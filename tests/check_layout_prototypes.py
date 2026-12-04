# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""布局原型闭环验收：加载四页，检查渲染、交互与页面错误；截图供人工复核。"""
from playwright.sync_api import sync_playwright
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "prototype/layout_prototypes"
PAGES = {
    "index": "index.html",
    "a": "a-left-stack.html",
    "b": "b-left-tree-right-props.html",
    "c": "c-single-side-tabs.html",
}

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    for key, name in PAGES.items():
        page = browser.new_page(viewport={"width": 1600, "height": 950})
        errors = []
        page.on("pageerror", lambda e, _p=key: errors.append(f"{_p}: {e}"))
        page.goto((BASE / name).as_uri())
        page.wait_for_timeout(400)
        if key != "index":
            # 树渲染与默认选中
            rows = page.locator("#tree .row").count()
            assert rows >= 15, f"{key}: 树行数不足 {rows}"
            assert page.locator("#tree .row.sel").count() == 1, f"{key}: 默认选中缺失"
            # 视口画布有内容（非全黑：采样一个像素 alpha）
            painted = page.evaluate("""() => {
              const c=document.querySelector('canvas'),x=c.getContext('2d');
              const d=x.getImageData(0,0,c.width,c.height).data;
              for(let i=3;i<d.length;i+=4)if(d[i]>0)return true;return false;}""")
            assert painted, f"{key}: 视口没有绘制任何内容"
            # 选一个块 → 作用域行更新
            page.locator("#tree .row[data-id='L00.ssm_in']").click()
            scope = page.locator(".scope").inner_text()
            assert "Mamba · 输入投影" in scope, f"{key}: 选中块后作用域未更新：{scope}"
            # 灰度滑块已接线：先进灰度子页签，再拖动后画布变化
            page.get_by_role("button", name="灰度与筛选").click()
            page.locator("#field-black").wait_for()
            before = page.evaluate("""() => {
              const c=document.querySelector('canvas'),x=c.getContext('2d');
              return x.getImageData(0,0,c.width,c.height).data.slice(0,4000).join(',');}""")
            page.locator("input[type=range]").first.evaluate("el=>{el.value=0.6;el.dispatchEvent(new Event('input'))}")
            page.wait_for_timeout(120)
            after = page.evaluate("""() => {
              const c=document.querySelector('canvas'),x=c.getContext('2d');
              return x.getImageData(0,0,c.width,c.height).data.slice(0,4000).join(',');}""")
            assert before != after, f"{key}: 黑端滑块未触发重绘"
            # 视图页签切换
            page.get_by_role("button", name="一级切片 Critical").click()
            page.get_by_role("button", name="一级统计").click()
            assert page.locator("#field-gridX").count() == 1, f"{key}: 一级视图缺 gridX"
            assert page.locator("#field-windowMode").count() == 0, f"{key}: 一级视图混入灰度窗口"
            page.get_by_role("button", name="通用").click()
            # 说明书浮层
            page.locator(".doc-toggle").click()
            assert page.locator(".doc-inner").is_visible(), f"{key}: 说明书打不开"
            assert "分析" in page.locator(".doc-inner").inner_text(), f"{key}: 说明书缺分析"
            page.locator("#docX").click()
            page.screenshot(path=str(ROOT / ".tmp_shots" / f"layout_{key}.png"))
        else:
            assert page.locator(".card").count() == 3, "index 卡片数不为 3"
        print(f"{key}: OK  errors={errors}")
        assert not errors, f"{key}: 页面错误 {errors}"
        page.close()
    browser.close()
print("全部原型验收通过")
