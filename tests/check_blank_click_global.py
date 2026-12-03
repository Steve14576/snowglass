# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""验收：视口空白单击 → 选中全局；点对象 → 正常选对象。"""
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page()
    page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
    page.wait_for_function("document.querySelectorAll('#tree .tree-row').length > 0")
    page.wait_for_timeout(1500)  # 等场景与首帧
    canvas = page.locator('canvas').first
    box = canvas.bounding_box()
    # 1) 点视口右上角空白（远离模型中心）
    page.mouse.click(box['x'] + box['width'] - 30, box['y'] + 30)
    page.wait_for_timeout(300)
    sel = page.evaluate("[...document.querySelectorAll('#tree .tree-row.selected .tree-name')].map(e=>e.textContent)")
    print('空白单击后选中:', sel)
    # 2) 点视口正中（大概率命中模型或仍空白，仅记录行为不判定）
    page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    page.wait_for_timeout(300)
    sel2 = page.evaluate("[...document.querySelectorAll('#tree .tree-row.selected .tree-name')].map(e=>e.textContent)")
    print('中心单击后选中:', sel2)
    # 3) 再点空白，确认能回到全局（toggle 路径不受影响）
    page.mouse.click(box['x'] + 30, box['y'] + box['height'] - 30)
    page.wait_for_timeout(300)
    sel3 = page.evaluate("[...document.querySelectorAll('#tree .tree-row.selected .tree-name')].map(e=>e.textContent)")
    print('再次空白单击后选中:', sel3)
    browser.close()
