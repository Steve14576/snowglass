"""一次性补救：4B 的 mmproj 同名覆盖了 9B 的——把 4B 塔改名隔离，重下 9B 塔并校验。"""
from __future__ import annotations
import hashlib
import sys
from pathlib import Path

REPO = "unsloth/Qwen3.5-9B-GGUF"
NAME = "mmproj-BF16.gguf"
DEST = Path(__file__).resolve().parent.parent / "data" / "gguf"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(16 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    from huggingface_hub import HfApi, hf_hub_download

    current = DEST / NAME
    expect = None
    size = None
    info = HfApi().model_info(REPO, files_metadata=True)
    for s in info.siblings:
        if s.rfilename == NAME:
            size = s.size or 0
            lfs = s.lfs
            expect = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
    print(f"期望（9B）: size={size}  sha256={expect}", flush=True)

    if current.exists():
        got = sha256_of(current)
        if expect and got == expect:
            print("9B 视觉塔完好，无需补救", flush=True)
            return 0
        alt = DEST / "mmproj-4B-BF16.gguf"
        print(f"当前文件是 4B 塔（sha {got[:16]}…），改名隔离 → {alt.name}", flush=True)
        if alt.exists():
            print("mmproj-4B-BF16.gguf 已存在，跳过改名", flush=True)
        else:
            current.rename(alt)

    t0 = time.time()
    path = Path(hf_hub_download(REPO, NAME, local_dir=DEST))
    got = path.stat().st_size
    print(f"重下完成 {time.time()-t0:.0f}s  size={got} (expect {size})  {'OK' if got == size else 'MISMATCH'}", flush=True)
    sha = sha256_of(path)
    match = sha == expect
    print(f"sha256 {'OK' if match else 'MISMATCH'}: {sha}", flush=True)
    return 0 if match and got == size else 1


if __name__ == "__main__":
    import time
    sys.exit(main())
