"""二级切片核心：cell（灰度）→ subcell（0/1）的展开与 bit 打包。

设计见 docs/project_format.md §6.4。要点：
- 每个 cell 展开成 a·b·c 个 subcell，值只有 0/1（打点/不打点）。
- 灰度用 subcell 的疏密承载：g → 打前 round(g·a·b·c) 个。
- 填充顺序是**径向序列**（确定性，无随机）：子格中心到 cell 中心的
  欧氏距离（各方向按自身边长归一化），同壳层按坐标字典序。
- 全局 Bayer 明确不做（运算量）；策略入口留在这里，后续可加。
"""
import numpy as np


def fill_order(a: int, b: int, c: int) -> np.ndarray:
    """径向填充序列：返回长度 a·b·c 的索引数组，第 k 个是最该先打的子格。

    距离用归一化坐标（每方向除以自身边长），所以 a≠b≠c 时
    等距面是椭球，点簇形状匹配 cell 形状而不是各向异性条纹。
    同壳层（距离相同）按 (x,y,z) 字典序，保证确定性、可复现。
    """
    if min(a, b, c) < 1 or max(a, b, c) > 64:
        raise ValueError("subcell 边长须为 1–64 的整数")
    # 子格中心在 [0,1] 内：坐标 (i+.5)/a 等；归一化后以 cell 中心为原点
    xs = (np.arange(a) + .5) / a - .5
    ys = (np.arange(b) + .5) / b - .5
    zs = (np.arange(c) + .5) / c - .5
    x, y, z = np.meshgrid(xs, ys, zs, indexing="ij")
    dist = np.sqrt(x * x + y * y + z * z).ravel()
    # lexsort：先按距离，再按展平索引（即 x 主序字典序）破平局
    order = np.lexsort((np.arange(dist.size), dist))
    return order.astype(np.int32)


def expand_cell(gray: float, a: int, b: int, c: int,
                order: np.ndarray | None = None) -> np.ndarray:
    """单个 cell → a·b·c 个 0/1（按 fill order 索引序排列，便于 bit 打包）。

    gray=0 → 全 0（cell 完全消失，与一级 mask=0 行为一致）；
    gray=1 → 全 1。中间值按 round(g·n) 取前 k 个。
    """
    n = a * b * c
    if not 0.0 <= gray <= 1.0:
        raise ValueError(f"灰度须在 [0,1]：{gray}")
    if order is None:
        order = fill_order(a, b, c)
    k = int(round(gray * n))
    out = np.zeros(n, dtype=np.uint8)
    if k > 0:
        out[order[:k]] = 1
    return out


def pack_bits(cells: np.ndarray, bits_per_cell: int) -> bytes:
    """把 N 个 cell 的 0/1 数组（形状 [N, bits_per_cell]）按 bit 打包。

    每 cell 占 ceil(bits/8) 字节，高位在前；字节内 bit 顺序 = fill order 索引序。
    选 n=4（64 bit）时每 cell 正好 8 字节。
    """
    if cells.ndim != 2 or cells.shape[1] != bits_per_cell:
        raise ValueError(f"期望形状 [N,{bits_per_cell}]，得到 {cells.shape}")
    if not np.isin(cells, (0, 1)).all():
        raise ValueError("subcell 值只能是 0 或 1")
    nbytes = (bits_per_cell + 7) // 8
    packed = np.zeros((cells.shape[0], nbytes), dtype=np.uint8)
    for bit in range(bits_per_cell):
        if cells[:, bit].any():
            packed[:, bit // 8] |= (cells[:, bit].astype(np.uint8) << (7 - bit % 8))
    return packed.tobytes()


def unpack_bits(data: bytes, n_cells: int, bits_per_cell: int) -> np.ndarray:
    """pack_bits 的逆操作；校验/调参时用，不进主链路。"""
    nbytes = (bits_per_cell + 7) // 8
    raw = np.frombuffer(data, dtype=np.uint8).reshape(n_cells, nbytes)
    out = np.zeros((n_cells, bits_per_cell), dtype=np.uint8)
    for bit in range(bits_per_cell):
        out[:, bit] = (raw[:, bit // 8] >> (7 - bit % 8)) & 1
    return out


def expand_all(gray: np.ndarray, a: int, b: int, c: int) -> bytes:
    """一批 cell 的灰度（0–1 float）→ 打包好的 subcell 字节流。"""
    order = fill_order(a, b, c)
    n = a * b * c
    cells = np.zeros((gray.size, n), dtype=np.uint8)
    k = np.round(np.clip(gray, 0.0, 1.0) * n).astype(np.int32)
    # 向量化：按 k 分组批量填，避免逐 cell 循环
    for kk in np.unique(k):
        rows = np.nonzero(k == kk)[0]
        if kk > 0:
            cells[np.ix_(rows, order[:kk])] = 1
    return pack_bits(cells, n)


def density(gray: np.ndarray, a: int, b: int, c: int) -> np.ndarray:
    """派生统计量：每 cell 展开后的点密度（= round(g·n)/n）。

    它不是存储形态——存储是 0/1 的 subcell；这个函数只用于
    校验、统计和 UI 显示。
    """
    n = a * b * c
    return np.round(np.clip(gray, 0.0, 1.0) * n) / n
