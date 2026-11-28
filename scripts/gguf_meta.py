"""阶段 A：只读 GGUF 元数据，导出架构事实与张量角色签名（不修改现有 inventory）。

与 gguf_inventory.py 的分工：
  - gguf_inventory.py：读文件头，落盘每个张量的名字/形状/量化类型，供拓扑生成使用；
  - 本脚本：读同一批头部信息，但重点落盘"架构声明"与"角色-层签名"，
    用于判断任意新模型能否在不读 HF config 的前提下张出结构。

输出：
  out/inventory/<文件名>.meta.json

为什么单独一个文件而不是并进 tensors.json：
  现有 tensors.json 是 build_topology_qwen35.py 的输入契约，改它等于动已冻结的链路。
  新增 .meta.json 是并排产物，两个文件互不影响。

用法：
  uv run --no-project --with gguf python scripts/gguf_meta.py [gguf 路径]
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "data" / "gguf" / "Qwen3.5-9B-Q4_K_M.gguf"
OUT_DIR = ROOT / "out" / "inventory"

# 这些后缀只表示"存储形式"，不表示"接到哪个算子"，分析角色时剥掉。
WEIGHT_SUFFIXES = ("weight", "bias")

# 架构超参里值得单独抽出来的键（后缀匹配，键名本身带架构前缀，如 qwen3.block_count）。
HYPER_SUFFIXES = (
    "block_count", "context_length", "embedding_length", "feed_forward_length",
    "attention.head_count", "attention.head_count_kv", "attention.key_length",
    "attention.value_length", "attention.layer_norm_rms_epsilon",
    "full_attention_interval", "expert_count", "expert_used_count",
    "expert_shared_count", "expert_feed_forward_length", "rope.freq_base",
    "rope.dimension_count", "ssm.conv_kernel", "ssm.state_size", "ssm.group_count",
)


def to_jsonable(field) -> object:
    """把 GGUF 元数据字段转成可写入 JSON 的 Python 值；长数组只留长度与前若干项。"""
    from gguf import GGUFValueType

    types = field.types
    if not types:
        return None
    if types[0] == GGUFValueType.ARRAY:
        count = len(field.data)
        sub = types[-1]
        if sub == GGUFValueType.STRING:
            values = [bytes(field.parts[i]).decode("utf-8", "replace") for i in field.data]
        else:
            values = []
            for i in field.data:
                part = field.parts[i]
                values.append(part.tolist()[0] if hasattr(part, "tolist") else part)
        if count <= 64:
            return values
        return {"array_len": count, "head": values[:16]}
    part = field.parts[field.data[0]]
    if types[0] == GGUFValueType.STRING:
        return bytes(part).decode("utf-8", "replace")
    return part.tolist()[0] if hasattr(part, "tolist") else part


def role_of(tensor_name: str) -> str:
    """从张量名取"作用角色"：blk.7.attn_q.weight -> attn_q；token_embd.weight -> token_embd。"""
    parts = tensor_name.split(".")
    if len(parts) >= 3 and parts[0] == "blk":
        rest = parts[2:]
        if rest and rest[-1] in WEIGHT_SUFFIXES:
            rest = rest[:-1]
        return ".".join(rest) if rest else tensor_name
    return parts[0]


def layer_of(tensor_name: str) -> int | None:
    parts = tensor_name.split(".")
    if len(parts) >= 3 and parts[0] == "blk":
        try:
            return int(parts[1])
        except ValueError:
            return None
    return None


def main(argv: list[str]) -> int:
    from gguf import GGUFReader

    path = Path(argv[1]) if len(argv) > 1 else DEFAULT
    if not path.exists():
        print(f"文件不存在：{path}")
        return 1

    reader = GGUFReader(str(path), "r")

    # 元数据：全部键转成 JSON 友好值，同时抽出架构超参。
    metadata: dict[str, object] = {}
    general: dict[str, object] = {}
    hyper: dict[str, object] = {}
    for key in reader.fields:
        try:
            value = to_jsonable(reader.fields[key])
        except Exception as exc:  # 个别字段解码失败不应让整份审计失败
            value = f"<decode failed: {exc}>"
        metadata[key] = value
        if key.startswith("general."):
            general[key] = value
        if any(key.endswith("." + suffix) or key == suffix for suffix in HYPER_SUFFIXES):
            hyper[key] = value

    arch = general.get("general.architecture")

    # 张量角色直方图，以及逐层的角色集合（层类型推断的依据）。
    role_histogram: collections.Counter[str] = collections.Counter()
    per_layer: dict[int, set[str]] = collections.defaultdict(set)
    shape_order = None
    for tensor in reader.tensors:
        role = role_of(tensor.name)
        role_histogram[role] += 1
        layer = layer_of(tensor.name)
        if layer is not None:
            per_layer[layer].add(role)
        if shape_order is None:
            shape_order = len(tensor.shape)

    layer_roles = {str(k): sorted(v) for k, v in sorted(per_layer.items())}

    # 用角色集合给每层打一个"形状指纹"，相同指纹的层归为一类。
    # 这能在没有 layer_types 字段时，直接看出"哪些层是同一类"。
    groups: dict[tuple[str, ...], list[int]] = collections.defaultdict(list)
    for layer, roles in sorted(per_layer.items()):
        groups[tuple(sorted(roles))].append(layer)
    layer_classes = [
        {"roles": list(sig), "layers": layers, "count": len(layers)}
        for sig, layers in sorted(groups.items(), key=lambda kv: -len(kv[1]))
    ]

    ssm_layers = sorted(layer for layer, roles in per_layer.items() if any(r.startswith("ssm") or "linear_attn" in r for r in roles))

    out = {
        "file": path.name,
        "file_bytes": path.stat().st_size,
        "shape_order": shape_order,
        "general": general,
        "architecture": arch,
        "hyper": hyper,
        "tensor_count": len(reader.tensors),
        "role_histogram": dict(sorted(role_histogram.items())),
        "layer_count_seen": len(per_layer),
        "layer_roles": layer_roles,
        "layer_classes": layer_classes,
        "layers_with_linear_mixer": ssm_layers,
        "metadata": metadata,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / (path.stem + ".meta.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"file         : {path.name} ({path.stat().st_size/1e9:.3f} GB)")
    print(f"architecture : {arch}")
    print(f"tensors      : {len(reader.tensors)}  layers: {len(per_layer)}")
    print(f"hyper        : {json.dumps(hyper, ensure_ascii=False)[:400]}")
    print(f"layer classes: {len(layer_classes)}")
    for item in layer_classes:
        preview = ",".join(item["roles"])
        print(f"  [{item['count']:>2} layers] {preview[:150]}")
    print(f"linear mixer : {len(ssm_layers)} layers -> {ssm_layers[:12]}{' ...' if len(ssm_layers) > 12 else ''}")
    print(f"roles        : {json.dumps(dict(sorted(role_histogram.items())), ensure_ascii=False)}")
    print(f"written      : {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
