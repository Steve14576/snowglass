# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""逐源探测：对全部内容源调 /api/production/match，收集服务端拒绝的源与真实错误。"""
import json
from playwright.sync_api import sync_playwright

log = lambda *a: print(*a, flush=True)

def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page()
        page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        result = page.evaluate('''async () => {
          const dir = (await (await fetch('/api/project')).json()).dir;
          const u = uxEditor, M = u.model;
          const frozen = new UXModel.Model(M.topo, M.provenance); frozen.restore(M.snapshot());
          const items = UXProduction.catalog(frozen, ['work'], 2);
          const bad = []; let good = 0;
          for (const item of items) {
            let payload;
            try { payload = await UXProduction.source(frozen, u.data, item); }
            catch (e) { bad.push({id: item.id, kind: item.kind, stage: 'build', error: String(e.message)}); continue; }
            const r = await fetch('/api/production/match', {method:'POST',
              headers:{'Content-Type':'application/json','X-Snowglass-Token':u.slicing.token},
              body: JSON.stringify({...payload, project_dir: dir})});
            if (!r.ok) { const b = await r.json(); bad.push({id: item.id, kind: item.kind, stage: 'validate', error: b.error}); }
            else good++;
          }
          return {total: items.length, good, badCount: bad.length, bad: bad.slice(0, 20)};
        }''')
        log(json.dumps(result, ensure_ascii=False, indent=1)[:3000])
        browser.close()

if __name__ == '__main__':
    main()
