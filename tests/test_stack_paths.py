"""栈路径表：把层号从各种命名里认出来。

这张表是"换一种命名"的唯一入口。加错一行，一整类模型的层会全落进 globals，
画出来是一排横条而不是柱子——所以每种命名都要有一条断言钉住。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_topology_gguf as bt  # noqa: E402


class StackPathTests(unittest.TestCase):
    def check(self, name, want):
        self.assertEqual(bt.split_name(name), want, name)

    def test_llama_cpp_text(self):
        self.check("blk.7.attn_q.weight", ("text", 7, "attn_q.weight"))
        self.check("blk.0.ffn_down.weight", ("text", 0, "ffn_down.weight"))

    def test_llama_cpp_vision(self):
        self.check("v.blk.3.attn_qkv.weight", ("vision", 3, "attn_qkv.weight"))
        self.check("v.patch_embd.weight", ("text", None, "v.patch_embd.weight"))

    def test_bert_family(self):
        # attention.self.query / output.dense 会被归一化成表认识的 attn_q / ffn_down：
        # 不归一化的话，bert 的 FFN 会整个掉进 generic 的 other 槽。
        self.check("encoder.layer.0.attention.self.query.weight",
                   ("encoder", 0, "attn_q.weight"))
        self.check("encoder.layer.11.output.dense.weight",
                   ("encoder", 11, "ffn_down.weight"))

    def test_bert_with_backbone_prefix(self):
        # HF 原生 BERT 的键带 bert./roberta. 前缀，不能因为多一层就认不出
        self.check("bert.encoder.layer.0.attention.self.query.weight",
                   ("encoder", 0, "attn_q.weight"))
        self.check("roberta.encoder.layer.3.output.dense.weight",
                   ("encoder", 3, "ffn_down.weight"))

    def test_vit_not_stolen_by_generic_encoder(self):
        # 通用 encoder 规则带可选前缀，必须让 vit. 先命中，否则视觉塔被归成文本编码器
        self.assertEqual(
            bt.split_name("vit.encoder.layer.0.attention.attention.query.weight")[0], "vision")
        self.assertEqual(
            bt.split_name("model.vision_model.encoder.layers.0.x")[0], "vision")

    def test_t5_and_whisper(self):
        # T5 的层内还有一层 sublayer 索引，整体作为 role 保留
        self.check("encoder.block.1.layer.0.SelfAttention.q.weight",
                   ("encoder", 1, "layer.0.SelfAttention.q.weight"))
        self.check("decoder.blocks.2.attn.q.weight", ("decoder", 2, "attn.q.weight"))

    def test_bart(self):
        self.check("model.encoder.layers.0.self_attn.q_proj.weight",
                   ("encoder", 0, "attn_q.weight"))
        self.check("model.decoder.layers.0.self_attn.k_proj.weight",
                   ("decoder", 0, "attn_k.weight"))

    def test_hf_native_decoder(self):
        # HF 的 self_attn.q_proj 会被归一化成表认识的 attn_q
        self.check("model.layers.5.self_attn.q_proj.weight",
                   ("text", 5, "attn_q.weight"))

    def test_role_aliases(self):
        # 归一化本身：同一个模型从 GGUF 与 safetensors 进来要落到同一个角色名
        self.assertEqual(bt.normalize_role("self_attn.o_proj.weight"), "attn_output.weight")
        self.assertEqual(bt.normalize_role("mlp.down_proj.weight"), "ffn_down.weight")
        self.assertEqual(bt.normalize_role("input_layernorm.weight"), "attn_norm.weight")
        self.assertEqual(bt.normalize_role("post_attention_layernorm.weight"), "ffn_norm.weight")
        self.assertEqual(bt.normalize_role("lm_head.weight"), "output.weight")
        # GGUF 自己的名字不能被改
        self.assertEqual(bt.normalize_role("attn_q.weight"), "attn_q.weight")

    def test_gpt2(self):
        self.check("transformer.h.11.attn.c_attn.weight", ("text", 11, "attn.c_attn.weight"))

    def test_vit(self):
        # attention.attention.query 会被归一化成 attn_q；层号与塔仍是 vision
        self.check("vit.encoder.layer.3.attention.attention.query.weight",
                   ("vision", 3, "attn_q.weight"))

    def test_wav2vec(self):
        self.check("wav2vec2.encoder.layers.4.attention.q_proj.weight",
                   ("encoder", 4, "attention.q_proj.weight"))

    def test_globals_and_malformed(self):
        # 无层张量：塔标 text、层号 None
        self.check("token_embd.weight", ("text", None, "token_embd.weight"))
        # 层号不是数字：整条不认，回落为全局，不能把错的名字硬拆
        self.check("blk.abc.x", ("text", None, "blk.abc.x"))

    def test_patterns_do_not_overlap(self):
        # model.layers.N 与 model.encoder.layers.N 不能互相抢
        self.assertEqual(bt.split_name("model.encoder.layers.0.x")[0], "encoder")
        self.assertEqual(bt.split_name("model.layers.0.x")[0], "text")


class TowerSummaryTests(unittest.TestCase):
    def lay(self, n):
        return {i: {"x.weight": f"x.{i}"} for i in range(n)}

    def test_no_stack(self):
        main, notes = bt.tower_summary({})
        self.assertEqual(main, "text")
        self.assertIn("未识别到层栈", notes[0])

    def test_single_tower(self):
        main, notes = bt.tower_summary({"text": self.lay(32)})
        self.assertEqual(main, "text")
        self.assertEqual(notes, ["text（32 层）"])

    def test_multi_tower_reports_extra(self):
        main, notes = bt.tower_summary({"text": self.lay(32), "vision": self.lay(27)})
        self.assertEqual(main, "text")
        self.assertIn("vision 27 层", notes[0])
        # 必须一行说清“还有别的塔、但没排布”，不能只报数量
        self.assertIn("仅排布 text", notes[0])

    def test_encoder_decoder_without_text(self):
        # whisper：只有 encoder/decoder，取层数最多的那个作主塔
        main, notes = bt.tower_summary({"encoder": self.lay(12), "decoder": self.lay(6)})
        self.assertEqual(main, "encoder")
        self.assertIn("decoder 6 层", notes[0])
        self.assertIn("仅排布 encoder", notes[0])

    def test_text_wins_over_bigger_tower(self):
        # 有 text 塔时就以 text 为主，哪怕别的塔更大
        main, _ = bt.tower_summary({"text": self.lay(4), "vision": self.lay(40)})
        self.assertEqual(main, "text")


if __name__ == "__main__":
    unittest.main(verbosity=2)
