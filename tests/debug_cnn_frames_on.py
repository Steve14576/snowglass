# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""A 方案验收：CNN 框灰度全开（0.16）→ 保存 → 二级切片 → 预览。"""
import json
import time
from playwright.sync_api import sync_playwright

log = lambda *a: print(*a, flush=True)

def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page()
        page.set_default_timeout(30000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        # 框全开
        page.evaluate("uxEditor.model.set('global','frameGray',0.16)")
        page.click('#save-project'); page.wait_for_timeout(2000)
        log('1 已保存，frameGray=0.16')
        page.click('#slice-2')
        page.wait_for_selector('#confirm-dialog[open]')
        body = page.locator('#confirm-body').text_content()
        log('2 确认框：', [l.strip() for l in body.split('\n') if '内容源' in l])
        page.click('#confirm-ok')
        t0 = time.time()
        while page.evaluate('uxEditor.production.busy') and time.time() - t0 < 180:
            time.sleep(0.5)
        st = page.evaluate("async()=>{const j=uxEditor.production.job;return j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null}")
        log('3 终态：state=%s %s/%s reused=%s failed=%s elapsed=%ss rejected=%s' % (
            st and st['state'], st and st['completed'], st and st['total'], st and st['reused'],
            st and st['failed'], st and st['elapsed_seconds'], json.dumps(st and st.get('rejected'), ensure_ascii=False)[:200]))
        try: page.wait_for_function("uxEditor.viewMode==='preview2'", timeout=20000)
        except Exception: page.click('#view-secondary')
        page.wait_for_timeout(4000)
        info = page.evaluate('''() => ({badge: document.getElementById('preview-state').textContent,
            occupied: uxEditor.secondary.status().occupied,
            load: {done: uxEditor.previewStatus.load.done, total: uxEditor.previewStatus.load.total,
                   failures: uxEditor.previewStatus.load.failures.length}})''')
        log('4 预览：', json.dumps(info, ensure_ascii=False)[:300])
        log('5 pageerrors=', errors[:3])
        browser.close()

if __name__ == '__main__':
    main()
