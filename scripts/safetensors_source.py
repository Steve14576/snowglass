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

import hashlib
import json
from pathlib import Path

# safetensors header 的长度上限，防止把损坏文件当成天文数字去读
MAX_HEADER = 100_000_000


def _read_header(path: Path) -> tuple[dict, int]:
    """读单个 .safetensors 文件的 JSON header，返回 (header, header 字节数)。

    格式：8 字节小端 u64（header 字节数） + header JSON。
    数据区从 8 + header 字节数 处开始，所以算绝对偏移要用它。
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
    return header, size


def _shapes_from_header(header: dict, shard: str) -> dict[str, dict]:
    items: dict[str, dict] = {}
    for name, info in header.items():
        if name == "__metadata__":
            continue
        if not isinstance(info, dict) or "shape" not in info:
            continue
        shape = [int(x) for x in info["shape"]]          # safetensors 就是正序，不翻转
        offsets = info.get("data_offsets") or [0, 0]
        count = 1
        for dim in shape:
            count *= dim
        if name in items:
            raise ValueError(f"张量重名：{name}（在 {shard} 内重复）")
        items[name] = {
            "shape": shape,
            "qtype": str(info.get("dtype", "")).upper(),  # F16 / BF16 / F32 / I8 …
            "n_elements": count,
            "begin": int(offsets[0]),
            "end": int(offsets[1]),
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


# safetensors 的 dtype → numpy。bf16 不在里面：numpy 没有原生 bf16，要单独移位还原。
DTYPES = {
    "F16": "float16", "F32": "float32", "F64": "float64",
    "I8": "int8", "U8": "uint8", "I16": "int16", "I32": "int32", "I64": "int64",
}


class SafetensorsTensor:
    """一个 safetensors 张量的字节位置。读数据时才 import numpy。"""

    def __init__(self, shard: Path, start: int, end: int, dtype: str,
                 shape: list[int], name: str):
        self.shard, self.start, self.end = shard, start, end
        self.dtype_name, self.shape, self.name = dtype, list(shape), name
        st = shard.stat()
        # 缓存签名：分片身份 + 字节区间 + 文件时间。文件一改，签名就变。
        self.sha = hashlib.sha256(
            f"{shard.name}:{st.st_size}:{st.st_mtime_ns}:{start}:{end}".encode()).hexdigest()

    def read(self):
        """整块读成 float32。"""
        import numpy as np

        raw = np.memmap(self.shard, dtype=np.uint8, mode="r",
                        offset=self.start, shape=(self.end - self.start,))
        if self.dtype_name == "BF16":
            # bf16 就是 fp32 的高 16 位：左移 16 位后当 float32 看。
            # 不这么转的话，numpy 会把 bf16 当 uint16 读，静默得到一堆整数。
            u16 = raw.view(np.uint16).reshape(self.shape)
            return np.ascontiguousarray((u16.astype(np.uint32) << 16).view(np.float32))
        if self.dtype_name not in DTYPES:
            raise ValueError(f"不支持的 safetensors dtype：{self.dtype_name}")
        return np.ascontiguousarray(raw.view(DTYPES[self.dtype_name]).reshape(self.shape),
                                    dtype=np.float32)

    def read_rows(self, start: int, end: int):
        """按行读。

        当前是“整块读再切片”，不是真流式：单张量最大约 235 MB（fp16→fp32），
        比 GGUF 的量化流式重，但远小于整个模型。真要流式可按行偏移 memmap，
        等遇到大张量再补。
        """
        import numpy as np

        if len(self.shape) != 2:
            raise ValueError("流式路径只支持二维矩阵")
        rows, _ = self.shape
        if not 0 <= start < end <= rows:
            raise ValueError("行范围无效")
        return np.ascontiguousarray(self.read()[start:end])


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
        self.offsets: dict[str, tuple[Path, int, int, str]] = {}
        for shard in _find_shards(folder):
            header, header_len = _read_header(shard)
            base = 8 + header_len          # 数据区起点
            for name, info in _shapes_from_header(header, shard.name).items():
                if name in self.items:
                    raise ValueError(f"张量重名：{name}（跨分片重复）")
                self.items[name] = info
                self.offsets[name] = (shard, base + info["begin"], base + info["end"], info["qtype"])
        if not self.items:
            raise ValueError(f"{folder} 的 safetensors 里没有任何张量")

    def tensor(self, name: str) -> "SafetensorsTensor":
        """按名字拿到一个可读的张量描述（只算位置，不读数据）。"""
        if name not in self.offsets:
            raise KeyError(f"{self.path} 里没有张量 {name}")
        shard, start, end, dtype = self.offsets[name]
        return SafetensorsTensor(shard, start, end, dtype, self.items[name]["shape"], name)
