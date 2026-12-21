"""一级统计发布辅助：从已完成产物中取结果，不负责模型导入或拓扑重建。"""
import json
from pathlib import Path

STORE = Path(__file__).resolve().parents[1] / 'out/slices'
DEFAULT_GRID = [16, 16, 32]


def load_artifact(store, entry):
    signature = entry.get('slice_signature')
    if not signature:
        return {}
    want = entry.get('data_sha256')
    for marker in (Path(store) / 'artifacts' / signature).glob('*/complete.json'):
        try:
            index = json.loads(marker.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if want and index.get('data_sha256') != want:
            continue
        path = marker.parent / 'result.json'
        if not path.exists():
            continue
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
    return {}


def normalize_tensor(entry):
    tensor = {k: v for k, v in entry.items() if k != 'url'}
    key = str(tensor.get('key') or '')
    file_part, _, name_part = key.partition(':')
    if not tensor.get('file'):
        tensor['file'] = file_part
    if not tensor.get('name'):
        tensor['name'] = name_part or key
    if not tensor.get('grid'):
        tensor['grid'] = DEFAULT_GRID
    tensor['data_file'] = f"{tensor['file']}__{tensor['name']}.json"
    return tensor
