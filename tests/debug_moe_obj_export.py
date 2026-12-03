# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""MoE 工程 OBJ 导出复现：捕获确认框实体数、任务创建、阶段推进与卡点。"""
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
        log('1 页面就绪')
        page.click('#export')
        page.wait_for_selector('#export-dialog[open]')
        page.locator('#export-format').select_option('obj')
        page.click('#export-start')
        # 第一道确认
        page.wait_for_selector('#confirm-dialog[open]')
        log('2 第一道确认：', page.locator('#confirm-body').text_content()[:200].replace('\n', ' | '))
        page.click('#confirm-ok')
        # 等第二道确认（预估后）或错误弹窗；期间轮询状态
        t0 = time.time()
        second = False
        while time.time() - t0 < 120:
            dlg = page.evaluate("document.getElementById('confirm-dialog')?.open || false")
            if dlg:
                txt = page.locator('#confirm-body').text_content()
                if '实体' in txt or '独立' in txt:  # 第二道：预估后终确认
                    log('3 预估终确认（%ds）：' % int(time.time()-t0), txt[:250].replace('\n', ' | '))
                    second = True
                    break
                log('  [%ds] 其他弹窗：' % int(time.time()-t0), txt[:150].replace('\n', ' | '))
            time.sleep(1)
        if second:
            page.click('#confirm-ok')
            log('4 已确认导出，等待任务')
        t1 = time.time()
        last = ''
        while time.time() - t1 < 300:
            st = page.evaluate("async()=>{const j=uxEditor.production.job;return j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null}")
            busy = page.evaluate('uxEditor.production.busy')
            status = page.evaluate("document.getElementById('status').textContent")
            line = 'state=%s %s/%s stage=%s elapsed=%s' % (st and st['state'], st and st['completed'], st and st['total'], st and st['stage'], st and st['elapsed_seconds'])
            if line != last:
                last = line
                log('  [%ds] %s | 页面: %s' % (int(time.time()-t1), line, status[:120]))
            if st and st['state'] in ('complete', 'failed', 'cancelled', 'partial'):
                log('5 终态：', json.dumps(st, ensure_ascii=False)[:500])
                break
            if not busy and not st:
                log('  [%ds] busy=false 且无任务 —— 卡在任务创建之前' % int(time.time()-t1))
                break
            time.sleep(1)
        dlg = page.evaluate("document.getElementById('confirm-dialog')?.open ? document.getElementById('confirm-body').textContent : null")
        if dlg: log('6 遗留弹窗：', dlg[:300].replace('\n', ' | '))
        log('7 pageerrors=', errors[:5])
        browser.close()

if __name__ == '__main__':
    main()
