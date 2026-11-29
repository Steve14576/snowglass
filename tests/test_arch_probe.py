# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""架构兼容性探针：把未知架构的工程逐个打开，看是否真能排布并渲染。

只验证“能不能打开、有没有几何、有无脚本错误”，不验切片、不比数值。
用法：uv run --with playwright python tests/test_arch_probe.py --projects a,b,c
"""
import argparse
import json
import urllib.request

DEFAULT = ["zz-arch-rwkv", "zz-arch-mamba", "zz-arch-llama"]
BACK = "qwen35_9b"


def call(base, path, body, token):
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("X-Snowglass-Token", token)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8128")
    parser.add_argument("--projects", default=",".join(DEFAULT))
    args = parser.parse_args()
    base = args.url.rstrip("/")
    token = json.loads(urllib.request.urlopen(base + "/api/slice1/capabilities", timeout=30).read())["token"]
    names = [n for n in args.projects.split(",") if n]

    from playwright.sync_api import sync_playwright
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1050})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        for name in names:
            errors.clear()
            info = call(base, "/api/project/open", {"name": name}, token)
            blocks = (info.get("ready") or {}).get("tensors", 0)
            topology = json.loads(urllib.request.urlopen(base + "/p/topology.json", timeout=30).read())
            want = len(topology.get("blocks") or [])
            arch = (topology.get("model") or {}).get("architecture")
            page.goto(base + "/", wait_until="domcontentloaded", timeout=20000)
            try:
                page.wait_for_function("window.uxEditor && uxEditor.model && uxEditor.model.nodes.size > 0", timeout=45000)
                loaded = True
            except Exception:
                loaded = False
            nodes = page.evaluate("()=>uxEditor.model.nodes.size") if loaded else 0
            # 几何在 model.bases：rebase() 为每个有节点的块写入一份基准矩阵。
            bases = page.evaluate("()=>uxEditor.model.bases?uxEditor.model.bases.size:-1") if loaded else 0
            label = page.eval_on_selector("#project-name", "el=>el.textContent") if loaded else ""
            # 启动失败时 app.js 会把原因写进状态栏，比 pageerror 更有用
            note = "" if loaded else (page.eval_on_selector("#status", "el=>el.textContent") or "").strip()
            ok = loaded and nodes >= want and bases == want and not errors
            print(("OK   " if ok else "FAIL ") + f"{name}  arch={arch} blocks={want} nodes={nodes} bases={bases} tensors={blocks} errors={errors[:2]} status={note[:160]}")
            if not ok:
                failures.append(name)
        call(base, "/api/project/open", {"name": BACK}, token)
        print(f"已切回 {BACK}")
        browser.close()

    print(f"\n{len(names) - len(failures)}/{len(names)} 通过")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
