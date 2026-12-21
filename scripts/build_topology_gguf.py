"""张量目录与架构规则 → 展示拓扑。数值切片、下载和工程写入不在这里。

新导入由 model_import 读文件集、固定选择并生成报告，再调用 build_catalogs。
架构表、命名规则和既有块分组在这里保留；按实际架构选规则，不由旧 profile 报告决定。
build_catalogs 返回 (topology, notes)，不访问文件系统、不用全局诊断传状态。
build(args) 和 LAST_NOTES 仅是已有脚本测试的兼容包装，不是第二套工程导入器。
未知角色按原名保留；额外塔的未排布参数单列，不把展示结构当作真实计算图。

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
import copy
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FOLD_ASPECT = {"basis": "aspect", "note": "长轴按块的长宽比分解成两个因子，由编辑器按块尺寸决定"}
FOLD_1D = {"basis": "aspect_1d", "note": "一维张量按长度因式分解成小块"}
FOLD_PER_TENSOR = {"basis": "per_tensor", "note": "各张量独立处理后分区填充"}

WEIGHT_SUFFIXES = ("weight", "bias")


# 栈路径表：把“层”从任意命名里识别出来。顺序即优先级，第一条命中即用。
# 括号 1 = 层号，括号 2 = 层内角色路径。
# 这张表是“换一种命名”的唯一入口：新增一种命名 = 加一行正则，不改代码分支。
STACK_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern), tower) for pattern, tower in (
        (r"^v\.blk\.(\d+)\.(.+)$", "vision"),          # llama.cpp 视觉塔
        (r"^blk\.(\d+)\.(.+)$", "text"),              # llama.cpp 全家族
        (r"^model\.layers\.(\d+)\.(.+)$", "text"),     # HF 原生 decoder
        (r"^transformer\.h\.(\d+)\.(.+)$", "text"),    # GPT-2 系
        # vit./model.vision_model. 必须排在通用 encoder 规则之前，否则被抢成 encoder
        (r"^vit\.encoder\.layer\.(\d+)\.(.+)$", "vision"),       # ViT / DINOv2
        (r"^model\.vision_model\.encoder\.layers?\.(\d+)\.(.+)$", "vision"),
        # 可选小写前缀：bert./roberta./deberta./xlm_roberta. 等
        (r"^(?:[a-z_]+\.)?encoder\.layer\.(\d+)\.(.+)$", "encoder"),  # BERT 系（单数 layer）
        (r"^(?:[a-z_]+\.)?encoder\.blocks?\.(\d+)\.(.+)$", "encoder"), # T5 / whisper
        (r"^(?:[a-z_]+\.)?decoder\.blocks?\.(\d+)\.(.+)$", "decoder"), # T5 / whisper
        (r"^model\.encoder\.layers?\.(\d+)\.(.+)$", "encoder"),  # BART
        (r"^model\.decoder\.layers?\.(\d+)\.(.+)$", "decoder"),  # BART
        (r"^wav2vec2?\.encoder\.layers\.(\d+)\.(.+)$", "encoder"),
        (r"^layers\.(\d+)\.(.+)$", "text"),           # 少数自定义实现，放最后
    )
)


def split_name(name: str) -> tuple[str, int | None, str]:
    """把张量名拆成 (塔, 层号, 角色路径)。角色路径**保留 .weight/.bias**。

    blk.7.attn_q.weight                      -> ('text', 7, 'attn_q.weight')
    v.blk.3.attn_qkv.weight                  -> ('vision', 3, 'attn_qkv.weight')
    encoder.layer.0.attention.self.query     -> ('encoder', 0, 'attention.self.query')
    token_embd.weight                        -> ('text', None, 'token_embd.weight')

    为什么保留后缀：视觉层的 ln1 同时有 weight 与 bias，若剥掉后缀两者
    会得到同一个角色名，在按角色建字典时互相覆盖，另一张量就丢了。
    """
    for pattern, tower in STACK_PATTERNS:
        match = pattern.match(name)
        if not match:
            continue
        try:
            layer = int(match.group(1))
        except ValueError:
            break
        return tower, layer, normalize_role(match.group(2))
    return "text", None, normalize_role(name)


# HF 命名 → llama.cpp 命名。架构表是按后者写的；不归一化的话，
# 同一个模型从 GGUF 进来能命中表，从 safetensors 进来 0 命中，结果天差地别。
ROLE_ALIASES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(a), b) for a, b in (
        (r"^self_attn\.q_proj\.", "attn_q."),
        (r"^self_attn\.k_proj\.", "attn_k."),
        (r"^self_attn\.v_proj\.", "attn_v."),
        (r"^self_attn\.o_proj\.", "attn_output."),
        (r"^mlp\.gate_proj\.", "ffn_gate."),
        (r"^mlp\.up_proj\.", "ffn_up."),
        (r"^mlp\.down_proj\.", "ffn_down."),
        (r"^input_layernorm\.", "attn_norm."),
        (r"^post_attention_layernorm\.", "ffn_norm."),
        (r"^embed_tokens\.", "token_embd."),
        (r"^model\.embed_tokens\.", "token_embd."),
        (r"^lm_head\.", "output."),
        (r"^model\.norm\.", "output_norm."),
        # BERT 系：post-norm 结构（attn → LN → ffn → LN），与四槽的 pre-norm 顺序
        # 本来就不同；先保证四类部件各归各位，顺序差异由报告标注。
        (r"^attention\.output\.dense\.", "attn_output."),   # 必须排在 output.dense 之前
        (r"^attention\.self\.query\.", "attn_q."),
        (r"^attention\.self\.key\.", "attn_k."),
        (r"^attention\.self\.value\.", "attn_v."),
        (r"^intermediate\.dense\.", "ffn_up."),
        (r"^output\.dense\.", "ffn_down."),
        # ViT：注意力在 attention.attention.*，两个 norm 是 layernorm_before/after
        (r"^attention\.attention\.query\.", "attn_q."),
        (r"^attention\.attention\.key\.", "attn_k."),
        (r"^attention\.attention\.value\.", "attn_v."),
        (r"^layernorm_before\.", "attn_norm."),
        (r"^layernorm_after\.", "ffn_norm."),
        # T5 的门控 / 非门控 FFN：DenseReluDense.wi_0 / wi_1 / wi / wo
        (r"^layer\.\d+\.DenseReluDense\.wi_0\.", "ffn_gate."),
        (r"^layer\.\d+\.DenseReluDense\.wi_1\.", "ffn_up."),
        (r"^layer\.\d+\.DenseReluDense\.wi\.", "ffn_up."),
        (r"^layer\.\d+\.DenseReluDense\.wo\.", "ffn_down."),
        # MoE：expert 权重是一个 3D 张量 [n_expert, ...]，router 是门控
        (r"^self_attn\.q_norm\.weight$", "qk_norm_q"),
        (r"^self_attn\.k_norm\.weight$", "qk_norm_k"),
        (r"^mlp\.experts\.down_proj$", "ffn_down"),
        (r"^mlp\.experts\.gate_up_proj$", "ffn_up"),
        (r"^mlp\.gate\.weight$", "router"),
        # Qwen2-MoE 多一组共享专家
        (r"^mlp\.shared_expert\.down_proj\.weight$", "ffn_down_shared"),
        (r"^mlp\.shared_expert\.gate_proj\.weight$", "ffn_gate_shared"),
        (r"^mlp\.shared_expert\.up_proj\.weight$", "ffn_up_shared"),
        (r"^mlp\.shared_expert_gate\.weight$", "router_shared"),
    )
)


def normalize_role(role: str) -> str:
    """把 HF 风格的角色路径换成架构表认识的名字；认不出就原样返回。"""
    for pattern, repl in ROLE_ALIASES:
        if pattern.match(role):
            return pattern.sub(repl, role, count=1)
    return role


def strip_suffix(role: str) -> str:
    for suffix in (".weight", ".bias"):
        if role.endswith(suffix):
            return role[: -len(suffix)]
    return role


class TensorSet:
    """一份 GGUF 的张量表，按名字索引。"""

    kind = "gguf"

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
        # 已知不排布的张量（属于其它塔）。不参与“漏了”的断言，但会单独报告。
        self.expected_unused: set[str] = set()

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
            "binding": getattr(self.tensors, "kind", "gguf"),
        }

    def add(self, block_id: str, names: list[str], **kw) -> None:
        tensors = [t for t in (self.take(n, block_id) for n in names) if t]
        if not tensors:
            return
        # id 必须唯一：generic 配方按前缀聚合时，不同张量可能落到同一个 tag
        # （RWKV 的 output_norm 就撞了两次）。重名会让前端按 id 建节点时互相覆盖，
        # 表现成“块数对了但少几个几何”。
        taken = {b["id"] for b in self.blocks}
        unique, suffix = block_id, 2
        while unique in taken:
            unique = f"{block_id}_{suffix}"
            suffix += 1
        block = {"id": unique, **kw, "tensors": tensors, "params": sum(t["params"] for t in tensors)}
        # 3D 张量 = N 个专家堆在一起（MoE 的 expert 权重就是这么存的）。
        # 记下 N，不拆块：张量确实只有一个，拆成 N 块会让切片统计重复计数。
        if len(tensors) == 1 and len(tensors[0]["shape"]) == 3:
            block["parallel"] = int(tensors[0]["shape"][0])
        self.blocks.append(block)

    def uncovered(self) -> list[str]:
        if self.tensors is None:
            return []
        return [n for n in self.tensors.items if n not in self.used and n not in self.expected_unused]

    def uncovered_unarranged(self) -> list[str]:
        """属于未排布塔的张量：不是漏，但必须在报告里点名。"""
        if self.tensors is None:
            return []
        return [n for n in self.tensors.items if n not in self.used and n in self.expected_unused]


def layer_index(tensors: TensorSet) -> dict[str, dict[int, dict[str, str]]]:
    """按塔收集 role -> 张量名。返回 {塔: {层号: {role: 名字}}}。

    塔名取自 STACK_PATTERNS（text / vision / encoder / decoder）。
    一个文件里可以有多个塔（whisper 的 encoder+decoder、CLIP 的双塔）。
    """
    towers: dict[str, dict[int, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    for name in tensors.items:
        tower, layer, role = split_name(name)
        if layer is None:
            continue
        towers[tower][layer][role] = name
    return towers


# 旧 build(args) 的测试兼容诊断；新导入只用 build_catalogs 返回的本次 notes。
# 不把这个全局变量用于并发请求或工程发布。
LAST_NOTES: list[str] = []


def tower_summary(towers: dict[str, dict[int, dict[str, str]]]) -> tuple[str, list[str]]:
    """选主塔，并给出人读的塔摘要。

    主塔优先 text；没有 text 时取层数最多的塔（whisper 只有 encoder/decoder）。
    其余塔不会被排布，但**必须写进摘要**——静默丢弃多出来的塔，
    等于告诉用户这个模型只有一半。
    """
    if not towers:
        return "text", ["未识别到层栈：所有张量都在 globals"]
    main = "text" if "text" in towers else max(towers, key=lambda k: len(towers[k]))
    layers = len(towers[main])
    extras = {k: len(v) for k, v in towers.items() if k != main}
    if not extras:
        return main, [f"{main}（{layers} 层）"]
    detail = "、".join(f"{k} {n} 层" for k, n in sorted(extras.items()))
    return main, [f"{main} {layers} 层、{detail}（仅排布 {main}）"]


def is_linear_layer(roles: dict[str, str]) -> bool:
    """有状态空间或线性注意力张量就是线性层。这是从张量名推出来的，不看 config。"""
    return any(r.startswith("ssm") or "linear_attn" in r for r in roles)


# ---------------------------------------------------------------- profiles

# qwen35 的文本配方已迁到 ARCH_SPECS["qwen35"]。文本与视觉现在都是“查表”。

# 视觉塔的架构表。与 ARCH_SPECS 同构：槽位 + role 正则 + 标签 + 折叠。
# 以前这里是一个函数，里面硬编码了 v.blk.N.ln1 这些全名；
# 换一个视觉塔就得再写一个函数，而写函数就又开始“为某个模型开分叉”。
# 现在加一个视觉塔 = 加一条表，名字用 split_name 之后的 role（不带 v.blk.N 前缀）。
VISION_SPECS: dict[str, dict] = {
    "qwen35": {
        "ends": [
            {"id": "V.patch", "pos": "head", "slot": "vision_end", "role": "vis_patch",
             "label": "视觉 patch 嵌入 + 位置编码", "fold": "aspect",
             "names": [r"^patch_embd\.weight$", r"^patch_embd\.weight\.1$",
                       r"^patch_embd\.bias$", r"^position_embd\.weight$"]},
            {"id": "V.merger", "pos": "tail", "slot": "vision_end", "role": "vis_merger",
             "label": "视觉投影器（2×2 合并 → 4096）", "fold": "aspect",
             "names": [r"^post_ln\.weight$", r"^post_ln\.bias$", r"^mm\.0\.weight$",
                       r"^mm\.0\.bias$", r"^mm\.2\.weight$", r"^mm\.2\.bias$"]},
        ],
        "slots": [
            {"id": "norm1", "slot": "v_norm1", "role": "norm", "label": "视觉 · norm1",
             "fold": "per_tensor", "names": [r"^ln1\.weight$", r"^ln1\.bias$"]},
            {"id": "attn", "slot": "v_attn", "role": "vis_attn", "label": "视觉 · attn",
             "fold": "per_tensor", "names": [r"^attn_qkv\.weight$", r"^attn_qkv\.bias$",
                                             r"^attn_out\.weight$", r"^attn_out\.bias$"]},
            {"id": "norm2", "slot": "v_norm2", "role": "norm", "label": "视觉 · norm2",
             "fold": "per_tensor", "names": [r"^ln2\.weight$", r"^ln2\.bias$"]},
            {"id": "mlp", "slot": "v_mlp", "role": "vis_mlp", "label": "视觉 · mlp",
             "fold": "per_tensor", "names": [r"^ffn_up\.weight$", r"^ffn_up\.bias$",
                                             r"^ffn_down\.weight$", r"^ffn_down\.bias$"]},
        ],
    },
}


def loose_roles(builder: Builder) -> dict[str, str]:
    """无层张量的 role -> 名字。视觉塔的 patch / merger 就在这一层。

    有层张量（v.blk.3.ln1.weight）的 role 不含 v.blk.N 前缀；
    无层张量（v.patch_embd.weight）却还带着 v.。
    这里把 v. 剥掉，让表里的正则只看部件名。
    """
    out: dict[str, str] = {}
    for name in (builder.tensors.items if builder.tensors else {}):
        _, layer, role = split_name(name)
        if layer is None:
            out[role[2:] if role.startswith("v.") else role] = name
    return out


def build_vision_from_spec(builder: Builder, layers: dict[int, dict[str, str]], spec: dict) -> None:
    """按视觉表生成块。只查表，不判断“这是哪个模型的视觉塔”。"""
    loose = loose_roles(builder)
    for item in spec.get("ends", []):
        if item.get("pos") != "head":
            continue
        names = pick(loose, item["names"])
        if names:
            builder.add(item["id"], names, group="vision_end", role=item["role"],
                        label=item["label"], fold=FOLDS[item["fold"]])
    for i in sorted(layers):
        roles = layers[i]
        for slot_spec in spec.get("slots", []):
            names = pick(roles, slot_spec["names"])
            if names:
                builder.add(f"V{i:02d}.{slot_spec['id']}", names, vlayer=i,
                            slot=slot_spec["slot"], role=slot_spec["role"],
                            label=slot_spec["label"], fold=FOLDS[slot_spec["fold"]])
    for item in spec.get("ends", []):
        if item.get("pos") != "tail":
            continue
        names = pick(loose, item["names"])
        if names:
            builder.add(item["id"], names, group="vision_end", role=item["role"],
                        label=item["label"], fold=FOLDS[item["fold"]])


LABELS = {
    ("mixer", "decay"): "衰减 / 更新",
    ("mixer", "rkv"): "R/K/V 投影",
    ("mixer", "gate"): "门控",
    ("mixer", "attn"): "注意力",
    ("mixer", "q"): "Q 投影",
    ("mixer", "k"): "K 投影",
    ("mixer", "v"): "V 投影",
    ("mixer", "o"): "输出投影",
    ("mixer", "in"): "输入投影",
    ("mixer", "ssm"): "SSM / Conv",
    ("mixer", "out"): "输出投影",
    ("mixer", "time"): "混合器",
    ("ffn", "gate"): "上投影 · Gate",
    ("ffn", "up"): "上投影 · Up",
    ("ffn", "down"): "下投影 · Down",
    ("ffn", "key"): "ChannelMix · Key",
    ("ffn", "value"): "ChannelMix · Value",
    ("ffn", "ffn"): "前馈",
    ("norm1", "norm1"): "输入 Norm",
    ("norm1", "norm"): "Norm",
    ("norm2", "norm2"): "后置 Norm",
}

# 槽内排序：layout 的 group() 按 order 从小到大从左到右排。
ORDER = {"norm1": 0, "in": 1, "q": 1, "decay": 1, "key": 1, "gate": 1,
         "ssm": 2, "k": 2, "rkv": 2, "up": 2, "time": 2,
         "v": 3, "ffn": 3, "o": 4, "out": 4, "down": 4, "value": 5, "other": 9}


def classify(role: str) -> tuple[str, str]:
    """把张量名映射到（槽位, 组名）。

    槽位只有 norm1 / mixer / norm2 / ffn / other 五种，与 layout.js 的专用配方对齐；
    组名决定同槽内拆几块（TimeMix 拆成 rkv / decay / gate，ChannelMix 拆成 key / value）。
    旧版只按首段前缀分组，`channel_mix` 和 `time_mix` 都被归成 other，
    24 个张量堆成一块，看上去就像模型“缺了一大块”。
    """
    base = strip_suffix(role).lower()
    # norm 先判：第 2 个 norm 必须归 norm2，否则会被 attn 前缀抢走
    if re.search(r"(attn_norm_2|post_attention_norm|ffn_norm|pre_ffn_norm|ln_?2\b|norm_2$)", base):
        return "norm2", "norm2"
    if re.search(r"(attn_norm|input_layernorm|attention_norm|ln_?1\b)", base):
        return "norm1", "norm1"
    if "norm" in base or base.startswith("ln"):
        return "norm1", "norm"
    # FFN 类：channel_mix 是 RWKV 的前馈，不是混合器
    if "channel_mix" in base:
        if "key" in base:
            return "ffn", "key"
        if "value" in base:
            return "ffn", "value"
        return "ffn", "ffn"
    if re.search(r"(ffn|mlp|feed_forward)", base):
        if "gate" in base:
            return "ffn", "gate"
        if re.search(r"(up|proj_up)", base):
            return "ffn", "up"
        if re.search(r"(down|proj_down)", base):
            return "ffn", "down"
        return "ffn", "ffn"
    # 混合器类
    if "time_mix" in base:
        if re.search(r"time_mix_(a\d|w|decay)", base):
            return "mixer", "decay"
        if re.search(r"time_mix_(k|v|r)", base):
            return "mixer", "rkv"
        if re.search(r"time_mix_(g|gk|gv|xg)", base):
            return "mixer", "gate"
        return "mixer", "time"
    if re.search(r"(ssm_in|ssm_x\b|in_proj)", base):
        return "mixer", "in"
    if re.search(r"(ssm_out|out_proj)", base):
        return "mixer", "out"
    if re.search(r"(ssm|conv1d|conv\.|mamba)", base):
        return "mixer", "ssm"
    # 注意力：qkv 合一块，q/k/v/o 分开，否则一块里堆四个矩阵
    if re.search(r"(attn_qkv|qkv)", base):
        return "mixer", "o"
    if re.search(r"(attn_q\b|q_proj|wq\b|\.q\.)", base):
        return "mixer", "q"
    if re.search(r"(attn_k\b|k_proj|wk\b|\.k\.)", base):
        return "mixer", "k"
    if re.search(r"(attn_v\b|v_proj|wv\b|\.v\.)", base):
        return "mixer", "v"
    if re.search(r"(attn_output|o_proj|wo\b|\.o\.)", base):
        return "mixer", "o"
    if re.search(r"(attn|attention)", base):
        return "mixer", "attn"
    return "other", "other"


def profile_generic_text(builder: Builder, layers: dict[int, dict[str, str]]) -> list[dict]:
    """通用切分：映射到与 layout 相同的四槽，槽内再分子组。

    这样 normalize / mixer / ffn 的位置和 Qwen 配方一致，前端不用走“网格排布”兜底，
    也不会因为一堆张量丢掉语义而看起来“缺块”。
    """
    declared = []
    for i in sorted(layers):
        roles = layers[i]
        kind = "gdn" if is_linear_layer(roles) else "full"
        declared.append({"index": i, "kind": kind, "type": "linear_attention" if kind == "gdn" else "full_attention"})
        buckets: dict[tuple[str, str], list[str]] = defaultdict(list)
        for role, name in roles.items():
            buckets[classify(role)].append(name)
        for (slot, group), names in sorted(buckets.items()):
            builder.add(f"L{i:02d}.{slot}.{group}", sorted(names), layer=i, slot=slot,
                        order=ORDER.get(group, 9), role=slot,
                        label=LABELS.get((slot, group), group), fold=FOLD_PER_TENSOR)
    # 无层张量：先按“名子”合并 weight/bias，再识别 embedding / 最终 norm / lm_head。
    # GGUF 里是 `token_embd`（缩写），不是 `embed`，所以正则必须包含 `embd`。
    groups: dict[str, list[str]] = defaultdict(list)
    for name in sorted(builder.tensors.items if builder.tensors else {}):
        _, layer, role = split_name(name)
        if layer is not None:
            continue
        tag = strip_suffix(role).replace(".", "_").lower()
        # embedding 后的 norm 并进 embedding。不合并的话它会成为流落在外的孤立块
        # （RWKV 的 token_embd_norm 就是这样跑到右边杂项列的）。
        if re.search(r"^token_embd(_norm)?$|^tok_embeddings?(_norm)?$", tag):
            tag = "token_embd"
        groups[tag].append(name)
    taken = {"embed", "final_norm", "lm_head"}
    for tag, names in groups.items():
        if re.search(r"(token_embd|embd|embed|wte|word_embeddings)", tag) and "embed" in taken:
            block_id, slot, label = "embed", "embed", "Token Embedding"
        elif re.search(r"(lm_head|^output$)", tag) and "lm_head" in taken:
            block_id, slot, label = "lm_head", "lm_head", "LM Head"
        elif re.search(r"(output_norm|final_norm|token_embd_norm|^norm$|ln_f)", tag) and "final_norm" in taken:
            block_id, slot, label = "final_norm", "final_norm", "Final Norm"
        else:
            block_id, slot, label = "top." + tag, tag, tag
        taken.discard(block_id)
        builder.add(block_id, sorted(names), group="end", slot=slot, role=slot, label=label, fold=FOLD_ASPECT)
    return declared


def profile_generic_vision(builder: Builder, layers: dict[int, dict[str, str]]) -> None:
    """通用视觉切分：与文本同一套前缀规则；无层张量各自成块，不丢。"""
    for i in sorted(layers):
        buckets: dict[str, list[str]] = defaultdict(list)
        for role, name in layers[i].items():
            slot, group = classify(role)
            buckets[group].append(name)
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


# 视觉塔：表里的架构查表生成；表外回落到通用切分。
# 这里不再有“某个模型的视觉塔”函数：加一个 = 在 VISION_SPECS 里加一条。
VISION_PROFILES = {
    name: (lambda b, l, _spec=spec: build_vision_from_spec(b, l, _spec))
    for name, spec in VISION_SPECS.items()
}
VISION_PROFILES["generic"] = profile_generic_vision


# ---------------------------------------------------------------- 架构表
#
# 这里是唯一写“张量名 → 功能位置”的地方。执行器对所有架构是同一段代码：
#   查表 → 按槽位/子组取张量 → 记录依据 → 表外降级
# 加新架构 = 加一条数据，不改代码；表里没有的架构走 generic 并显式报告。
#
# 每条的字段：
#   id     块 id 后缀（会拼成 L{i:02d}.{id}）
#   slot   norm1 / mixer / norm2 / ffn / embed / final_norm / lm_head
#   role   语义角色，写进块里供前端与切片分派使用
#   label   显示名；label_gated 是“该层带门控张量时”的替代文案
#   fold   张量内部折叠方式（aspect / 1d / per_tensor）
#   names  角色名正则，顺序即块内张量顺序

FOLDS = {"aspect": FOLD_ASPECT, "1d": FOLD_1D, "per_tensor": FOLD_PER_TENSOR}

ARCH_SPECS: dict[str, dict] = {
    "qwen35": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding", "names": [r"^token_embd\.weight$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final RMSNorm", "names": [r"^output_norm\.weight$"]},
            "lm_head": {"id": "lm_head", "slot": "lm_head", "role": "lm_head", "fold": "aspect",
                        "label": "LM Head", "names": [r"^output\.weight$"]},
        },
        "norm1": {"id": "attn_norm", "label": "Input RMSNorm", "fold": "1d",
                  "names": [r"^attn_norm\.weight$"]},
        "norm2": {"id": "post_norm", "label": "Post RMSNorm", "fold": "1d",
                  "names": [r"^post_attention_norm\.weight$"]},
        "mixer": {
            "full": [
                {"id": "mix0", "role": "attn_q", "fold": "per_tensor",
                 "label": "Full Attention · Q", "label_gated": "Full Attention · Q / Gate",
                 "names": [r"^attn_q\.weight$", r"^attn_q_norm\.weight$"]},
                {"id": "mix1", "role": "attn_k", "fold": "per_tensor",
                 "label": "Full Attention · K / V",
                 "names": [r"^attn_k\.weight$", r"^attn_v\.weight$", r"^attn_k_norm\.weight$"]},
                {"id": "mix2", "role": "attn_o", "fold": "per_tensor",
                 "label": "Full Attention · 输出投影",
                 "names": [r"^attn_output\.weight$"]},
            ],
            "gdn": [
                {"id": "mix0", "role": "gdn_q", "fold": "per_tensor",
                 "label": "Gated DeltaNet · 输入投影 q / k / v",
                 "names": [r"^attn_qkv\.weight$"]},
                {"id": "mix1", "role": "gdn_ctrl", "fold": "per_tensor",
                 "label": "Gated DeltaNet · 门控 / Conv / 递推控制",
                 "names": [r"^attn_gate\.weight$", r"^ssm_alpha\.weight$", r"^ssm_beta\.weight$",
                           r"^ssm_conv1d\.weight$", r"^ssm_a$", r"^ssm_dt\.bias$", r"^ssm_norm\.weight$"]},
                {"id": "mix2", "role": "gdn_out", "fold": "per_tensor",
                 "label": "Gated DeltaNet · 输出投影",
                 "names": [r"^ssm_out\.weight$"]},
            ],
        },
        "ffn": [
            {"id": "gate", "role": "mlp_gate", "fold": "aspect", "label": "MLP · gate",
             "names": [r"^ffn_gate\.weight$"]},
            {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "MLP · up",
             "names": [r"^ffn_up\.weight$"]},
            {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "MLP · down",
             "names": [r"^ffn_down\.weight$"]},
        ],
    },

    # RWKV-7：TimeMix（代替 attention）+ ChannelMix（代替 FFN）。
    # 衰减/门控的子组直接对应 GGUF 里的 attention.decay_lora_rank 等字段。
    "rwkv7": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding",
                      "names": [r"^token_embd\.weight$", r"^token_embd_norm\.weight$", r"^token_embd_norm\.bias$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final Norm", "names": [r"^output_norm\.weight$", r"^output_norm\.bias$"]},
            "lm_head": {"id": "lm_head", "slot": "lm_head", "role": "lm_head", "fold": "aspect",
                        "label": "LM Head", "names": [r"^output\.weight$"]},
        },
        "norm1": {"id": "norm1", "label": "Pre Norm", "fold": "1d",
                  "names": [r"^attn_norm\.weight$", r"^attn_norm\.bias$"]},
        "norm2": {"id": "norm2", "label": "Post Norm", "fold": "1d",
                  "names": [r"^attn_norm_2\.weight$", r"^attn_norm_2\.bias$"]},
        "mixer": {
            "full": [
                {"id": "mixer.rkv", "role": "time_rkv", "fold": "per_tensor", "label": "TimeMix · R/K/V 投影",
                 "names": [r"^time_mix_(key|value|receptance)\.weight$", r"^time_mix_(k_a|k_k|v\d|r_k)\.weight$"]},
                {"id": "mixer.decay", "role": "time_decay", "fold": "per_tensor", "label": "TimeMix · 衰减 / 更新",
                 "names": [r"^time_mix_(a\d|w\d)\.weight$"]},
                {"id": "mixer.gate", "role": "time_gate", "fold": "per_tensor", "label": "TimeMix · 门控 / 内层 Norm",
                 "names": [r"^time_mix_(g\d|lerp_fused)\.weight$", r"^time_mix_ln\.(weight|bias)$"]},
                {"id": "mixer.out", "role": "time_out", "fold": "per_tensor", "label": "TimeMix · 输出投影",
                 "names": [r"^time_mix_output\.weight$"]},
            ],
        },
        "ffn": [
            {"id": "key", "role": "channel_key", "fold": "aspect", "label": "ChannelMix · Key",
             "names": [r"^channel_mix_key\.weight$", r"^channel_mix_lerp_k\.weight$"]},
            {"id": "value", "role": "channel_value", "fold": "aspect", "label": "ChannelMix · Value",
             "names": [r"^channel_mix_value\.weight$"]},
        ],
    },

    # Mamba-1：每层只有 SSM mixer，没有 FFN。
    "mamba": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding", "names": [r"^token_embd\.weight$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final Norm", "names": [r"^output_norm\.weight$"]},
            "lm_head": {"id": "lm_head", "slot": "lm_head", "role": "lm_head", "fold": "aspect",
                        "label": "LM Head", "names": [r"^output\.weight$"]},
        },
        "norm1": {"id": "norm1", "label": "Pre Norm", "fold": "1d", "names": [r"^attn_norm\.weight$"]},
        "mixer": {
            "full": [
                {"id": "mixer.in", "role": "ssm_in", "fold": "per_tensor", "label": "Mamba · 输入投影",
                 "names": [r"^ssm_in\.weight$"]},
                {"id": "mixer.ssm", "role": "ssm_core", "fold": "per_tensor", "label": "Mamba · Conv + SSM",
                 "names": [r"^ssm_conv1d\.(weight|bias)$", r"^ssm_x\.weight$", r"^ssm_dt\.(weight|bias)$",
                           r"^ssm_a$", r"^ssm_d$"]},
                {"id": "mixer.out", "role": "ssm_out", "fold": "per_tensor", "label": "Mamba · 输出投影",
                 "names": [r"^ssm_out\.weight$"]},
            ],
        },
    },

    # Llama 类（含 TinyLlama / Qwen 非 3.5 系列）：标准 attention + SwiGLU FFN。
    "llama": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding", "names": [r"^token_embd\.weight$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final Norm", "names": [r"^output_norm\.weight$"]},
            "lm_head": {"id": "lm_head", "slot": "lm_head", "role": "lm_head", "fold": "aspect",
                        "label": "LM Head", "names": [r"^output\.weight$"]},
        },
        "norm1": {"id": "attn_norm", "label": "Input Norm", "fold": "1d", "names": [r"^attn_norm\.weight$"]},
        "norm2": {"id": "ffn_norm", "label": "Post Norm", "fold": "1d", "names": [r"^ffn_norm\.weight$"]},
        "mixer": {
            "full": [
                {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Attention · Q",
                 "names": [r"^attn_q\.weight$"]},
                {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Attention · K",
                 "names": [r"^attn_k\.weight$"]},
                {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Attention · V",
                 "names": [r"^attn_v\.weight$"]},
                {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Attention · 输出投影",
                 "names": [r"^attn_output\.weight$"]},
            ],
        },
        "ffn": [
            {"id": "gate", "role": "mlp_gate", "fold": "aspect", "label": "MLP · gate",
             "names": [r"^ffn_gate\.weight$"]},
            {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "MLP · up",
             "names": [r"^ffn_up\.weight$"]},
            {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "MLP · down",
             "names": [r"^ffn_down\.weight$"]},
        ],
    },

    # BERT 系：post-norm（attn → LN → ffn → LN）。四槽只能放两个 norm，
    # 所以这里是“归位优先、顺序标错”：norm1 实为 attn 之后，视觉上却排在最左。
    # 真正修顺序需要表里能声明“部件顺序”，那是下一轮的事；现在至少不再把 FFN 丢进 other。
    "bert": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding",
                      "names": [r"^bert\.embeddings\.word_embeddings\.weight$"]},
        },
        "norm1": {"id": "post_attn_norm", "label": "Attention 后 Norm", "fold": "1d", "seq": 1,
                  "names": [r"^attention\.output\.LayerNorm\.weight$",
                            r"^attention\.output\.LayerNorm\.bias$"]},
        "norm2": {"id": "post_ffn_norm", "label": "FFN 后 Norm", "fold": "1d", "seq": 3,
                  "names": [r"^output\.LayerNorm\.weight$", r"^output\.LayerNorm\.bias$"]},
        "mixer": {
            "full": [
                {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Attention · Q", "seq": 0,
                 "names": [r"^attn_q\.weight$", r"^attn_q\.bias$"]},
                {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Attention · K", "seq": 0,
                 "names": [r"^attn_k\.weight$", r"^attn_k\.bias$"]},
                {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Attention · V", "seq": 0,
                 "names": [r"^attn_v\.weight$", r"^attn_v\.bias$"]},
                {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Attention · 输出投影", "seq": 0,
                 "names": [r"^attn_output\.weight$", r"^attn_output\.bias$"]},
            ],
        },
        "ffn": [
            {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "FFN · up", "seq": 2,
             "names": [r"^ffn_up\.weight$", r"^ffn_up\.bias$"]},
            {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "FFN · down", "seq": 2,
             "names": [r"^ffn_down\.weight$", r"^ffn_down\.bias$"]},
        ],
    },

    # ViT：pre-norm，四槽天然对齐（layernorm_before → attn → layernorm_after → mlp）。
    "vit": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Patch Embedding + CLS + 位置",
                      "names": [r"^vit\.embeddings\.patch_embeddings\.projection\.weight$",
                                r"^vit\.embeddings\.patch_embeddings\.projection\.bias$",
                                r"^vit\.embeddings\.cls_token$",
                                r"^vit\.embeddings\.position_embeddings$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final Norm",
                           "names": [r"^vit\.layernorm\.weight$", r"^vit\.layernorm\.bias$"]},
        },
        "norm1": {"id": "attn_norm", "label": "Layernorm Before", "fold": "1d",
                  "names": [r"^attn_norm\.weight$", r"^attn_norm\.bias$"]},
        "norm2": {"id": "ffn_norm", "label": "Layernorm After", "fold": "1d",
                  "names": [r"^ffn_norm\.weight$", r"^ffn_norm\.bias$"]},
        "mixer": {
            "full": [
                {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Attention · Q",
                 "names": [r"^attn_q\.weight$", r"^attn_q\.bias$"]},
                {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Attention · K",
                 "names": [r"^attn_k\.weight$", r"^attn_k\.bias$"]},
                {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Attention · V",
                 "names": [r"^attn_v\.weight$", r"^attn_v\.bias$"]},
                {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Attention · 输出投影",
                 "names": [r"^attn_output\.weight$", r"^attn_output\.bias$"]},
            ],
        },
        "ffn": [
            {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "MLP · up",
             "names": [r"^ffn_up\.weight$", r"^ffn_up\.bias$"]},
            {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "MLP · down",
             "names": [r"^ffn_down\.weight$", r"^ffn_down\.bias$"]},
        ],
    },

    # T5：encoder / decoder 两个塔。两塔的 role 长得几乎一样（layer.0.SelfAttention），
    # 只是落在不同的层目录里，所以两张表几乎相同；decoder 多一个 cross-attention。
    # decoder 每层有 3 个 LayerNorm（self / cross / ffn 前），四槽只放得下 2 个：
    # layer.1 与 layer.2 的 LayerNorm 合并进 norm2，张量不丢。
    "t5": {
        "towers": {
            "encoder": {
                "norm1": {"id": "norm1", "label": "Pre Norm", "fold": "1d",
                          "names": [r"^layer\.0\.layer_norm\.weight$", r"^layer\.0\.layer_norm\.bias$"]},
                "norm2": {"id": "norm2", "label": "Pre FFN Norm", "fold": "1d",
                          "names": [r"^layer\.1\.layer_norm\.weight$", r"^layer\.1\.layer_norm\.bias$"]},
                "mixer": {"full": [
                    {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Self-Attn · Q",
                     "names": [r"^layer\.0\.SelfAttention\.q\.weight$"]},
                    {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Self-Attn · K",
                     "names": [r"^layer\.0\.SelfAttention\.k\.weight$"]},
                    {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Self-Attn · V",
                     "names": [r"^layer\.0\.SelfAttention\.v\.weight$"]},
                    {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Self-Attn · O",
                     "names": [r"^layer\.0\.SelfAttention\.o\.weight$"]},
                    {"id": "mixer.rel", "role": "rel_bias", "fold": "aspect", "label": "相对位置偏置",
                     "names": [r"^layer\.0\.SelfAttention\.relative_attention_bias\.weight$"]},
                ]},
                "ffn": [
                    {"id": "gate", "role": "mlp_gate", "fold": "aspect", "label": "FFN · wi_0",
                     "names": [r"^ffn_gate\.weight$"]},
                    {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "FFN · wi_1",
                     "names": [r"^ffn_up\.weight$"]},
                    {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "FFN · wo",
                     "names": [r"^ffn_down\.weight$"]},
                ],
            },
            "decoder": {
                "norm1": {"id": "norm1", "label": "Pre Self-Attn Norm", "fold": "1d",
                          "names": [r"^layer\.0\.layer_norm\.weight$", r"^layer\.0\.layer_norm\.bias$"]},
                "norm2": {"id": "norm2", "label": "Pre FFN Norm", "fold": "1d",
                          "names": [r"^layer\.1\.layer_norm\.weight$", r"^layer\.1\.layer_norm\.bias$",
                                    r"^layer\.2\.layer_norm\.weight$", r"^layer\.2\.layer_norm\.bias$"]},
                "mixer": {"full": [
                    {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Self-Attn · Q",
                     "names": [r"^layer\.0\.SelfAttention\.q\.weight$"]},
                    {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Self-Attn · K",
                     "names": [r"^layer\.0\.SelfAttention\.k\.weight$"]},
                    {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Self-Attn · V",
                     "names": [r"^layer\.0\.SelfAttention\.v\.weight$"]},
                    {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Self-Attn · O",
                     "names": [r"^layer\.0\.SelfAttention\.o\.weight$"]},
                    {"id": "cross", "role": "cross_attn", "fold": "aspect", "label": "Cross-Attn · Q/K/V/O",
                     "names": [r"^layer\.1\.EncDecAttention\.(q|k|v|o)\.weight$"]},
                    {"id": "mixer.rel", "role": "rel_bias", "fold": "aspect", "label": "相对位置偏置",
                     "names": [r"^layer\.0\.SelfAttention\.relative_attention_bias\.weight$",
                               r"^layer\.1\.EncDecAttention\.relative_attention_bias\.weight$"]},
                ]},
                "ffn": [
                    {"id": "gate", "role": "mlp_gate", "fold": "aspect", "label": "FFN · wi_0",
                     "names": [r"^ffn_gate\.weight$"]},
                    {"id": "up", "role": "mlp_up", "fold": "aspect", "label": "FFN · wi_1",
                     "names": [r"^ffn_up\.weight$"]},
                    {"id": "down", "role": "mlp_down", "fold": "aspect", "label": "FFN · wo",
                     "names": [r"^ffn_down\.weight$"]},
                ],
            },
        },
    },

    # MoE：router 选专家，专家权重是 3D 张量（n_expert 在第一维）。
    # 块里会带 parallel=N，留给渲染层以后画“层内并行”；拓扑层不拆块。
    "mixtral": {
        "ends": {
            "embed": {"id": "embed", "slot": "embed", "role": "embed", "fold": "aspect",
                      "label": "Token Embedding", "names": [r"^token_embd\.weight$"]},
            "final_norm": {"id": "final_norm", "slot": "final_norm", "role": "norm", "fold": "1d",
                           "label": "Final Norm", "names": [r"^output_norm\.weight$"]},
            "lm_head": {"id": "lm_head", "slot": "lm_head", "role": "lm_head", "fold": "aspect",
                        "label": "LM Head", "names": [r"^output\.weight$"]},
        },
        "norm1": {"id": "attn_norm", "label": "Input Norm", "fold": "1d",
                  "names": [r"^attn_norm\.weight$"]},
        "norm2": {"id": "ffn_norm", "label": "Post Norm", "fold": "1d",
                  "names": [r"^ffn_norm\.weight$"]},
        "mixer": {"full": [
            {"id": "mixer.q", "role": "attn_q", "fold": "aspect", "label": "Attention · Q",
             "names": [r"^attn_q\.weight$", r"^attn_q\.bias$"]},
            {"id": "mixer.k", "role": "attn_k", "fold": "aspect", "label": "Attention · K",
             "names": [r"^attn_k\.weight$", r"^attn_k\.bias$"]},
            {"id": "mixer.v", "role": "attn_v", "fold": "aspect", "label": "Attention · V",
             "names": [r"^attn_v\.weight$", r"^attn_v\.bias$"]},
            {"id": "mixer.o", "role": "attn_o", "fold": "aspect", "label": "Attention · O",
             "names": [r"^attn_output\.weight$", r"^attn_output\.bias$"]},
            {"id": "mixer.qk_norm", "role": "qk_norm", "fold": "per_tensor", "label": "QK-Norm",
             "names": [r"^qk_norm_q$", r"^qk_norm_k$"]},
        ]},
        "ffn": [
            {"id": "router", "role": "router", "fold": "aspect", "label": "Router",
             "names": [r"^router$"]},
            {"id": "experts_up", "role": "mlp_up", "fold": "per_tensor", "label": "Experts · gate_up",
             "names": [r"^ffn_up$"]},
            {"id": "experts_down", "role": "mlp_down", "fold": "per_tensor", "label": "Experts · down",
             "names": [r"^ffn_down$"]},
        ],
    },
}


# 另外两个 MoE 与 mixtral 结构相同，只差共享专家。
# 用复制而不是再写两遍 35 行，避免三份表日后改一漏二。
ARCH_SPECS["olmoe"] = copy.deepcopy(ARCH_SPECS["mixtral"])

_qwen_moe = copy.deepcopy(ARCH_SPECS["mixtral"])
_qwen_moe["ffn"].insert(1, {"id": "shared", "role": "mlp_shared", "fold": "per_tensor",
                           "label": "Shared Expert",
                           "names": [r"^ffn_gate_shared$", r"^ffn_up_shared$", r"^ffn_down_shared$"]})
_qwen_moe["ffn"].insert(2, {"id": "shared_router", "role": "router_shared", "fold": "aspect",
                           "label": "Shared Gate", "names": [r"^router_shared$"]})
ARCH_SPECS["qwen2_moe"] = _qwen_moe


def pick(roles: dict[str, str], patterns: list[str]) -> list[str]:
    """按名字模式取张量。外层遍历 patterns，保证块内张量顺序由表决定。"""
    out: list[str] = []
    for pattern in patterns:
        for role, name in roles.items():
            if name not in out and re.search(pattern, role):
                out.append(name)
    return out


# 多塔架构的块 id 前缀。layout 靠它把两个塔并排而不是叠在一起。
TOWER_PREFIX = {"encoder": "E", "decoder": "D", "vision": "V", "text": ""}


def seq_kw(item: dict) -> dict:
    """表里声明了 seq 才写进块。没声明的（qwen/llama 等）不带这个字段——
    否则 topology 字节会变，现有工程与切片缓存全部失效。"""
    return {"seq": item["seq"]} if "seq" in item else {}


def build_from_spec(builder: Builder, layers: dict[int, dict[str, str]], spec: dict,
                    prefix: str = "") -> list[dict]:
    """按架构表生成块。不判断架构，不写任何“某个模型应该怎样”的知识。

    prefix 用于多塔：encoder/decoder 各自一个表，块 id 加 E/D 前缀，
    layout 靠前缀把两塔并排而不是叠在一起。单塔架构传空串，id 与以前一致。
    """
    declared = []
    loose = {}
    for name in (builder.tensors.items if builder.tensors else {}):
        tower, layer, role = split_name(name)
        if layer is None:
            loose[role] = name
    # 起止块顺序：embedding → 各层 → final_norm → lm_head
    for key in ("embed",):
        item = spec.get("ends", {}).get(key)
        if item:
            names = pick(loose, item["names"])
            if names:
                builder.add(item["id"], names, group="end", slot=item["slot"], role=item["role"],
                            label=item["label"], fold=FOLDS[item["fold"]])
    for i in sorted(layers):
        roles = layers[i]
        gated = any(r.startswith("attn_gate") for r in roles)
        # 层类型：表里有 gdn 分支才需要区分 full/gdn（混合注意力架构）；
        # 纯 SSM（如 Mamba）只有一个分支，不能被 is_linear_layer 误判成 gdn。
        mixer_spec = spec.get("mixer", {})
        full = not is_linear_layer(roles) or "gdn" not in mixer_spec
        declared.append({"index": i, "kind": "full" if full else "gdn",
                         "type": "full_attention" if full else "linear_attention"})
        tag = f"L{i:02d}"
        norm1 = spec.get("norm1")
        if norm1:
            names = pick(roles, norm1["names"])
            if names:
                builder.add(f"{prefix}{tag}.{norm1['id']}", names, layer=i, slot="norm1", role="norm",
                            label=norm1["label"], fold=FOLDS[norm1["fold"]], **seq_kw(norm1))
        branch = spec.get("mixer", {}).get("gdn" if not full else "full", [])
        for j, item in enumerate(branch):
            names = pick(roles, item["names"])
            if not names:
                continue
            label = item.get("label_gated") if (gated and item.get("label_gated")) else item["label"]
            builder.add(f"{prefix}{tag}.{item['id']}", names, layer=i, slot="mixer", order=j,
                        role=item["role"], label=label, fold=FOLDS[item["fold"]], **seq_kw(item))
        norm2 = spec.get("norm2")
        if norm2:
            names = pick(roles, norm2["names"])
            if names:
                builder.add(f"{prefix}{tag}.{norm2['id']}", names, layer=i, slot="norm2", role="norm",
                            label=norm2["label"], fold=FOLDS[norm2["fold"]], **seq_kw(norm2))
        for j, item in enumerate(spec.get("ffn", [])):
            names = pick(roles, item["names"])
            if names:
                builder.add(f"{prefix}{tag}.{item['id']}", names, layer=i, slot="ffn", order=j,
                            role=item["role"], label=item["label"], fold=FOLDS[item["fold"]], **seq_kw(item))
    for key in ("final_norm", "lm_head"):
        item = spec.get("ends", {}).get(key)
        if item:
            names = pick(loose, item["names"])
            if names:
                builder.add(item["id"], names, group="end", slot=item["slot"], role=item["role"],
                            label=item["label"], fold=FOLDS[item["fold"]])
    # 表只覆盖主链。其余无层张量（position/token_type embedding、pooler、
    # 各种任务头）不能丢：按名字分组落到 top.*。否则一个陌生模型的 embedding
    # 和分类头会被当成“未吸收”而拒绝出图。表内已吸收的不会被重复处理。
    leftovers: dict[str, list[str]] = defaultdict(list)
    for name in sorted(builder.tensors.items if builder.tensors else {}):
        if name in builder.used:
            continue
        _, layer, role = split_name(name)
        if layer is not None:
            continue
        tag = strip_suffix(role).replace(".", "_").lower()
        leftovers[tag].append(name)
    for tag, names in leftovers.items():
        builder.add("top." + tag, sorted(names), group="end", slot=tag, role=tag,
                    label=tag, fold=FOLD_ASPECT)
    return declared


# ---------------------------------------------------------------- assemble

def check(builder: Builder, label: str) -> list[str]:
    problems = []
    uncovered = builder.uncovered()
    if uncovered:
        problems.append(f"{label}: {len(uncovered)} 个张量未被吸收，例如 {uncovered[:5]}")
    if builder.missing:
        problems.append(f"{label}: {len(builder.missing)} 个声明的张量在文件里不存在，例如 {builder.missing[:5]}")
    # id 重复会让前端的节点 Map 互相覆盖：块数对得上，但几何会少几个。
    seen = set()
    for block in builder.blocks:
        if block["id"] in seen:
            problems.append(f"{label}: 块 id 重复 {block['id']}")
        seen.add(block["id"])
    for block in builder.blocks:
        expected = sum(t["params"] for t in block["tensors"])
        if block["params"] != expected:
            problems.append(f"{label}: 块 {block['id']} 参数总量不符")
    return problems


def open_tensors(path: Path, source: str):
    """按路径形态选适配器：目录或 .safetensors 走 HF 适配器，其余按 GGUF。

    GGUF 与 safetensors 产出的对象同形（.arch/.items/.kind），
    所以后面的栈路径表、归类器、自检都不需要知道输入是什么格式。
    """
    path = Path(path)
    if path.is_dir() or path.name.endswith(('.safetensors', '.safetensors.index.json')):
        from safetensors_source import SafetensorsSet
        return SafetensorsSet(path, source)
    return TensorSet(path, source)


def build(args) -> dict:
    """旧脚本/测试的结构入口；新导入直接传只读目录到 build_catalogs。"""
    text = open_tensors(args.gguf, "text")
    vision = open_tensors(args.mmproj, "vision") if args.mmproj and args.mmproj.exists() else None
    doc, notes = build_catalogs(args, text, vision)
    LAST_NOTES[:] = notes
    return doc


def build_catalogs(args, text, vision=None) -> tuple[dict, list[str]]:
    """已读取的张量目录 → 拓扑和本次诊断；不通过全局变量传给新导入。"""
    build_vision = VISION_PROFILES.get(text.arch, profile_generic_vision)
    towers = layer_index(text)
    notes = []
    bt = Builder(text)
    table = ARCH_SPECS.get(text.arch or "")
    declared: list[dict] = []

    if table and "towers" in table:
        # 多塔架构：每个塔用自己的表，全部排布。块 id 加 E/D 前缀供 layout 分列。
        for tower, tower_spec in table["towers"].items():
            tlayers = towers.get(tower, {})
            if not tlayers:
                notes.append(f"表里声明了 {tower} 塔，但文件里没有对应张量")
                continue
            declared.extend(build_from_spec(bt, tlayers, tower_spec,
                                             prefix=TOWER_PREFIX.get(tower, "")))
        for tower, tlayers in towers.items():
            if tower in table["towers"]:
                continue
            for roles in tlayers.values():
                bt.expected_unused.update(roles.values())
            notes.append(f"发现未声明的塔 {tower}（{len(tlayers)} 层），未排布")
        # n_layers 只用于算层高：多塔取最深的那个
        text_layers = max((towers.get(t, {}) for t in table["towers"]), key=len, default={})
    else:
        main, tower_notes = tower_summary(towers)
        notes.extend(tower_notes)
        text_layers = towers.get(main, {})
        # 除主塔外的张量：不排布，但不计作“漏了”，只在报告里点名
        unarranged = 0
        for tower, tlayers in towers.items():
            if tower == main:
                continue
            for roles in tlayers.values():
                bt.expected_unused.update(roles.values())
                unarranged += len(roles)
        if unarranged:
            notes.append(f"另有 {unarranged} 个张量属于其它塔，本次未排布")
        # 文本塔：有架构表就走表（与本机传的 profile 无关，避免“后台偷偷用另一套配方”）；
        # 表外的架构才回落到通用零解释分组。
        declared = build_from_spec(bt, text_layers, table) if table else profile_generic_text(bt, text_layers)

    # 架构表未覆盖的参数仍可查看：按原始名字建明确的降级块，不伪装命中。
    for name in bt.uncovered():
        _, layer, _ = split_name(name)
        tag = name.replace('.', '_')
        kw = {'layer': layer, 'slot': 'other', 'order': 99} if layer is not None else {'group': 'end', 'slot': 'other'}
        bt.add('raw.' + tag, [name], role='unclassified', label=name, fold=FOLD_ASPECT, **kw)
        notes.append('参数未命中架构规则，按原名保留：' + name)

    v_layers: dict[int, dict[str, str]] = {}
    bv = Builder(vision)
    if build_vision and vision is not None:
        v_layers = layer_index(vision).get("vision", {})
        build_vision(bv, v_layers)
        # 表外视觉参数仍保留为明确的原名块，不能因投影器变体而静默丢掉。
        for name in bv.uncovered():
            tag = name.replace('.', '_')
            bv.add('Vraw.' + tag, [name], group='vision_end', slot='v_other',
                   role='unclassified', label=name, fold=FOLD_ASPECT)
            notes.append('视觉参数未命中规则，按原名平铺：' + name)

    problems = check(bt, "text") + check(bv, "vision")
    if problems:
        raise ValueError("拓扑校验失败：\n  " + "\n  ".join(problems))

    # L4 可画性：只算标记，不当失败。
    # 没有层栈时不拒绝——拒绝会连“里面有哪些张量”都看不到；
    # 但要明确标出来，否则一堆平铺散块看起来像是画成功了。
    no_stack = not text_layers
    if no_stack:
        notes.append("未识别到层栈：本结构不能画成柱，块只能平铺")

    # 层宽一致性：用“每层张量参数总量”的比值。阈值 4（当场选取，未做敏感性分析）：
    # 典型 Transformer 每层总量完全相等（比值为 1）；ResNet 的 stage 间通道数翻倍，比值 8。
    per_layer = []
    for roles in (text_layers or {}).values():
        per_layer.append(sum(text.items[n]["n_elements"] for n in roles.values() if n in text.items))
    width_ratio = 1.0
    if len(per_layer) > 1 and min(per_layer) > 0:
        width_ratio = max(per_layer) / min(per_layer)
    if width_ratio > 4:
        notes.append(f"层宽不一致：最大/最小层参数比 {width_ratio:.1f}×，柱体等宽会失真")


    blocks = bt.blocks + bv.blocks

    # 自检 3：层间槽位一致。只报“某层缺了某个槽”，不报“块数不同”——
    # qwen 的 linear/full 交替、t5 decoder 多一个 cross，都是合法设计，不是错。
    # 分塔比较：E/D 的层号会重叠，不分开会互相误报。
    def tower_of(bid: str) -> str:
        return bid[:1] if bid[:1] in ("E", "D") and bid[1:2].isdigit() else ""
    by_layer: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for b in blocks:
        if isinstance(b.get("layer"), int):
            by_layer[(tower_of(b["id"]), b["layer"])].append(b)
    slot_gaps: list[str] = []
    for tower in sorted({t for t, _ in by_layer}):
        layers = sorted(i for t, i in by_layer if t == tower)
        if len(layers) < 2:
            continue
        base_slots = {b.get("slot") for b in by_layer[(tower, layers[0])]}
        for i in layers[1:]:
            missing = base_slots - {b.get("slot") for b in by_layer[(tower, i)]}
            if missing:
                slot_gaps.append(f"{tower or 'text'} L{i} 缺 {sorted(missing)}")
    if slot_gaps:
        notes.append("层间不一致（" + "；".join(slot_gaps[:3])
                          + ("…" if len(slot_gaps) > 3 else "") + "），照画但柱体可能缺段")

    formats = {'text': text.kind, **({'vision': vision.kind} if vision else {})}
    policy = {"layout_reference": "real_config4.2", "unit_mm": 1, "residual_rod": False,
              "profile": text.arch if table else 'generic', "source": formats,
              "config_used": text.kind == 'safetensors' and bool(getattr(text, 'meta', {}))}
    doc = {
        "schema_version": 2,
        "config": {"source": formats},
        "model": {
            "name": args.gguf.stem,
            "architecture": text.arch,
            "n_layers": len(text_layers),
            "vision_layers": len(v_layers),
            "vision_architecture": vision.arch if vision else None,
            "tensor_count": len(text.items) + (len(vision.items) if vision else 0),
            # L4：只在需要时写入，未声明时字段不存在，否则 qwen 的 sha 会变。
            **({"no_stack": True} if no_stack else {}),
            **({"layer_width_ratio": round(width_ratio, 2)} if width_ratio > 4 else {}),
            # 层类型序列：编辑器与标注生成直接读它（如判断 Full Attention / Gated DeltaNet）。
            # 与旧拓扑同形：逐层给出 'linear_attention' 或 'full_attention'。
            "layer_types": [layer["type"] for layer in declared],
        },
        "coverage": {
            "status": "catalog_checked",
            "text_tensors": len(text.items),
            "vision_tensors": len(vision.items) if vision else 0,
            "source": formats,
        },
        "policy": policy,
        "sources": {},  # 文件来源由导入文件集层注入，纯构造器不访问文件系统。
        "layers": declared,
        "blocks": blocks,
        "geometry_only": [],
    }
    digest = hashlib.sha256(json.dumps(blocks, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    doc["topology_id"] = digest
    return doc, notes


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
    ap = argparse.ArgumentParser(description="模型文件集检查与拓扑输出，不自动创建工程或切片")
    # 不设默认：以前默认指向 Qwen3.5-9B，等于把“默认就是 qwen”写进了工具。
    ap.add_argument("--gguf", type=Path, required=True,
                    help="GGUF 文件，或 safetensors 模型目录")
    # 默认 None：以前默认指向 qwen 的 mmproj，陌生模型会白白多出 27 层视觉块。
    ap.add_argument("--mmproj", type=Path, default=None, help="可选的视觉塔；不传就不建视觉块")
    ap.add_argument("--profile", choices=sorted(VISION_PROFILES), default="generic", help="旧 CLI 兼容参数，不覆盖架构识别结果")
    ap.add_argument("--output", type=Path, default=ROOT / "out" / "topology_gguf.json")
    ap.add_argument("--compare", type=Path, default=None)
    args = ap.parse_args()

    from model_import import inspect
    checked = inspect({'source': str(args.gguf), 'vision': str(args.mmproj) if args.mmproj else None})
    if checked['report']['status'] not in ('ready', 'warning'):
        print(json.dumps(checked['report'], ensure_ascii=False, indent=2))
        return 1
    doc = checked['topology']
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
