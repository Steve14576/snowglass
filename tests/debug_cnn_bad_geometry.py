# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""枚举 CNN 全部内容源，列出几何校验失败的源与它们的 geometry。"""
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
          const u = uxEditor, M = u.model;
          const frozen = new UXModel.Model(M.topo, M.provenance); frozen.restore(M.snapshot());
          const items = UXProduction.catalog(frozen, ['work'], 2);
          const bad = [], ok = {weight:0, box:0, glyph:0};
          for (const item of items) {
            try { await UXProduction.source(frozen, u.data, item); ok[item.kind] = (ok[item.kind]||0)+1; }
            catch (e) {
              if (String(e.message).includes('矩阵') || String(e.message).includes('几何')) {
                const g = UXData.cellGeometry(item.owner, frozen).description;
                bad.push({id: item.id, kind: item.kind, err: String(e.message), size: g.size_abc_mm, det_issue: true});
              } else bad.push({id: item.id, kind: item.kind, err: String(e.message)});
            }
          }
          return {total: items.length, ok, badCount: bad.length, bad: bad.slice(0, 8)};
        }''')
        log(json.dumps(result, ensure_ascii=False, indent=1)[:2500])
        browser.close()

if __name__ == '__main__':
    main()
