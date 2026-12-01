# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""一次性闭环调试：真实浏览器驱动二级切片到二级预览，逐步输出落点。"""
import json
import sys
import time
from playwright.sync_api import sync_playwright

BASE='http://127.0.0.1:8128'
log=lambda *a:print(*a,flush=True)

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page()
        page.set_default_timeout(30000)
        errors=[];failed=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('requestfailed',lambda r:failed.append(r.url+' :: '+str(r.failure)))
        page.on('response',lambda r:log('  http',r.status,r.request.method,r.url.split('8128')[-1][:90]) if '/api/' in r.url and r.status>=400 else None)
        page.goto(BASE,wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online',timeout=30000)
        log('1 页面就绪; project open=',page.evaluate('!!uxEditor'),)
        cap=page.evaluate("async()=>({prod:await (await fetch('/api/production/capabilities')).json(),slice1:await (await fetch('/api/slice1/capabilities')).json()})")
        log('2 capabilities: slice2-in-slice1cap=',cap['slice1'].get('slice2'),'prod.open=',cap['prod']['open'])
        src=page.evaluate("async()=>(await (await fetch('/api/production/sources')).json()).sources.length")
        log('3 现有二级缓存源数 =',src)
        log('4 点二级切片')
        page.click('#slice-2')
        page.wait_for_selector('#confirm-dialog[open]')
        log('5 确认框：',page.locator('#confirm-body').text_content()[:300].replace('\n',' | '))
        page.click('#confirm-ok')
        # 轮询任务状态直到终态
        for i in range(300):
            if not page.evaluate('uxEditor.production.busy'):break
            time.sleep(1)
            if i%10==9:
                st=page.evaluate("async()=>{const j=uxEditor.production.job;return j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null}")
                log(f'  [{i}s] state={st and st["state"]} {st and st["completed"]}/{st and st["total"]} reused={st and st["reused"]} failed={st and st["failed"]} stage={st and st["stage"]}')
        st=page.evaluate("async()=>{const j=uxEditor.production.job;return j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null}")
        log('6 任务终态:',json.dumps(st,ensure_ascii=False)[:600])
        # 等预览自动进入并载入
        try:
            page.wait_for_function("uxEditor.viewMode==='preview2'",timeout=15000)
            log('7 已自动进入二级预览')
        except Exception as e:
            log('7 未自动进入二级预览:',e);page.click('#view-secondary')
            page.wait_for_function("uxEditor.viewMode==='preview2'",timeout=15000)
        page.wait_for_timeout(4000)
        info=page.evaluate('''() => ({
            viewMode:uxEditor.viewMode,
            load:{...uxEditor.previewStatus.load},
            secondary:uxEditor.secondary.status(),
            badge:document.getElementById('preview-state').textContent,
            stale:document.getElementById('preview-stale').hidden?null:document.getElementById('preview-stale').textContent,
            caption:document.getElementById('view-caption').textContent,
            ready2:uxEditor.slicing.ready2.size})''')
        log('8 预览落点:',json.dumps(info,ensure_ascii=False)[:800])
        src2=page.evaluate("async()=>(await (await fetch('/api/production/sources')).json()).sources.length")
        log('9 任务后二级缓存源数 =',src2)
        log('10 pageerrors=',errors[:5])
        log('11 requestfailed=',failed[:5])
        browser.close()

if __name__=='__main__':
    sys.exit(main())
