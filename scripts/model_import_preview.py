"""从已检查的目录派生只读导入预览；不改拓扑、统计或创建指纹。"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import build_topology_gguf as topology
from model_discovery import file_detail


def local_candidates(root, choices):
    """候选扫描只给文件组成，不提前宣称架构或真实权重可读。"""
    for choice in choices:
        names = list(choice['files'])
        selected = root / choice['id']
        config = selected.parent / 'config.json'
        if choice['format'] == 'safetensors' and config.is_file():
            names.append(config.relative_to(root).as_posix())
        files = []
        for name in dict.fromkeys(names):
            try:
                path = Path(root / name).resolve()
                present = path.is_relative_to(root.resolve()) and path.is_file()
                info = {'size': path.stat().st_size} if present else None
            except OSError:
                info = None
            detail = file_detail(name, info)
            files.append(detail)
        choice['file_details'] = files
        choice['bytes'] = sum(f['size'] or 0 for f in files)
        choice['size_complete'] = all(f['size'] is not None for f in files)
    return choices


def expected_layers(component, tower, tower_count):
    meta = component.meta
    config = meta.get('vision_config' if component.preview_role == 'vision' else 'text_config')
    config = config if isinstance(config, dict) else meta
    keys = {'encoder': ('encoder_layers', 'num_layers'), 'decoder': ('decoder_layers', 'num_decoder_layers')}.get(tower, ())
    for key in keys:
        value = config.get(key)
        if type(value) is int and value >= 0:
            return {'count': value, 'field': key}
    if tower_count == 1:
        for key in ('num_hidden_layers', 'block_count'):
            value = config.get(key)
            if type(value) is int and value >= 0:
                return {'count': value, 'field': key}
    return None


def attach(report, topo, components, resolved):
    refs = defaultdict(list)
    for block in topo['blocks']:
        for ref in block['tensors']:
            key = (ref['file'], ref['gguf'])
            if block['id'] not in {b['id'] for b in refs[key]}:
                refs[key].append(block)
    tensor_ids = {(t['source_role'], t['name']): i for i, t in enumerate(report['tensors'])}
    towers = []
    for role, component in zip(('text', 'vision'), components):
        component.preview_role = role
        groups = defaultdict(list)
        for key, original in component.originals.items():
            tower, layer, _ = topology.split_name(key)
            if role == 'vision':
                tower = 'vision'
            elif layer is None:
                tower = 'shared'
            index = tensor_ids[(component.source, original)]
            item = report['tensors'][index]
            item.update(tower=tower, layer=layer, blocks=[b['id'] for b in refs[(component.source, original)]])
            base = component.base
            offsets = getattr(base, 'offsets', {})
            path = offsets[original][0] if original in offsets else base.path if base.kind == 'gguf' else None
            item['file_path'] = str(path) if path is not None else None
            groups[tower].append(index)
        counted = sum(any(report['tensors'][i]['layer'] is not None for i in ids) for ids in groups.values())
        for tower, ids in groups.items():
            by_layer = defaultdict(list)
            for index in ids:
                by_layer[report['tensors'][index]['layer']].append(index)
            layers = []
            for layer in sorted(by_layer, key=lambda n: (n is None, n if n is not None else 0)):
                blocks = {}
                for index in by_layer[layer]:
                    item = report['tensors'][index]
                    linked = refs[(item['source_role'], item['name'])]
                    for block in linked or [{'id': None, 'label': '未排布张量', 'slot': None}]:
                        entry = blocks.setdefault(block['id'], {'id': block['id'], 'label': block.get('label') or block['id'],
                                                              'slot': block.get('slot'), 'tensor_indexes': []})
                        entry['tensor_indexes'].append(index)
                layers.append({'index': layer, 'tensor_count': len(by_layer[layer]), 'blocks': list(blocks.values())})
            indices = sorted(n for n in by_layer if n is not None)
            declared = expected_layers(component, tower, counted) if tower != 'shared' else None
            towers.append({'id': role + ':' + tower, 'component': role, 'tower': tower,
                           'architecture': component.arch, 'detected_layers': len(indices), 'layer_indices': indices,
                           'expected_layers': declared, 'tensors': len(ids), 'layers': layers})
            if declared and declared['count'] != len(indices):
                report['warnings'].append(f'{role}/{tower}：配置 {declared["field"]} 声明 {declared["count"]} 层，实际名字识别 {len(indices)} 层；不补造权重')
    report['structure'] = {'semantics': '由张量名字与已登记规则识别的展示层级，不是计算执行图', 'towers': towers}
    package_files = []
    for source, spec in resolved.items():
        entries = [(p, 'weight') for p in spec['files']]
        entries += [(spec[k], k) for k in ('config', 'index') if spec[k] is not None]
        for path, role in entries:
            package_files.append({'source_role': source, 'role': role, 'path': str(path),
                                  'name': path.relative_to(spec['root']).as_posix(), 'size': path.stat().st_size, 'present': True})
    report['package_files'] = package_files
    unreadable = sum(not t['readable'] for t in report['tensors'])
    degraded = any(c['rule'] == 'generic' or c['unclassified'] or c['unarranged'] for c in report['components'])
    mismatch = any(t['expected_layers'] and t['expected_layers']['count'] != t['detected_layers'] for t in towers)
    report['assessment'] = {
        'integrity': {'status': 'checked', 'note': '已检查所选文件、索引与字节布局；不保证任意架构的全部必要参数齐全'},
        'architecture': {'status': 'degraded' if degraded or mismatch else 'matched',
                         'note': '规则匹配或明确降级；层数按实际识别计数，配置声明另外列出'},
        'readability': {'status': 'partial' if unreadable else 'available', 'unreadable': unreadable,
                        'note': '只验证 dtype／解码能力；未读取并验证真实权重数值，不承诺推理可运行'}}
