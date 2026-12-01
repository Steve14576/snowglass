# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""一次性探针：复现 CNN 二级的 400 拒绝，打印响应体里的真实原因。"""
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8128'
tdir = ROOT / 'projects/zz-cnn.snowglass/cache/production/task-20261202-035709-36d88d58'

def call(path, body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token: headers['X-Snowglass-Token'] = token
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

cap = call('/api/slice1/capabilities')[1]
token = cap['token']
topo_sha = json.loads((ROOT / 'projects/zz-cnn.snowglass/topology.json').read_text(encoding='utf-8'))
import hashlib
topo_sha256 = hashlib.sha256((ROOT / 'projects/zz-cnn.snowglass/topology.json').read_bytes()).hexdigest()
log = lambda *a: print(*a, flush=True)

sources = {}
for p in sorted(tdir.glob('*.source.json')):
    s = json.loads(p.read_text(encoding='utf-8'))
    sources[s['id']] = s
log('已存源：', len(sources))

# 1) 检查拓扑一致性
bad_topo = [i for i, s in sources.items() if s.get('topology_sha256') != topo_sha256]
log('拓扑不一致的源数：', len(bad_topo), bad_topo[:3])

# 2) 先试单请求冻结（带全部源），抓拒绝原因；再退回 base。
ids = list(sources)
base = {'action': 'slice2', 'format': None, 'topology_sha256': topo_sha256,
        'source_ids': ids, 'document': {}, 'scope': 'selected',
        'project_dir': str(ROOT / 'projects/zz-cnn.snowglass')}
status, body = call('/api/production/prepare', {**base, 'sources': list(sources.values())}, token)
log('prepare(带全部源)：', status, '' if status == 201 else body.get('error'))
if status != 201:
    status, job = call('/api/production/prepare', base, token)
    log('prepare(base)：', status, '' if status == 201 else body.get('error'))
    if status != 201:
        sys.exit('base 也被拒，无法继续')
jid = job['id']
reasons = {}
for i, sid in enumerate(ids):
    code, body = call(f'/api/production/jobs/{jid}/source', sources[sid], token)
    if code != 200:
        msg = body.get('error', '?')
        reasons.setdefault(msg, []).append(sid)
        if len(reasons) <= 3 and len(reasons[msg]) == 1:
            log(f'  400[{sid}]：', msg)
        if len(sum(reasons.values(), [])) >= 40: break
for msg, lst in reasons.items():
    log(f'原因「{msg}」：{len(lst)} 个，如 {lst[:3]}')
call(f'/api/production/jobs/{jid}/cancel', {}, token)
