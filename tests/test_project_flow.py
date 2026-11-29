# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""工程容器验收：页面能打开工程、保存写回、另存为互相独立、切换工程不崩。

对应 docs/decisions.md「阶段 6 本轮范围」的四条验收标准。
不截图、不读原权重、不跑切片。
"""
import argparse
import json
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT / "projects"


def call(base, path, body=None, token=""):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    request = urllib.request.Request(base + path, data=data, method="POST" if body is not None else "GET")
    if body is not None:
        request.add_header("Content-Type", "application/json")
        request.add_header("X-Snowglass-Token", token)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8128")
    parser.add_argument("--project", default="qwen35_9b")
    parser.add_argument("--skip-browser", action="store_true")
    args = parser.parse_args()
    base = args.url.rstrip("/")
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))
        print(("OK   " if ok else "FAIL ") + name + ("  " + detail if detail else ""))

    token = call(base, "/api/slice1/capabilities").get("token", "")
    # 清掉上一轮验收留下的副本（只按本测试自己的命名规则删）。
    for stale in list(PROJECTS.glob("*.snowglass")):
        if stale.name.startswith("验收副本") or stale.name.startswith("zz-acceptance-copy"):
            shutil.rmtree(stale, ignore_errors=True)

    # ---- 1. 当前工程 ---- 
    info = call(base, "/api/project")
    if info.get("open") and info.get("name") != args.project:
        info = call(base, "/api/project/open", {"name": args.project}, token)
    check("打开着工程", info.get("open") is True, info.get("name", ""))
    check("工程名正确", info.get("name") == args.project, info.get("name", ""))
    ready = info.get("ready") or {}
    check("拓扑/清单/来源齐全", all(ready.get(k) for k in ("topology", "manifest", "provenance")), json.dumps(ready, ensure_ascii=False))
    check("块云在工程目录", (ready.get("tensors") or 0) > 0, f"{ready.get('tensors')} 个张量")
    check("源文件都找得到", not info.get("missing_sources"), json.dumps(info.get("missing_sources"), ensure_ascii=False))

    # ---- 2. 保存：写回 project.json，不下载 ---- 
    project_file = PROJECTS / (args.project + ".snowglass") / "project.json"
    before = json.loads(project_file.read_text(encoding="utf-8")).get("modified_at")
    document = json.loads(project_file.read_text(encoding="utf-8")).get("document") or {}
    document.setdefault("nodes", [])
    call(base, "/api/project/save", {"document": document}, token)
    after = json.loads(project_file.read_text(encoding="utf-8")).get("modified_at")
    check("保存写回 project.json", after and after != before, f"{before} -> {after}")

    # ---- 3. 另存为：复制块云，两份独立 ---- 
    # 名字用 ASCII：服务端会规整非法字符与首尾下划线，直接用返回值算目录。
    copy_name = "zz-acceptance-copy"
    if (PROJECTS / (copy_name + ".snowglass")).exists():
        shutil.rmtree(PROJECTS / (copy_name + ".snowglass"))
    created = call(base, "/api/project/save-as", {"name": copy_name, "document": document}, token)
    copy_dir = PROJECTS / ((created.get("name") or copy_name) + ".snowglass")
    check("另存为成功", created.get("name") == copy_name, created.get("name", ""))
    check("副本带块云", (copy_dir / "manifest.json").is_file() and any((copy_dir / "tensors").glob("*.json")))
    check("副本的 sources 仍在", bool((json.loads((copy_dir / "project.json").read_text(encoding="utf-8")).get("models") or [])), "")
    missing = call(base, "/api/project").get("missing_sources")
    check("副本不依赖原工程", not missing, json.dumps(missing, ensure_ascii=False))

    # ---- 4. 切回原工程并清理副本 ---- 
    back = call(base, "/api/project/open", {"name": args.project}, token)
    check("切回原工程", back.get("name") == args.project, back.get("name", ""))
    shutil.rmtree(copy_dir, ignore_errors=True)
    check("副本已清理", not copy_dir.exists())

    # ---- 5. 页面加载（浏览器） ---- 
    if not args.skip_browser:
        from playwright.sync_api import sync_playwright
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width": 1600, "height": 1050})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/", wait_until="domcontentloaded", timeout=20000)
            try:
                page.wait_for_function("window.uxEditor && uxEditor.results && uxEditor.results.length > 0", timeout=60000)
                loaded = True
            except Exception:
                loaded = False
            check("页面载入工程数据", loaded, f"errors={errors[:3]}")
            name_text = page.eval_on_selector("#project-name", "el=>el.textContent") if loaded else ""
            check("顶栏显示工程名", args.project in (name_text or ""), name_text or "")
            blocks = page.evaluate("()=>uxEditor.data.manifest.blocks.length") if loaded else 0
            check("清单块数与工程一致", blocks == 369, str(blocks))
            page.evaluate("()=>document.getElementById('save-project').click()")
            saved = False
            for _ in range(30):
                page.wait_for_timeout(300)
                if "已保存" in (page.eval_on_selector("#status", "el=>el.textContent") or ""):
                    saved = True
                    break
            check("页面内保存成功", saved, page.eval_on_selector("#status", "el=>el.textContent") or "")
            check("无脚本错误", not errors, str(errors[:3]))
            browser.close()

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} 通过")
    if failed:
        print("失败：" + "；".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
