# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""导入 UI 隔离交互检查：不启动服务、不读权重、不操作真实工程；需用户授权运行。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'prototype/editor_ux/20261122-055413-124110'


class ImportUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel='msedge', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width': 1280, 'height': 960})
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on('pageerror', lambda err: self.errors.append(str(err)))
        # 只载入工作区 DOM 和导入脚本；不建立三维编辑器、不发真实网络请求。
        html = (BUNDLE / 'index.html').read_text(encoding='utf-8')
        html = re.sub(r'<script\b[^>]*>.*?</script>|<link\b[^>]*>', '', html, flags=re.S)
        self.page.set_content(html)
        self.page.add_style_tag(content=(BUNDLE / 'assets/base.css').read_text(encoding='utf-8'))
        self.page.add_style_tag(content=(BUNDLE / 'assets/import.css').read_text(encoding='utf-8'))
        self.page.add_style_tag(content=(BUNDLE / 'assets/workspace.css').read_text(encoding='utf-8'))
        self.page.add_script_tag(content=(BUNDLE / 'assets/workspace.js').read_text(encoding='utf-8'))
        self.page.add_script_tag(content=(BUNDLE / 'assets/import_ui.js').read_text(encoding='utf-8'))
        self.page.evaluate('''() => {
          window.calls=[];window.dirty=false;window.allow=true;
          window.report={status:'ready',errors:[],warnings:[],components:[],checks:['fixture'],tensors:[]};
          window.reply={session:'s1',report};
          window.ws=new UXWorkspaces();
          window.ui=new UXImportUI({project:()=>({dir:'old-project'}),isDirty:()=>dirty,show:()=>ws.select('model'),
            message:t=>window.message=t,connect:async()=>{},confirm:async()=>allow,
            api:async(path,body)=>{calls.push({path,body});
              if(path==='/api/models')return {models:[]};
              if(path==='/api/import/inspect')return reply;
              if(path==='/api/import/create')throw Error('测试提交已捕获，禁止页面导航');
              if(path.endsWith('/cancel'))return {state:'cancelling'};
              return {};}});
          ws.onChange=name=>{if(name==='model')ui.open();};
        }''')
        self.page.evaluate('ui.open()')
        self.page.select_option('#new-source', 'path')
        self.page.fill('#new-path', 'fixture/model.safetensors')
        self.page.fill('#new-name', 'fresh')

    def test_check_then_create_and_input_change_invalidates(self):
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.page.click('#new-inspect')
        self.page.wait_for_function('ui.session === "s1" && !ui.busy')
        self.assertFalse(self.page.is_disabled('#new-ok'))
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/import/create")'))
        self.page.fill('#new-path', 'different/model.safetensors')
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.assertIsNone(self.page.evaluate('ui.session'))
        self.assertEqual(self.errors, [])

    def test_dirty_decline_does_not_create(self):
        self.page.click('#new-inspect'); self.page.wait_for_function('!ui.busy')
        self.page.evaluate('dirty=true;allow=false')
        self.page.click('#new-ok'); self.page.wait_for_function('!ui.busy')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/import/create")'))

    def test_submit_uses_checked_session_and_expected_project(self):
        self.page.click('#new-inspect'); self.page.wait_for_function('!ui.busy')
        self.page.click('#new-ok'); self.page.wait_for_function('!ui.busy')
        sent = self.page.evaluate('calls.find(c=>c.path==="/api/import/create").body')
        self.assertEqual(sent, {'session': 's1', 'name': 'fresh', 'expected_project': 'old-project'})

    def test_choose_file_set_is_not_auto_merged(self):
        self.page.evaluate('reply={session:null,report:{...report,status:"choose",choose_role:"text",root:"fixture",candidates:[{id:"a.safetensors",format:"safetensors",files:["a.safetensors"]},{id:"b.safetensors",format:"safetensors",files:["b.safetensors"]}]}}')
        self.page.click('#new-inspect'); self.page.wait_for_function('!ui.busy')
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.page.select_option('#new-candidate', 'b.safetensors')
        self.assertEqual(self.page.evaluate('ui.inputs().source'), {'path': 'fixture', 'selection': 'b.safetensors'})

    def test_cancel_ignores_late_inspection_response(self):
        self.page.evaluate('ui.c.api=(path,body)=>path==="/api/import/inspect"?new Promise(resolve=>window.late=resolve):Promise.resolve({})')
        self.page.click('#new-inspect'); self.page.wait_for_function('typeof late === "function"')
        self.page.click('#new-cancel')
        self.page.evaluate('late({session:"late",report})')
        self.assertIsNone(self.page.evaluate('ui.session'))
        self.assertFalse(self.page.evaluate('ui.busy'))
        self.assertFalse(self.page.evaluate('document.getElementById("workspace-model").hidden'))

    def test_cancel_late_download_start_sends_job_cancel(self):
        self.page.select_option('#new-source', 'cloud')
        self.page.evaluate('''() => {
          ui.resolved={id:'resolved'};ui.options([{id:'main.gguf',format:'gguf',files:['main.gguf']}]);
          document.getElementById('new-candidate').value='main.gguf';ui.sync();
          ui.c.api=(path,body)=>{calls.push({path,body});return path.endsWith('/download')?new Promise(resolve=>window.startLate=resolve):Promise.resolve({state:'cancelling'});};
        }''')
        self.page.click('#new-download'); self.page.wait_for_function('typeof startLate === "function"')
        self.page.click('#new-cancel'); self.page.evaluate('startLate({id:"late-job"})')
        self.page.wait_for_function('calls.some(c=>c.path==="/api/import/hf/jobs/late-job/cancel")')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/import/create")'))

    def test_workspace_roundtrip_keeps_form_and_checked_session(self):
        self.page.click('#new-inspect'); self.page.wait_for_function('!ui.busy')
        before = self.page.evaluate('calls.length')
        self.page.click('#workspace-tab-editor')
        self.assertTrue(self.page.evaluate('document.getElementById("workspace-model").hidden'))
        self.page.click('#workspace-tab-model')
        self.assertEqual(self.page.input_value('#new-path'), 'fixture/model.safetensors')
        self.assertEqual(self.page.input_value('#new-name'), 'fresh')
        self.assertEqual(self.page.evaluate('ui.session'), 's1')
        self.assertEqual(self.page.evaluate('calls.length'), before)
        self.assertFalse(self.page.is_disabled('#new-ok'))

    def test_hidden_editor_is_inert_and_tabs_support_keyboard(self):
        self.assertTrue(self.page.evaluate('document.getElementById("workspace-editor").inert'))
        self.page.focus('#workspace-tab-model'); self.page.keyboard.press('ArrowRight')
        self.assertEqual(self.page.evaluate('ws.current'), 'editor')
        self.assertTrue(self.page.evaluate('document.getElementById("workspace-model").inert'))
        self.page.keyboard.press('Home')
        self.assertEqual(self.page.evaluate('ws.current'), 'model')
        self.assertEqual(self.page.get_attribute('#workspace-tab-model', 'aria-selected'), 'true')

    def test_switching_workspace_does_not_cancel_pending_inspection(self):
        self.page.evaluate('ui.c.api=(path,body)=>path==="/api/import/inspect"?new Promise(resolve=>window.late=resolve):Promise.resolve({})')
        self.page.click('#new-inspect'); self.page.wait_for_function('typeof late === "function"')
        self.page.click('#workspace-tab-editor')
        self.assertTrue(self.page.evaluate('ui.busy'))
        self.page.evaluate('late({session:"s2",report})')
        self.page.wait_for_function('!ui.busy')
        self.page.click('#workspace-tab-model')
        self.assertEqual(self.page.evaluate('ui.session'), 's2')
        self.assertFalse(self.page.is_disabled('#new-ok'))


if __name__ == '__main__':
    unittest.main()
