"""safetensors + config.json 的只读张量索引。

只读 header，不碰权重数据。产出的对象与 build_topology_gguf.TensorSet 同形：

    .path  .source  .arch  .items{name: {shape, qtype, n_elements}}  .meta  .kind

为什么要单独一个适配器：HF 上主流的模型是 safetensors，不是 GGUF。
safetensors 的 header 是「8 字节长度 + JSON」，读几 KB 就能拿到全部张量名与形状，
不需要下载 18 GB 权重。

边界（必须记住）：
- 这里只给"有哪些张量、什么形状"，给不了"谁连谁"。
- 切片链路目前只认 GGUF；本适配器产出 binding="safetensors"，一级切片会明确拒绝。
"""
from __future__ import annotations

import json
from pathlib import Path

# safetensors header 的长度上限，防止把损坏文件当成天文数字去读
MAX_HEADER = 100_000_000


def _read_header(path: Path) -> dict:
    """读单个 .safetensors 文件的 JSON header。

    格式：8 字节小端 u64（header 字节数） + header JSON。
    JSON 里每个键是一个张量名（"__metadata__" 除外），值是
    {"dtype": "F16", "shape": [...], "data_offsets": [start, end]}。
    """
    with open(path, "rb") as f:
        raw = f.read(8)
        if len(raw) != 8:
            raise ValueError(f"{path.name} 只有 {len(raw)} 字节，不是 safetensors")
        size = int.from_bytes(raw, "little")
        if size <= 0 or size > MAX_HEADER:
            raise ValueError(f"{path.name} 的 header 长度异常：{size}")
        blob = f.read(size)
        if len(blob) != size:
            raise ValueError(f"{path.name} 的 header 不完整")
    try:
        header = json.loads(blob)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} 的 header 不是合法 JSON") from exc
    if not isinstance(header, dict):
        raise ValueError(f"{path.name} 的 header 不是对象")
    return header


def _shapes_from_header(header: dict, shard: str) -> dict[str, dict]:
    items: dict[str, dict] = {}
    for name, info in header.items():
        if name == "__metadata__":
            continue
        if not isinstance(info, dict) or "shape" not in info:
            continue
        shape = [int(x) for x in info["shape"]]          # safetensors 就是正序，不翻转
        count = 1
        for dim in shape:
            count *= dim
        if name in items:
            raise ValueError(f"张量重名：{name}（在 {shard} 内重复）")
        items[name] = {
            "shape": shape,
            "qtype": str(info.get("dtype", "")).upper(),  # F16 / BF16 / F32 / I8 …
            "n_elements": count,
        }
    return items


def _find_shards(folder: Path) -> list[Path]:
    """分片模型先从 index.json 的 shard 列表拿顺序；没有 index 就用目录里的单文件。"""
    index = folder / "model.safetensors.index.json"
    if index.is_file():
        try:
            doc = json.loads(index.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("model.safetensors.index.json 不是合法 JSON") from exc
        weight_map = doc.get("weight_map") or {}
        shards = sorted(set(weight_map.values()))
        paths = [folder / s for s in shards]
        missing = [p.name for p in paths if not p.is_file()]
        if missing:
            raise FileNotFoundError(f"index.json 指向的分片不存在：{', '.join(missing[:5])}")
        return paths
    files = sorted(folder.glob("*.safetensors"))
    if not files:
        raise FileNotFoundError(f"{folder} 里没有 .safetensors 文件")
    return files


class SafetensorsSet:
    """一个 HF 模型目录（config.json + 若干 .safetensors）的只读张量表。"""

    kind = "safetensors"

    def __init__(self, folder: Path, source: str):
        folder = Path(folder)
        if not folder.is_dir():
            raise NotADirectoryError(f"{folder} 不是目录；safetensors 需要一个模型目录")
        self.path = folder
        self.source = source

        config_path = folder / "config.json"
        self.meta: dict = {}
        if config_path.is_file():
            try:
                self.meta = json.loads(config_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError("config.json 不是合法 JSON") from exc

        # arch 优先 model_type；architectures[0] 常带 ForCausalLM 这类后缀，只作兜底
        arch = self.meta.get("model_type")
        if not arch:
            archs = self.meta.get("architectures") or []
            arch = archs[0] if archs else None
        self.arch = str(arch) if arch else None

        self.items: dict[str, dict] = {}
        for shard in _find_shards(folder):
            header = _read_header(shard)
            for name, info in _shapes_from_header(header, shard.name).items():
                if name in self.items:
                    raise ValueError(f"张量重名：{name}（跨分片重复）")
                self.items[name] = info
        if not self.items:
            raise ValueError(f"{folder} 的 safetensors 里没有任何张量")
