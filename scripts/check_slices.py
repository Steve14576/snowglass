"""对每个样本模型走一遍真实切片链路，验证「能打开」是否等于「能切」。

流程：建工程（拓扑）→ plan → start → 轮询 → ingest → 记录。
所有模型同一套流程，输出一张表——不靠打开页面看。

用法（服务需已在 8128 运行）：
    python scripts/check_slices.py [--keep] [--grid 8,8,8]
--keep 保留临时工程，默认跑完删除。
"""
import argparse
import json
import shutil
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8128"
PROJECTS = ROOT / "projects"
PREFIX = "zz-slice-"


def call(path, body=None, token=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data,
                                     method=method or ("POST" if data else "GET"))
    if data:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Snowglass-Token", token)
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode())


def samples():
    out = []
    models = ROOT / "data" / "models"
    if models.is_dir():
        out += [d for d in sorted(models.iterdir())
                if d.is_dir() and any(d.glob("*.safetensors"))]
    probe = ROOT / "data" / "gguf" / "arch_probe"
    if probe.is_dir():
        out += sorted(probe.glob("*.gguf"))
    return out


def project_name(src: Path) -> str:
    stem = src.stem if src.is_file() else src.name
    return PREFIX + "".join(c if c.isalnum() else "_" for c in stem)[:24]


def wipe(name: str):
    folder = PROJECTS / (name + ".snowglass")
    if folder.is_dir():
        shutil.rmtree(folder)


def run_one(src: Path, token: str, grid):
    name = project_name(src)
    wipe(name)
    try:
        checked = call('/api/import/inspect', {'source': {'path': str(src)}}, token)
        if not checked.get('session'):
            return name, 'IMPORT-BLOCKED', json.dumps(checked['report'].get('errors'), ensure_ascii=False)
        current = call('/api/project')
        info = call('/api/import/create', {'name': name, 'session': checked['session'],
                                          'expected_project': current.get('dir')}, token)
        topo_path = Path(info["dir"]) / "topology.json"
        topo = json.loads(topo_path.read_text(encoding="utf-8"))
        block = next((b for b in topo["blocks"] if b.get("tensors")), None)
        if block is None:
            return name, "NO-BLOCK", ""
        # 单个块、最小网格：验的是“链路能不能走通”，不是数值精度
        body = {"blocks": [{"id": block["id"], "grid": list(grid)}]}
        call("/api/slice1/plan", body, token)
        job = call("/api/slice1/start", body, token)
        job_id = job["id"]
        status = {"state": "queued"}
        for _ in range(120):
            time.sleep(1)
            status = call(f"/api/slice1/jobs/{job_id}/status", token=token)
            if status["state"] in ("complete", "failed", "cancelled"):
                break
        if status["state"] != "complete":
            detail = str(status.get("error") or status.get("stage") or "")[:70]
            return name, f"FAIL {status['state']}", detail
        ing = call("/api/project/ingest", {"job": job_id}, token)
        return name, "OK", f"{ing['blocks']}b/{ing['tensors']}t  block={block['id']}"
    except Exception as exc:                     # 建工程、plan、切片任何一步失败
        return name, "ERROR", f"{type(exc).__name__}: {exc}"[:70]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep", action="store_true", help="保留临时工程")
    ap.add_argument("--grid", default="8,8,8")
    args = ap.parse_args()
    grid = tuple(int(v) for v in args.grid.split(","))
    token = call("/api/slice1/capabilities")["token"]
    # 跑之前记一下当前工程：本脚本会建、切、删临时工程，
    # 不恢复的话服务会指着已删的目录，页面报 /p/topology.json 404。
    try:
        before = (call("/api/project") or {}).get("name")
    except Exception:
        before = None

    rows = [run_one(src, token, grid) for src in samples()]
    width = max(len(r[0]) for r in rows) + 2
    print(f"{'工程':<{width}}{'结果':<14}说明")
    print("-" * (width + 50))
    failed = 0
    for name, status, detail in rows:
        failed += 0 if status == "OK" else 1
        print(f"{name:<{width}}{status:<14}{detail}")
    print("-" * (width + 50))
    print(f"{len(rows) - failed}/{len(rows)} 切片成功")

    if not args.keep:
        for name, _, _ in rows:
            wipe(name)
        # 当前工程可能刚被删：优先回到原来的，否则回到第一个还在的。
        # 注意 glob 拿到的是带 .snowglass 的目录名，open 要裸名。
        suffix = ".snowglass"
        alive = sorted(p.name[:-len(suffix)] for p in PROJECTS.glob("*" + suffix))
        target = before if before in alive else (alive[0] if alive else None)
        if target:
            try:
                call("/api/project/open", {"name": target}, token)
                print(f"当前工程已恢复到 {target}")
            except Exception as exc:
                print(f"恢复当前工程失败：{exc}")
        print("临时工程已清理（--keep 可保留）")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
