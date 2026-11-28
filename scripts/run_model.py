# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0", "threadpoolctl>=3,<4", "psutil>=6,<8"]
# ///
"""一条命令把 GGUF 变成编辑器能打开的东西：GGUF → 拓扑 →（可选）一级切片 → 发布 → 打印网址。

设计取向（见 docs/editor_spec.md §3.1 与"工厂/成品"原则）：
  - 架构与层类型从 GGUF 推导，不问用户"这是什么架构"；
  - 已知特殊切分自动命中（目前是 qwen35），命中不了回落 generic，并如实报告降级；
  - 改这个工具不该让已有缓存凭空失效：拓扑与源文件走环境变量，不进脚本常量。

发布是破坏性的（会替换编辑器 data/ 下的 topology/manifest/tensors），但会先把旧内容移到
out/backups/<时间戳>/，并打印回滚命令。

用法：
  uv run --no-project --with gguf --with numpy --with threadpoolctl --with psutil \
      python scripts/run_model.py --gguf data/gguf/Qwen3.5-9B-Q4_K_M.gguf --no-slice
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

BUNDLE = ROOT / "prototype/editor_ux/20261122-055413-124110"
BACKUPS = ROOT / "out/backups"
INSTANCES = ROOT / "out/instances"
DEFAULT_GRID = [16, 16, 32]

# 已知"每层固定切几块"的特殊配方。命中就沿用，保证老模型的画面不变；
# 命中不了走 generic（按名字前缀分组），块数会不同，会如实报告。
KNOWN_PROFILES = {"qwen35": "qwen35"}
PROFILE_HINT = {
    "qwen35": "命中已知配方：Qwen3.5 的 3:1 线性/全注意力八块切分",
    "generic": "未命中已知配方，按张量名前缀分组（块数与 Qwen 布局不同，属正常降级）",
}


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def read_arch(gguf: Path) -> str | None:
    from gguf import GGUFReader

    reader = GGUFReader(str(gguf), "r")
    key = "general.architecture"
    if key not in reader.fields:
        return None
    field = reader.fields[key]
    return bytes(field.parts[field.data[0]]).decode("utf-8", "replace")


def make_topology(gguf: Path, mmproj: Path | None, profile: str) -> dict:
    import build_topology_gguf as bt

    return bt.build(SimpleNamespace(gguf=gguf, mmproj=mmproj, profile=profile))


def block_request(topo: dict, limit: int) -> list[dict]:
    blocks = [b for b in topo["blocks"] if b.get("tensors")]
    if limit > 0:
        blocks = blocks[:limit]
    return [{"id": b["id"], "grid": DEFAULT_GRID} for b in blocks]


def run_slice(topo_path: Path, gguf: Path, mmproj: Path | None, topo: dict, limit: int) -> Path | None:
    """建 job 并跑完。返回 job 目录；没有可切内容时返回 None。"""
    import slice1
    import survey_data as d

    # 关键：主进程建 job 时算签名用的是模块里的路径常量，子进程用的是环境变量。
    # 两边必须指向同一份拓扑与源文件，否则 run_job 会判定"源文件或拓扑已变化"而拒绝。
    d.TOPO = topo_path
    d.FILES = {"text": gguf}
    if mmproj:
        d.FILES["vision"] = mmproj

    request = block_request(topo, limit)
    if not request:
        return None
    job = slice1.create_job({"blocks": request})
    env = {**os.environ, "PYTHONIOENCODING": "utf-8",
           "SNOWGLASS_TOPO": str(topo_path), "SNOWGLASS_GGUF": str(gguf)}
    if mmproj:
        env["SNOWGLASS_MMPROJ"] = str(mmproj)
    with (job / "process.log").open("x", encoding="utf-8") as log:
        proc = subprocess.Popen([sys.executable, "-u", str(SCRIPTS / "slice1.py"), "--job", str(job)],
                                cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    print(f"切片任务   : {job.name}（{len(request)} 个块，日志 {job / 'process.log'}）", flush=True)
    last = -1
    while True:
        if proc.poll() is not None:
            break
        try:
            status = json.loads((job / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(2)
            continue
        done, total = status.get("completed", 0), status.get("total", 0) or 0
        if total and done != last:
            last = done
            print(f"  进度     : {done}/{total} 张量  {status.get('stage', '')}", flush=True)
        time.sleep(2)
    status = json.loads((job / "status.json").read_text(encoding="utf-8"))
    print(f"切片结束   : {status.get('state')} 失败 {status.get('failed', 0)}", flush=True)
    return job


def normalize_tensor(entry: dict) -> dict:
    """切片结果转成编辑器缓存条目：去掉服务 URL，补上 data_file 与 file/name。

    result.json 里通常带 file，但个别早期产物缺它；缺了就从 key（file:name）里拆，
    不能让一个字段缺失把整次发布炸掉——那已经影响到现场了。
    """
    tensor = {k: v for k, v in entry.items() if k != "url"}
    key = str(tensor.get("key") or "")
    file_part, _, name_part = key.partition(":")
    if not tensor.get("file"):
        tensor["file"] = file_part
    if not tensor.get("name"):
        tensor["name"] = name_part or key
    if not tensor.get("grid"):
        tensor["grid"] = DEFAULT_GRID
    tensor["data_file"] = f"{tensor['file']}__{tensor['name']}.json"
    return tensor


def build_manifest(topo_path: Path, job: Path | None) -> dict:
    job_manifest = None
    if job is not None and (job / "manifest.json").exists():
        job_manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
    if not job_manifest:
        return {
            "schema": "snowglass.editor-cache.v1", "status": "empty", "blocks": [], "tensors": [],
            "source_run": None, "topology_sha256": sha(topo_path),
            "note": "仅结构：未执行切片，页面可打开但没有雪花",
        }
    return {
        "schema": "snowglass.editor-cache.v1",
        "status": job_manifest.get("status", "partial"),
        "blocks": job_manifest["blocks"],
        "tensors": [normalize_tensor(e) for e in job_manifest["tensors"]],
        "source_run": job_manifest.get("source_run"),
        "topology_sha256": job_manifest["topology_sha256"],
        "signature": job_manifest.get("signature"),
        "recipe": job_manifest.get("recipe"),
        "failures": job_manifest.get("failures", []),
        "note": "由 run_model.py 从一级切片任务发布；块与张量只含已成功切片的部分",
    }


def publish(topo_path: Path, topo: dict, job: Path | None) -> dict:
    """先在同目录建好完整暂存，全部成功后才替换 data/。中途失败不动现场。"""
    data_dir = BUNDLE / "data"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    staging = BUNDLE / f".staging-{stamp}"
    staging.mkdir(parents=True, exist_ok=False)
    try:
        (staging / "tensors").mkdir()
        shutil.copy2(topo_path, staging / "topology.json")
        manifest = build_manifest(topo_path, job)
        for tensor in manifest["tensors"]:
            (staging / "tensors" / tensor["data_file"]).write_text(
                json.dumps(tensor, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    backup = None
    if data_dir.exists():
        backup = BACKUPS / stamp
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(data_dir), str(backup))
    shutil.move(str(staging), str(data_dir))

    provenance = {
        "bundle": BUNDLE.name,
        "source_run": manifest["source_run"],
        "topology_sha256": sha(topo_path),
        "manifest_sha256": digest(manifest),
        "generated_by": "run_model.py",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "degrade": PROFILE_HINT.get(topo["policy"]["profile"], ""),
    }
    (BUNDLE / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"backup": backup, "blocks": len(manifest["blocks"]), "tensors": len(manifest["tensors"]),
            "status": manifest["status"]}


def main() -> int:
    ap = argparse.ArgumentParser(description="GGUF → 拓扑 → 切片 → 发布，一条命令")
    ap.add_argument("--gguf", type=Path, default=ROOT / "data/gguf/Qwen3.5-9B-Q4_K_M.gguf")
    ap.add_argument("--mmproj", type=Path, default=ROOT / "data/gguf/mmproj-BF16.gguf")
    ap.add_argument("--profile", default="auto", choices=("auto", "qwen35", "generic"))
    ap.add_argument("--limit", type=int, default=0, help="只切前 N 个块（0=全部），用于快速验证")
    ap.add_argument("--no-slice", action="store_true", help="只出结构，不切片")
    ap.add_argument("--no-publish", action="store_true", help="只在 out/instances 留下产物，不动编辑器 data/")
    ap.add_argument("--port", type=int, default=8128)
    args = ap.parse_args()

    gguf = args.gguf.resolve()
    if not gguf.exists():
        print(f"找不到 GGUF：{gguf}")
        return 1
    mmproj = args.mmproj.resolve() if args.mmproj and Path(args.mmproj).exists() else None

    arch = read_arch(gguf)
    if args.profile == "auto":
        profile = KNOWN_PROFILES.get(arch or "", "generic")
    else:
        profile = args.profile

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    instance = INSTANCES / f"{stamp}-{profile}"
    instance.mkdir(parents=True, exist_ok=False)

    print(f"模型       : {gguf.name}")
    print(f"架构       : {arch or '(未声明)'}  → 配方 {profile}")
    print(f"降级说明   : {PROFILE_HINT[profile]}")
    if profile == "generic" and arch and arch != "qwen35":
        print(f"警告       : GGUF 声明的是 {arch}，本工具还没有它的专用切分，先用前缀分组")

    topo = make_topology(gguf, mmproj, profile)
    topo_path = instance / "topology.json"
    topo_path.write_text(json.dumps(topo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"拓扑       : {len(topo['blocks'])} 块 / {topo['model']['tensor_count']} 张量 → {topo_path}")

    job = None
    if not args.no_slice:
        job = run_slice(topo_path, gguf, mmproj, topo, args.limit)

    if args.no_publish:
        print(f"\n未发布。产物在 {instance}")
        return 0

    result = publish(topo_path, topo, job)
    print(f"发布       : {result['status']} / {result['blocks']} 块 / {result['tensors']} 个张量缓存 → {BUNDLE / 'data'}")
    if result["backup"]:
        print(f"旧内容     : 已移到 {result['backup']}")
        print(f"回滚       : Move-Item '{result['backup']}' '{BUNDLE / 'data'}' -Force")
    print(f"\n下一步     : uv run --no-project --with numpy --with gguf --with threadpoolctl --with psutil python scripts/serve_editor.py --port {args.port}")
    print(f"打开       : http://localhost:{args.port}/")
    if not job:
        print("注意       : 本次未切片，页面能开但雪花为空；去掉 --no-slice 或者用页面里的切片按钮")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
