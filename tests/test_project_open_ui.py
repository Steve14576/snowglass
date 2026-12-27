# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""打开模型双模式 UI 隔离检查；需用户明确授权后运行，不访问真实服务。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'prototype/editor_ux/20261122-055413-124110'


class ProjectOpenUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        html = (BUNDLE / 'index.html').read_text(encoding='utf-8')
        html = re.sub(r'<script\b[^>]*>.*?</script>|<link\b[^>]*>', '', html, flags=re.S)
        self.page.set_content(html)
        self.page.add_script_tag(content=(BUNDLE / 'assets/project_open.js').read_text(encoding='utf-8'))
        self.page.evaluate('''() => {
          window.calls=[];window.dirty=false;window.allow=true;window.openedCount=0;window.legacyCount=0;window.importCount=0;
          window.fixtureProjects=[
            {name:'inside',dir:'fixture/inside.snowglass',kind:'snowglass.project.v1',available:true,models:['Qwen'],modified_at:'2026-01-01T01:02:03',missing_sources:[],ready:{topology:true,manifest:true,provenance:true,tensors:12}},
            {name:'outside',dir:'D:/elsewhere/outside.snowglass',kind:'snowglass.project.v1',available:true,external:true,opened_at:'2026-01-02T01:02:03',models:['BERT'],missing_sources:[{model:'m1',role:'text',path:'old.gguf'}],ready:{topology:true,manifest:true,provenance:true,tensors:8}},
            {name:'gone',dir:'D:/gone.snowglass',kind:null,available:false,error:'工程目录不存在',missing_sources:[],ready:{}}
          ];
          window.ui=new UXProjectOpen({
            project:()=>({open:true,dir:'fixture/inside.snowglass'}),
            api:async(path,body)=>{calls.push({path,body});
              if(path==='/api/projects')return {projects:fixtureProjects};
              if(path==='/api/project/inspect')return {project:{name:'custom',dir:body.path,kind:'snowglass.project.v1',available:true,models:['Custom'],missing_sources:[],ready:{topology:true,tensors:1}}};
              return {};},
            isDirty:()=>dirty,confirm:async()=>allow,connect:async()=>{},show:()=>{},import:()=>{importCount++;},
            opened:async()=>{openedCount++;},legacy:()=>{legacyCount++;}
          });
        }''')

    def test_parallel_modes_share_page_without_open_dialog(self):
        self.assertEqual(self.page.locator('#new-project').inner_text(), '打开模型')
        self.assertEqual(self.page.locator('#open-dialog').count(), 0)
        self.page.click('#model-mode-import-tab')
        self.assertTrue(self.page.is_visible('#new-form'))
        self.assertFalse(self.page.is_visible('#model-mode-existing'))
        self.assertEqual(self.page.evaluate('importCount'), 1)
        self.page.click('#model-mode-existing-tab')
        self.page.wait_for_function('document.querySelectorAll(".project-choice").length===3')
        self.assertTrue(self.page.is_visible('#model-mode-existing'))
        self.assertFalse(self.page.is_visible('#new-form'))

    def test_selection_changes_details_without_opening(self):
        self.page.evaluate('ui.load()')
        self.page.wait_for_function('document.querySelectorAll(".project-choice").length===3')
        self.assertIn('inside', self.page.locator('#project-detail').inner_text())
        self.page.locator('.project-choice').nth(1).click()
        self.assertIn('D:/elsewhere/outside.snowglass', self.page.locator('#project-detail').inner_text())
        self.assertIn('一级 8 份', self.page.locator('#project-detail').inner_text())
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/project/open")'))
        self.assertEqual(self.page.evaluate('openedCount'), 0)

    def test_path_inspection_then_explicit_open(self):
        self.page.evaluate('ui.load()')
        self.page.wait_for_function('ui.projects.length===3')
        self.page.fill('#open-path', 'D:/custom/work.snowglass')
        self.page.click('#open-path-ok')
        self.page.wait_for_function('ui.selected?.name==="custom"')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/project/open")'))
        self.page.click('#open-selected')
        self.page.wait_for_function('openedCount===1')
        sent = self.page.evaluate('calls.find(c=>c.path==="/api/project/open").body')
        self.assertEqual(sent, {'path': 'D:/custom/work.snowglass'})

    def test_dirty_decline_sends_no_open_request(self):
        self.page.evaluate('ui.load()')
        self.page.wait_for_function('ui.projects.length===3')
        self.page.evaluate('dirty=true;allow=false')
        self.page.click('#open-selected')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/project/open")'))
        self.assertEqual(self.page.evaluate('openedCount'), 0)

    def test_legacy_json_is_separate(self):
        self.page.evaluate('ui.load()')
        self.page.wait_for_function('ui.selected!==null')
        self.page.click('#open-local')
        self.assertEqual(self.page.evaluate('legacyCount'), 1)
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/project/open")'))

    def test_missing_source_relink_payload(self):
        self.page.evaluate('ui.renderProject({open:true,missing_sources:[{model:"m1",role:"text",path:"old/model.gguf"}]})')
        self.assertTrue(self.page.is_visible('#source-warning'))
        self.page.fill('#source-warning input', 'D:/moved/model.gguf')
        self.page.click('#source-warning button')
        self.page.wait_for_function('openedCount===1')
        sent = self.page.evaluate('calls.find(c=>c.path==="/api/project/relink-source").body')
        self.assertEqual(sent, {'model_id': 'm1', 'role': 'text', 'path': 'D:/moved/model.gguf'})


if __name__ == '__main__':
    unittest.main()
