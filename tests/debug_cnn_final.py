# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""CNN 最终闭环：全局框灰度归零 → 保存 → 二级切片 → 验证预览出图。"""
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
        # 1) 全局框灰度归零（持久开关是参数，不是删对象）
        page.evaluate("uxEditor.model.set('global','frameGray',0)")
        page.evaluate("uxEditor.model.set('global','shellGray',0)")
        # 2) 保存工程
        page.click('#save-project')
        page.wait_for_timeout(2500)
        log('1 已保存（frameGray=0）：', page.evaluate("document.getElementById('status').textContent"))
        # 3) 二级切片
        page.click('#slice-2')
        page.wait_for_selector('#confirm-dialog[open]')
        body = page.locator('#confirm-body').text_content()
        log('2 确认框内容源数：', [l for l in body.split('\n') if '内容源' in l])
        page.click('#confirm-ok')
        t0 = time.time()
        while page.evaluate('uxEditor.production.busy') and time.time() - t0 < 120:
            time.sleep(0.5)
        st = page.evaluate("async()=>{const j=uxEditor.production.job;return j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null}")
        log('3 任务终态：state=%s %s/%s reused=%s failed=%s elapsed=%ss' % (st and st['state'], st and st['completed'], st and st['total'], st and st['reused'], st and st['failed'], st and st['elapsed_seconds']))
        # 4) 预览验证
        try:
            page.wait_for_function("uxEditor.viewMode==='preview2'", timeout=20000)
        except Exception:
            page.click('#view-secondary')
        page.wait_for_timeout(4000)
        info = page.evaluate('''() => ({badge: document.getElementById('preview-state').textContent,
            caption: document.getElementById('view-caption').textContent,
            occupied: uxEditor.secondary.status().occupied,
            load: {done: uxEditor.previewStatus.load.done, total: uxEditor.previewStatus.load.total,
                   failures: uxEditor.previewStatus.load.failures.length}})''')
        log('4 预览落点：', json.dumps(info, ensure_ascii=False)[:400])
        log('5 pageerrors=', errors[:3])
        browser.close()

if __name__ == '__main__':
    main()
