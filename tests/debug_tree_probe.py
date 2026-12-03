# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(channel='msedge', headless=True)
    p = b.new_page()
    errs = []
    p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
    p.wait_for_timeout(3000)
    print('uxEditor:', p.evaluate('typeof uxEditor'))
    print('tree rows:', p.evaluate("document.querySelectorAll('#tree .tree-row').length"))
    print('tree html len:', p.evaluate("(document.getElementById('tree')||{innerHTML:''}).innerHTML.length"))
    print('pageerrors:', errs[:3])
    b.close()
