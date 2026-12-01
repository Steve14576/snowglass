# /// script
# requires-python = ">=3.12"
# dependencies = ["huggingface_hub"]
# ///
"""秒级探针：搜索 Qwen3.5-4B 的 GGUF 仓库与量化文件（只读元数据，不下载）。"""
from __future__ import annotations
import sys

def main() -> int:
    from huggingface_hub import HfApi
    api = HfApi()
    seen = set()
    print("== Hub 搜索：Qwen3.5-4B GGUF ==", flush=True)
    try:
        for m in api.list_models(search="Qwen3.5-4B GGUF", limit=25):
            if m.id.endswith(".gguf") or "GGUF" in m.id.upper():
                seen.add(m.id)
    except Exception as exc:
        print("搜索失败:", type(exc).__name__, str(exc)[:120])
    # 也直接试探常见上传者的命名
    seen |= {
        "unsloth/Qwen3.5-4B-GGUF",
        "Qwen/Qwen3.5-4B-GGUF",
        "lmstudio-community/Qwen3.5-4B-GGUF",
        "bartowski/Qwen_Qwen3.5-4B-GGUF",
    }
    for repo in sorted(seen):
        print("=" * 72)
        print(repo)
        try:
            info = api.model_info(repo, files_metadata=True)
        except Exception as exc:
            print(f"  不可用: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        print(f"  gated={info.gated}  sha={info.sha[:10]}")
        rows = sorted((s.rfilename, s.size or 0) for s in info.siblings)
        for name, size in rows:
            if name.endswith(".gguf"):
                print(f"  {size/1e9:7.2f} GB  {name}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
