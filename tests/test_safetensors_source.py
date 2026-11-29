"""safetensors 适配器：只读 header 就能张出拓扑。

四个 tiny 模型按需下载（scripts/fetch_hf_tiny.py），没有就跳过。
判据不是"块数等于某个数"（表会变），而是三条硬约束：
  1. 每个张量都被吸收（或明确属于未排布塔）
  2. 有层栈，层数与 config 一致
  3. 多塔时主塔之外必须写进报告
"""
import sys
import unittest
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_topology_gguf as bt  # noqa: E402
from safetensors_source import SafetensorsSet  # noqa: E402

MODELS = ROOT / "data" / "models"


def have(name: str) -> bool:
    folder = MODELS / name
    return folder.is_dir() and any(folder.glob("*.safetensors"))


class SafetensorsSourceTests(unittest.TestCase):
    def test_header_only(self):
        """header 里就该有全部张量与形状，不需要读数据区。"""
        if not have("bert-tiny"):
            self.skipTest("bert-tiny 未下载")
        s = SafetensorsSet(MODELS / "bert-tiny", "text")
        self.assertEqual(s.kind, "safetensors")
        self.assertEqual(s.arch, "bert")
        self.assertGreater(len(s.items), 10)
        shape = s.items["bert.embeddings.word_embeddings.weight"]["shape"]
        self.assertEqual(len(shape), 2)
        self.assertTrue(all(d > 0 for d in shape))

    def test_bad_folder_rejected(self):
        with self.assertRaises((FileNotFoundError, NotADirectoryError)):
            SafetensorsSet(MODELS / "__不存在__", "text")


class SafetensorsTopologyTests(unittest.TestCase):
    """跑完整的 build()：适配器 → 栈路径 → 归类 → 自检。"""

    def build(self, name):
        args = Namespace(gguf=MODELS / name, mmproj=None, profile="generic",
                         compare=None, output=None)
        return bt.build(args)

    def assert_fully_absorbed(self, doc, model):
        blocks = doc["blocks"]
        self.assertGreater(len(blocks), 5, model)
        total = sum(len(b["tensors"]) for b in blocks)
        self.assertEqual(total, doc["model"]["tensor_count"], f"{model}: 块内张量数与声明不符")
        # 每个张量只出现一次
        names = [t["gguf"] for b in blocks for t in b["tensors"]]
        self.assertEqual(len(names), len(set(names)), f"{model}: 有张量被重复吸收")

    def test_llama_hf_naming(self):
        """model.layers.N + self_attn.q_proj 必须能被归一化成表认识的名字。"""
        if not have("llama-tiny"):
            self.skipTest("llama-tiny 未下载")
        doc = self.build("llama-tiny")
        self.assertEqual(doc["model"]["architecture"], "llama")
        self.assertEqual(doc["model"]["n_layers"], 2)
        self.assert_fully_absorbed(doc, "llama-tiny")
        ids = {b["id"] for b in doc["blocks"]}
        self.assertIn("embed", ids)
        self.assertIn("L00.mixer.q", ids)   # 表命中，不是 generic 的 L00.mixer.attn

    def test_bert_prefix(self):
        """bert.encoder.layer.N 带主干前缀，仍要认成层。"""
        if not have("bert-tiny"):
            self.skipTest("bert-tiny 未下载")
        doc = self.build("bert-tiny")
        self.assertEqual(doc["model"]["architecture"], "bert")
        self.assertGreaterEqual(doc["model"]["n_layers"], 2)
        self.assert_fully_absorbed(doc, "bert-tiny")

    def test_vit_naming(self):
        if not have("vit-tiny"):
            self.skipTest("vit-tiny 未下载")
        doc = self.build("vit-tiny")
        self.assertEqual(doc["model"]["architecture"], "vit")
        self.assertEqual(doc["model"]["n_layers"], 12)
        self.assert_fully_absorbed(doc, "vit-tiny")

    def test_t5_dual_tower_reported(self):
        """T5 有 encoder 与 decoder 两个塔：只排布一个，但必须说出来。"""
        if not have("t5-small"):
            self.skipTest("t5-small 未下载")
        doc = self.build("t5-small")
        self.assertEqual(doc["model"]["architecture"], "t5")
        notes = " ".join(bt.LAST_NOTES)
        self.assertIn("仅排布", notes)
        self.assertIn("encoder", notes)
        # 未排布的 encoder 张量不能算作“漏了”
        self.assertNotIn("未被吸收", notes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
