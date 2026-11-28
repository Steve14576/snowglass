"""探针：只用 GGUF 的前若干字节，能否读出完整的元数据与张量表。

为什么需要它：
  张量表与元数据都在文件头部，权重数据在后面。若截断文件仍可读，
  "扫描大量模型的结构"每模型只需几 MB，而不是几 GB；后续要铺开测试矩阵时
  这是成本上的决定性差别。

做法：
  把源文件前 N 字节复制成临时文件，用 GGUFReader 打开，与完整文件的张量数比对。
  用完删除临时文件，不污染仓库。

用法：
  uv run --no-project --with gguf python scripts/gguf_head_probe.py [gguf 路径] [字节数...]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "data" / "gguf" / "Qwen3.5-9B-Q4_K_M.gguf"
TMP_DIR = ROOT / "out" / "tmp"
MB = 1024 * 1024


def copy_head(source: Path, target: Path, nbytes: int) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with source.open("rb") as src, target.open("wb") as dst:
        while written < nbytes:
            chunk = src.read(min(4 * MB, nbytes - written))
            if not chunk:
                break
            dst.write(chunk)
            written += len(chunk)
    return written


def probe(source: Path, nbytes: int) -> tuple[bool, str]:
    from gguf import GGUFReader

    target = TMP_DIR / f"_head_{nbytes // MB}mb.gguf"
    try:
        actual = copy_head(source, target, nbytes)
        reader = GGUFReader(str(target), "r")
        tensors = len(reader.tensors)
        fields = len(reader.fields)
        arch = None
        key = "general.architecture"
        if key in reader.fields:
            field = reader.fields[key]
            arch = bytes(field.parts[field.data[0]]).decode("utf-8", "replace")
        return True, f"{actual/MB:.0f} MB -> fields={fields} tensors={tensors} arch={arch}"
    except Exception as exc:
        return False, f"{nbytes/MB:.0f} MB -> FAILED: {type(exc).__name__}: {str(exc)[:160]}"
    finally:
        if target.exists():
            target.unlink()


def main(argv: list[str]) -> int:
    source = Path(argv[1]) if len(argv) > 1 else DEFAULT
    if not source.exists():
        print(f"文件不存在：{source}")
        return 1
    sizes = [int(x) * MB for x in argv[2:]] or [4 * MB, 8 * MB, 16 * MB, 32 * MB, 64 * MB]

    # 完整文件的基准值。
    from gguf import GGUFReader

    full = GGUFReader(str(source), "r")
    baseline = (len(full.tensors), len(full.fields))
    print(f"baseline     : {source.name} ({source.stat().st_size/1e9:.3f} GB) tensors={baseline[0]} fields={baseline[1]}")
    print()
    for size in sizes:
        ok, detail = probe(source, size)
        flag = "OK  " if ok and f"tensors={baseline[0]}" in detail else "     "
        print(f"{flag}{detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
