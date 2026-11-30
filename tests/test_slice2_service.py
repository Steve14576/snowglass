# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3"]
# ///
"""slice2_service 单元测试：写盘、盘点、校验与灰度边界。不起 HTTP 服务、不读权重。"""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import slice2 as s2
import slice2_service as svc

TOPO = {"blocks": [{"id": "L0.a"}, {"id": "V1.b"}], "geometry_only": [{"id": "mtp"}]}


def gray_of(values):
    return base64.b64encode(np.array(values, dtype=np.uint8).tobytes()).decode()


class WriteBlockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, **over):
        base = {"block": "L0.a", "ijk": [4, 4, 4], "topology_sha256": "t0",
                "pieces": [{"tensor": "blk.0", "name": "权重", "grid": [2, 2, 2],
                            "gray": gray_of([0, 255, 128, 0, 64, 255, 0, 10])}]}
        base.update(over)
        return base

    def test_write_and_list_roundtrip(self):
        result = svc.write_block(self.dir, TOPO, self.request())
        self.assertEqual(result["block"], "L0.a")
        self.assertEqual(result["cells"], 8)
        self.assertEqual(result["pieces"], 1)
        # 期望打点数 = Σ round(g·64)，g = 原值/255
        expected = int(sum(round(v / 255 * 64) for v in [0, 255, 128, 0, 64, 255, 0, 10]))
        self.assertEqual(result["subcells_on"], expected)
        header = json.loads((self.dir / "blocks" / "L0.a.l2.json").read_text(encoding="utf-8"))
        self.assertEqual(header["schema"], "snowglass.slice2.v1")
        self.assertEqual(header["ijk"], [4, 4, 4])
        self.assertEqual(header["bit_order"], "xyz-lexicographic-z-fast-msb-first")
        self.assertEqual(header["pieces"][0]["offset"], 0)
        data = (self.dir / "blocks" / "L0.a.l2.bin").read_bytes()
        self.assertEqual(len(data), result["bytes"])
        import hashlib
        self.assertEqual(header["bin_sha256"], hashlib.sha256(data).hexdigest())
        # 展开内容可逆：解包后 1 的个数与统计一致
        unpacked = s2.unpack_bits(data, 8, 64)
        self.assertEqual(int(unpacked.sum()), expected)
        listing = svc.list_blocks(self.dir)
        self.assertEqual([b["block"] for b in listing["blocks"]], ["L0.a"])

    def test_gray_zero_vanishes_and_one_fills(self):
        result = svc.write_block(self.dir, TOPO, self.request(
            pieces=[{"tensor": "t", "name": "n", "grid": [2, 2, 2], "gray": gray_of([0] * 8)}]))
        self.assertEqual(result["subcells_on"], 0)
        self.assertEqual((self.dir / "blocks" / "L0.a.l2.bin").read_bytes(), bytes(result["bytes"]))
        result = svc.write_block(self.dir, TOPO, self.request(
            pieces=[{"tensor": "t", "name": "n", "grid": [2, 2, 2], "gray": gray_of([255] * 8)}]))
        unpacked = s2.unpack_bits((self.dir / "blocks" / "L0.a.l2.bin").read_bytes(), 8, 64)
        self.assertEqual(int(unpacked.sum()), 8 * 64)

    def test_offsets_accumulate_across_pieces(self):
        pieces = [{"tensor": f"t{i}", "name": "n", "grid": [2, 2, 2], "gray": gray_of([255] * 8)}
                  for i in range(3)]
        result = svc.write_block(self.dir, TOPO, self.request(pieces=pieces))
        header = json.loads((self.dir / "blocks" / "L0.a.l2.json").read_text(encoding="utf-8"))
        offsets = [p["offset"] for p in header["pieces"]]
        self.assertEqual(offsets, [0, header["pieces"][0]["bytes"],
                                   header["pieces"][0]["bytes"] * 2])
        self.assertEqual(result["pieces"], 3)

    def test_rejects_unknown_block_and_bad_payload(self):
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(block="../evil"))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(block="nope"))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(ijk=[4, 4]))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(pieces=[]))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(
                pieces=[{"tensor": "t", "name": "n", "grid": [2, 2, 2], "gray": gray_of([255] * 7)}]))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(
                pieces=[{"tensor": "t", "name": "n", "grid": [2, 2, 65], "gray": gray_of([255] * 260)}]))
        # 写失败后不留半成品
        self.assertFalse((self.dir / "blocks").exists())

    def test_abc_metadata_does_not_change_occupancy(self):
        geometry = {"size_abc_mm": [.02, .04, .08], "orientation_xyzw": [0, 0, 0, 1],
                    "centers_matrix_mm": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 2, 3, 4, 1],
                    "coordinateSystem": "snowglass.xyz-z-up.v1", "center_order": "x-major-y-middle-z-fast"}
        request = self.request(cell_geometry=geometry)
        request["pieces"][0]["region"] = {"min": [-.5, -.5, -.5], "size": [1, 1, 1]}
        first = svc.write_block(self.dir, TOPO, request, expected_topology_sha="t0")
        binary = (self.dir / "blocks" / "L0.a.l2.bin").read_bytes()
        header = json.loads((self.dir / "blocks" / "L0.a.l2.json").read_text(encoding="utf-8"))
        self.assertEqual(header["subcell_size_at_slice_mm"], [.005, .01, .02])
        self.assertEqual(header["cell_geometry_at_slice"], geometry)
        self.assertEqual(header["pieces"][0]["region"], request["pieces"][0]["region"])
        geometry["size_abc_mm"] = [.03, .06, .12]
        second = svc.write_block(self.dir, TOPO, request)
        self.assertEqual((self.dir / "blocks" / "L0.a.l2.bin").read_bytes(), binary)
        self.assertEqual(first["subcells_on"], second["subcells_on"])
        current = json.loads((self.dir / "blocks" / "L0.a.l2.json").read_text(encoding="utf-8"))
        self.assertEqual(current["cell_geometry_at_slice"]["size_abc_mm"], [.03, .06, .12])
        self.assertEqual(current["geometry_binding"], "current-project-node")

    def test_ijk_changes_only_expansion_and_supports_legacy_sub(self):
        request = self.request(ijk=[2, 3, 4])
        result = svc.write_block(self.dir, TOPO, request)
        self.assertEqual(result["bytes"], 8 * 3)
        legacy = self.request(); legacy["sub"] = legacy.pop("ijk")
        svc.write_block(self.dir, TOPO, legacy)
        self.assertEqual(svc.list_blocks(self.dir)["blocks"][0]["ijk"], [4, 4, 4])
        self.assertFalse(svc.list_blocks(self.dir)["blocks"][0]["geometry_known"])
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(sub=[1, 1, 1]))

    def test_bad_geometry_and_topology_leave_no_artifacts(self):
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(), expected_topology_sha="different")
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(cell_geometry={"size_abc_mm": [0, 1, 1]}))
        with self.assertRaises(ValueError):
            svc.write_block(self.dir, TOPO, self.request(ijk=[True, 4, 4]))
        self.assertFalse((self.dir / "blocks").exists())

    def test_list_accepts_old_headers_without_rewriting(self):
        path = self.dir / "blocks"; path.mkdir()
        file = path / "legacy.l2.json"
        original = json.dumps({"schema": svc.SCHEMA, "block": "L0.a", "sub": [3, 4, 5]})
        file.write_text(original, encoding="utf-8")
        self.assertEqual(svc.list_blocks(self.dir)["blocks"][0]["ijk"], [3, 4, 5])
        self.assertEqual(file.read_text(encoding="utf-8"), original)

    def test_geometry_only_block_accepted(self):
        result = svc.write_block(self.dir, TOPO, self.request(block="mtp"))
        self.assertEqual(result["block"], "mtp")

    def test_list_ignores_foreign_files(self):
        svc.write_block(self.dir, TOPO, self.request())
        (self.dir / "blocks" / "junk.json").write_text("{}", encoding="utf-8")
        listing = svc.list_blocks(self.dir)
        self.assertEqual(len(listing["blocks"]), 1)


if __name__ == "__main__":
    unittest.main()
