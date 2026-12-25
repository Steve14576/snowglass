"""只读核对 Qwen3.8-Flash-Next 官方包的模块与分片，不下载权重。

用法：uv run --no-project python scripts/probe_qwen38_package.py
结果写入 docs/model_input_spec.md 的“主体＋通用附件的待实施修正”。
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from urllib.request import Request, urlopen

REPO = "Qwen/Qwen3.8-Flash-Next"
API = "https://huggingface.co/api/models"
RAW = "https://huggingface.co"


def read_json(url: str):
    headers = {"User-Agent": "snowglass-package-probe/1"}
    if os.environ.get("HF_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["HF_TOKEN"]
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def main():
    meta = read_json(f"{API}/{REPO}/revision/main?blobs=true")
    commit = meta.get("sha")
    if not isinstance(commit, str) or not commit:
        raise ValueError("官方仓库未返回固定 commit")
    base = f"{RAW}/{REPO}/raw/{commit}"
    config = read_json(base + "/config.json")
    index = read_json(base + "/model.safetensors.index.json")
    weights = index.get("weight_map")
    if not isinstance(weights, dict):
        raise ValueError("索引缺少 weight_map")
    text = config.get("text_config") or {}
    print("仓库:", REPO)
    print("固定 commit:", commit)
    print("架构:", config.get("model_type"), "/", text.get("model_type"))
    print("分片数:", len(set(weights.values())), "；张量数:", len(weights))
    print("N-Gram 配置:", {key: text.get(key) for key in (
        "ngram_size", "ngram_vocab_size_base", "split_ngram_parts", "heads_per_ngram")})
    print("MTP 配置:", {"mtp_num_hidden_layers": text.get("mtp_num_hidden_layers"),
                         "mtp_use_dedicated_embeddings": text.get("mtp_use_dedicated_embeddings")})
    print("视觉配置存在:", isinstance(config.get("vision_config"), dict))
    patterns = {"ngram": re.compile("ngram", re.I), "mtp": re.compile("mtp", re.I),
                "visual": re.compile("visual", re.I)}
    counts = Counter({name: sum(bool(pattern.search(key)) for key in weights)
                      for name, pattern in patterns.items()})
    print("按张量名匹配的模块数量:", dict(counts))
    for name, pattern in patterns.items():
        examples = [(key, value) for key, value in weights.items() if pattern.search(key)][:2]
        print(name + " 示例:", examples)


if __name__ == "__main__":
    main()
