"""slice2 核心的单元测试：径向序列、展开、bit 打包往返、量化统计。"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import slice2 as s2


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

    def test_ijk_keywords_and_non_integer_counts(self):
        order = s2.fill_order(i=2, j=3, k=4)
        self.assertEqual(len(order), 24)
        self.assertEqual(len(s2.expand_all(np.array([1.0]), i=2, j=3, k=4)), 3)
        for dims in ((2.5, 3, 4), (True, 3, 4)):
            with self.assertRaises(ValueError):
                s2.fill_order(*dims)

    def test_rejects_bad_dims(self):
        with self.assertRaises(ValueError):
            s2.fill_order(0, 2, 2)
        with self.assertRaises(ValueError):
            s2.fill_order(2, 2, 65)


class ExpandTests(unittest.TestCase):
    def test_gray_zero_vanishes(self):
        self.assertEqual(int(s2.expand_cell(0.0, 4, 4, 4).sum()), 0)

    def test_gray_one_fills_all(self):
        self.assertEqual(int(s2.expand_cell(1.0, 4, 4, 4).sum()), 64)

    def test_count_matches_round(self):
        for g in (0.1, 0.25, 0.37, 0.5, 0.73, 0.9):
            self.assertEqual(int(s2.expand_cell(g, 4, 4, 4).sum()),
                             int(round(g * 64)), msg=f"g={g}")

    def test_filled_positions_are_the_innermost(self):
        # g=1/64 时只打 fill order 的第一个位置
        order = s2.fill_order(4, 4, 4)
        out = s2.expand_cell(1 / 64, 4, 4, 4)
        self.assertEqual(int(out.sum()), 1)
        self.assertEqual(int(np.flatnonzero(out)[0]), int(order[0]))

    def test_out_of_range_rejected(self):
        with self.assertRaises(ValueError):
            s2.expand_cell(1.5, 4, 4, 4)
        with self.assertRaises(ValueError):
            s2.expand_cell(-0.1, 4, 4, 4)


class PackingTests(unittest.TestCase):
    def test_roundtrip(self):
        rng = np.random.default_rng(7)
        cells = rng.integers(0, 2, size=(97, 64)).astype(np.uint8)
        packed = s2.pack_bits(cells, 64)
        self.assertEqual(len(packed), 97 * 8)               # 64 bit = 8 字节
        self.assertTrue(np.array_equal(s2.unpack_bits(packed, 97, 64), cells))

    def test_radial_selection_packs_spatial_xyz_indices(self):
        order = s2.fill_order(4, 4, 4)
        bits = s2.expand_cell(1 / 64, 4, 4, 4)
        packed = s2.pack_bits(bits[None], 64)
        index = int(order[0])
        expected = bytearray(8)
        expected[index // 8] = 1 << (7 - index % 8)
        self.assertEqual(packed, bytes(expected))

    def test_odd_bit_count_roundtrip(self):
        cells = np.array([[1, 0, 1, 1, 0, 0]], dtype=np.uint8)
        packed = s2.pack_bits(cells, 6)
        self.assertEqual(len(packed), 1)                    # ceil(6/8)=1 字节
        self.assertTrue(np.array_equal(s2.unpack_bits(packed, 1, 6), cells))

    def test_rejects_nonbinary(self):
        with self.assertRaises(ValueError):
            s2.pack_bits(np.array([[2, 0]], dtype=np.uint8), 2)


class BatchTests(unittest.TestCase):
    def test_expand_all_matches_single(self):
        gray = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
        packed = s2.expand_all(gray, 4, 4, 4)
        cells = s2.unpack_bits(packed, 5, 64)
        for i, g in enumerate(gray):
            self.assertTrue(np.array_equal(cells[i], s2.expand_cell(float(g), 4, 4, 4)))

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
