"""模型文件集：只读发现、路径约束、索引与 safetensors 字节布局校验。"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path, PurePosixPath

MAX_JSON = 100_000_000  # 元信息读取安全上限，不是模型大小限制。
DTYPE_BITS = {"BOOL": 8, "U8": 8, "I8": 8, "I16": 16, "U16": 16,
              "I32": 32, "U32": 32, "I64": 64, "U64": 64,
              "F16": 16, "BF16": 16, "F32": 32, "F64": 64,
              "F8_E4M3": 8, "F8_E5M2": 8, "F8_E8M0": 8,
              "F8_E4M3FN": 8, "F8_E5M2FNUZ": 8, "F4": 4, "F6_E2M3": 6, "F6_E3M2": 6}


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 字段重复：{key}")
        result[key] = value
    return result


def parse_json(raw):
    if len(raw) > MAX_JSON:
        raise ValueError("元信息超过安全读取上限")
    def invalid(value):
        raise ValueError(f"JSON 非有限值：{value}")
    try:
        value = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("元信息不是合法 UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("元信息必须是 JSON 对象")
    return value


def read_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_JSON:
        raise ValueError(f"{path.name} 元信息过大")
    return parse_json(path.read_bytes())


def safe_relative(name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name or "\x00" in name:
        raise ValueError("文件集成员路径无效")
    p = PurePosixPath(name)
    if p.is_absolute() or any(part in ("..", ".", "") for part in name.split("/")) or "//" in name:
        raise ValueError(f"文件集成员越界：{name}")
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}
    if any(any(c in part for c in '<>"|?*') or part.endswith((' ', '.')) or part.split('.')[0].upper() in reserved for part in p.parts):
        raise ValueError(f'文件成员名不能安全落盘：{name}')
    return p.as_posix()


def member(root, name):
    root = Path(root).resolve()
    path = (root / safe_relative(name)).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"文件集成员越界：{name}")
    if not path.is_file():
        raise FileNotFoundError(f"文件集缺少：{name}")
    return path


def weight_map(doc):
    mapping = doc.get("weight_map")
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("分片索引缺少非空 weight_map")
    for key, value in mapping.items():
        if not isinstance(key, str) or not key or not safe_relative(value).endswith(".safetensors"):
            raise ValueError("分片索引的张量名或成员格式无效")
    return mapping


def candidates(names, index_loader):
    """索引声明一套分片，未被索引引用的单文件是独立候选；绝不自动并集。"""
    names = sorted({safe_relative(n) for n in names})
    entries, claimed = [], set()
    for name in names:
        if name.endswith(".safetensors.index.json"):
            try:
                mapping = weight_map(index_loader(name))
                parent = PurePosixPath(name).parent
                shards = sorted({safe_relative(str(parent / s)) for s in mapping.values()})
                claimed.update(shards)
                missing = sorted(set(shards) - set(names))
                entries.append({"id": name, "format": "safetensors", "files": [name, *shards],
                                "error": "缺少分片：" + ", ".join(missing) if missing else None})
            except (ValueError, OSError) as exc:
                entries.append({"id": name, "format": "safetensors", "files": [name], "error": str(exc)})
    for name in names:
        if name.endswith(".gguf"):
            entries.append({"id": name, "format": "gguf", "files": [name], "error": None})
        elif name.endswith(".safetensors") and name not in claimed:
            split = re.search(r'-\d{5}-of-(\d{5})\.safetensors$', name)
            error = '这是分片文件，必须选择包含它的分片索引' if split and int(split[1]) > 1 else None
            entries.append({"id": name, "format": "safetensors", "files": [name], "error": error})
    return entries


def resolve(source, selection=None):
    path = Path(source).expanduser().resolve()
    if path.is_file():
        root, chosen = path.parent, path.name
    elif path.is_dir():
        root, chosen = path, selection
    else:
        raise FileNotFoundError(f"模型源不存在：{path}")
    if chosen:
        chosen = safe_relative(chosen)
        p = member(root, chosen)
        if not (chosen.endswith(".gguf") or chosen.endswith(".safetensors") or chosen.endswith(".safetensors.index.json")):
            raise ValueError("仅接受 GGUF、safetensors 文件、分片索引或模型目录")
        # 配置和 shard 都相对当前选中文件所在目录，不相对更高层的库目录。
        root, chosen = p.parent, p.name
        if chosen.endswith(".gguf"):
            files, fmt = [p], "gguf"
        elif chosen.endswith(".safetensors.index.json"):
            mapping = weight_map(read_json(p))
            files, fmt = [member(root, n) for n in sorted(set(mapping.values()))], "safetensors"
        else:
            split = re.search(r'-\d{5}-of-(\d{5})\.safetensors$', chosen)
            if split and int(split[1]) > 1:
                raise ValueError('不能把单个分片当完整模型；请选择 safetensors.index.json')
            files, fmt = [p], "safetensors"
        config = root / "config.json"
        return {"root": root, "selection": chosen, "format": fmt, "files": files,
                "index": p if chosen.endswith(".index.json") else None,
                "config": config if config.is_file() else None}
    names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
             and (p.name.endswith((".gguf", ".safetensors", ".safetensors.index.json")))]
    options = candidates(names, lambda n: read_json(member(root, n)))
    if not options:
        raise FileNotFoundError('目录中没有 GGUF 或 safetensors 文件集')
    if len(options) != 1:
        return {"root": root, "candidates": options}
    if options[0]["error"]:
        raise ValueError(options[0]["error"])
    return resolve(root, options[0]["id"])


def identities(paths):
    records = []
    for path in sorted({Path(p).resolve() for p in paths}, key=str):
        st = path.stat()
        records.append({"path": str(path), "size": st.st_size, "mtime_ns": st.st_mtime_ns})
    return records


def fingerprint(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def header(path):
    path = Path(path)
    length = path.stat().st_size
    with path.open("rb") as stream:
        size_bytes = stream.read(8)
        if len(size_bytes) != 8:
            raise ValueError(f"{path.name} safetensors 文件头不足 8 字节")
        size = int.from_bytes(size_bytes, "little")
        if not 0 < size <= MAX_JSON or size > length - 8:
            raise ValueError(f"{path.name} header 长度无效或截断")
        doc = parse_json(stream.read(size))
    base, spans, items = 8 + size, [], {}
    for name, info in doc.items():
        if name == "__metadata__":
            if not isinstance(info, dict) or any(not isinstance(v, str) for v in info.values()):
                raise ValueError("safetensors metadata 必须是字符串映射")
            continue
        if not name or not isinstance(info, dict):
            raise ValueError(f"非法张量描述：{name}")
        shape, offsets, dtype = info.get("shape"), info.get("data_offsets"), info.get("dtype")
        if not isinstance(shape, list) or any(type(d) is not int or d < 0 for d in shape):
            raise ValueError(f"{name} shape 必须是非负整数数组")
        if not isinstance(offsets, list) or len(offsets) != 2 or any(type(n) is not int for n in offsets):
            raise ValueError(f"{name} data_offsets 无效")
        a, b = offsets
        if not 0 <= a <= b <= length - base:
            raise ValueError(f"{name} 字节区间越界/文件截断")
        if not isinstance(dtype, str) or not dtype:
            raise ValueError(f"{name} 缺少 dtype")
        count = math.prod(shape)
        if dtype in DTYPE_BITS and b - a != (count * DTYPE_BITS[dtype] + 7) // 8:
            raise ValueError(f"{name} dtype/shape 与字节长度不一致")
        if b > a:
            spans.append((a, b, name))
        items[name] = {"shape": shape, "qtype": dtype, "n_elements": count,
                       "begin": a, "end": b}
    cursor = 0
    for a, b, name in sorted(spans):
        if a != cursor:
            raise ValueError(f"{name} 数据区重叠或有未声明空洞")
        cursor = b
    if cursor != length - base:
        raise ValueError("safetensors 数据区有未声明尾部字节")
    return doc, size, items
