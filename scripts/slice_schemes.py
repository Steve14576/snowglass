"""平行切片方案：冻结输入、固定缓存引用，成功后原子更新逻辑方案头。"""
from __future__ import annotations
import copy
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import secondary_cache as cache

SCHEMA = 'snowglass.slice-schemes.v1'


def state(project):
    value = (project.doc.get('document') or {}).get('slice', {}).get('schemes')
    if value is None:
        return {'schema': SCHEMA, 'current': {}, 'alternatives': []}
    if not isinstance(value, dict) or value.get('schema') != SCHEMA:
        raise ValueError('切片方案格式不兼容')
    return copy.deepcopy(value)


def pin_manifest(project, manifest, store):
    """只复制已完成统计；地址按内容固定，不覆盖历史张量文件。"""
    result = copy.deepcopy(manifest)
    if not isinstance(result, dict) or not isinstance(result.get('blocks'), list) or not isinstance(result.get('tensors'), list):
        raise ValueError('一级方案清单无效')
    root = (project.dir / 'tensors').resolve()
    root.mkdir(exist_ok=True)
    seen = {}

    def pin(index):
        url = index.get('url', '')
        if url.startswith('/api/slice1/files/'):
            path = (Path(store) / url[len('/api/slice1/files/'):]).resolve()
            if not path.is_relative_to((Path(store) / 'artifacts').resolve()) or path.name != 'result.json' or not (path.parent / 'complete.json').is_file():
                raise ValueError('一级任务资源无效')
        else:
            name = url[len('/p/tensors/'):] if url.startswith('/p/tensors/') else index.get('data_file', '')
            if not name or Path(name).name != name or '/' in name or '\\' in name:
                raise ValueError('一级工程资源位置无效')
            path = (root / name).resolve()
            if not path.is_relative_to(root):
                raise ValueError('一级工程资源越界')
        if str(path) not in seen:
            raw = path.read_bytes()
            payload = json.loads(raw)
            if payload.get('key') != index.get('key') or not payload.get('parts'):
                raise ValueError('一级统计身份不匹配')
            digest = hashlib.sha256(raw).hexdigest()
            target = root / ('scheme-' + digest + '.json')
            if target.exists():
                if cache.sha(target) != digest:
                    raise ValueError('已冻结统计损坏，不覆盖')
            else:
                with target.open('xb') as output:
                    output.write(raw)
            seen[str(path)] = (target.name, digest)
        name, digest = seen[str(path)]
        index.update(data_file=name, url='/p/tensors/' + name, pinned_sha256=digest)

    for index in result['tensors']:
        pin(index)
    for _, variants in result.get('providerSnapshot', []):
        for _, providers in variants:
            for index in providers.values():
                pin(index)
    return result


def freeze(project, target, store, level):
    if target is None:
        return None
    t = copy.deepcopy(target)
    if not isinstance(t, dict) or t.get('level') != level or t.get('mode') not in ('replace', 'new'):
        raise ValueError('切片方案目标无效')
    if not re.fullmatch(r'scheme-[a-f0-9]{32}', str(t.get('id', ''))):
        raise ValueError('方案编号无效')
    name = t.get('name', '')
    if not isinstance(name, str) or len(name.strip()) > 80 or (t['mode'] == 'new' and not name.strip()):
        raise ValueError('方案名称须为1–80个字符')
    t['name'] = name.strip() if t['mode'] == 'new' else '当前工作稿'
    existing = state(project)
    if t['mode'] == 'new' and any(r['level'] == level and r['name'].casefold() == t['name'].casefold() for r in existing['alternatives']):
        raise ValueError('该级已有同名方案')
    model = t.get('model')
    if not isinstance(model, dict) or not isinstance(model.get('nodes'), list) or model.get('topology_sha256') != cache.sha(project.dir / 'topology.json'):
        raise ValueError('冻结方案拓扑不匹配')
    if t.get('scope') not in ('work', 'selected') or not isinstance(t.get('scope_ids'), list):
        raise ValueError('方案范围无效')
    t['primary'] = pin_manifest(project, t['primary'], store)
    refs = existing['current'].get('2', {}).get('secondary')
    if refs is None:
        refs = [reference(e) for e in cache.listing(project.dir)['sources']]
    encoding = ((model.get('nodes') or []) and next((n.get('values', {}).get('secondaryEncoding', 'radial') for n in model['nodes'] if n.get('id') == 'global'), 'radial')) or 'radial'
    refs = [ref for ref in refs if ref.get('encoding', 'radial') == encoding]
    geometries = t.pop('geometries', {})
    t['secondary'] = []
    for ref in refs:
        entry = cache.explicit_entry(project.dir, ref['id'], ref['source_signature'], model['topology_sha256'], ref.get('encoding', 'radial'), ref.get('representation'))
        item = reference(entry)
        item.update({k: copy.deepcopy(v) for k, v in ref.items() if k in ('geometry', 'matrix')})
        if ref['id'] in geometries:
            item.update(geometries[ref['id']])
        t['secondary'].append(item)
    t['created_at'] = datetime.now().isoformat()
    # 首次命名之前固定旧工作稿，防止新任务的发布索引被误作旧工作稿。
    if not existing['current']:
        for current_level in (1, 2):
            baseline = {k: copy.deepcopy(v) for k, v in t.items() if k not in ('mode',)}
            baseline.update(id='current', name='当前工作稿', level=current_level, status='legacy')
            existing['current'][str(current_level)] = baseline
        document = project.doc.get('document') or copy.deepcopy(t['model'])
        document.setdefault('slice', {})['schemes'] = existing
        project.save(document)
    return t


