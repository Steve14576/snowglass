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
STORE = ROOT / "out" / "slices"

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
    path = Path(gguf)
    if path.is_dir():
        # safetensors 模型目录：架构看 config.json 的 model_type
        cfg = path / "config.json"
        if not cfg.is_file():
            return None
        try:
            meta = json.loads(cfg.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        arch = meta.get("model_type")
        if not arch:
            archs = meta.get("architectures") or []
            arch = archs[0] if archs else None
        return str(arch) if arch else None

    from gguf import GGUFReader

    reader = GGUFReader(str(path), "r")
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


def load_artifact(store: Path, entry: dict) -> dict:
    """根据 manifest 条目找回原始 result.json（含 parts）。

    slice1 发给父进程的 index 只有身份与索引，**不含 parts**——设计上前端是走 url 现读的。
    发布成静态缓存时必须把 result.json 实体并进来，否则前端会因为 parts 为空判定缓存无效。
    """
    signature = entry.get("slice_signature")
    if not signature:
        return {}
    want = entry.get("data_sha256")
    for marker in (store / "artifacts" / signature).glob("*/complete.json"):
        try:
            index = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if want and index.get("data_sha256") != want:
            continue
        path = marker.parent / "result.json"
        if not path.exists():
            continue
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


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


def build_manifest(topo_path: Path, job: Path | None, sources: dict, topology_sha: str) -> dict:
    job_manifest = None
    if job is not None and (job / "manifest.json").exists():
        job_manifest = json.loads((job / "manifest.json").read_text(encoding="utf-8"))
    if not job_manifest:
        return {
            "schema": "snowglass.editor-cache.v1", "status": "empty", "blocks": [], "tensors": [],
            "source_run": None, "topology_sha256": topology_sha, "sources": sources,
            "note": "仅结构：未执行切片，页面可打开但没有雪花",
        }
    return {
        "schema": "snowglass.editor-cache.v1",
        "status": job_manifest.get("status", "partial"),
        "blocks": job_manifest["blocks"],
        "tensors": [normalize_tensor(e) for e in job_manifest["tensors"]],
        "source_run": job_manifest.get("source_run"),
        "topology_sha256": job_manifest["topology_sha256"],
        "sources": job_manifest.get("sources") or sources,
        "signature": job_manifest.get("signature"),
        "recipe": job_manifest.get("recipe"),
        "failures": job_manifest.get("failures", []),
        "note": "由 run_model.py 从一级切片任务发布；块与张量只含已成功切片的部分",
    }


def publish(topo_path: Path, topo: dict, job: Path | None, project_dir: Path) -> dict:
    """发布到工程目录。先写完暂存，再逐个文件换上去；不整目录替换，避免抹掉 project.json。"""
    project_dir = Path(project_dir)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    staging = project_dir / f".staging-{stamp}"
    staging.mkdir(parents=True, exist_ok=False)
    # 先算指纹：下面会把旧文件移走，之后 topo_path 可能已失效。
    topology_sha = sha(topo_path)
    try:
        (staging / "tensors").mkdir()
        shutil.copy2(topo_path, staging / "topology.json")
        sources = topo.get("sources") or {}
        manifest = build_manifest(topo_path, job, sources, topology_sha)
        for tensor in manifest["tensors"]:
            payload = load_artifact(STORE, tensor)
            # index 里的网格/约定等是发布侧唯一可信来源，覆盖 result.json 的旧值
            payload.update({k: v for k, v in tensor.items()
                            if k in ("grid", "sourceConvention", "extraDiagnostics", "channel_status")})
            payload["data_file"] = tensor["data_file"]
            (staging / "tensors" / tensor["data_file"]).write_text(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            # 前端优先读 tensor.url；不补就会回头找 data/tensors/ 而 404。
            tensor["url"] = "/p/tensors/" + tensor["data_file"]
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    backup = None
    # 只有已经发布过才备份；新建工程里 tensors/ 是空目录，不是“旧内容”。
    if (project_dir / "manifest.json").exists():
        backup = BACKUPS / stamp
        backup.mkdir(parents=True, exist_ok=True)
        for name in ("topology.json", "manifest.json", "tensors"):
            source = project_dir / name
            if source.exists():
                shutil.move(str(source), str(backup / name))
    for name in ("topology.json", "manifest.json", "tensors"):
        source = staging / name
        if source.exists():
            shutil.move(str(source), str(project_dir / name))
    shutil.rmtree(staging, ignore_errors=True)

    provenance = {
        "project": project_dir.name,
        "source_run": manifest["source_run"],
        "topology_sha256": topology_sha,
        "manifest_sha256": digest(manifest),
        "sources": manifest.get("sources") or {},
        "generated_by": "run_model.py",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "degrade": PROFILE_HINT.get(topo["policy"]["profile"], ""),
    }
    (project_dir / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"backup": backup, "blocks": len(manifest["blocks"]), "tensors": len(manifest["tensors"]),
            "status": manifest["status"]}


def resolve_project(args, gguf: Path) -> Path:
    """命令行路径也落到工程目录；工程不存在就建一个（工程是目录，不是 bundle 里的 data/）。"""
    import projects as pj

    name = args.project or Path(gguf).stem
    directory = pj.PROJECTS / (pj.safe_name(name) + pj.SUFFIX)
    if not directory.is_dir():
        mmproj = Path(args.mmproj) if args.mmproj and Path(args.mmproj).exists() else None
        pj.create(name, [gguf], mmproj)
        print(f"新建工程   : {directory}")
    return directory


def main() -> int:
    ap = argparse.ArgumentParser(description="GGUF → 拓扑 → 切片 → 发布，一条命令")
    ap.add_argument("--gguf", type=Path, default=ROOT / "data/gguf/Qwen3.5-9B-Q4_K_M.gguf")
    ap.add_argument("--mmproj", type=Path, default=ROOT / "data/gguf/mmproj-BF16.gguf")
    ap.add_argument("--profile", default="auto", choices=("auto", "qwen35", "generic"))
    ap.add_argument("--limit", type=int, default=0, help="只切前 N 个块（0=全部），用于快速验证")
    ap.add_argument("--no-slice", action="store_true", help="只出结构，不切片")
    ap.add_argument("--no-publish", action="store_true", help="只在 out/instances 留下产物，不动工程目录")
    ap.add_argument("--port", type=int, default=8128)
    ap.add_argument("--from-job", default=None, help="跳过切片，直接把已有任务的结果发布到工程")
    ap.add_argument("--project", default=None, help="工程名；省略则用 GGUF 文件名")
    args = ap.parse_args()

    # 页面里跑完的切片只写 out/slices；把结果落到工程必须显式发布，否则刷新就没了。
    if args.from_job:
        job = ROOT / "out" / "slices" / "jobs" / args.from_job
        if not (job / "manifest.json").exists():
            print(f"job 里没有 manifest：{job / 'manifest.json'}")
            return 1
        project_dir = resolve_project(args, Path(args.gguf))
        topo_path = project_dir / "topology.json"
        if not topo_path.exists():
            print(f"工程里还没有拓扑：{topo_path}")
            return 1
        topo = json.loads(topo_path.read_text(encoding="utf-8"))
        result = publish(topo_path, topo, job, project_dir)
        print(f"发布       : {result['status']} / {result['blocks']} 块 / {result['tensors']} 个张量缓存 → {project_dir}")
        if result["backup"]:
            print(f"旧内容     : 已移到 {result['backup']}")
        print(f"打开       : http://localhost:{args.port}/")
        return 0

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

    project_dir = resolve_project(args, gguf)
    result = publish(topo_path, topo, job, project_dir)
    print(f"发布       : {result['status']} / {result['blocks']} 块 / {result['tensors']} 个张量缓存 → {project_dir}")
    if result["backup"]:
        print(f"旧内容     : 已移到 {result['backup']}")
        print(f"回滚       : 把该目录里的 topology.json / manifest.json / tensors 移回 {project_dir}")
    print(f"\n下一步     : uv run --no-project --with numpy --with gguf --with threadpoolctl --with psutil python scripts/serve_editor.py --port {args.port}")
    print(f"打开       : http://localhost:{args.port}/")
    if not job:
        print("注意       : 本次未切片，页面能开但雪花为空；去掉 --no-slice 或者用页面里的切片按钮")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
