# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0", "threadpoolctl>=3,<4", "psutil>=6,<8"]
# ///
"""本机编辑器服务：静态页面＋一级切片任务；只绑定 IPv4/IPv6 回环。"""
import argparse
import functools
import hashlib
import ipaddress
import json
import os
import secrets
import socket
import re
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'prototype/editor_ux/20261122-055413-124110'

# 切片与前端的拓扑必须是同一份：结果的 topology_sha 要和页面加载的 topology.json 对得上，
# 否则算完交回前端会被判“与当前拓扑不匹配”。必须在 import 之前设定——
# survey_data 在模块加载时就读取这个环境变量，之后再改模块属性不生效。
_served_topo = BUNDLE / 'data/topology.json'
if _served_topo.exists():
    os.environ.setdefault('SNOWGLASS_TOPO', str(_served_topo))

import slice1  # noqa: E402  （必须排在环境变量之后）
import projects as pj  # noqa: E402
import secondary_cache as l2cache  # noqa: E402
import production_geometry as production_geom  # noqa: E402
import gray_eval  # noqa: E402
import slice_schemes as schemes  # noqa: E402
from production_jobs import ProductionJobs  # noqa: E402
import model_import as imports  # noqa: E402
from model_hub import Hub  # noqa: E402


class ProjectState:
    """当前打开的工程。一个服务进程同时只开一个；多实例是以后的事。"""

    def __init__(self):
        self.project = None
        self.lock = threading.Lock()
        self.production = ProductionJobs(self.record_production)
        self.imports = imports.Imports()

    def record_production(self, job):
        # 只追加任务/导出记录，不覆盖编辑器参数或切片结果；读取磁盘最新工程避免吞掉并发保存。
        with self.lock:
            path = Path(job['project_dir'])
            if not (path / 'project.json').is_file():
                return
            project = pj.Project(path); project.load()
            if job.get('scheme_target'):
                schemes.publish(project, job['scheme_target'], job['id'], job['state'], secondary=job['result']['versions'])
            key = 'exports' if job['action'] == 'export' else 'secondary_runs'
            rows = project.doc.setdefault(key, [])
            if not any(row.get('id') == job['id'] for row in rows):
                rows.append({'id': job['id'], 'created_at': job['created_at'], 'format': job['format'], 'scope': job['scope'], 'result': job['result']})
                project.save()
            if self.project is not None and self.project.dir == path:
                self.project.doc = project.doc

    def record_primary(self, folder, store):
        capture = folder / 'scheme.json'
        if not capture.is_file():
            return None
        with self.lock:
            context = l2cache.read(capture)
            project = pj.Project(context['project_dir']); project.load()
            result = schemes.finish_primary(project, folder, store)
            if self.project is not None and self.project.dir == project.dir:
                self.project.doc = project.doc
            return result

    def open(self, name_or_path):
        with self.lock:
            project = pj.open_project(name_or_path)
            self.project = project
            self._sync_slicer()
            pj.remember(project)
            return project

    def relink_source(self, request):
        with self.lock:
            if self.project is None:
                raise RuntimeError('没有打开的工程')
            if self.production.active(self.project):
                raise RuntimeError('二级切片／导出仍在进行，完成或取消后再重定位')
            result = pj.relink_source(self.project, request.get('model_id') or '',
                                      request.get('role') or '', request.get('path') or '')
            self._sync_slicer()
            return result

    def create_import(self, request, jobs):
        with self.lock:
            current = str(self.project.dir) if self.project else None
            if 'expected_project' not in request or request['expected_project'] != current:
                raise ValueError('当前工程已切换，请重新确认导入')
            if jobs.active() or self.production.active():
                raise RuntimeError('切片/导出仍在进行，完成或取消后再创建工程')
            project = self.imports.create(request.get('session'), request.get('name'))
            self.project = project
            self._sync_slicer()
            pj.remember(project)
            return project

    def validate_primary(self, request):
        if not self.project:
            return
        report = self.project.dir / 'import-report.json'
        if not report.is_file():
            return  # 旧工程不迁移、不强行采用新报告。
        blocked = set(imports.package.read_json(report).get('blocked_blocks') or [])
        picked = {b.get('id') for b in request.get('blocks', []) if isinstance(b, dict)}
        bad = sorted(blocked & picked)
        if bad:
            raise ValueError('所选块包含当前不能解码的张量：' + ', '.join(bad[:12]) + '；请查看导入报告')

    def adopt(self, project):
        with self.lock:
            self.project = project
            self._sync_slicer()

    def save(self, document=None, extra=None):
        with self.lock:
            if self.project is None:
                raise RuntimeError('没有打开的工程')
            self.project.load()
            if document is not None:
                saved = self.project.doc.get('document') or {}
                if saved.get('slice', {}).get('schemes'):
                    document.setdefault('slice', {})['schemes'] = saved['slice']['schemes']
            return self.project.save(document, extra)

    def save_as(self, name, document=None):
        with self.lock:
            if self.production.active(self.project):
                raise RuntimeError('生产任务进行中；完成或取消后再另存为，避免复制到半成品')
            if self.project is None:
                raise RuntimeError('没有打开的工程')
            self.project.load()
            if document is not None and self.project.doc.get('document', {}).get('slice', {}).get('schemes'):
                document.setdefault('slice', {})['schemes'] = schemes.state(self.project)
            project = pj.save_as(self.project, name, document)
            self.project = project
            self._sync_slicer()
            pj.remember(project)
            return project

    def _sync_slicer(self):
        """切片的拓扑与源文件必须跟当前工程一致，否则父进程算的签名和子进程对不上。"""
        project = self.project
        for key in ('SNOWGLASS_TOPO', 'SNOWGLASS_GGUF', 'SNOWGLASS_MMPROJ', 'SNOWGLASS_SAFETENSORS_SELECTION'):
            os.environ.pop(key, None)
        slice1.d.TOPO, slice1.d.FILES = None, {}
        if project is None:
            return
        os.environ['SNOWGLASS_SAFETENSORS_SELECTION'] = imports.selection_environment(project)
        topo = project.dir / 'topology.json'
        if not topo.is_file():
            # 没有拓扑的工程不能切片。必须清掉指向：否则会沿用上一个工程的拓扑，
            # 拿 A 的拓扑去切 B 的权重（当场就发生过一次）。
            os.environ.pop('SNOWGLASS_TOPO', None)
            slice1.d.TOPO = None
            slice1.d.FILES = {}
            return
        roots = project.doc.get('search_roots') or []
        files = {}
        for model in project.doc.get('models') or []:
            for role, entry in (model.get('sources') or {}).items():
                found = pj.locate(entry, project.dir, roots)
                if found is not None and role in ('text', 'vision'):
                    files[role] = found
        os.environ['SNOWGLASS_TOPO'] = str(topo)
        slice1.d.TOPO = topo
        if 'text' in files:
            os.environ['SNOWGLASS_GGUF'] = str(files['text'])
            slice1.d.FILES = files
        if 'vision' in files:
            os.environ['SNOWGLASS_MMPROJ'] = str(files['vision'])
        elif 'vision' in slice1.d.FILES:
            slice1.d.FILES.pop('vision', None)
            os.environ.pop('SNOWGLASS_MMPROJ', None)


