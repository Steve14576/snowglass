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

    def test_bert_post_norm_order(self):
        """bert 是 post-norm：表里必须声明 mixer→norm1→ffn→norm2 的 seq。

        四槽默认顺序是 norm1→mixer→norm2→ffn；不写 seq 就会把两个 LN 排到
        与真实语义相反的位置。这条断言就钉住“表能声明顺序”这个能力。
        """
        if not have("bert-tiny"):
            self.skipTest("bert-tiny 未下载")
        doc = self.build("bert-tiny")
        by_id = {b["id"]: b for b in doc["blocks"]}
        order = [by_id["L00.mixer.q"]["seq"], by_id["L00.post_attn_norm"]["seq"],
                 by_id["L00.up"]["seq"], by_id["L00.post_ffn_norm"]["seq"]]
        self.assertEqual(order, [0, 1, 2, 3])

    def test_qwen_has_no_seq(self):
        """没声明 seq 的架构不能凭空多出字段，否则 topology sha 会变。"""
        if not have("llama-tiny"):
            self.skipTest("llama-tiny 未下载")
        doc = self.build("llama-tiny")
        self.assertFalse(any("seq" in b for b in doc["blocks"]))

    def test_missing_slot_in_a_layer_warns(self):
        """自检 3：某层缺了 ffn 槽。照画，但报告里必须点名哪一层缺什么。

        只报“缺槽”，不报“块数不同”——qwen 的 linear/full 交替、
        t5 decoder 的 cross 都是合法设计，报了只会变成噪音。
        """
        import json
        import tempfile

        import numpy as np
        from safetensors.numpy import save_file

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "config.json").write_text(json.dumps({"model_type": "synthetic"}), encoding="utf-8")
            f16 = np.float16
            save_file({
                "model.layers.0.attn_q.weight": np.zeros((16, 16), f16),
                "model.layers.0.ffn_down.weight": np.zeros((16, 16), f16),
                "model.layers.1.attn_q.weight": np.zeros((16, 16), f16),
                "model.embed_tokens.weight": np.zeros((10, 16), f16),
            }, str(folder / "model.safetensors"))
            args = Namespace(gguf=folder, mmproj=None, profile="generic",
                             compare=None, output=None)
            bt.build(args)

        notes = " ".join(bt.LAST_NOTES)
        self.assertIn("层间不一致", notes)
        self.assertIn("L1", notes)
        self.assertIn("ffn", notes)

    def test_layer_width_mismatch_warns(self):
        """L4 第二档：命名像层栈、但层宽差很大。照画，但要标出比例。

        真实世界里这一档目前没有样本（CNN 的命名进不来），所以现场造一个：
        两层结构相同、尺寸差 5 倍（参数量差 25 倍）。
        """
        import json
        import tempfile

        import numpy as np
        from safetensors.numpy import save_file

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "config.json").write_text(json.dumps({"model_type": "synthetic"}), encoding="utf-8")
            f16 = np.float16
            save_file({
                "model.layers.0.attn_q.weight": np.zeros((64, 64), f16),
                "model.layers.0.ffn_down.weight": np.zeros((64, 64), f16),
                "model.layers.1.attn_q.weight": np.zeros((320, 320), f16),
                "model.layers.1.ffn_down.weight": np.zeros((320, 320), f16),
                "model.embed_tokens.weight": np.zeros((100, 64), f16),
            }, str(folder / "model.safetensors"))
            args = Namespace(gguf=folder, mmproj=None, profile="generic",
                             compare=None, output=None)
            doc = bt.build(args)

        self.assertEqual(doc["model"]["n_layers"], 2)
        self.assertNotIn("no_stack", doc["model"], "有层号就不该标 no_stack")
        ratio = doc["model"].get("layer_width_ratio")
        self.assertIsNotNone(ratio, "层宽差 25 倍必须写出警告字段")
        self.assertGreater(ratio, 4)

    def test_cnn_degrades_not_fails(self):
        """CNN 没有我们意义的“层栈”：不拒绝，但要标 no_stack，张量仍全吸收。

        拒绝会把“里面有哪些张量”一起关在门外；静默当成功又会让散块看起来像柱。
        所以选降级：能列出所有块，但明确说不能画柱。
        """
        if not have("resnet18"):
            self.skipTest("resnet18 未下载")
        doc = self.build("resnet18")
        self.assertTrue(doc["model"].get("no_stack"), "CNN 应该被标为无层栈")
        self.assertEqual(doc["model"]["n_layers"], 0)
        self.assert_fully_absorbed(doc, "resnet18")

    def test_moe_parallel_and_router(self):
        """MoE 的专家是一个 3D 张量（第 0 维 = 专家数），不拆块但要标 parallel。"""
        if not have("mixtral-tiny"):
            self.skipTest("mixtral-tiny 未下载")
        doc = self.build("mixtral-tiny")
        ids = {b["id"]: b for b in doc["blocks"]}
        self.assertIn("L00.router", ids)
        self.assertEqual(ids["L00.experts_up"].get("parallel"), 4)
        self.assertEqual(ids["L00.experts_down"].get("parallel"), 4)
        self.assert_fully_absorbed(doc, "mixtral-tiny")

    def test_moe_with_shared_expert(self):
        """Qwen2-MoE 除路由专家外还有一组共享专家 + 共享门控。"""
        if not have("qwen2moe-tiny"):
            self.skipTest("qwen2moe-tiny 未下载")
        doc = self.build("qwen2moe-tiny")
        ids = {b["id"] for b in doc["blocks"]}
        self.assertIn("L00.shared", ids)
        self.assertIn("L00.shared_router", ids)
        self.assert_fully_absorbed(doc, "qwen2moe-tiny")

    def test_t5_dual_tower(self):
        """T5 的 encoder / decoder 两个塔都要画出来，块 id 带 E/D 前缀。

        以前只排布一个塔，另一个只写进报告；现在两塔都成块，
        layout 靠前缀把它们分到左右两列。
        """
        if not have("t5-small"):
            self.skipTest("t5-small 未下载")
        doc = self.build("t5-small")
        self.assertEqual(doc["model"]["architecture"], "t5")
        ids = [b["id"] for b in doc["blocks"]]
        self.assertTrue(any(i.startswith("EL") for i in ids), "encoder 塔没有块")
        self.assertTrue(any(i.startswith("DL") for i in ids), "decoder 塔没有块")
        # decoder 每层多一个 cross-attention
        self.assertTrue(any(i.endswith(".cross") for i in ids), "decoder 的 cross-attn 没成块")
        self.assert_fully_absorbed(doc, "t5-small")


if __name__ == "__main__":
    unittest.main(verbosity=2)
