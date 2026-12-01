"""二级权重源的灰度求值：从一级统计文件计算每格灰度，供二级切片与导出使用。

浏览器只提交「配方」（用哪份统计文件、哪个通道、灰度映射参数），灰度在这里计算，
不再由页面计算后上传。规则逐项对应前端 assets/data.js 的 tensor()/evaluate() 与
assets/curve_math.js：同为 IEEE 双精度、同样的运算顺序，因此与预览显示的灰度逐位一致，
已有二级缓存的内容签名也保持不变。
"""
from __future__ import annotations
import base64
import json
import math
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
import numpy as np

CHANNELS = ('full', 'feature', 'residual', 'rowcol')
PARAM_KEYS = ('channel', 'windowMode', 'black', 'white', 'curve', 'filter', 'cutoff')


# ---- 曲线：与 curve_math.js 的 segment/cubic/value/table/lookup 一一对应 ----
def _clip(v):
    return max(0.0, min(1.0, v))


def _segment(a, b):
    dx = (b['x'] - a['x']) / 3; dy = (b['y'] - a['y']) / 3
    return [[a['x'], a['y']], a.get('out') or [a['x'] + dx, a['y'] + dy],
            b.get('in') or [b['x'] - dx, b['y'] - dy], [b['x'], b['y']]]


def _cubic(p, t):
    u = 1 - t
    return u * u * u * p[0] + 3 * u * u * t * p[1] + 3 * u * t * t * p[2] + t * t * t * p[3]


def _value(nodes, x):
    i = 0; x = _clip(x)
    while i < len(nodes) - 2 and nodes[i + 1]['x'] < x:
        i += 1
    p = _segment(nodes[i], nodes[i + 1]); px = [v[0] for v in p]; py = [v[1] for v in p]
    lo, hi = 0.0, 1.0
    for _ in range(24):
        mid = (lo + hi) / 2
        if _cubic(px, mid) < x: lo = mid
        else: hi = mid
    if x == 0: return nodes[0]['y']
    if x == 1: return nodes[-1]['y']
    return _clip(_cubic(py, (lo + hi) / 2))


def validate_curve(curve):
    nodes = curve.get('nodes') if isinstance(curve, dict) else None
    if not isinstance(nodes, list) or not 2 <= len(nodes) <= 64:
        raise ValueError('曲线需要2–64个节点')
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or not all(isinstance(n.get(k), (int, float)) and math.isfinite(n[k]) and 0 <= n[k] <= 1 for k in ('x', 'y')):
            raise ValueError('曲线节点无效')
        if i and n['x'] <= nodes[i - 1]['x']:
            raise ValueError('曲线输入需递增')
        for side in ('in', 'out'):
            h = n.get(side)
            if h is not None and (not isinstance(h, list) or len(h) != 2 or any(not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in h)):
                raise ValueError('曲线手柄无效')
    if nodes[0]['x'] != 0 or nodes[-1]['x'] != 1:
        raise ValueError('输入端点必须为0和1')


@lru_cache(maxsize=32)
def _table(curve_json, size=4097):
    nodes = json.loads(curve_json)['nodes']
    return np.array([_value(nodes, i / (size - 1)) for i in range(size)], dtype=np.float64)


def curve_table(curve):
    validate_curve(curve)
    return _table(json.dumps(curve, sort_keys=True))


def lookup(lut, x):
    p = np.clip(x, 0.0, 1.0) * (len(lut) - 1); i = np.floor(p).astype(np.int64)
    j = np.minimum(i + 1, len(lut) - 1)
    return lut[i] + (lut[j] - lut[i]) * (p - i)


# ---- 分区排布：与 data.js 的 region(index,total) 相同 ----
def region(index, total):
    cols = min(3, total); rows = math.ceil(total / cols); width = .90 / cols; height = .90 / rows
    return {'min': [-.45 + (index % cols) * width + .03 * width, -.45 + math.floor(index / cols) * height + .03 * height, -.44],
            'size': [width * .94, height * .94, .88]}


# ---- 配方 ----
def validate_recipe(recipe):
    if not isinstance(recipe, dict) or not isinstance(recipe.get('params'), dict) or not isinstance(recipe.get('tensors'), list) or not recipe['tensors']:
        raise ValueError('权重配方缺少参数或张量')
    p = recipe['params']
    if p.get('channel') not in CHANNELS or p.get('windowMode') not in ('range', 'reference'):
        raise ValueError('权重配方通道或窗口模式无效')
    for k in ('black', 'white', 'cutoff'):
        if not isinstance(p.get(k), (int, float)) or not math.isfinite(p[k]):
            raise ValueError('权重配方数值参数无效：' + k)
    if p['white'] <= p['black']:
        raise ValueError('白端必须高于黑端')
    validate_curve(p.get('curve'))
    for t in recipe['tensors']:
        if not isinstance(t, dict) or not isinstance(t.get('key'), str):
            raise ValueError('权重配方张量身份无效：' + str(t.get('key')))
        for side in ('full', 'chosen'):
            ref = t.get(side)
            if not isinstance(ref, dict):
                raise ValueError('权重配方统计位置缺失：' + t['key'])
            # 两种合法定位：工程 tensors 目录里的文件名，或一级切片任务的发布产物地址。
            located = isinstance(ref.get('data_file'), str) and ref['data_file'].endswith('.json') and not any(c in ref['data_file'] for c in '/\\') and ref['data_file'] not in ('.', '..')
            jobfile = isinstance(ref.get('url'), str) and ref['url'].startswith('/api/slice1/files/')
            tensorfile = isinstance(ref.get('url'), str) and ref['url'].startswith('/p/tensors/')
            if not (located or jobfile or tensorfile):
                raise ValueError('权重配方统计文件位置无效：' + t['key'])
            if not isinstance(ref.get('data_sha256'), str) or not ref['data_sha256'] or len(ref['data_sha256']) > 128:
                raise ValueError('权重配方统计指纹缺失：' + t['key'])


