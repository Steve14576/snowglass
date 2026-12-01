# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3"]
# ///
"""一次性探针：把一个 frame 源喂给 write_source，分解计时每一步。"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import production_geometry as geom
import secondary_cache as cache
import production_jobs  # noqa: F401  (确保依赖一致)
import gray_eval

project = ROOT / 'projects/zz-cnn.snowglass'
req = json.loads((project / 'cache/production/task-20261202-035709-36d88d58/request.json').read_text(encoding='utf-8'))
ids = req['source_ids']
tdir = project / 'cache/production/task-20261202-035709-36d88d58'
sources = {}
for p in tdir.glob('*.source.json'):
    s = json.loads(p.read_text(encoding='utf-8'))
    sources[s['id']] = s
frame_id = next(i for i in sources if ':frame:' in i)
weight_id = next((i for i in ids if i in sources and sources[i]['kind'] == 'weight'), None)
if weight_id is None:
    weight_id = next((i for i in sources if sources[i]['kind'] == 'weight'), None)
log = lambda *a: print(*a, flush=True)

def timed(label, fn):
    t = time.perf_counter()
    out = fn()
    log(f'{label:<28} {(time.perf_counter()-t)*1000:8.1f} ms')
    return out

for name in (frame_id, weight_id):
    log('====', name, '====')
    s = sources[name]
    if s['kind'] == 'weight':
        files = gray_eval._Files(project, ROOT / 'out/slices')
        s = timed('materialize（配方→灰度）', lambda: gray_eval.materialize(project, s, files))
        log('   分区数=', len(s['parts']), ' 总格数=', sum(__import__('math').prod(p['grid']) for p in s['parts']))
    timed('validate_source', lambda: geom.validate_source(s, require_gray=False))
    sig = timed('content_identity', lambda: geom.content_identity(s))
    timed('matching_entry', lambda: cache.matching_entry(project, s))
    def full():
        return cache.write_source(project, s, lambda *a: None)
    r = timed('write_source 整体', full)
    log('   结果 reused=', r['reused'], ' on=', r['on'])
    r2 = timed('write_source 二次(应复用)', full)
    log('   二次 reused=', r2['reused'])