def ingest_job(project, job_id):
    """把一次切片任务并进当前工程：写 tensors、合并 manifest、补 url。

    切片的真实产物在 out/slices/artifacts，工程目录只是发布位置；
    所以这里必须用 load_artifact 把 result.json 实体并进来，index 里的 index 不含 parts。
    """
    import primary_publication as rm

    job = ROOT / 'out' / 'slices' / 'jobs' / job_id
    if not (job / 'manifest.json').is_file():
        raise FileNotFoundError('任务还没有可发布的清单')
    job_manifest = json.loads((job / 'manifest.json').read_text(encoding='utf-8'))
    current_path = project.dir / 'manifest.json'
    current = json.loads(current_path.read_text(encoding='utf-8')) if current_path.is_file() else {}
    current.setdefault('schema', 'snowglass.editor-cache.v1')
    tensors = {t.get('key'): t for t in current.get('tensors') or []}
    blocks = {b.get('id'): b for b in current.get('blocks') or []}
    (project.dir / 'tensors').mkdir(exist_ok=True)
    written = 0
    for entry in job_manifest.get('tensors') or []:
        tensor = rm.normalize_tensor(entry)
        payload = rm.load_artifact(rm.STORE, tensor)
        if not payload:
            continue
        payload.update({k: v for k, v in tensor.items()
                        if k in ('grid', 'sourceConvention', 'extraDiagnostics', 'channel_status')})
        payload['data_file'] = tensor['data_file']
        (project.dir / 'tensors' / tensor['data_file']).write_text(
            json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        tensor['url'] = '/p/tensors/' + tensor['data_file']
        tensors[tensor['key']] = tensor
        written += 1
    for block in job_manifest.get('blocks') or []:
        blocks[block['id']] = block
    current.update({'blocks': list(blocks.values()), 'tensors': list(tensors.values()),
                    'source_run': job_manifest.get('source_run') or current.get('source_run'),
                    'topology_sha256': job_manifest.get('topology_sha256') or current.get('topology_sha256'),
                    'sources': job_manifest.get('sources') or current.get('sources'),
                    'status': 'complete' if job_manifest.get('status') == 'complete' else 'partial'})
    current_path.write_text(json.dumps(current, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    for tray in project.doc.get('trays') or []:
        tray['slice'] = {**(tray.get('slice') or {}), 'level1': 'ready'}
    project.save()
    return {'tensors': written, 'blocks': len(blocks), 'status': current['status']}


class Jobs:
    def __init__(self, store=slice1.STORE):
        self.store = Path(store)
        self.process = None
        self.job = None
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)
        self.record = lambda *args: None

    def active(self):
        if self.process is not None and self.process.poll() is None:
            try:
                if slice1.read_json(self.job / 'status.json')['state'] in ('complete','partial','cancelled','failed'):
                    return None
            except (OSError, ValueError, KeyError):
                pass
            return self.job.name
        return None

    def start(self, request):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                status = slice1.read_json(self.job / 'status.json')
                if status['state'] in ('complete','partial','cancelled','failed'):
                    # 完成标记已发布，但进程可能仍回收读取器；等它正常退出，不并发启动第二个计算进程。
                    try:
                        self.process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        raise RuntimeError('已完成任务仍在回收进程，请稍后再试')
                else:
                    raise RuntimeError('已有切片任务正在运行，请先等待或取消')
            self.job = slice1.create_job(request, self.store)
            if request.get('scheme_target'):
                l2cache.atomic(self.job / 'scheme.json', {'project_dir': request['project_dir'], 'target': request['scheme_target']})
                journal = Path(request['project_dir']) / 'cache/schemes'
                journal.mkdir(parents=True, exist_ok=True)
                l2cache.atomic(journal / (self.job.name + '.json'), {'job': self.job.name})
            env = {**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'}
            with (self.job / 'process.log').open('x', encoding='utf-8') as log:
                self.process = subprocess.Popen([sys.executable, '-u', str(ROOT / 'scripts/slice1.py'), '--job', str(self.job)],
                                                cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
            process, folder = self.process, self.job
            def complete():
                process.wait()
                try:
                    self.record(folder, self.store)
                except Exception as error:
                    print('一级方案发布失败，完成缓存保留：' + str(error), flush=True)
            threading.Thread(target=complete, daemon=True).start()
            return slice1.read_json(self.job / 'status.json')

    def path(self, ident):
        if not ident.startswith('slice-') or any(c not in 'slice-0123456789' for c in ident):
            raise ValueError('任务编号无效')
        job = self.store / 'jobs' / ident
        if not job.is_dir():
            raise FileNotFoundError('任务不存在')
        return job

    @staticmethod
    def tail_error(job):
        """取 process.log 里最后一条非 JSON 输出，当作崩溃原因。"""
        try:
            lines = (job / 'process.log').read_text(encoding='utf-8', errors='replace').strip().splitlines()
        except OSError:
            return ''
        for line in reversed(lines[-10:]):
            text = line.strip()
            if text and not text.startswith('{'):
                return text[:300]
        return ''

    def status(self, ident):
        job = self.path(ident)
        result = slice1.read_json(job / 'status.json')
        if (job / 'scheme.json').is_file():
            context = l2cache.read(job / 'scheme.json')
            result['scheme_target'] = {k: context['target'][k] for k in ('id', 'mode', 'level', 'name')}
            if result['state'] in ('complete', 'partial'):
                self.record(job, self.store)
        if result['state'] in ('running', 'queued') and (self.job is None or self.job.name != ident or not self.active()):
            # 子进程崩了要把日志里的真原因带出来。否则界面只说"进程已退出"，
            # 而真因可能是代码已更新、服务需要重启，使用者只能瞎猜。
            reason = self.tail_error(job)
            stage = f'任务进程已退出：{reason}' if reason else '任务进程已退出；再次切片可复用已完成张量'
            result = {**result, 'state': 'interrupted', 'stage': stage}
        return result

    def cancel(self, ident):
        job = self.path(ident)
        if self.active() != ident:
            raise ValueError('任务没有运行')
        (job / 'cancel').touch(exist_ok=True)
        return {'id': ident, 'state': 'cancelling'}

    def listing(self):
        """只列任务编号与进度；不启动、不续跑、不改任何结果。"""
        found = []
        root = self.store / 'jobs'
        if root.is_dir():
            for job in sorted(root.iterdir(), reverse=True):
                if not job.is_dir() or not job.name.startswith('slice-'):
                    continue
                try:
                    status = slice1.read_json(job / 'status.json')
                except (OSError, ValueError, KeyError):
                    continue
                found.append({'id': job.name, 'state': status.get('state'), 'completed': status.get('completed'),
                              'total': status.get('total'), 'failed': status.get('failed')})
                if len(found) >= 200:
                    break
        return {'jobs': found}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, bundle, jobs, port, state, downloads, **kwargs):
        self.bundle, self.jobs, self.port = Path(bundle).resolve(), jobs, port
        self.state, self.downloads = state, downloads
        self.jobs.record = state.record_primary
        super().__init__(*args, directory=str(self.bundle), **kwargs)

    def send_project_file(self, rel):
        """工程目录里的只读资源：拓扑、清单、来源、块云。不允许越界。"""
        project = self.state.project
        if project is None:
            raise FileNotFoundError('没有打开的工程')
        name = rel.strip('/')
        if name in ('topology.json', 'manifest.json', 'provenance.json', 'import-report.json'):
            target = project.dir / name
        elif name.startswith('tensors/'):
            target = project.dir / 'tensors' / Path(name).name
        elif name.startswith('export/'):
            parts=name.split('/')
            if len(parts)!=3:raise ValueError('导出资源路径无效')
            root=pj.export_dir(project,parts[1],self.state.production.export_root).resolve()
            target=(root/parts[2]).resolve()
            if target.parent!=root or target.suffix in ('.part','.tmp') or not (root/'complete.json').is_file():
                raise FileNotFoundError('导出不存在或尚未完成')
        elif name.startswith('blocks/'):
            target = (project.dir / name).resolve()
            root = (project.dir / 'blocks').resolve()
            if not root.is_relative_to(project.dir) or not target.is_relative_to(root) or target.suffix in ('.part', '.tmp') or target.name == 'index.json':
                raise ValueError('工程资源路径无效')
            # 轮廓 mesh-*.json 是数据文件，头文件仍是同目录 result.l2.json；不能像普通 JSON 头一样解析它。
            header = target.parent / 'result.l2.json' if target.name.startswith('mesh-') and target.suffix == '.json' else (
                target if target.suffix == '.json' else (target.with_suffix('.json') if target.parent == root else target.parent / 'result.l2.json'))
            entry = l2cache.entry_at(project.dir, header)
            if not entry or name not in (entry['header_url'][3:], entry['bin_url'][3:]):
                raise FileNotFoundError('二级文件不存在或尚未完成')
        else:
            raise FileNotFoundError('未知工程资源')
        if not target.is_file():
            raise FileNotFoundError('工程里没有 ' + name)
        types = {'.json': 'application/json; charset=utf-8', '.bin': 'application/octet-stream', '.zip': 'application/zip', '.3mf': 'model/3mf', '.ply': 'text/plain; charset=utf-8', '.obj': 'text/plain; charset=utf-8', '.stl': 'model/stl', '.step': 'application/step'}
        self.send_response(200)
        self.send_header('Content-Type', types.get(target.suffix, 'application/octet-stream'))
        self.send_header('Content-Length', str(target.stat().st_size))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        with target.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                self.wfile.write(chunk)

    def allowed(self, write=False):
        try:
            address = ipaddress.ip_address(self.client_address[0])
            if not address.is_loopback:
                return self._deny(f'非回环地址 {self.client_address[0]}')
        except ValueError:
            return self._deny('地址无法解析')
        hosts = {f'localhost:{self.port}', f'127.0.0.1:{self.port}', f'[::1]:{self.port}'}
        if self.headers.get('Host') not in hosts:
            return self._deny(f'Host 不在白名单：{self.headers.get("Host")!r}')
        origin = self.headers.get('Origin')
        if origin and origin not in {'http://' + h for h in hosts}:
            return self._deny(f'Origin 不在白名单：{origin!r}')
        if not write:
            return True
        got = self.headers.get('X-Snowglass-Token', '')
        if not secrets.compare_digest(got, self.jobs.token):
            return self._deny(f'令牌不匹配：收到 {len(got)} 字节 / 期望 {len(self.jobs.token)} 字节')
        return True

    def _deny(self, reason):
        """写操作被拒时把"为什么拒"打出来；不然页面上只有一句笼统的 403。"""
        print(f'拒绝写操作 {self.path}: {reason}', flush=True)
        return False

    def send_json(self, value, code=200):
        data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def file_response(self, path):
        data = Path(path).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            self.send_json({'error': '仅允许本机同源访问'}, 403)
            return
        path = unquote(urlsplit(self.path).path)
        try:
            if path == '/api/project':
                if self.state.project:
                    for journal in (self.state.project.dir / 'cache/schemes').glob('slice-*.json'):
                        ident = l2cache.read(journal)['job']
                        self.state.record_primary(self.jobs.path(ident), self.jobs.store)
                self.send_json(pj.status(self.state.project))
            elif path == '/api/projects':
                self.send_json({'projects': pj.list_projects()})
            elif path == '/api/models':
                self.send_json({'models': pj.list_models()})
            elif path.startswith('/api/import/hf/jobs/'):
                self.send_json(self.downloads.status(path.rsplit('/', 1)[1]))
            elif path.startswith('/p/'):
                self.send_project_file(path[3:])
            elif path == '/api/production/capabilities':
                project = self.state.project
                if project is not None:
                    self.state.production.recover(project)
                self.send_json({'kind': 'snowglass.production.v1', 'schemes': 2, 'encodings': ['radial', 'binary', 'solid'], 'open': project is not None,
                                'formats': {'3mf': 1, 'ply': 2, 'obj': 2, 'stl': 2, 'step': 2},
                                'active': self.state.production.active(project) if project else None,
                                'latest_export': self.state.production.latest_export(project) if project else None})
            elif path == '/api/production/sources':
                if self.state.project is None:
                    raise RuntimeError('没有打开的工程')
                self.send_json(l2cache.listing(self.state.project.dir))
            elif path.startswith('/api/production/jobs/'):
                parts = path.split('/')
                if len(parts) != 6 or parts[5] != 'status':
                    raise ValueError('任务路径无效')
                self.state.production.require_project(parts[4], self.state.project)
                self.send_json(self.state.production.status(parts[4]))
            elif path == '/api/slice1/capabilities':
                self.send_json({'kind': 'snowglass.slice1-service.v1', 'token': self.jobs.token,
                                'active': self.jobs.active(), 'recipe': 'on-demand-v1', 'schemes': 1, 'default_grid': slice1.DEFAULT_GRID,
                                'pid': os.getpid(), 'topology': str(slice1.d.TOPO),
                                'import_features': {'search': 1, 'preview': 1},
                                'sources': list(slice1.CHANNELS), 'conventions': ['gguf','hf'], 'optional_diagnostics': True})
            elif path == '/api/slice1/jobs':
                self.send_json(self.jobs.listing())
            elif path.startswith('/api/slice1/jobs/'):
                parts = path.split('/')
                if len(parts) != 6:
                    raise ValueError('任务路径无效')
                ident, action = parts[4:]
                if action == 'status':
                    self.send_json(self.jobs.status(ident))
                elif action == 'manifest':
                    self.file_response(self.jobs.path(ident) / 'manifest.json')
                else:
                    raise FileNotFoundError('未知任务资源')
            elif path.startswith('/api/slice1/files/'):
                resource = (self.jobs.store / path[len('/api/slice1/files/'):]).resolve()
                if not resource.is_relative_to((self.jobs.store / 'artifacts').resolve()) or resource.name != 'result.json':
                    raise ValueError('只提供完成的张量统计，不提供原权重')
                if not (resource.parent / 'complete.json').exists():
                    raise FileNotFoundError('张量尚未完成')
                self.file_response(resource)
            elif path.startswith('/api/'):
                raise FileNotFoundError('未知接口')
            else:
                target = Path(self.translate_path(path)).resolve()
                if not target.is_relative_to(self.bundle):
                    self.send_json({'error': '静态路径越界'}, 403)
                    return
                super().do_GET()
        except FileNotFoundError as e:
            self.send_json({'error': str(e)}, 404)
        except (ValueError, KeyError) as e:
            self.send_json({'error': str(e)}, 400)
        except RuntimeError as e:
            self.send_json({'error': str(e)}, 409)

    def do_POST(self):
        if not self.allowed(write=True):
            self.send_json({'error': '需要本机同源任务令牌'}, 403)
            return
        try:
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ValueError('仅接受 JSON')
            length = int(self.headers.get('Content-Length', '0'))
            path = urlsplit(self.path).path
            limit = 64 if path.startswith(('/api/production/', '/api/project/', '/api/slice1/start')) else 8
            if not 0 < length <= limit * 1024 * 1024:
                raise ValueError('请求大小无效')
            request = json.loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(request, dict):
                raise ValueError('请求须为对象')
            if path == '/api/production/version':
                project = self.state.project
                if project is None or request.get('project_dir') != str(project.dir):
                    raise ValueError('工程已切换，请刷新页面')
                entry = l2cache.explicit_entry(project.dir, request.get('id'), request.get('source_signature'), l2cache.sha(project.dir / 'topology.json'), request.get('encoding', 'radial'), request.get('representation'))
                self.send_json({'matched': True, 'entry': entry})
            elif path == '/api/production/match':
                production_geom.validate_source(request, require_gray=False)
                project = self.state.project
                if project is None or request.get('project_dir') != str(project.dir) or request['topology_sha256'] != l2cache.sha(project.dir / 'topology.json'):
                    raise ValueError('工程已切换或拓扑不匹配，请刷新页面')
                # 权重配方先在服务端求灰度，再按内容签名匹配已有二级缓存。
                # 与生产任务同一配置：统计可能只存在于一级任务发布目录，须传入 slice1.STORE，
                # 否则该定位形态的配方在预览匹配时报「未配置切片产物目录」。
                request = gray_eval.materialize(project.dir, request, gray_eval._Files(project.dir, slice1.STORE))
                entry = l2cache.matching_entry(project.dir, request)
                self.send_json({'matched': entry is not None, 'entry': entry})
            elif path == '/api/production/prepare':
                with self.state.lock:
                    project = self.state.project
                    if project is None:
                        raise RuntimeError('没有打开的工程')
                    if request.get('project_dir') != str(project.dir):
                        raise ValueError('工程已切换，请刷新后重试')
                    result = self.state.production.prepare(project, request)
                self.send_json(result, 201)
            elif path.startswith('/api/production/jobs/'):
                parts = path.split('/')
                if len(parts) != 6:
                    raise ValueError('生产任务路径无效')
                ident, action = parts[4:]
                self.state.production.require_project(ident, self.state.project)
                methods = {'source': lambda: self.state.production.upload(ident, request), 'plan': lambda: self.state.production.plan(ident), 'cancel': lambda: self.state.production.cancel(ident)}
                if action == 'start':
                    with self.state.lock:
                        self.state.production.require_project(ident, self.state.project)
                        if self.jobs.active():
                            raise RuntimeError('一级切片正在运行，不能并发启动生产任务')
                        result = self.state.production.start(ident)
                    self.send_json(result, 202)
                elif action in methods:
                    self.send_json(methods[action]())
                else:
                    raise ValueError('未知生产任务动作')
            elif path == '/api/import/inspect':
                self.send_json(self.state.imports.inspect(request))
            elif path == '/api/import/create':
                project = self.state.create_import(request, self.jobs)
                self.send_json(pj.status(project), 201)
            elif path == '/api/import/hf/search':
                self.send_json(self.downloads.search(request.get('query', ''), request.get('format', 'all'),
                                                     request.get('sort', 'relevance'), request.get('page'), request.get('previous'), request.get('max_results', 100)))
            elif path == '/api/import/hf/resolve':
                self.send_json(self.downloads.resolve(request.get('repo'), request.get('revision')))
            elif path == '/api/import/hf/download':
                self.send_json(self.downloads.download(request.get('resolution'), request.get('main'), request.get('vision')), 202)
            elif path.startswith('/api/import/hf/jobs/') and path.endswith('/cancel'):
                self.send_json(self.downloads.cancel(path.split('/')[-2]))
            elif path == '/api/project/inspect':
                self.send_json({'project': pj.inspect_project(request.get('path') or '')})
            elif path == '/api/project/open':
                if self.jobs.active() or self.state.production.active(self.state.project):
                    raise RuntimeError('切片／导出仍在进行，完成或取消后再切换工程')
                project = self.state.open(request.get('path') or request.get('name') or '')
                self.send_json(pj.status(project))
            elif path == '/api/project/relink-source':
                if self.jobs.active():
                    raise RuntimeError('一级切片仍在进行，完成或取消后再重定位')
                self.send_json({'relinked': self.state.relink_source(request),
                                'project': pj.status(self.state.project)})
            elif path == '/api/project/save':
                self.send_json(self.state.save(request.get('document'), request.get('extra')))
            elif path == '/api/project/save-as':
                project = self.state.save_as(request.get('name') or '未命名副本', request.get('document'))
                self.send_json(pj.status(project), 201)
            elif path == '/api/project/ingest':
                if self.state.project is None:
                    raise RuntimeError('没有打开的工程，无法写入切片结果')
                folder = self.jobs.path(request.get('job') or '')
                if (folder / 'scheme.json').is_file():
                    context = l2cache.read(folder / 'scheme.json')
                    if Path(context['project_dir']).resolve() != self.state.project.dir:
                        raise ValueError('任务属于另一个工程')
                    self.send_json({'scheme': self.state.record_primary(folder, self.jobs.store)})
                else:
                    self.send_json(ingest_job(self.state.project, request.get('job') or ''))
            elif path == '/api/slice1/plan':
                if self.state.project is None or slice1.d.TOPO is None:
                    raise RuntimeError('当前工程还没有拓扑（或未打开工程），不能切片')
                self.state.validate_primary(request)
                plan = slice1.make_plan(request)
                print(f"plan 拓扑：{slice1.d.TOPO}  sha={plan.get('topology_sha256', '?')[:16]}", flush=True)
                self.send_json({k: plan[k] for k in ('request', 'block_count', 'tensor_count', 'signature', 'recipe', 'note')})
            elif path == '/api/slice1/start':
                with self.state.lock:
                    if self.state.production.active():
                        raise RuntimeError('二级切片或导出任务正在运行')
                    if self.state.project is None or slice1.d.TOPO is None:
                        raise RuntimeError('当前工程还没有拓扑（或未打开工程），不能切片')
                    if request.get('scheme_target'):
                        if request.get('project_dir') != str(self.state.project.dir):
                            raise ValueError('工程已切换，请刷新页面')
                        request['scheme_target'] = schemes.freeze(self.state.project, request['scheme_target'], self.jobs.store, 1)
                    self.state.validate_primary(request)
                    result = self.jobs.start(request)
                self.send_json(result, 202)
            elif path.startswith('/api/slice1/jobs/') and path.endswith('/cancel'):
                parts = path.split('/')
                if len(parts) != 6:
                    raise ValueError('任务路径无效')
                self.send_json(self.jobs.cancel(parts[4]), 202)
            else:
                self.send_json({'error': '未知接口'}, 404)
        except RuntimeError as e:
            self.send_json({'error': str(e)}, 409)
        except (ValueError, KeyError, FileNotFoundError, FileExistsError, TypeError) as e:
            self.send_json({'error': str(e)}, 400)
        except OSError as e:
            self.send_json({'error': '文件/磁盘操作失败：' + str(e)}, 500)

    def list_directory(self, path):
        self.send_error(403, 'Directory listing is disabled')
        return None

    def do_HEAD(self):
        target=Path(self.translate_path(unquote(urlsplit(self.path).path))).resolve()
        if self.allowed() and target.is_relative_to(self.bundle) and not self.path.startswith('/api/'):
            super().do_HEAD()
        else:
            self.send_error(403)

    def log_message(self, fmt, *args):
        if '/api/slice1/jobs/' not in str(args[0] if args else ''):
            super().log_message(fmt, *args)


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8128)
    parser.add_argument('--project', default=None, help='启动时打开的工程名或目录；省略则打开最近修改的一个')
    args = parser.parse_args()
    state = ProjectState()
    downloads = Hub()
    opened = None
    try:
        if args.project:
            opened = state.open(args.project)
        else:
            found = pj.list_projects()
            last = pj.last_name()
            if last:
                try:
                    # 新版保存完整目录；旧版纯工程名仍由 open_project 解析。
                    state.adopt(pj.open_project(last))
                    opened = state.project
                except (OSError, ValueError) as exc:
                    print('最近工程恢复失败，回退到可用工程：' + str(exc), flush=True)
            if opened is None and found:
                # 优先打开“有主模型数据”的最近工程：空壳（无拓扑）和只建了结构的探针工程都不该成为默认，
                # 否则页面一启动就 /p/topology.json 404，或者打开一个没雪花的空工程。
                available = [item for item in found if item.get('available', True)]
                usable = [item for item in available if (Path(item['dir']) / 'topology.json').is_file()]
                with_data = [item for item in usable if any((Path(item['dir']) / 'tensors').glob('*.json'))]
                candidates = with_data or usable or available
                if candidates:
                    state.adopt(pj.open_project(candidates[0]['dir']))
                    opened = state.project
    except (OSError, ValueError) as e:
        print('打开工程失败，以未打开状态启动：' + str(e), flush=True)
    if opened is not None:
        pj.remember(opened)
    # 先打开工程再打印，否则会报出默认拓扑，与实际切片用的不一致。
    print('工程       : ' + (str(opened.dir) if opened else '（无；页面里新建或打开）'), flush=True)
    print('切片拓扑：' + str(slice1.d.TOPO), flush=True)
    jobs = Jobs()
    handler = functools.partial(Handler, bundle=BUNDLE, jobs=jobs, port=args.port,
                                state=state, downloads=downloads)
    servers = [ThreadingHTTPServer(('127.0.0.1', args.port), handler)]
    try:
        servers.append(IPv6Server(('::1', args.port), handler))
    except OSError as e:
        print('IPv6 回环不可用，请使用 127.0.0.1：' + str(e), flush=True)
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f'snowglass 本机计算服务 http://localhost:{args.port}/ （仅回环；旧缓存不覆盖）', flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        if jobs.active():
            jobs.cancel(jobs.active())
            jobs.process.wait(timeout=15)
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
