# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""验收：对象树三段顺序=默认对象树/文本标签树/组树，且默认全部收起（全新 profile 即新会话默认）。"""
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page()  # 全新临时 profile，无历史 localStorage
    page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
    page.wait_for_function("document.querySelectorAll('#tree .tree-row').length > 0")
    rows = page.evaluate("""[...document.querySelectorAll('#tree .tree-row')].map(r=>({
        key:r.dataset.key, name:r.querySelector('.tree-name').textContent,
        expanded:r.getAttribute('aria-expanded')}))""")
    for r in rows:
        print(' ', r['key'], '|', r['name'], '| expanded=', r['expanded'])
    order = [r['name'] for r in rows if r['key'].split(':',1)[1].startswith('$')]
    print('三段顺序:', order)
    collapsed = all(r['expanded'] in (None,'false') for r in rows if r['key'].split(':',1)[1].startswith('$'))
    print('三段默认收起:', collapsed)
    print('工程根展开:', rows[0]['expanded'] if rows else None)
    browser.close()
