"""二级切片核心：cell（灰度）→ subcell（0/1）的展开与 bit 打包。

设计见 docs/project_format.md §6.4。要点：
- 每个 cell 展开成 i·j·k 个 subcell，值只有 0/1（打点/不打点）。
- 灰度用 subcell 的疏密承载：g → 打前 round(g·i·j·k) 个。
- 填充顺序是**径向序列**（确定性，无随机）：子格中心到 cell 中心的
  欧氏距离（各方向按自身边长归一化），同壳层按坐标字典序。
- 径向与二进制共用 bit 容器；实心 cell 使用每格一个 uint8 尺寸比例，容器分离。
- 全局 Bayer 明确不做（运算量）；策略入口留在这里，后续可加。

本模块是打包的唯一实现：全系统只有 pack() 一条产出 bit 流的路径，
预览、导出与缓存读到的都是同一份字节。
"""
import numpy as np

IJK_LIMIT = 64


def valid_ijk(ijk):
    return (isinstance(ijk, (list, tuple)) and len(ijk) == 3
            and all(type(v) is int and 1 <= v <= IJK_LIMIT for v in ijk))


def fill_order(i: int, j: int, k: int) -> np.ndarray:
    """径向填充序列：返回长度 i·j·k 的索引数组，排序第 r 项是第 r 个该打的子格。

    距离用归一化坐标（每方向除以自身边长），所以 i≠j≠k 时
    等距面是椭球，点簇形状匹配 cell 形状而不是各向异性条纹。
    同壳层（距离相同）按 (x,y,z) 字典序，保证确定性、可复现。
    """
    if not valid_ijk((i, j, k)):
        raise ValueError("subcell 数量 i/j/k 须为 1–%d 的整数" % IJK_LIMIT)
    # 子格中心在 [0,1] 内：坐标 (索引+.5)/对应轴数量；归一化后以 cell 中心为原点
    xs = (np.arange(i) + .5) / i - .5
    ys = (np.arange(j) + .5) / j - .5
    zs = (np.arange(k) + .5) / k - .5
    x, y, z = np.meshgrid(xs, ys, zs, indexing="ij")
    dist = np.sqrt(x * x + y * y + z * z).ravel()
    # lexsort：先按距离，再按展平索引（即 x 主序字典序）破平局
    order = np.lexsort((np.arange(dist.size), dist))
    return order.astype(np.int32)


def pack(gray, ijk):
    """一批 cell 的灰度（0–1 float）→ (打包 bit 流, 打点总数)。

    有界缓冲实现：按占用数分组批量填，不分配 cell数×subcell数 的全量矩阵。
    每 cell 占 ceil(n/8) 字节，xyz 字典序 z 最快、字节高位在前。
    """
    if not valid_ijk(ijk):
        raise ValueError("subcell 数量 i/j/k 须为 1–%d 的整数" % IJK_LIMIT)
    i, j, k = ijk
    n = i * j * k
    stride = (n + 7) // 8
    gray = np.asarray(gray, dtype=np.float64)
    counts = np.rint(np.clip(gray, 0.0, 1.0) * n).astype(np.int64)
    output = np.empty((len(gray), stride), dtype=np.uint8)
    order = fill_order(i, j, k)
    for count in np.unique(counts):
        bits = np.zeros(n, dtype=np.uint8)
        if count > 0:
            bits[order[:count]] = 1
        output[counts == count] = np.packbits(bits)
    return output.tobytes(), int(counts.sum())


def pack_binary(gray, ijk):
    """一 subcell 一 bit：n=i·j·k 个位置编码 2^n 个灰度档位，高位在前。

    这是数据编码，不是视觉密度编码；相邻灰度会整组翻位。返回值与 pack()
    使用同一 bit 格序，预览和 PLY/OBJ 导出器无需第二套位置实现。
    """
    if not valid_ijk(ijk):
        raise ValueError("subcell 数量 i/j/k 须为 1–%d 的整数" % IJK_LIMIT)
    n = int(np.prod(ijk)); stride = (n + 7) // 8
    gray = np.clip(np.asarray(gray, dtype=np.float64), 0.0, 1.0)
    levels = (1 << n) - 1
    # 大整数 levels 先乘 float 会把 2^n-1 圆成 2^n；逐值钳回合法灰度上限。
    values = np.array([min(levels, max(0, round(float(v) * levels))) for v in gray], dtype=object)
    output = np.empty((len(gray), stride), dtype=np.uint8); on = 0
    for row, value in enumerate(values):
        number = int(value)
        # 高位占格序最前；非整字节时低位补零。int.to_bytes 避免逐 bit Python 内循环。
        packed = (number << (stride * 8 - n)).to_bytes(stride, 'big')
        output[row] = np.frombuffer(packed, dtype=np.uint8)
        on += number.bit_count()
    return output.tobytes(), on


def pack_solid(gray):
    """实心 cell：每格一个尺寸字节，0=无实体，255=完整 a/b/c。"""
    gray = np.clip(np.asarray(gray, dtype=np.float64), 0.0, 1.0)
    values = np.rint(gray * 255).astype(np.uint8)
    return values.tobytes(), int(np.count_nonzero(values))


def unpack_bits(data: bytes, n_cells: int, bits_per_cell: int) -> np.ndarray:
    """pack() 的逐 cell 逆操作；校验/调参/测试用，不进主链路。"""
    nbytes = (bits_per_cell + 7) // 8
    raw = np.frombuffer(data, dtype=np.uint8).reshape(n_cells, nbytes)
    out = np.zeros((n_cells, bits_per_cell), dtype=np.uint8)
    for bit in range(bits_per_cell):
        out[:, bit] = (raw[:, bit // 8] >> (7 - bit % 8)) & 1
    return out


def density(gray: np.ndarray, i: int, j: int, k: int) -> np.ndarray:
    """派生统计量：每 cell 展开后的点密度（= round(g·n)/n）。

    它不是存储形态——存储是 0/1 的 subcell；这个函数只用于
    校验、统计和 UI 显示。
    """
    n = i * j * k
    return np.round(np.clip(gray, 0.0, 1.0) * n) / n
