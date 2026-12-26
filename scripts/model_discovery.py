"""HF 官方 JSON 模型列表；只读元信息，分页地址保留在本机服务中。"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit

import model_package as package

PAGE_SIZE = 20  # 单页显示初值，不是模型数量限制。
DEFAULT_MAX_RESULTS = 100  # 新搜索的结果数量默认上限，可选 50/100/200/500。
MAX_RESULT_CHOICES = {50, 100, 200, 500}
SORTS = {'relevance': None, 'updated': 'lastModified', 'downloads': 'downloads', 'likes': 'likes'}


def text(value):
    return value if isinstance(value, str) else None


def number(value):
    return value if type(value) is int and value >= 0 else None


def summary(metadata, repo=None):
    """只使用官方返回字段；缺少描述、计数或格式时不补示例。"""
    ident = text(metadata.get('id')) or text(metadata.get('modelId')) or repo
    tags = [t for t in metadata.get('tags', []) if isinstance(t, str)] if isinstance(metadata.get('tags'), list) else []
    card = metadata.get('cardData') if isinstance(metadata.get('cardData'), dict) else {}
    names = [v.get('rfilename', '') for v in metadata.get('siblings', []) if isinstance(v, dict)] if isinstance(metadata.get('siblings'), list) else []
    formats = [fmt for fmt in ('gguf', 'safetensors') if fmt in tags or any(n.endswith('.' + fmt) for n in names if isinstance(n, str))]
    return {'repo': ident, 'author': text(metadata.get('author')) or (ident.split('/')[0] if ident and '/' in ident else None),
            'description': text(card.get('description')) or text(metadata.get('description')),
            'pipeline': text(metadata.get('pipeline_tag')), 'tags': tags,
            'downloads': number(metadata.get('downloads')), 'likes': number(metadata.get('likes')),
            'updated': text(metadata.get('lastModified')) or text(metadata.get('last_modified')),
            'private': metadata.get('private') is True, 'gated': bool(metadata.get('gated')),
            'formats': formats, 'url': 'https://huggingface.co/' + ident if ident else None}


def file_detail(name, info=None):
    info = info or {}
    lfs = info.get('lfs') if isinstance(info.get('lfs'), dict) else {}
    size = number(lfs.get('size'))
    if size is None:
        size = number(info.get('size'))
    role = 'config' if name.endswith('/config.json') or name == 'config.json' else (
        'index' if name.endswith('.safetensors.index.json') else
        'weight' if name.endswith(('.gguf', '.safetensors')) else 'other')
    return {'name': name, 'size': size, 'role': role, 'present': bool(info),
            'hash_kind': 'sha256' if lfs.get('sha256') else 'git-blob-sha1' if info.get('blobId') else None}


class Discovery:
    def __init__(self, fetch):
        self.fetch = fetch
        self.pages = {}
        self.lock = threading.Lock()

    def search(self, query='', format='all', sort='relevance', page=None, previous=None, max_results=DEFAULT_MAX_RESULTS):
        if type(max_results) is not int or max_results not in MAX_RESULT_CHOICES:
            raise ValueError('单次搜索上限须为 50／100／200／500')
        if not isinstance(query, str) or len(query) > 200 or any(ord(c) < 32 for c in query):
            raise ValueError('搜索词须为不超过 200 字符的文本')
        if format not in ('all', 'gguf', 'safetensors') or sort not in SORTS:
            raise ValueError('搜索格式或排序无效')
        key = (query.strip(), format, sort, max_results)
        url = None
        if page:
            if not isinstance(page, str):
                raise ValueError('搜索分页标识无效')
            with self.lock:
                saved = self.pages.get(page)
            if not saved or saved['key'] != key or time.monotonic() - saved['time'] >= 3600:
                raise ValueError('搜索分页已失效或条件改变，请重新搜索')
            url = saved['url']
            next_page, number = page, saved['number'] + 1
            back = previous
        elif previous:
            if not isinstance(previous, str):
                raise ValueError('返回上一页标识无效')
            with self.lock:
                saved = self.pages.get(previous)
            if not saved or saved['key'] != key or time.monotonic() - saved['time'] >= 3600:
                raise ValueError('上一页已失效或条件改变，请重新搜索')
            url = saved['url']
            next_page = page
            back = previous
            number = saved['number'] - 1
        else:
            next_page = None
            back = None
            number = 1
        if not 1 <= number <= max_results // PAGE_SIZE:
            raise ValueError('页码超出本次搜索结果上限；请重新搜索或减少结果数量')
        if url is None:
            params = {'search': key[0], 'limit': PAGE_SIZE, 'full': 'true'}
            if format != 'all':
                params['filter'] = format
            if SORTS[sort]:
                params.update(sort=SORTS[sort], direction=-1)
            url = 'https://huggingface.co/api/models?' + urlencode(params)
        try:
            if not url:
                raise ValueError('分页地址无效')
            with self.fetch(url) as response:
                raw = response.read(package.MAX_JSON + 1)
                link = response.headers.get('Link', '')
            if len(raw) > package.MAX_JSON:
                raise ValueError('搜索元信息超过安全读取上限')
            def invalid(value):
                raise ValueError('搜索元信息含非有限数值：' + value)
            try:
                values = json.loads(raw, object_pairs_hook=package.unique_pairs, parse_constant=invalid)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError('HF 搜索返回的不是合法 JSON') from exc
            if not isinstance(values, list):
                raise ValueError('HF 搜索返回的不是模型列表')
            items = [summary(v) for v in values if isinstance(v, dict)]
            items = [v for v in items if v['repo'] and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', v['repo'])]
            next_url = None
            for target, attrs in re.findall(r'<([^>]+)>([^,]*)', link):
                parsed = urlsplit(target)
                if re.search(r'\brel=["\']?next\b', attrs) and parsed.scheme == 'https' and parsed.netloc == 'huggingface.co' and parsed.path == '/api/models' and not parsed.fragment:
                    next_url = target
                    break
            if next_page:
                saved['next_number'] = number + 1
            else:
                next_page = uuid.uuid4().hex
                with self.lock:
                    self.pages = {k: v for k, v in self.pages.items() if time.monotonic() - v['time'] < 3600}
                    if len(self.pages) >= 32:
                        self.pages.pop(next(iter(self.pages)))
                    self.pages[next_page] = {'key': key, 'url': url, 'time': time.monotonic(), 'number': number, 'next_number': number + 1}
            if number >= max_results // PAGE_SIZE:
                next_url = None
            if next_url:
                token = uuid.uuid4().hex
                with self.lock:
                    self.pages[token] = {'key': key, 'url': next_url, 'time': time.monotonic(), 'number': number + 1, 'next_number': number + 2}
                next_page = token
            return {'provider': 'huggingface', 'query': key[0], 'format': format, 'sort': sort,
                    'items': items, 'next': next_page, 'previous': back, 'page': number, 'max_results': max_results,
                    'note': '格式筛选依据源站标签，未验证文件完整性；实际文件集以仓库详情和下载后检查为准。'}
        except HTTPError as exc:
            if exc.code == 429:
                raise ValueError('Hugging Face 请求限流（429），请稍后重试；不自动反复请求') from None
            if exc.code in (401, 403):
                raise ValueError('HF 搜索无权限，请检查本机服务的 HF_TOKEN') from None
            raise ValueError(f'HF 搜索失败 HTTP {exc.code}') from None
        except (URLError, TimeoutError, ConnectionError) as exc:
            raise ValueError('HF 搜索连接失败或超时：' + str(exc)) from None
