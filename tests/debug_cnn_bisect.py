# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""二分定位：构建全部内容源载荷，POST prepare 用二分找出服务端拒绝的具体源。"""
import json
from playwright.sync_api import sync_playwright

log = lambda *a: print(*a, flush=True)

def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page()
        page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        payloads = page.evaluate('''async () => {
          const u = uxEditor, M = u.model;
          const frozen = new UXModel.Model(M.topo, M.provenance); frozen.restore(M.snapshot());
          const items = UXProduction.catalog(frozen, ['work'], 2);
          const out = [];
          for (const item of items) out.push(await UXProduction.source(frozen, u.data, item));
          return out;
        }''')
        log('载荷总数：', len(payloads))

        def prepare(batch):
            return page.evaluate('''async (args) => {
              const [batch, dir] = args;
              const r = await fetch('/api/production/prepare', {method:'POST',
                headers:{'Content-Type':'application/json','X-Snowglass-Token':uxEditor.slicing.token},
                body: JSON.stringify({action:'slice2', format:null,
                  topology_sha256:uxEditor.model.provenance.topology_sha256,
                  source_ids:batch.map(s=>s.id), document:{}, scope:'selected',
                  project_dir: dir,
                  sources:batch})});
              const b = await r.json();
              if (r.ok && b.id) fetch('/api/production/jobs/'+b.id+'/cancel',{method:'POST',headers:{'X-Snowglass-Token':uxEditor.slicing.token}});
              return {ok: r.ok, error: b.error || null};
            }''', [batch, 'E:\\\\E_Vault\\\\CC_Formed_Projs2\\\\snowglass\\\\projects\\\\zz-cnn.snowglass'])

        batch = payloads
        log('全部：', prepare(batch))
        # 二分：每次砍半，直到定位单个坏源
        suspects = batch
        while len(suspects) > 1:
            half = len(suspects) // 2
            left, right = suspects[:half], suspects[half:]
            rl = prepare(left)
            if not rl['ok']:
                suspects = left; continue
            rr = prepare(right)
            if not rr['ok']:
                suspects = right; continue
            log('两半都通过？异常。停止。'); break
        if len(suspects) == 1:
            s = suspects[0]
            log('坏源：', s['id'], ' kind=', s['kind'])
            log('单源 prepare 错误：', prepare(suspects))
            log('geometry =', json.dumps(s['geometry'], ensure_ascii=False))
            if s.get('matrix'): log('matrix =', s['matrix'])
            log('gray =', s.get('gray'), ' ijk =', s.get('ijk'))
        browser.close()

if __name__ == '__main__':
    main()
