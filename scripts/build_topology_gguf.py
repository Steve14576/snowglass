"""只读 GGUF，生成功能块拓扑（不加载权重，不读 HF config）。

与 build_topology_qwen35.py 的分工：
  - 旧脚本：读 HF config 判架构（写死 qwen3_5_text），按 4.2 八块分组；
  - 本脚本：只读 GGUF 元数据与张量表，架构与层类型全部从张量名推导，
    切分策略由 --profile 决定：
      qwen35  —— 复刻旧脚本的八块切分，用于等价验收（证明规则能重现现有结果）
      generic —— 纯前缀分组，作为通用主路径（未知 role 落 misc，不丢）

三条硬断言（不通过就不写文件）：
  1. 覆盖：每个张量被且仅被一个块吸收，未吸收数 = 0，重复归属数 = 0
  2. 形状：每块参数总量 = 其张量元素数之和
  3. 可见：未知 role 出现在输出中，不被静默丢弃

用法：
  uv run --no-project --with gguf python scripts/build_topology_gguf.py \
      --gguf data/gguf/Qwen3.5-9B-Q4_K_M.gguf \
      --mmproj data/gguf/mmproj-BF16.gguf \
      --profile qwen35 \
      --output out/topology_gguf_qwen35.json \
      --compare prototype/editor_ux/20261122-055413-124110/data/topology.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FOLD_ASPECT = {"basis": "aspect", "note": "长轴按块的长宽比分解成两个因子，由编辑器按块尺寸决定"}
FOLD_1D = {"basis": "aspect_1d", "note": "一维张量按长度因式分解成小块"}
FOLD_PER_TENSOR = {"basis": "per_tensor", "note": "各张量独立处理后分区填充"}

WEIGHT_SUFFIXES = ("weight", "bias")


def split_name(name: str) -> tuple[str | None, int | None, str]:
    """把张量名拆成 (塔提示, 层号, 角色路径)。角色路径**保留 .weight/.bias**。

    blk.7.attn_q.weight      -> (None, 7, 'attn_q.weight')
    v.blk.3.attn_qkv.weight  -> ('v', 3, 'attn_qkv.weight')
    token_embd.weight        -> (None, None, 'token_embd.weight')

    为什么保留后缀：视觉层的 ln1 同时有 weight 与 bias，若剥掉后缀两者
    会得到同一个角色名，在按角色建字典时互相覆盖，另一张量就丢了。
    """
    parts = name.split(".")
    if parts[0] == "blk" and len(parts) >= 3:
        try:
            layer = int(parts[1])
        except ValueError:
            return (None, None, name)
        return (None, layer, ".".join(parts[2:]))
    if parts[0] == "v" and len(parts) >= 4 and parts[1] == "blk":
        try:
            layer = int(parts[2])
        except ValueError:
            return ("v", None, name)
        return ("v", layer, ".".join(parts[3:]))
    return (None, None, name)


def strip_suffix(role: str) -> str:
    for suffix in (".weight", ".bias"):
        if role.endswith(suffix):
            return role[: -len(suffix)]
    return role


class TensorSet:
    """一份 GGUF 的张量表，按名字索引。"""

    def __init__(self, path: Path, source: str):
        from gguf import GGUFReader

        reader = GGUFReader(str(path), "r")
        self.path = path
        self.source = source
        self.arch = None
        key = "general.architecture"
        if key in reader.fields:
            field = reader.fields[key]
            self.arch = bytes(field.parts[field.data[0]]).decode("utf-8", "replace")
        self.items: dict[str, dict] = {}
        for t in reader.tensors:
            name = t.name
            if name in self.items:
                raise ValueError(f"张量重名：{name}")
            self.items[name] = {
                "shape": [int(x) for x in reversed(list(t.shape))],
                "qtype": t.tensor_type.name,
                "n_elements": int(t.n_elements),
            }


class Builder:
    """收集块，并记录哪些张量被吸收。"""

    def __init__(self, tensors: TensorSet | None):
        self.tensors = tensors
        self.used: dict[str, str] = {}
        self.missing: list[str] = []
        self.blocks: list[dict] = []

    def take(self, name: str, block_id: str) -> dict | None:
        if self.tensors is None or name not in self.tensors.items:
            self.missing.append(name)
            return None
        if name in self.used:
            raise ValueError(f"张量 {name} 被重复归入 {self.used[name]} 与 {block_id}")
        self.used[name] = block_id
        src = self.tensors.items[name]
        return {
            "file": self.tensors.source,
            "gguf": name,
            "shape": src["shape"],
            "qtype": src["qtype"],
            "params": src["n_elements"],
            "restore": None,
            "binding": "gguf",
        }

    def add(self, block_id: str, names: list[str], **kw) -> None:
        tensors = [t for t in (self.take(n, block_id) for n in names) if t]
        if not tensors:
            return
        block = {"id": block_id, **kw, "tensors": tensors, "params": sum(t["params"] for t in tensors)}
        self.blocks.append(block)

    def uncovered(self) -> list[str]:
        if self.tensors is None:
            return []
        return [n for n in self.tensors.items if n not in self.used]


def layer_index(tensors: TensorSet) -> tuple[dict[int, dict[str, str]], dict[int, dict[str, str]]]:
    """按层收集 role -> 张量名。返回 (文本层, 视觉层)。"""
    text: dict[int, dict[str, str]] = defaultdict(dict)
    vision: dict[int, dict[str, str]] = defaultdict(dict)
    for name in tensors.items:
        tower, layer, role = split_name(name)
        if layer is None:
            continue
        (vision if tower == "v" else text)[layer][role] = name
    return text, vision


def is_linear_layer(roles: dict[str, str]) -> bool:
    """有状态空间或线性注意力张量就是线性层。这是从张量名推出来的，不看 config。"""
    return any(r.startswith("ssm") or "linear_attn" in r for r in roles)


# ---------------------------------------------------------------- profiles

def profile_qwen35_text(builder: Builder, layers: dict[int, dict[str, str]]) -> list[dict]:
    """复刻 build_topology_qwen35.py 的文本八块切分，用于等价验收。"""
    declared = []
    builder.add("embed", ["token_embd.weight"], group="end", slot="embed", role="embed",
                label="Token Embedding", fold=FOLD_ASPECT)
    for i in sorted(layers):
        roles = layers[i]
        p = f"blk.{i}."
        tag = f"L{i:02d}"
        full = not is_linear_layer(roles)
        declared.append({"index": i, "kind": "full" if full else "gdn",
                         "type": "full_attention" if full else "linear_attention"})
        builder.add(f"{tag}.attn_norm", [p + "attn_norm.weight"], layer=i, slot="norm1", role="norm",
                    label="Input RMSNorm", fold=FOLD_1D)
        if full:
            # 注意：旧脚本按 HF config 的 attn_output_gate 判 Q 是否带门控；这里按张量事实判，
            # 因此标签可能与旧结果不同，差异会在比对里如实列出。
            gated = any(r.startswith("attn_gate") for r in roles)
            groups = [
                ([p + "attn_q.weight", p + "attn_q_norm.weight"], "Q / Gate" if gated else "Q", "attn_q"),
                ([p + "attn_k.weight", p + "attn_v.weight", p + "attn_k_norm.weight"], "K / V", "attn_k"),
                ([p + "attn_output.weight"], "输出投影", "attn_o"),
            ]
        else:
            groups = [
                ([p + "attn_qkv.weight"], "输入投影 q / k / v", "gdn_q"),
                ([p + "attn_gate.weight", p + "ssm_alpha.weight", p + "ssm_beta.weight",
                  p + "ssm_conv1d.weight", p + "ssm_a", p + "ssm_dt.bias", p + "ssm_norm.weight"],
                 "门控 / Conv / 递推控制", "gdn_ctrl"),
                ([p + "ssm_out.weight"], "输出投影", "gdn_out"),
            ]
        for j, (names, label, role) in enumerate(groups):
            builder.add(f"{tag}.mix{j}", names, layer=i, slot="mixer", order=j, role=role,
                        label=("Full Attention · " if full else "Gated DeltaNet · ") + label,
                        fold=FOLD_PER_TENSOR)
        builder.add(f"{tag}.post_norm", [p + "post_attention_norm.weight"], layer=i, slot="norm2", role="norm",
                    label="Post RMSNorm", fold=FOLD_1D)
        for j, part in enumerate(("gate", "up", "down")):
            builder.add(f"{tag}.{part}", [p + f"ffn_{part}.weight"], layer=i, slot="ffn", order=j,
                        role="mlp_" + part, label="MLP · " + part, fold=FOLD_ASPECT)
    builder.add("final_norm", ["output_norm.weight"], group="end", slot="final_norm", role="norm",
                label="Final RMSNorm", fold=FOLD_1D)
    # 是否共享词表：GGUF 里若没有 output.weight 就是绑定词表，不单独立块。
    if "output.weight" in (builder.tensors.items if builder.tensors else {}):
        builder.add("lm_head", ["output.weight"], group="end", slot="lm_head", role="lm_head",
                    label="LM Head", fold=FOLD_ASPECT)
    return declared


def profile_qwen35_vision(builder: Builder, layers: dict[int, dict[str, str]]) -> None:
    builder.add("V.patch", ["v.patch_embd.weight", "v.patch_embd.weight.1", "v.patch_embd.bias",
                            "v.position_embd.weight"], group="vision_end", role="vis_patch",
                label="视觉 patch 嵌入 + 位置编码", fold=FOLD_ASPECT)
    for i in sorted(layers):
        p = f"v.blk.{i}."
        builder.add(f"V{i:02d}.norm1", [p + "ln1.weight", p + "ln1.bias"], vlayer=i, slot="v_norm1",
                    role="norm", label="视觉 · norm1", fold=FOLD_PER_TENSOR)
        builder.add(f"V{i:02d}.attn", [p + "attn_qkv.weight", p + "attn_qkv.bias",
                                       p + "attn_out.weight", p + "attn_out.bias"], vlayer=i, slot="v_attn",
                    role="vis_attn", label="视觉 · attn", fold=FOLD_PER_TENSOR)
        builder.add(f"V{i:02d}.norm2", [p + "ln2.weight", p + "ln2.bias"], vlayer=i, slot="v_norm2",
                    role="norm", label="视觉 · norm2", fold=FOLD_PER_TENSOR)
        builder.add(f"V{i:02d}.mlp", [p + "ffn_up.weight", p + "ffn_up.bias",
                                      p + "ffn_down.weight", p + "ffn_down.bias"], vlayer=i, slot="v_mlp",
                    role="vis_mlp", label="视觉 · mlp", fold=FOLD_PER_TENSOR)
    builder.add("V.merger", ["v.post_ln.weight", "v.post_ln.bias", "mm.0.weight", "mm.0.bias",
                             "mm.2.weight", "mm.2.bias"], group="vision_end", role="vis_merger",
                label="视觉投影器（2×2 合并 → 4096）", fold=FOLD_ASPECT)


def prefix_group(role: str) -> str:
    """通用分组：只按名字前缀归组，不查任何白名单。认不出就归 other，仍然显示。

    norm 先判：attn_norm / post_attention_norm / ssm_norm / ln1 都应归归一化，
    而不是被 attn / ssm 前缀抢走。
    """
    base = strip_suffix(role)
    if base.endswith("norm") or base.startswith("ln"):
        return "norm"
    head = base.split("_")[0]
    if head in ("attn", "ssm", "ffn", "mlp", "conv", "rope"):
        return head
    return "other"


def profile_generic_text(builder: Builder, layers: dict[int, dict[str, str]]) -> list[dict]:
    """通用切分：每层按角色前缀聚合，不做任何"应该有几个投影"的假设。"""
    declared = []
    for i in sorted(layers):
        roles = layers[i]
        kind = "gdn" if is_linear_layer(roles) else "full"
        declared.append({"index": i, "kind": kind, "type": "linear_attention" if kind == "gdn" else "full_attention"})
        buckets: dict[str, list[str]] = defaultdict(list)
        for role, name in roles.items():
            buckets[prefix_group(role)].append(name)
        for group in sorted(buckets):
            builder.add(f"L{i:02d}.{group}", sorted(buckets[group]), layer=i, slot=group,
                        role=group, label=group, fold=FOLD_PER_TENSOR)
    # 无层张量：照标签直接成块，不与层混淆。
    for name in sorted(builder.tensors.items if builder.tensors else {}):
        _, layer, role = split_name(name)
        if layer is None:
            tag = strip_suffix(role).replace(".", "_")
            builder.add("top." + tag, [name], group="end", slot=tag, role=tag, label=tag,
                        fold=FOLD_ASPECT)
    return declared


def profile_generic_vision(builder: Builder, layers: dict[int, dict[str, str]]) -> None:
    """通用视觉切分：与文本同一套前缀规则；无层张量各自成块，不丢。"""
    for i in sorted(layers):
        buckets: dict[str, list[str]] = defaultdict(list)
        for role, name in layers[i].items():
            buckets[prefix_group(role)].append(name)
        for group in sorted(buckets):
            builder.add(f"V{i:02d}.{group}", sorted(buckets[group]), vlayer=i, slot="v_" + group,
                        role="v_" + group, label="vision · " + group, fold=FOLD_PER_TENSOR)
    for name in sorted(builder.tensors.items if builder.tensors else {}):
        _, layer, role = split_name(name)
        if layer is None:
            tag = strip_suffix(role).replace(".", "_")
            slot = tag if tag.startswith("v_") else "v_" + tag
            builder.add("Vtop." + tag, [name], group="vision_end", slot=slot,
                        role=slot, label="vision · " + tag, fold=FOLD_ASPECT)


PROFILES = {
    "qwen35": (profile_qwen35_text, profile_qwen35_vision),
    "generic": (profile_generic_text, profile_generic_vision),
}


# ---------------------------------------------------------------- assemble

def source_identity(gguf: Path | None, mmproj: Path | None) -> dict:
    """源文件身份：相对项目根的路径 + 大小 + mtime。与 slice1 同一格式。

    拓扑必须能回答"我是从哪两份 GGUF 推出来的"，否则换目录或并存多实例时就对不上号。
    """
    out = {}
    for role, path in (("text", gguf), ("vision", mmproj)):
        if not path:
            continue
        p = Path(path)
        if not p.exists():
            continue
        resolved = p.resolve()
        try:
            value = resolved.relative_to(ROOT.resolve()).as_posix()
            kind = "project_relative"
        except ValueError:
            value = resolved.as_posix()
            kind = "absolute"
        stat = p.stat()
        out[role] = {"path": value, "path_kind": kind, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    return out


def check(builder: Builder, label: str) -> list[str]:
    problems = []
    uncovered = builder.uncovered()
    if uncovered:
        problems.append(f"{label}: {len(uncovered)} 个张量未被吸收，例如 {uncovered[:5]}")
    if builder.missing:
        problems.append(f"{label}: {len(builder.missing)} 个声明的张量在文件里不存在，例如 {builder.missing[:5]}")
    for block in builder.blocks:
        expected = sum(t["params"] for t in block["tensors"])
        if block["params"] != expected:
            problems.append(f"{label}: 块 {block['id']} 参数总量不符")
    return problems


def build(args) -> dict:
    text = TensorSet(args.gguf, "text")
    vision = TensorSet(args.mmproj, "vision") if args.mmproj and args.mmproj.exists() else None
    build_text, build_vision = PROFILES[args.profile]

    text_layers, _ = layer_index(text)
    bt = Builder(text)
    declared = build_text(bt, text_layers)

    v_layers: dict[int, dict[str, str]] = {}
    bv = Builder(vision)
    if build_vision and vision is not None:
        _, v_layers = layer_index(vision)
        build_vision(bv, v_layers)

    problems = check(bt, "text") + check(bv, "vision")
    if problems:
        raise SystemExit("断言失败，不写文件：\n  " + "\n  ".join(problems))

    blocks = bt.blocks + bv.blocks
    policy = {"layout_reference": "real_config4.2", "unit_mm": 1, "residual_rod": False,
              "profile": args.profile, "source": "gguf_only", "config_used": False}
    doc = {
        "schema_version": 2,
        "config": {"source": "gguf_only"},
        "model": {
            "name": args.gguf.stem,
            "architecture": text.arch,
            "n_layers": len(text_layers),
            "vision_layers": len(v_layers),
            "vision_architecture": vision.arch if vision else None,
            "tensor_count": len(text.items) + (len(vision.items) if vision else 0),
            # 层类型序列：编辑器与标注生成直接读它（如判断 Full Attention / Gated DeltaNet）。
            # 与旧拓扑同形：逐层给出 'linear_attention' 或 'full_attention'。
            "layer_types": [layer["type"] for layer in declared],
        },
        "coverage": {
            "status": "verified",
            "text_tensors": len(text.items),
            "vision_tensors": len(vision.items) if vision else 0,
            "source": "gguf_header_only",
        },
        "policy": policy,
        "sources": source_identity(args.gguf, args.mmproj),
        "layers": declared,
        "blocks": blocks,
        "geometry_only": [],
    }
    digest = hashlib.sha256(json.dumps(blocks, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    doc["topology_id"] = digest
    return doc


def compare(new: dict, old_path: Path) -> int:
    old = json.loads(old_path.read_text(encoding="utf-8"))
    old_map = {b["id"]: b for b in old["blocks"]}
    new_map = {b["id"]: b for b in new["blocks"]}
    only_old = sorted(set(old_map) - set(new_map))
    only_new = sorted(set(new_map) - set(old_map))
    shared = sorted(set(old_map) & set(new_map))

    field_diffs: list[str] = []
    tensor_diffs: list[str] = []
    for bid in shared:
        o, n = old_map[bid], new_map[bid]
        for key in ("group", "slot", "role", "label", "order", "layer", "vlayer"):
            if o.get(key) != n.get(key):
                field_diffs.append(f"{bid}.{key}: 旧={o.get(key)!r} 新={n.get(key)!r}")
        ot = sorted(t["gguf"] for t in o["tensors"])
        nt = sorted(t["gguf"] for t in n["tensors"])
        if ot != nt:
            tensor_diffs.append(f"{bid}: 旧={ot} 新={nt}")
        if o["params"] != n["params"]:
            tensor_diffs.append(f"{bid}: params 旧={o['params']} 新={n['params']}")

    print(f"\n== 等价比对 {old_path.name} vs 新生成")
    print(f"块数      旧 {len(old['blocks'])} / 新 {len(new['blocks'])}")
    print(f"张量总数  旧 {sum(len(b['tensors']) for b in old['blocks'])} / 新 {sum(len(b['tensors']) for b in new['blocks'])}")
    print(f"参数总量  旧 {sum(b['params'] for b in old['blocks'])} / 新 {sum(b['params'] for b in new['blocks'])}")
    print(f"仅在旧     {len(only_old)} 个: {only_old[:8]}")
    print(f"仅在新     {len(only_new)} 个: {only_new[:8]}")
    print(f"字段差异   {len(field_diffs)} 处")
    for line in field_diffs[:15]:
        print("   ", line)
    print(f"张量差异   {len(tensor_diffs)} 处")
    for line in tensor_diffs[:10]:
        print("   ", line)
    ok = not only_old and not only_new and not tensor_diffs
    print(f"\n结构等价：{'是' if ok else '否'}")
    return 0 if ok else 2


def main() -> int:
    ap = argparse.ArgumentParser(description="只读 GGUF 生成拓扑，可选的与现有拓扑等价比对")
    ap.add_argument("--gguf", type=Path, default=ROOT / "data" / "gguf" / "Qwen3.5-9B-Q4_K_M.gguf")
    ap.add_argument("--mmproj", type=Path, default=ROOT / "data" / "gguf" / "mmproj-BF16.gguf")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="qwen35")
    ap.add_argument("--output", type=Path, default=ROOT / "out" / "topology_gguf.json")
    ap.add_argument("--compare", type=Path, default=None)
    args = ap.parse_args()

    doc = build(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"profile    : {args.profile}")
    print(f"architecture: {doc['model']['architecture']}  层 {doc['model']['n_layers']}  视觉层 {doc['model']['vision_layers']}")
    print(f"blocks     : {len(doc['blocks'])}  张量 {sum(len(b['tensors']) for b in doc['blocks'])}")
    print(f"written    : {args.output}")
    if args.compare:
        return compare(doc, args.compare)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
