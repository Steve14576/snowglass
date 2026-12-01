# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""CNN 二级闭环诊断：捕获单请求冻结被拒的原因与逐源 400 的响应体，然后取消任务。"""
import json
import time
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8128'
log = lambda *a: print(*a, flush=True)

def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page()
        page.set_default_timeout(30000)
        rejects = []
        def on_response(r):
            if '/api/production/' in r.url and r.status >= 400:
                try: rejects.append((r.status, r.url.split('/api/production/')[-1][:60], r.text()[:200]))
                except Exception: pass
        page.on('response', on_response)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE, wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        log('1 页面就绪')
        page.click('#slice-2')
        page.wait_for_selector('#confirm-dialog[open]')
        page.click('#confirm-ok')
        log('2 已确认，开始观察')
        seen = set()
        for i in range(360):
            time.sleep(1)
            status = page.evaluate("document.getElementById('status').textContent")
            key = status[:120]
            if key not in seen:
                seen.add(key)
                log(f'  [{i:3d}s] {status[:180]}')
            if '单请求冻结被拒' in status and i > 5:
                log('3 捕获单请求被拒原因 ↑')
                break
            if not page.evaluate('uxEditor.production.busy') and i > 5:
                log('3 任务已结束')
                break
        log('4 被拒响应样本：')
        for code, path, body in rejects[:8]:
            log(f'   {code} {path} :: {body}')
        jid = page.evaluate('uxEditor.production.job')
        if jid:
            try: page.evaluate("fetch('/api/production/jobs/'+uxEditor.production.job+'/cancel',{method:'POST'})")
            except Exception: pass
            log('5 已请求取消任务', jid)
        log('6 pageerrors=', errors[:3])
        browser.close()

if __name__ == '__main__':
    main()
