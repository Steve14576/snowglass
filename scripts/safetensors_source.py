"""safetensors + config.json 的只读张量索引。

只读 header，不碰权重数据。产出的对象与 build_topology_gguf.TensorSet 同形：

    .path  .source  .arch  .items{name: {shape, qtype, n_elements}}  .meta  .kind

为什么要单独一个适配器：HF 上主流的模型是 safetensors，不是 GGUF。
safetensors 的 header 是「8 字节长度 + JSON」，读几 KB 就能拿到全部张量名与形状，
不需要下载 18 GB 权重。

边界（必须记住）：
- 这里只给"有哪些张量、什么形状"，给不了"谁连谁"。
- 一级切片通过本适配器读取真实值；低比特浮点与预量化配置不冒充普通浮点权重。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import model_package as package

# safetensors 的 dtype → numpy。bf16 不在里面：numpy 没有原生 bf16，要单独移位还原。
DTYPES = {
    "F16": "<f2", "F32": "<f4", "F64": "<f8",
    "I8": "int8", "U8": "uint8", "I16": "<i2", "I32": "<i4", "I64": "<i8",
    "U16": "<u2", "U32": "<u4", "U64": "<u8", "BOOL": "bool",
}


class SafetensorsTensor:
    """一个 safetensors 张量的字节位置。读数据时才 import numpy。"""

    def __init__(self, shard: Path, start: int, end: int, dtype: str,
                 shape: list[int], name: str, verify_bytes=False):
        self.shard, self.start, self.end = shard, start, end
        self.dtype_name, self.shape, self.name = dtype, list(shape), name
        st = shard.stat()
        # 缓存签名：分片身份 + 字节区间 + 文件时间。文件一改，签名就变。
        self.sha = hashlib.sha256(
            f"{shard.name}:{st.st_size}:{st.st_mtime_ns}:{start}:{end}".encode()).hexdigest()
        if verify_bytes:
            # 新导入的选择绑定走真实字节指纹；旧工程保持历史缓存的身份口径。
            digest = hashlib.sha256()
            with shard.open('rb') as stream:
                stream.seek(start)
                remaining = end - start
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError(f'{name} 原始权重字节截断')
                    digest.update(chunk); remaining -= len(chunk)
            self.sha = digest.hexdigest()

    def read(self):
        """整块读成 float32。"""
        import numpy as np

        with self.shard.open('rb') as stream:
            stream.seek(self.start)
            blob = stream.read(self.end - self.start)
        if len(blob) != self.end - self.start:
            raise ValueError(f'{self.name} 权重数据已截断')
        raw = np.frombuffer(blob, dtype=np.uint8)
        if self.dtype_name == "BF16":
            # bf16 就是 fp32 的高 16 位：左移 16 位后当 float32 看。
            # 不这么转的话，numpy 会把 bf16 当 uint16 读，静默得到一堆整数。
            u16 = raw.view('<u2').reshape(self.shape)
            return np.ascontiguousarray((u16.astype(np.uint32) << 16).view(np.float32))
        if self.dtype_name not in DTYPES:
            raise ValueError(f"不支持的 safetensors dtype：{self.dtype_name}")
        return np.ascontiguousarray(raw.view(DTYPES[self.dtype_name]).reshape(self.shape),
                                    dtype=np.float32)

    def read_rows(self, start: int, end: int):
        """按二维行字节区间读取，不载入整个矩阵。"""
        import numpy as np

        if len(self.shape) != 2:
            raise ValueError("流式路径只支持二维矩阵")
        rows, _ = self.shape
        if not 0 <= start < end <= rows:
            raise ValueError("行范围无效")
        dtype = '<u2' if self.dtype_name == 'BF16' else DTYPES.get(self.dtype_name)
        if dtype is None:
            raise ValueError(f'不支持的 safetensors dtype：{self.dtype_name}')
        width = self.shape[1] * np.dtype(dtype).itemsize
        with self.shard.open('rb') as stream:
            stream.seek(self.start + start * width)
            blob = stream.read((end - start) * width)
        if len(blob) != (end - start) * width:
            raise ValueError(f'{self.name} 行数据截断')
        values = np.frombuffer(blob, dtype=dtype).reshape(end - start, self.shape[1])
        if self.dtype_name == 'BF16':
            values = (values.astype(np.uint32) << 16).view(np.float32)
        return np.ascontiguousarray(values, dtype=np.float32)


class SafetensorsSet:
    """一个 HF 模型目录（config.json + 若干 .safetensors）的只读张量表。"""

    kind = "safetensors"

    def __init__(self, folder: Path, source: str, selection=None):
        folder = Path(folder).resolve()
        if selection is None and folder.is_dir():
            selections = json.loads(os.environ.get('SNOWGLASS_SAFETENSORS_SELECTION', '{}'))
            selection = selections.get(source + ':' + str(folder))
        resolved = package.resolve(folder, selection)
        if 'candidates' in resolved:
            raise ValueError('模型目录包含多套文件集；请显式选择 safetensors 文件或分片索引')
        if resolved['format'] != 'safetensors':
            raise ValueError('不是 safetensors 文件集')
        self.path = resolved['root']
        self.selection = resolved['selection']
        self.files = resolved['files']
        self.source = source

        config_path = self.path / "config.json"
        self.meta: dict = {}
        if config_path.is_file():
            self.meta = package.read_json(config_path)
            if 'model_type' in self.meta and not isinstance(self.meta['model_type'], str):
                raise ValueError('config.model_type 必须是字符串')
            architectures = self.meta.get('architectures', [])
            if not isinstance(architectures, list) or any(not isinstance(a, str) for a in architectures):
                raise ValueError('config.architectures 必须是字符串数组')
            for key in ('text_config', 'vision_config', 'quantization_config'):
                if self.meta.get(key) is not None and not isinstance(self.meta[key], dict):
                    raise ValueError(f'config.{key} 必须是对象')

        # arch 优先 model_type；architectures[0] 常带 ForCausalLM 这类后缀，只作兜底
        arch = self.meta.get("model_type")
        if not arch:
            archs = self.meta.get("architectures") or []
            arch = archs[0] if archs else None
        self.arch = str(arch) if arch else None

        self.items: dict[str, dict] = {}
        self.offsets: dict[str, tuple[Path, int, int, str]] = {}
        for shard in self.files:
            _, header_len, shard_items = package.header(shard)
            base = 8 + header_len          # 数据区起点
            for name, info in shard_items.items():
                if name in self.items:
                    raise ValueError(f"张量重名：{name}（跨分片重复）")
                self.items[name] = info
                self.offsets[name] = (shard, base + info["begin"], base + info["end"], info["qtype"])
        if not self.items:
            raise ValueError(f"{folder} 的 safetensors 里没有任何张量")
        if resolved['index']:
            mapping = package.weight_map(package.read_json(resolved['index']))
            if set(mapping) != set(self.items):
                raise ValueError('索引张量清单与实际分片不一致（缺失或额外张量）')
            for name, shard in mapping.items():
                if package.member(self.path, shard) != self.offsets[name][0]:
                    raise ValueError(f'{name} 出现在索引未指定的分片中')

    def tensor(self, name: str) -> "SafetensorsTensor":
        """按名字拿到一个可读的张量描述（只算位置，不读数据）。"""
        if name not in self.offsets:
            raise KeyError(f"{self.path} 里没有张量 {name}")
        shard, start, end, dtype = self.offsets[name]
        selected = json.loads(os.environ.get('SNOWGLASS_SAFETENSORS_SELECTION', '{}'))
        verify = self.source + ':' + str(self.path) in selected
        return SafetensorsTensor(shard, start, end, dtype, self.items[name]["shape"], name, verify_bytes=verify)
