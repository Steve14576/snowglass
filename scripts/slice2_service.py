"""二级切片服务层：把编辑器算好的输出灰度展开成 subcell 块云并写进工程。

输入是前端按当前输出映射（窗口／曲线／黑白端／显式筛除，D7：预览与输出共用
同一求值规则）算好的每格灰度，量化到 0–255；这里只做展开与打包（D5c），
不重读权重、不改一级结果。产物按 docs/project_format.md §6.4：
工程 blocks/<块>.l2.json（头）+ .bin（bit 打包的 subcell）。
"""
import base64
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np

import slice2 as s2

SCHEMA = 'snowglass.slice2.v1'
_BLOCK_ID = re.compile(r'^[A-Za-z0-9_.-]{1,80}$')


def _grid(value, name):
    if (not isinstance(value, list) or len(value) != 3
            or not all(isinstance(v, int) and 1 <= v <= 64 for v in value)):
        raise ValueError(f'{name} 网格无效：须为三个 1–64 的整数')
    return value


def _vector(value, length, name, positive=False):
    if (not isinstance(value, list) or len(value) != length
            or any(type(v) not in (int, float) or not np.isfinite(v) or (positive and v <= 0) for v in value)):
        raise ValueError(name + ' 无效')
    return value


def _geometry(value):
    if not isinstance(value, dict):
        raise ValueError('cell 几何定义无效')
    size = _vector(value.get('size_abc_mm'), 3, 'cell 三边 a/b/c', True)
    orientation = _vector(value.get('orientation_xyzw'), 4, 'cell 朝向')
    centers = _vector(value.get('centers_matrix_mm'), 16, 'cell 中心矩阵')
    if not np.isclose(np.linalg.norm(orientation), 1, atol=1e-6, rtol=0):
        raise ValueError('cell 朝向四元数须为单位长度')
    matrix = np.asarray(centers).reshape(4, 4, order='F')
    if abs(np.linalg.det(matrix)) < 1e-12 or not np.allclose(matrix[3], [0, 0, 0, 1], atol=1e-8, rtol=0):
        raise ValueError('cell 中心矩阵须为可逆仿射矩阵')
    if value.get('coordinateSystem') != 'snowglass.xyz-z-up.v1' or value.get('center_order') != 'x-major-y-middle-z-fast':
        raise ValueError('cell 坐标或索引约定不支持')
    return {**value, 'size_abc_mm': size, 'orientation_xyzw': orientation, 'centers_matrix_mm': centers}


