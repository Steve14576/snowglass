# /// script
# requires-python = ">=3.12"
# ///
"""界面说明分层静态回归；不启动浏览器，不验证视觉。"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'prototype/editor_ux/20261122-055413-124110'


class UICopyTests(unittest.TestCase):
    def text(self, name):
        return (BUNDLE / name).read_text(encoding='utf-8')

    def test_development_history_left_default_ui(self):
        content = '\n'.join(self.text(name) for name in (
            'index.html', 'assets/inspector.js', 'assets/annotation_ui.js'))
        for phrase in ('原探路配方', '旧自动标签已移除', 'ModelScope · 待接', '不是另行拍板'):
            self.assertNotIn(phrase, content)

    def test_help_is_registered_and_loaded_before_inspector(self):
        html = self.text('index.html')
        self.assertLess(html.index('assets/property_help.js'), html.index('assets/inspector.js'))
        help_text = self.text('assets/property_help.js')
        for key in ('transform', 'slice', 'encoding', 'gray', 'cell', 'subcell', 'labels', 'machine'):
            self.assertIn(key + '(', help_text)

    def test_repeated_scope_and_effect_lines_stay_collapsed(self):
        inspector = self.text('assets/inspector.js')
        self.assertNotIn('写入所选 ${this.ids.length}', inspector)
        self.assertNotIn("source.append(document.createElement('br'),impact)", inspector)
        self.assertIn("source.title=full+'\\n'+EFFECTS", inspector)
        self.assertIn("summary.title='修改值才建立本地覆盖", inspector)

    def test_essential_states_and_warnings_remain(self):
        inspector = self.text('assets/inspector.js')
        for phrase in ('缺匹配统计时需执行一级切片', '未核实参照，不代表可辨灰阶或加工安全',
                       '厚度 0 不生成；灰度 0 保留几何但不显影', '所选对象的容量不同',
                       '不等于爆点数'):
            self.assertIn(phrase, inspector)
        self.assertIn('隐藏时不显示、不切片、不导出', inspector)

    def test_import_progress_and_errors_remain(self):
        importer = self.text('assets/import_ui.js')
        for phrase in ('正在下载所选文件', '下载完成，请检查模型包', '检查未通过', '取消请求未送达'):
            self.assertIn(phrase, importer)


if __name__ == '__main__':
    unittest.main()
