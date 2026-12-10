"""slice2 核心的单元测试：径向序列、pack 打包、往返、与朴素参考实现逐位一致。"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import slice2 as s2


def naive_bits(gray, ijk):
    """朴素参考实现：全量矩阵 + 逐位置填 1。与 pack() 必须逐位一致。"""
    i, j, k = ijk
    n = i * j * k
    order = s2.fill_order(i, j, k)
    counts = np.rint(np.clip(gray, 0.0, 1.0) * n).astype(np.int64)
    cells = np.zeros((len(gray), n), dtype=np.uint8)
    for row, count in enumerate(counts):
        if count > 0:
            cells[row, order[:count]] = 1
    return cells


class FillOrderTests(unittest.TestCase):
    def test_order_is_permutation(self):
        order = s2.fill_order(4, 4, 4)
        self.assertEqual(sorted(order.tolist()), list(range(64)))

    def test_starts_at_center_for_cube(self):
        # 4×4×4 的中心没有正好居中的子格；最近的是 8 个角心位，
        # 第一个必须属于这 8 个（距中心 0.25·√3）而不是表面层。
        order = s2.fill_order(4, 4, 4)
        first = np.unravel_index(int(order[0]), (4, 4, 4))
        self.assertIn(first, {(1, 1, 1), (1, 1, 2), (1, 2, 1), (2, 1, 1),
                              (1, 2, 2), (2, 1, 2), (2, 2, 1), (2, 2, 2)})

    def test_anisotropic_starts_on_long_axis_center(self):
        # 4×4×2：z 只有 2 层，归一化后 z 方向的坐标是 ±0.25，
        # x/y 的最内层是 ±0.25，所以第一层是"两层全要、x/y 取内圈"。
        order = s2.fill_order(4, 4, 2)
        first = np.unravel_index(int(order[0]), (4, 4, 2))
        self.assertEqual(first[2] in (0, 1), True)          # z 两层都有候选
        self.assertIn(first[0], (1, 2))                     # x 内圈
        self.assertIn(first[1], (1, 2))                     # y 内圈

    def test_deterministic(self):
        self.assertTrue(np.array_equal(s2.fill_order(3, 5, 2), s2.fill_order(3, 5, 2)))

    def test_ijk_keywords(self):
        order = s2.fill_order(i=2, j=3, k=4)
        self.assertEqual(len(order), 24)

    def test_rejects_bad_dims(self):
        for dims in ((0, 2, 2), (2, 2, 65), (2.5, 3, 4), (True, 3, 4)):
            with self.assertRaises(ValueError):
                s2.fill_order(*dims)
        with self.assertRaises(ValueError):
            s2.pack(np.zeros(4), (0, 2, 2))
        self.assertFalse(s2.valid_ijk([2, 2]))
        self.assertFalse(s2.valid_ijk([2, 2, 2.0]))


class PackTests(unittest.TestCase):
    def test_gray_zero_vanishes_and_one_fills(self):
        data, on = s2.pack(np.array([0.0, 1.0]), (4, 4, 4))
        self.assertEqual(on, 64)
        bits = s2.unpack_bits(data, 2, 64)
        self.assertEqual(int(bits[0].sum()), 0)
        self.assertEqual(int(bits[1].sum()), 64)

    def test_count_matches_round(self):
        gray = np.array([0.1, 0.25, 0.37, 0.5, 0.73, 0.9])
        _, on = s2.pack(gray, (4, 4, 4))
        self.assertEqual(on, sum(int(round(g * 64)) for g in gray))

    def test_filled_positions_are_the_innermost(self):
        # g=1/64 时只打 fill order 的第一个位置
        order = s2.fill_order(4, 4, 4)
        data, _ = s2.pack(np.array([1 / 64]), (4, 4, 4))
        bits = s2.unpack_bits(data, 1, 64)
        self.assertEqual(int(bits.sum()), 1)
        self.assertEqual(int(np.flatnonzero(bits[0])[0]), int(order[0]))

    def test_out_of_range_clipped_not_rejected(self):
        # pack 的输入来自服务端已验证的灰度；越界值按界处理而不是抛错。
        data, on = s2.pack(np.array([-0.5, 1.5]), (2, 2, 2))
        self.assertEqual(on, 8)
        bits = s2.unpack_bits(data, 2, 8)
        self.assertEqual(int(bits[0].sum()), 0)
        self.assertEqual(int(bits[1].sum()), 8)

    def test_roundtrip_non_multiple_of_eight(self):
        # 3×3×2 = 18 bit → 3 字节，验证末尾补位不破坏位序。
        rng = np.random.default_rng(11)
        gray = rng.random(97)
        data, on = s2.pack(gray, (3, 3, 2))
        self.assertEqual(len(data), 97 * 3)
        counts = np.rint(np.clip(gray, 0, 1) * 18).astype(int)
        self.assertEqual(on, int(counts.sum()))
        bits = s2.unpack_bits(data, 97, 18)
        order = s2.fill_order(3, 3, 2)
        for row, count in enumerate(counts):
            self.assertEqual(int(bits[row].sum()), int(count))
            # 径向序列不按展平索引单调；逐位对照填充集合本身。
            self.assertEqual({int(i) for i in np.flatnonzero(bits[row])},
                             {int(i) for i in order[:count]})

    def test_matches_naive_reference_bit_for_bit(self):
        # 打包唯一实现的关键断言：分组批量填与逐位置填产出同一字节流。
        rng = np.random.default_rng(7)
        for ijk in ((4, 4, 4), (3, 3, 2), (2, 3, 5)):
            gray = rng.random(53)
            data, _ = s2.pack(gray, ijk)
            n = ijk[0] * ijk[1] * ijk[2]
            expected = np.packbits(naive_bits(gray, ijk), axis=1).tobytes()
            self.assertEqual(data, expected, msg=str(ijk))

    def test_binary_uses_one_bit_per_subcell(self):
        gray = np.array([0, 31 / 63, 32 / 63, 1.0])
        data, on = s2.pack_binary(gray, (2, 3, 1))
        bits = s2.unpack_bits(data, 4, 6)
        np.testing.assert_array_equal(bits, [[0,0,0,0,0,0], [0,1,1,1,1,1], [1,0,0,0,0,0], [1,1,1,1,1,1]])
        self.assertEqual(on, 12)

    def test_binary_64_positions_do_not_overflow(self):
        data, on = s2.pack_binary(np.array([0.0, 0.5, 1.0]), (4, 4, 4))
        bits = s2.unpack_bits(data, 3, 64)
        self.assertEqual(len(data), 24)
        self.assertEqual(bits.sum(axis=1).tolist(), [0, 1, 64])
        self.assertEqual(int(bits[1, 0]), 1)
        self.assertEqual(on, 65)

    def test_solid_scale_bytes_preserve_zero_and_full(self):
        data, on = s2.pack_solid(np.array([0.0, 0.5, 1.0]))
        self.assertEqual(list(data), [0, 128, 255])
        self.assertEqual(on, 2)

    def test_radial_selection_packs_spatial_xyz_indices(self):
        order = s2.fill_order(4, 4, 4)
        data, _ = s2.pack(np.array([1 / 64]), (4, 4, 4))
        index = int(order[0])
        expected = bytearray(8)
        expected[index // 8] = 1 << (7 - index % 8)
        self.assertEqual(data, bytes(expected))


class DensityTests(unittest.TestCase):
    def test_density_matches_counts(self):
        gray = np.array([0.0, 0.37, 1.0])
        d = s2.density(gray, 4, 4, 4)
        self.assertTrue(np.allclose(d, np.array([0.0, round(0.37 * 64) / 64, 1.0])))

    def test_volume_estimate(self):
        # 623 万 cell（文档 §6.2 口径）× 8 字节 ≈ 50 MB
        total = 6_230_000 * 8
        self.assertLess(total, 60 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