def reference(entry, source=None):
    h = entry['header']
    source = source or {'geometry': h['geometry_at_slice'], 'matrix': h.get('matrix_at_slice')}
    result = {**{k: entry[k] for k in ('id', 'owner', 'kind', 'source_signature', 'bytes', 'encoding')},
              'topology_sha256': h['topology_sha256'], 'geometry': copy.deepcopy(source['geometry']),
              'matrix': source.get('matrix'), 'ijk': h.get('ijk', [1, 1, 1])}
    if h.get('representation'):
        result['representation'] = h['representation']
    if result['encoding'] == 'solid':
        result['solid_shape'] = source.get('solid_shape', h.get('solid_shape_at_slice', 'box'))
        result['solid_segments'] = source.get('solid_segments', h.get('solid_segments_at_slice', 16))
    return result


def merge_primary(base, fresh, target):
    """只替换本次成功块；失败的范围不冒充完成，未切范围保留。"""
    result = copy.deepcopy(base)
    affected = set(target['scope_ids']) if target['scope'] == 'selected' else {b['id'] for b in base['blocks']}
    removed = {t['file'] + ':' + t['gguf'] for b in base['blocks'] if b['id'] in affected for t in b['tensors']}
    result['blocks'] = [b for b in base['blocks'] if b['id'] not in affected] + fresh['blocks']
    result['tensors'] = [t for t in base['tensors'] if t['key'] not in removed] + fresh['tensors']
    result['providerSnapshot'] = [v for v in base.get('providerSnapshot', []) if v[0] not in removed]
    # 新清单交给 Data.register；旧范围精确的各通道绑定单独保留。
    result['source_run'] = fresh.get('source_run')
    result['source_runs'] = list(dict.fromkeys([*(base.get('source_runs') or [base.get('source_run')]), fresh.get('source_run')]))
    result['topology_sha256'] = fresh.get('topology_sha256', base.get('topology_sha256'))
    return result


def idle_glyph_owners(target):
    """无输出文字也须推进冻结签名；真正提交但失败的文字不在此列。"""
    labels = {n.get('id') for n in target.get('model', {}).get('nodes', []) if n.get('type') == 'label'}
    result = set()
    for owner in labels:
        raw = target.get('l2Signatures', {}).get(owner)
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(value, list) or len(value) < 10 or value[1] != owner or value[3] != 'glyph-v1':
            continue
        depth, gray = value[8], value[9]
        if value[4] is False or (isinstance(depth, (int, float)) and depth <= 0) or (isinstance(gray, (int, float)) and gray <= 0):
            result.add(owner)
    return result


def publish(project, target, job_id, outcome, primary=None, secondary=None):
    if target is None or outcome not in ('complete', 'partial'):
        return None
    schemes = state(project)
    for row in [*schemes['current'].values(), *schemes['alternatives']]:
        if row.get('job') == job_id:
            return row
    record = {k: copy.deepcopy(v) for k, v in target.items() if k not in ('mode', 'geometries')}
    record.update(job=job_id, status=outcome)
    if primary is not None:
        record['primary'] = merge_primary(target['primary'], primary, target)
    if secondary is not None:
        selected = set(target['scope_ids'])
        record['secondary'] = [r for r in target['secondary'] if target['scope'] != 'work' and r['owner'] not in selected] + secondary
        previous = schemes['current'].get('2', {}).get('l2Signatures', {})
        # 文字也是独立二级内容源；只记录本次成功版本的冻结签名，不取任务期间的新参数。
        completed = {r['owner'] for r in secondary if r['kind'] in ('weight', 'glyph')}
        # 隐藏／零厚度／零灰度文字没有新版本可写，但重切已确认其冻结状态；否则旧启用签名会让星号永远无法消退。
        completed |= idle_glyph_owners(target)
        record['l2Signatures'] = {**previous, **{k:v for k,v in target.get('l2Signatures', {}).items() if k in completed}}
    if target['mode'] == 'new':
        if any(r['level'] == record['level'] and r['name'].casefold() == record['name'].casefold() for r in schemes['alternatives']):
            raise ValueError('同名方案已存在，完成缓存保留')
        schemes['alternatives'].append(record)
    else:
        schemes['current'][str(record['level'])] = record
    document = project.doc.get('document') or copy.deepcopy(target['model'])
    project.doc['document'] = document
    document.setdefault('slice', {})['schemes'] = schemes
    if target['mode'] == 'replace' and record['level'] == 2:
        document['slice']['l2Signatures'] = record['l2Signatures']
    project.save()
    return record


def finish_primary(project, folder, store):
    capture = folder / 'scheme.json'
    if not capture.is_file():
        return None
    context = cache.read(capture)
    if Path(context['project_dir']).resolve() != project.dir:
        raise ValueError('一级任务属于另一个工程')
    status = cache.read(folder / 'status.json')
    if status['state'] not in ('complete', 'partial'):
        return None
    target = context['target']
    existing = state(project)
    for record in [*existing['current'].values(), *existing['alternatives']]:
        if record.get('job') == folder.name:
            if target['mode'] == 'replace' and not (project.dir / 'manifest.json').is_file():
                cache.atomic(project.dir / 'manifest.json', record['primary'])
            return record
    manifest = cache.read(folder / 'manifest.json')
    if not manifest.get('blocks'):
        return None
    keys = {t['file'] + ':' + t['gguf'] for b in manifest['blocks'] for t in b['tensors']}
    manifest['tensors'] = [t for t in manifest['tensors'] if t['key'] in keys]
    pinned = pin_manifest(project, manifest, store)
    record = publish(project, target, folder.name, status['state'], primary=pinned)
    if target['mode'] == 'replace':
        cache.atomic(project.dir / 'manifest.json', record['primary'])
    return record
