"""导入检查与事务创建。检查不写工程，创建只接受未变化的检查 session。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import build_topology_gguf as topology
import model_package as package
import model_catalog as catalogs
import projects as projects
import model_import_preview as preview


def digest(value):
    return package.fingerprint(value)


def source_spec(value, role):
    if isinstance(value, str):
        value = {'path': value}
    if not isinstance(value, dict) or set(value) - {'path', 'selection'} or not isinstance(value.get('path'), str):
        raise ValueError(f'{role} 需要单一模型路径和可选文件集 selection')
    return package.resolve(value['path'], value.get('selection'))


def inspect(request):
    if not isinstance(request, dict) or set(request) - {'source', 'vision', 'origin'}:
        raise ValueError('导入接受一个主模型包和可选视觉附件，不接受多个独立模型')
    resolved = {}
    report = {'schema': 'snowglass.import-report.v1', 'status': 'blocked', 'errors': [],
              'warnings': [], 'components': [], 'tensors': [], 'checks': [],
              'origin': copy.deepcopy(request.get('origin')), 'values_verified': False,
              'assessment': {key: {'status': 'pending', 'note': '尚未完成检查'}
                             for key in ('integrity', 'architecture', 'readability')}}
    for role, value in [('text', request.get('source')), ('vision', request.get('vision'))]:
        if role == 'vision' and not value:
            continue
        try:
            result = source_spec(value, role)
            if 'candidates' in result:
                return {'report': {**report, 'status': 'choose', 'choose_role': role,
                                   'candidates': preview.local_candidates(result['root'], result['candidates']), 'root': str(result['root'])}}
            resolved[role] = result
        except (OSError, ValueError, TypeError) as exc:
            report['errors'].append(f'{role}：{exc}')
    if report['errors']:
        return {'report': report}
    tracked = []
    for role, result in resolved.items():
        tracked.extend(result['files'])
        tracked.extend(p for p in (result['index'], result['config']) if p is not None)
    try:
        before = package.identities(tracked)
        sources = {role: catalogs.catalog(result, role) for role, result in resolved.items()}
        main = sources['text']
        if main.arch == 'clip' or (main.kind == 'gguf' and 'mmproj' in main.path.name.lower()):
            raise ValueError('视觉附件不能作为主模型；请选择主权重并填视觉附件')
        text, vision = catalogs.views(main, sources.get('vision'))
        args = SimpleNamespace(gguf=main.path, mmproj=sources['vision'].path if 'vision' in sources else None,
                               profile='qwen35' if text.arch == 'qwen35' else 'generic')
        topo, notes = topology.build_catalogs(args, text, vision)
        # 解释视图的名字仅用于匹配，输出绑定回原始张量名，不改变权重数值。
        for block in topo['blocks']:
            component = vision if block['id'].startswith('V') and vision else text
            for ref in block['tensors']:
                ref['gguf'] = component.originals[ref['gguf']]
        report['warnings'].extend(notes)
        if text.arch not in topology.ARCH_SPECS:
            report['warnings'].append(f'架构 {main.arch or "未声明"} 未登记，按名字降级；不代表真实计算图')
        if main.kind == 'safetensors' and not resolved['text']['config']:
            report['warnings'].append('缺少 config.json；保留张量，不猜测架构')
        if main.meta.get('vision_config') and vision is None:
            report['warnings'].append('配置声明了视觉塔，但当前包中未识别到视觉权重；本次只有主塔')
        components = [text] + ([vision] if vision else [])
        for idx, component in enumerate(components):
            ids = {r['gguf'] for b in topo['blocks'] if (b['id'].startswith('V')) == (idx == 1)
                   for r in b['tensors']}
            rule = text.arch if idx == 0 and text.arch in topology.ARCH_SPECS else (
                text.arch + ':vision' if idx == 1 and text.arch in topology.VISION_SPECS else 'generic')
            described = catalogs.describe(component.base, ids, component.originals, rule)
            raw_names = {r['gguf'] for b in topo['blocks'] if (b['id'].startswith('V')) == (idx == 1)
                         and (b.get('role') == 'unclassified' or b['id'].startswith(('top.', 'Vtop.')))
                         for r in b['tensors']}
            described.update(role='vision' if idx else 'text', architecture=component.arch,
                             unclassified=sorted(raw_names), rule_matched_tensors=len(ids - raw_names) if rule != 'generic' else 0)
            cfg = component.base.meta.get('vision_config' if idx else 'text_config') or component.base.meta
            expected_layers = cfg.get('num_hidden_layers') if isinstance(cfg, dict) else None
            detected_layers = len(topology.layer_index(component).get('vision' if idx else 'text', {}))
            if type(expected_layers) is int and detected_layers and expected_layers != detected_layers:
                report['warnings'].append(f'{described["role"]} 配置声明 {expected_layers} 层，但名字规则识别 {detected_layers} 层；不补造权重')
            if raw_names:
                report['warnings'].append(f'{described["role"]} 有 {len(raw_names)} 个张量按原名降级显示，不宣称架构规则精确解释')
            report['components'].append(described)
            if described['unreadable']:
                report['warnings'].append(f'{described["role"]} 有 {len(described["unreadable"])} 个张量仅能显示元信息，相关块不能切片')
            if described['unarranged']:
                report['warnings'].append(f'{described["role"]} 有 {len(described["unarranged"])} 个张量尚未排布，完整名单保存在报告')
            for key, original in component.originals.items():
                item = component.items[key]
                report['tensors'].append({'name': original, 'role': described['role'], 'source_role': component.source,
                                          'shape': item['shape'], 'dtype': item['qtype'],
                                          'arranged': original in ids, 'readable': original not in described['unreadable']})
        unreadable = {(t['source_role'], t['name']) for t in report['tensors'] if not t['readable']}
        report['blocked_blocks'] = [b['id'] for b in topo['blocks'] if any((r['file'], r['gguf']) in unreadable for r in b['tensors'])]
        report['blocks'] = len(topo['blocks'])
        if not topo['blocks']:
            raise ValueError('没有可显示的权重块，不创建空壳工程')
        # 当前树按 0..n_layers 建节点，稀疏层编号需以最大编号建容器，不重编号权重。
        for field, layerkey in [('n_layers', 'layer'), ('vision_layers', 'vlayer')]:
            indexes = [b[layerkey] for b in topo['blocks'] if type(b.get(layerkey)) is int]
            if indexes:
                topo['model'][field] = max(indexes) + 1
        preview.attach(report, topo, components, resolved)
        after = package.identities(tracked)
        if after != before:
            raise ValueError('检查期间文件发生变化，请重新检查')
        report['files'] = after
        report['fingerprint'] = digest({'files': after, 'selection': {k: v['selection'] for k, v in resolved.items()}})
        report['warnings'] = list(dict.fromkeys(report['warnings']))
        report['status'] = 'warning' if report['warnings'] else 'ready'
        report['checks'] = ['文件集/索引与数据字节区间已检查', '块归属和元素总量已检查',
                            '读取能力已检查；真实权重数值未读取', '架构表命中仅代表规则匹配，不代表完整计算图']
        formats = {k: s.kind for k, s in sources.items()}
        config_used = main.kind == 'safetensors' and bool(resolved['text']['config'])
        topo['config'] = {'source': formats, 'config_used': config_used}
        topo['policy'].update(source=formats, config_used=config_used)
        topo['coverage'].update(status='catalog_checked', source=formats)
        topo['sources'] = {k: {'path': str(s.path), 'format': s.kind,
                              'selection': resolved[k]['selection']} for k, s in sources.items()}
        report['topology_semantics'] = '张量名和架构规则推导的展示结构；不是执行图'
        return {'report': report, 'topology': topo, 'resolved': resolved}
    except (OSError, ValueError, KeyError, TypeError, ImportError, OverflowError) as exc:
        report['status'] = 'blocked'
        report['assessment'] = {key: {'status': 'pending', 'note': '检查被阻断，不能认为已验证；见具体错误'}
                                for key in ('integrity', 'architecture', 'readability')}
        report['errors'].append(str(exc))
        return {'report': report}


class Imports:
    def __init__(self):
        self.sessions = {}
        self.lock = threading.Lock()

    def inspect(self, request):
        result = inspect(request)
        if result['report']['status'] in ('ready', 'warning'):
            ident = uuid.uuid4().hex
            with self.lock:
                self.sessions = {k: v for k, v in self.sessions.items() if time.monotonic() - v['time'] < 3600}
                if len(self.sessions) >= 16:
                    self.sessions.pop(next(iter(self.sessions)))
                self.sessions[ident] = {'request': copy.deepcopy(request), 'result': result, 'time': time.monotonic()}
            return {'session': ident, 'report': result['report']}
        return {'session': None, 'report': result['report']}

    def create(self, ident, name):
        with self.lock:
            saved = self.sessions.get(ident)
            if not saved or time.monotonic() - saved['time'] >= 3600:
                raise ValueError('检查会话不存在或过期，请重新检查')
            result = inspect(saved['request'])
            if result['report']['status'] not in ('ready', 'warning') or result['report']['fingerprint'] != saved['result']['report']['fingerprint']:
                raise ValueError('源文件或配置已经变化，请重新检查后再创建')
            project = create_project(name, result)
            self.sessions.pop(ident, None)
            return project


def create_project(name, result):
    if not isinstance(name, str) or not name.strip():
        raise ValueError('工程名不能为空')
    clean = projects.safe_name(name)
    directory = projects.PROJECTS / (clean + projects.SUFFIX)
    projects.PROJECTS.mkdir(parents=True, exist_ok=True)
    if directory.exists():
        raise FileExistsError('同名工程已存在，不覆盖：' + directory.name)
    staging = projects.PROJECTS / ('.import-' + uuid.uuid4().hex)
    staging.mkdir(exist_ok=False)
    try:
        sources = {}
        for role, resolved in result['resolved'].items():
            # safetensors 保留原目录和显式选择，让未改动的 slice1 继续按目录读取。
            path = resolved['root'] if resolved['format'] == 'safetensors' else resolved['files'][0]
            source = projects.source_identity(path, directory)
            source.update(format=resolved['format'], selection=resolved['selection'])
            sources[role] = source
        stamp = projects.now()
        topo = result['topology']
        raw = json.dumps(topo, ensure_ascii=False, indent=1)
        sha = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        manifest = {'schema': 'snowglass.editor-cache.v1', 'status': 'empty', 'blocks': [], 'tensors': [],
                    'source_run': None, 'topology_sha256': sha, 'sources': sources, 'note': '已检查导入，尚未切片'}
        provenance = {'project': clean, 'source_run': None, 'topology_sha256': sha,
                      'manifest_sha256': digest(manifest), 'sources': sources, 'generated_by': 'model_import.v1',
                      'created_at': stamp, 'notes': result['report']['warnings'], 'import_report': 'import-report.json'}
        doc = {'kind': projects.KIND, 'name': clean, 'created_at': stamp, 'modified_at': stamp,
               'models': [{'id': 'm1', 'name': topo['model']['name'], 'sources': sources, 'tray': 'tray-1'}],
               'trays': [projects._tray(1, ['m1'])], 'search_roots': ['data/gguf', 'data/models'],
               'display_unit': 'mm', 'document': projects.empty_document(clean),
               'import': {'schema': 'snowglass.import.v1', 'report': 'import-report.json',
                          'formats': {k: v['format'] for k, v in result['resolved'].items()},
                          'fingerprint': result['report']['fingerprint'], 'origin': result['report']['origin']}}
        # topology_sha256 对原始字节计算；固定 LF，避免 Windows 的 CRLF 转换使内存哈希与磁盘哈希分叉。
        (staging / 'topology.json').write_text(raw, encoding='utf-8', newline='\n')
        for filename, value in [('project.json', doc), ('manifest.json', manifest), ('provenance.json', provenance),
                                ('import-report.json', result['report'])]:
            (staging / filename).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=1), encoding='utf-8')
        (staging / 'tensors').mkdir()
        if package.identities([f['path'] for f in result['report']['files']]) != result['report']['files']:
            raise ValueError('写入暂存期间模型源发生变化，请重新检查')
        # rename 在 Windows/Linux 上都不覆盖非空已存在工程；提前检查亦保证正常同名拒绝。
        if directory.exists():
            raise FileExistsError('同名工程已存在，不覆盖')
        staging.rename(directory)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    project = projects.Project(directory)
    project.load()
    return project


def selection_environment(project):
    selection = {}
    for model in project.doc.get('models') or []:
        for role, source in (model.get('sources') or {}).items():
            found = projects.locate(source, project.dir, project.doc.get('search_roots') or [])
            if found and found.is_dir() and source.get('selection'):
                selection[role + ':' + str(found)] = source['selection']
    return json.dumps(selection, ensure_ascii=False)


def read_arch(path):
    resolved = package.resolve(path)
    if 'candidates' in resolved:
        raise ValueError('请选择一个文件集')
    return catalogs.catalog(resolved, 'text').arch


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='只读模型导入检查，不自动建工程/切片')
    parser.add_argument('source')
    parser.add_argument('--vision')
    parser.add_argument('--selection')
    args = parser.parse_args()
    result = inspect({'source': {'path': args.source, 'selection': args.selection}, 'vision': args.vision})
    print(json.dumps(result['report'], ensure_ascii=False, indent=2))
    raise SystemExit(1 if result['report']['status'] == 'blocked' else 0)