def write_block(project_dir, topo, request, expected_topology_sha=None):
    """已有灰度按 i/j/k 离散化；a/b/c 只记录几何，不参与占用计算。"""
    if not isinstance(request, dict):
        raise ValueError('二级请求须为对象')
    if expected_topology_sha is not None and request.get('topology_sha256') != expected_topology_sha:
        raise ValueError('二级请求与当前工程拓扑不匹配')
    block = str(request.get('block') or '')
    if not _BLOCK_ID.fullmatch(block):
        raise ValueError('块编号无效')
    known = {b['id'] for b in topo.get('blocks') or []} | {b['id'] for b in topo.get('geometry_only') or []}
    if block not in known:
        raise ValueError('当前拓扑里没有块 ' + block)
    # sub 是旧接口的计数名称；新接口只用 ijk。旧产物不会被这里自动迁写。
    ijk = request.get('ijk', request.get('sub'))
    if 'ijk' in request and 'sub' in request and request['ijk'] != request['sub']:
        raise ValueError('新旧 subcell 数量冲突')
    if (not isinstance(ijk, list) or len(ijk) != 3
            or not all(type(v) is int and 1 <= v <= 64 for v in ijk)):
        raise ValueError('subcell 数量 i/j/k 须为三个 1–64 的整数')
    geometry = _geometry(request['cell_geometry']) if 'cell_geometry' in request else None
    pieces = request.get('pieces')
    if not isinstance(pieces, list) or not pieces:
        raise ValueError('没有可展开的统计')
    n = ijk[0] * ijk[1] * ijk[2]
    entries, bin_parts = [], []
    gray_sha, total_on, total_cells, offset = hashlib.sha256(), 0, 0, 0
    for piece in pieces:
        if not isinstance(piece, dict):
            raise ValueError('二级分区须为对象')
        grid = _grid(piece.get('grid'), str(piece.get('name') or piece.get('tensor') or '未知'))
        region = piece.get('region')
        if geometry is not None:
            if not isinstance(region, dict):
                raise ValueError('cell 中心分区缺失')
            _vector(region.get('min'), 3, '分区起点')
            _vector(region.get('size'), 3, '分区尺寸', True)
        raw = base64.b64decode(piece.get('gray') or '', validate=True)
        if len(raw) != grid[0] * grid[1] * grid[2]:
            raise ValueError(f"{piece.get('name') or piece.get('tensor')}：灰度长度与网格不符")
        gray_sha.update(raw)
        g = np.frombuffer(raw, dtype=np.uint8).astype(np.float64) / 255.0
        packed = s2.expand_all(g, *ijk)
        total_on += int(np.round(g * n).sum())
        entries.append({'tensor': str(piece.get('tensor') or '')[:200],
                        'name': str(piece.get('name') or '')[:200], 'grid': grid,
                        'cells': int(g.size), 'offset': offset, 'bytes': len(packed),
                        'region': region, 'data_sha256': piece.get('data_sha256'), 'channel': piece.get('channel')})
        bin_parts.append(packed)
        offset += len(packed)
        total_cells += int(g.size)
    data = b''.join(bin_parts)
    # 全部校验与展开成功后才建目录写盘：中途失败不留半成品。
    out_dir = Path(project_dir) / 'blocks'
    out_dir.mkdir(exist_ok=True)
    bin_path = out_dir / (block + '.l2.bin')
    tmp = bin_path.with_suffix('.bin.part')
    tmp.write_bytes(data)
    tmp.replace(bin_path)
    header = {'schema': SCHEMA, 'block': block, 'ijk': ijk,
              'bit_order': 'xyz-lexicographic-z-fast-msb-first',
              'fill_order': 'normalized-euclidean-radius-xyz-ties', 'quantizer': 'round-half-to-even',
              'geometry_binding': 'current-project-node', 'cell_geometry_at_slice': geometry,
              'subcell_size_at_slice_mm': [v / count for v, count in zip(geometry['size_abc_mm'], ijk)] if geometry else None,
              'topology_sha256': str(request.get('topology_sha256') or ''),
              'pieces': entries, 'cells': total_cells, 'subcells_on': total_on,
              'bytes': len(data), 'bin_sha256': hashlib.sha256(data).hexdigest(),
              'gray_sha256': gray_sha.hexdigest(),
              'created_at': datetime.now().isoformat(timespec='seconds'),
              'note': '输出灰度（窗口／曲线／黑白端／筛除后）的 subcell 径向展开；'
                      '不是已核实的厂家加工文件，导出器另行显化。'}
    header_path = out_dir / (block + '.l2.json')
    tmp = header_path.with_suffix('.json.part')
    tmp.write_text(json.dumps(header, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    tmp.replace(header_path)
    return {'block': block, 'pieces': len(entries), 'cells': total_cells,
            'subcells_on': total_on, 'bytes': len(data)}


def list_blocks(project_dir):
    """列出工程里已有的 l2 产物；只读头文件，不读 bin。"""
    out = []
    for header_path in sorted((Path(project_dir) / 'blocks').glob('*.l2.json')):
        try:
            doc = json.loads(header_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if doc.get('schema') != SCHEMA:
            continue
        out.append({'block': doc.get('block'), 'ijk': doc.get('ijk', doc.get('sub')),
                    'geometry_known': doc.get('cell_geometry_at_slice') is not None,
                    'cells': doc.get('cells'), 'subcells_on': doc.get('subcells_on'),
                    'bytes': doc.get('bytes'), 'created_at': doc.get('created_at')})
    return {'blocks': out}
