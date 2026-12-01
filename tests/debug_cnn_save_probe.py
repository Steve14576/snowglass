# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='msedge', headless=True)
    p = b.new_page(); p.set_default_timeout(20000)
    p.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
    p.wait_for_function('window.uxEditor && uxEditor.slicing.online')
    p.evaluate("uxEditor.model.set('global','frameGray',0)")
    print('save btn exists:', p.evaluate("!!document.getElementById('save-project')"))
    p.click('#save-project'); p.wait_for_timeout(2500)
    print('status after save:', p.evaluate("document.getElementById('status').textContent"))
    print('confirm open:', p.evaluate("document.getElementById('confirm-dialog')?.open"))
    b.close()
