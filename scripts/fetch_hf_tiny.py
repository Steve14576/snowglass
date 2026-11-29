"""下载几个 tiny 模型到 data/models/，只用于验证 safetensors 适配器。

选 tiny 是为了快（几 MB），它们的权重是随机的，结构却是真的：
- bert-tiny：验证 encoder.layer.N 命名
- t5-tiny：验证 encoder.block.N / decoder.block.N 双塔
- vit-tiny：验证 vit.encoder.layer.N 命名
"""
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "models"

REPOS = {
    "bert-tiny": "hf-internal-testing/tiny-random-bert",
    "llama-tiny": "hf-internal-testing/tiny-random-LlamaForCausalLM",
    "vit-tiny": "WinKawaks/vit-tiny-patch16-224",
    "t5-small": "google-t5/t5-small",
    "mixtral-tiny": "hf-internal-testing/tiny-random-MixtralForCausalLM",
    "qwen2moe-tiny": "hf-internal-testing/tiny-random-Qwen2MoeForCausalLM",
    "olmoe-tiny": "hf-internal-testing/tiny-random-OLMoEForCausalLM",
}
FILES = ("config.json", "model.safetensors")


def fetch(repo: str, name: str, target: Path) -> None:
    url = f"https://huggingface.co/{repo}/resolve/main/{name}"
    req = urllib.request.Request(url, headers={"User-Agent": "snowglass-probe/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    target.write_bytes(data)
    print(f"  {name}  {len(data)/1024:.0f} KB")


def main() -> int:
    failed = 0
    for folder, repo in REPOS.items():
        dest = OUT / folder
        dest.mkdir(parents=True, exist_ok=True)
        print(f"{folder}  <- {repo}")
        for name in FILES:
            target = dest / name
            if target.is_file() and target.stat().st_size > 0:
                print(f"  {name}  已存在，跳过")
                continue
            try:
                fetch(repo, name, target)
            except Exception as exc:  # 单个文件失败不阻断其余模型
                print(f"  {name} 失败：{exc}")
                failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