class _Files:
    """单次求值内的小型读文件缓存；统计文件按 修改时间+大小 识别。"""
    def __init__(self, project, slice1_store=None, limit=24):
        self.root = (Path(project) / 'tensors').resolve()
        self.store = Path(slice1_store).resolve() if slice1_store else None
        self.items = OrderedDict(); self.limit = limit

    def read(self, ref, key):
        # 优先级：任务发布地址 > 工程 tensors 地址 > data_file（它可能是任务产物内的相对名，如 result.json）。
        if ref.get('url', '').startswith('/api/slice1/files/'):
            if self.store is None:
                raise ValueError('未配置切片产物目录：' + key)
            path = (self.store / ref['url'][len('/api/slice1/files/'):]).resolve()
            if not path.is_relative_to((self.store / 'artifacts').resolve()) or path.name != 'result.json':
                raise ValueError('统计位置越界：' + key)
        elif ref.get('url', '').startswith('/p/tensors/'):
            path = (self.root / ref['url'][len('/p/tensors/'):]).resolve()
        elif ref.get('data_file'):
            path = (self.root / ref['data_file']).resolve()
        else:
            raise ValueError('统计文件位置无效：' + key)
        if not path.is_relative_to(self.root) and not (self.store and path.is_relative_to(self.store)):
            raise ValueError('统计文件越界：' + key)
        if not path.is_file():
            raise ValueError('统计文件不存在：' + key)
        stamp = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
        if stamp not in self.items:
            value = json.loads(path.read_text(encoding='utf-8'))
            if value.get('key') != key or not value.get('parts'):
                raise ValueError('张量缓存身份无效：' + key)
            self.items[stamp] = value
            while len(self.items) > self.limit:
                self.items.popitem(last=False)
        return self.items[stamp]


def evaluate(project, recipe, files=None):
    """返回与前端 evaluate() 同序的分区列表：每项含 gray(float64)、mask(uint8)。"""
    validate_recipe(recipe)
    files = files or _Files(project); p = recipe['params']; channel = p['channel']
    lut = curve_table(p['curve']); pieces = []
    for t in recipe['tensors']:
        full = files.read(t['full'], t['key']); chosen = files.read(t['chosen'], t['key'])
        if full.get('packed_sha256') != chosen.get('packed_sha256'):
            raise ValueError(t['key'] + '：通道来自不同原张量，拒绝混用，请重新切片')
        windows = {**full.get('windows', {}), channel: (chosen.get('windows') or {}).get(channel)}
        hashes = {'full': t['full'].get('data_sha256'), channel: t['chosen'].get('data_sha256')}
        reference = full.get('reference_white') or 0
        for part in full['parts']:
            c = next((v for v in chosen['parts'] if v['name'] == part['name']), None)
            if c is None or c['grid'] != part['grid'] or c['counts'] != part['counts']:
                raise ValueError(t['key'] + '：通道网格或合并计数不匹配')
            used = channel if c.get(channel) else 'full'
            raw = np.asarray(c[channel] if used == channel else part['full'], dtype=np.float64)
            w = windows.get(used)
            if not w:
                raise ValueError(t['key'] + '：缺少 ' + used + ' 窗口统计')
            if p['windowMode'] == 'range' and w['high'] > w['low']:
                u = (raw - w['low']) / (w['high'] - w['low'])
            else:
                u = raw / reference if reference > 0 else np.zeros_like(raw)
            x = np.clip((u - p['black']) / (p['white'] - p['black']), 0.0, 1.0)
            keep = np.ones(len(x), dtype=bool) if not p['filter'] else x > p['cutoff']
            gray = np.where(keep, lookup(lut, x), 0.0)
            pieces.append({'name': part['name'], 'tensor': t['key'], 'grid': part['grid'], 'data_sha256': hashes[used],
                           'channel': used, 'gray': gray, 'mask': keep.astype(np.uint8)})
    for i, piece in enumerate(pieces):
        piece['region'] = region(i, len(pieces))
    return pieces


def materialize(project, source, files=None):
    """配方源 → 带 gray64/mask 的完整源；已带灰度的源原样返回。下游几何与缓存代码不变。"""
    if source.get('kind') != 'weight' or 'recipe' not in source:
        return source
    parts = []
    for p in evaluate(project, source['recipe'], files):
        parts.append({k: p[k] for k in ('name', 'tensor', 'grid', 'region', 'data_sha256', 'channel')} |
                     {'gray64': base64.b64encode(p['gray'].astype('<f8').tobytes()).decode(),
                      'mask': base64.b64encode(p['mask'].tobytes()).decode()})
    return {k: v for k, v in source.items() if k != 'recipe'} | {'parts': parts}
