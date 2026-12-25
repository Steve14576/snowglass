"""HF 文件集解析与独立下载作业。固定 commit，不执行仓库代码或自动创建工程。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

import model_package as package
from model_discovery import Discovery, summary, file_detail

TIMEOUT = 20  # 网络单次读超时；取消最迟在当前读返回/超时后响应。
CHUNK = 1024 * 1024


class Cancelled(Exception):
    pass


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != 'https':
            raise ValueError('拒绝把模型下载重定向到非 HTTPS 地址')
        result = super().redirect_request(req, fp, code, msg, headers, newurl)
        if result is not None and urlsplit(newurl).hostname != 'huggingface.co':
            result.remove_header('Authorization')
        return result


def fetch(url):
    headers = {'User-Agent': 'snowglass-import/1', 'Accept-Encoding': 'identity'}
    token = os.environ.get('HF_TOKEN') or os.environ.get('HUGGING_FACE_HUB_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return build_opener(SafeRedirect()).open(Request(url, headers=headers), timeout=TIMEOUT)


def small_json(url):
    with fetch(url) as stream:
        data = stream.read(package.MAX_JSON + 1)
    return package.parse_json(data)


class Hub:
    def __init__(self, root=None):
        self.root = Path(root or Path(__file__).resolve().parents[1] / 'data/models')
        self.resolutions, self.jobs, self.events = {}, {}, {}
        self.lock = threading.Lock()
        self.discovery = Discovery(lambda url: fetch(url))

    def search(self, query='', format='all', sort='relevance', page=None, previous=None, max_results=100):
        return self.discovery.search(query, format, sort, page, previous, max_results)

    def resolve(self, repo, revision):
        if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or '..' in repo:
            raise ValueError('仓库须为 组织/仓库，不接受 URL 或路径')
        if not isinstance(revision, str) or not revision.strip() or len(revision) > 160:
            raise ValueError('必须明确指定 revision（如 main、标签或 commit）')
        revision = revision.strip()
        try:
            metadata = small_json(f'https://huggingface.co/api/models/{repo}/revision/{quote(revision, safe="")}?blobs=true')
            commit = metadata.get('sha')
            if not isinstance(commit, str) or not re.fullmatch(r'[a-fA-F0-9]{40,64}', commit):
                raise ValueError('HF 未返回固定 commit；不能继续下载浮动版本')
            members = {}
            for value in metadata.get('siblings') or []:
                name = package.safe_relative(value['rfilename'])
                members[name] = value
            def index(name):
                return small_json(self.url(repo, commit, name))
            choices = package.candidates(members, index)
            for choice in choices:
                config = str(PurePosixPath(choice['id']).parent / 'config.json')
                if choice['format'] == 'safetensors' and config in members:
                    choice['files'] = [*choice['files'], config]
                choice['file_details'] = [file_detail(n, members.get(n)) for n in choice['files']]
                choice['bytes'] = sum(self.file_size(members[n]) or 0 for n in choice['files'] if n in members)
                choice['size_complete'] = all(f['size'] is not None for f in choice['file_details'])
                choice['attachment_hint'] = bool(re.search(r'mmproj|vision', choice['id'], re.I))
                choice['warnings'] = (['未发现同目录 config.json；下载后将明确降级检查']
                                      if choice['format'] == 'safetensors' and config not in members else [])
            result = {'id': uuid.uuid4().hex, 'repo': repo, 'requested_revision': revision, 'commit': commit,
                      'candidates': choices, 'repository': summary(metadata, repo),
                      'files': [file_detail(n, info) for n, info in sorted(members.items())],
                      'note': '文件名仅用于选择候选，塔与架构须下载后检查；尚未验证真实权重数值。' if choices else '仓库没有当前支持的 GGUF / safetensors 文件集，可查看文件但不能下载为本模型包。',
                      'members': members, 'time': time.monotonic()}
            with self.lock:
                self.resolutions = {k: v for k, v in self.resolutions.items() if time.monotonic() - v['time'] < 3600}
                if len(self.resolutions) >= 16:
                    self.resolutions.pop(next(iter(self.resolutions)))
                self.resolutions[result['id']] = result
            return {k: copy.deepcopy(v) for k, v in result.items() if k not in ('members', 'time')}
        except HTTPError as exc:
            if exc.code == 429:
                raise ValueError('Hugging Face 请求限流（429），请稍后重试') from None
            if exc.code in (401, 403):
                raise ValueError('HF 仓库无权限；私有/受限仓库需服务环境中的 HF_TOKEN') from None
            raise ValueError(f'HF 仓库/版本解析失败 HTTP {exc.code}') from None
        except (URLError, TimeoutError) as exc:
            raise ValueError('HF 连接失败或超时：' + str(exc)) from None

    @staticmethod
    def url(repo, commit, name):
        return f'https://huggingface.co/{repo}/resolve/{commit}/{quote(package.safe_relative(name), safe="/")}'

    @staticmethod
    def file_size(info):
        return (info.get('lfs') or {}).get('size', info.get('size'))

    def download(self, resolution, main, vision=None):
        with self.lock:
            resolved = self.resolutions.get(resolution)
            if not resolved or time.monotonic() - resolved['time'] >= 3600:
                raise ValueError('仓库解析会话失效，请重新列文件集')
            if any(j['state'] in ('running', 'cancelling') for j in self.jobs.values()):
                raise RuntimeError('已有下载任务；完成或取消后再下载')
            options = {c['id']: c for c in resolved['candidates']}
            chosen = []
            for name in [main, vision] if vision else [main]:
                if name not in options or options[name].get('error'):
                    raise ValueError('所选文件集不存在或不完整')
                chosen.append(options[name])
            if vision and main == vision:
                raise ValueError('主模型和视觉附件不能选择同一文件集')
            if set(chosen[0]['files']) & (set(chosen[1]['files']) - {'config.json'} if vision else set()):
                raise ValueError('主模型和视觉附件的权重文件重叠')
            ident = uuid.uuid4().hex
            root = self.root / resolved['repo'].replace('/', '__') / resolved['commit'] / ident
            names = sorted({n for c in chosen for n in c['files']})
            event = threading.Event()
            self.events[ident] = event
            self.jobs[ident] = {'id': ident, 'state': 'running', 'repo': resolved['repo'], 'commit': resolved['commit'],
                               'done': 0, 'total': sum(self.file_size(resolved['members'][n]) or 0 for n in names),
                               'file_count': len(names), 'file_index': 0, 'file': '', 'file_done': 0, 'verified': [],
                               'started_at': time.time()}
            while len(self.jobs) > 100:
                expired = next((k for k, j in self.jobs.items() if j['state'] not in ('running', 'cancelling')), None)
                if expired is None:
                    break
                self.jobs.pop(expired); self.events.pop(expired, None)
            thread = threading.Thread(target=self._run, args=(ident, resolved, chosen, names, root, event), daemon=True)
            thread.start()
            return copy.deepcopy(self.jobs[ident])

    def status(self, ident):
        with self.lock:
            if ident not in self.jobs:
                raise FileNotFoundError('下载任务不存在')
            return copy.deepcopy(self.jobs[ident])

    def cancel(self, ident):
        with self.lock:
            if ident not in self.jobs:
                raise FileNotFoundError('下载任务不存在')
            if self.jobs[ident]['state'] == 'running':
                self.events[ident].set()
                self.jobs[ident]['state'] = 'cancelling'
            return copy.deepcopy(self.jobs[ident])

    def update(self, ident, **values):
        with self.lock:
            self.jobs[ident].update(values)

    def _run(self, ident, resolved, chosen, names, root, event):
        written, verified = 0, []
        def check():
            if event.is_set():
                raise Cancelled()
        try:
            root.mkdir(parents=True, exist_ok=False)
            for idx, name in enumerate(names):
                check()
                info = resolved['members'][name]
                target = root / package.safe_relative(name)
                target.parent.mkdir(parents=True, exist_ok=True)
                part = target.with_name(target.name + '.part')
                size = self.file_size(info)
                expected = (info.get('lfs') or {}).get('sha256')
                gitsha = info.get('blobId') if not expected else None
                self.update(ident, file=name, file_index=idx + 1, file_done=0)
                for attempt in range(3):
                    check()
                    try:
                        done, sha, git = 0, hashlib.sha256(), hashlib.sha1()
                        if size is not None:
                            git.update(f'blob {size}\0'.encode())
                        with fetch(self.url(resolved['repo'], resolved['commit'], name)) as stream, part.open('wb') as output:
                            response_size = int(stream.headers.get('Content-Length') or 0)
                            if size is not None and response_size and response_size != size:
                                raise ValueError(f'{name} HTTP 大小与仓库清单不符')
                            while True:
                                check()
                                chunk = stream.read(CHUNK)
                                check()
                                if not chunk:
                                    break
                                output.write(chunk); done += len(chunk); sha.update(chunk); git.update(chunk)
                                self.update(ident, done=written + done, file_done=done, file_total=size or response_size,
                                            attempt=attempt + 1)
                            output.flush(); os.fsync(output.fileno())
                        if size is not None and done != size or size is None and response_size and done != response_size:
                            raise ValueError(f'{name} 下载截断/大小不符')
                        if expected and sha.hexdigest() != expected:
                            raise ValueError(f'{name} SHA256 不匹配')
                        if gitsha and size is not None and git.hexdigest() != gitsha:
                            raise ValueError(f'{name} Git blob SHA1 不匹配')
                        check()
                        part.rename(target)
                        break
                    except (HTTPError, URLError, TimeoutError, ConnectionError) as exc:
                        if attempt == 2:
                            raise ValueError(f'{name} 网络失败（已尝试 3 次）：{exc}') from None
                        if event.wait(attempt + 1):
                            raise Cancelled()
                written += done
                verified.append({'file': name, 'bytes': done, 'sha256': sha.hexdigest(),
                                 'verification': 'sha256' if expected else 'git-blob-sha1' if gitsha and size is not None else 'size-only'})
                self.update(ident, done=written, verified=list(verified))
            check()
            source = {'path': str(root), 'selection': chosen[0]['id']}
            vision = {'path': str(root), 'selection': chosen[1]['id']} if len(chosen) > 1 else None
            origin = {k: resolved[k] for k in ('repo', 'requested_revision', 'commit')}
            origin['files'] = verified
            record = {'schema': 'snowglass.model-package.v1', 'source': source, 'vision': vision, 'origin': origin}
            # 完成标记前再检查取消；取消与完成发布在同一个锁中仲裁。
            with self.lock:
                check()
                (root / 'model-package.json').write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
                self.jobs[ident].update(state='complete', done=written, path=str(root), **record)
        except Cancelled:
            self.update(ident, state='cancelled', note='未发布文件集；没有创建或切换工程')
        except Exception as exc:
            self.update(ident, state='failed', error=str(exc), note='文件集未发布；再次下载使用新目录，不覆盖旧源')
