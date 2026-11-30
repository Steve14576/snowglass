"""一次性离线验证：任务发布形态（/api/slice1/files/...）的统计定位能被 gray_eval 读取。用完删除。

# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=1.26", "psutil>=5.9"]
# ///
"""
import json, sys
from pathlib import Path
sys.path.insert(0, 'scripts')
import gray_eval

STORE = Path('out/slices').resolve()

marker = next(Path(STORE, 'artifacts').glob('*/complete.json'))
rel = marker.parent.joinpath('result.json').relative_to(STORE).as_posix()
t = json.loads(marker.parent.joinpath('result.json').read_text(encoding='utf-8'))
sha = t.get('data_sha256') or '0' * 64
recipe = {'params': {'channel': 'full', 'windowMode': 'range', 'black': 0, 'white': 1,
                     'curve': {'nodes': [{'x': 0, 'y': 0}, {'x': 1, 'y': 1}]}, 'filter': False, 'cutoff': 0},
          'tensors': [{'key': t['key'],
                       'full': {'url': '/api/slice1/files/' + rel, 'data_sha256': sha},
                       'chosen': {'url': '/api/slice1/files/' + rel, 'data_sha256': sha}}]}
pieces = gray_eval.evaluate('projects/qwen35_9b.snowglass', recipe, gray_eval._Files('projects/qwen35_9b.snowglass', STORE))
print('key', t['key'], 'pieces', len(pieces), 'cells', sum(len(p['gray']) for p in pieces),
      'positive', sum(int(p['gray'].sum()) for p in pieces))
