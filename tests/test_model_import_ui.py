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
        self.page.add_script_tag(content=(BUNDLE / 'assets/import_view.js').read_text(encoding='utf-8'))
        self.page.add_script_tag(content=(BUNDLE / 'assets/import_browser.js').read_text(encoding='utf-8'))
        self.page.add_script_tag(content=(BUNDLE / 'assets/import_presentation.js').read_text(encoding='utf-8'))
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
        self.page.fill('#new-path', 'fixture/model.safetensors')

    def check(self):
        self.page.click('#new-inspect'); self.page.wait_for_function('!ui.busy')
        if self.page.is_visible('#new-name'):
            self.page.fill('#new-name', 'fresh')

    def test_check_then_create_and_input_change_invalidates(self):
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.page.click('#new-inspect')
        self.page.wait_for_function('ui.session === "s1" && !ui.busy')
        self.page.fill('#new-name', 'fresh')
        self.assertFalse(self.page.is_disabled('#new-ok'))
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/import/create")'))
        self.page.fill('#new-path', 'different/model.safetensors')
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.assertIsNone(self.page.evaluate('ui.session'))
        self.assertEqual(self.errors, [])

    def test_dirty_decline_does_not_create(self):
        self.check()
        self.page.evaluate('dirty=true;allow=false')
        self.page.click('#new-ok'); self.page.wait_for_function('!ui.busy')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path==="/api/import/create")'))

    def test_submit_uses_checked_session_and_expected_project(self):
        self.check()
        self.page.click('#new-ok'); self.page.wait_for_function('!ui.busy')
        sent = self.page.evaluate('calls.find(c=>c.path==="/api/import/create").body')
        self.assertEqual(sent, {'session': 's1', 'name': 'fresh', 'expected_project': 'old-project'})

    def test_choose_file_set_is_not_auto_merged(self):
        self.page.evaluate('reply={session:null,report:{...report,status:"choose",choose_role:"text",root:"fixture",candidates:[{id:"a.safetensors",format:"safetensors",files:["a.safetensors"]},{id:"b.safetensors",format:"safetensors",files:["b.safetensors"]}]}}')
        self.check()
        self.assertTrue(self.page.is_disabled('#new-ok'))
        self.page.locator('.import-package').nth(1).get_by_role('button', name='选为模型主体').click()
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
        self.page.click('#import-online')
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
        self.check()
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
        self.page.fill('#new-name', 'fresh')
        self.assertEqual(self.page.evaluate('ui.session'), 's2')
        self.assertFalse(self.page.is_disabled('#new-ok'))

    def test_hf_search_repository_and_package_selection_use_real_contract(self):
        self.page.click('#import-online')
        self.page.evaluate('''() => {
          const candidates=[{id:'main.gguf',format:'gguf',files:['main.gguf'],bytes:100,file_details:[{name:'main.gguf',size:100,role:'weight',present:true}]},
            {id:'mmproj.gguf',format:'gguf',files:['mmproj.gguf'],bytes:40,file_details:[{name:'mmproj.gguf',size:40,role:'weight',present:true}]}];
          ui.c.api=async(path,body)=>{calls.push({path,body});
            if(path.endsWith('/search'))return {items:[{repo:'org/model',downloads:7,formats:['gguf']}],next:null,note:'官方接口测试'};
            if(path.endsWith('/resolve'))return {id:'r1',repo:'org/model',commit:'abc',candidates,repository:{repo:'org/model',downloads:7},files:candidates.flatMap(c=>c.file_details)};
            return {};};
        }''')
        self.page.fill('#hf-query', 'model'); self.page.click('#hf-search')
        self.page.wait_for_selector('.import-repo')
        self.page.click('.import-repo'); self.page.wait_for_function('ui.resolved && !ui.busy')
        self.assertIn('org/model', self.page.inner_text('#import-repository'))
        self.page.locator('.import-package').nth(0).get_by_role('button', name='选为模型主体').click()
        self.page.locator('.import-package').nth(1).get_by_role('button', name='选择为视觉附件').click()
        self.assertEqual(self.page.input_value('#new-candidate'), 'main.gguf')
        self.assertEqual(self.page.input_value('#new-vision-candidate'), 'mmproj.gguf')
        self.assertIn('2 个去重文件', self.page.inner_text('.import-selection'))
        self.page.locator('[data-format-target="package-format"] [data-format="safetensors"]').click()
        self.assertEqual(self.page.locator('.import-package').count(), 0)
        self.assertIn('2 个去重文件', self.page.inner_text('.import-selection'))
        self.assertEqual(self.page.input_value('#new-vision-candidate'), 'mmproj.gguf')
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path.endsWith("/download")||c.path.endsWith("/create"))'))
        self.assertEqual(self.errors, [])

    def test_changed_search_ignores_late_results(self):
        self.page.click('#import-online')
        self.page.evaluate('ui.c.api=(path,body)=>new Promise(resolve=>window.searchLate=resolve)')
        self.page.fill('#hf-query', 'old'); self.page.click('#hf-search')
        self.page.wait_for_function('typeof searchLate === "function"')
        self.page.fill('#hf-query', 'new')
        self.page.evaluate('searchLate({items:[{repo:"org/old"}],next:"old-page"})')
        self.assertNotIn('org/old', self.page.inner_text('#hf-results'))
        self.assertTrue(self.page.is_disabled('#hf-next'))

    def test_check_report_lazy_hierarchy_and_file_origin(self):
        self.page.evaluate('''() => {
          report={...report,assessment:{integrity:{status:'checked',note:'字节布局'},architecture:{status:'degraded',note:'规则推导'},readability:{status:'available',note:'未验数值'}},
            tensors:[{name:'model.layers.7.q.weight',shape:[2,2],dtype:'F32',arranged:true,readable:true,file_path:'fixture/model.safetensors',blocks:['L07.q']}],
            structure:{semantics:'不是计算图',towers:[{component:'text',tower:'text',architecture:'llama',detected_layers:1,expected_layers:{count:8,field:'num_hidden_layers'},tensors:1,layers:[{index:7,tensor_count:1,blocks:[{id:'L07.q',label:'Q',tensor_indexes:[0]}]}]}]}};
          reply={session:'s1',report};
        }''')
        self.check()
        self.assertIn('文件完整性 · 已检查', self.page.inner_text('#new-report'))
        self.assertEqual(self.page.locator('.import-tensor').count(), 0)
        self.page.locator('#new-report summary').filter(has_text='实识别 1 层').click()
        self.page.locator('#new-report summary').filter(has_text='层 7').click()
        self.page.locator('#new-report summary').filter(has_text='L07.q').click()
        self.assertIn('fixture/model.safetensors', self.page.inner_text('.import-tensor'))
        self.assertIn('8 层', self.page.inner_text('#new-report'))
        self.assertEqual(self.errors, [])

    def test_empty_detail_and_creation_follow_phase_not_static_form(self):
        self.assertFalse(self.page.is_visible('#new-name'))
        self.assertFalse(self.page.is_visible('#new-ok'))
        self.page.fill('#new-path', '')
        self.assertTrue(self.page.is_visible('#import-detail-empty'))
        self.assertFalse(self.page.is_visible('#import-action-dock'))
        self.page.fill('#new-path', 'fixture/model.safetensors')
        self.assertTrue(self.page.is_visible('#new-inspect'))
        self.assertFalse(self.page.is_visible('#new-name'))
        self.check()
        self.assertTrue(self.page.is_visible('#new-name'))
        self.assertTrue(self.page.is_visible('#new-ok'))
        self.assertFalse(self.page.is_visible('#new-inspect'))
        self.assertEqual(self.page.get_attribute('#import-steps [data-step="4"]', 'aria-current'), 'step')

    def test_sources_are_tabs_and_catalogue_note_does_not_leak(self):
        self.page.click('#import-online')
        self.assertEqual(self.page.get_attribute('#import-online', 'aria-selected'), 'true')
        self.assertFalse(self.page.is_visible('#new-path'))
        self.assertFalse(self.page.evaluate('document.getElementById("import-manual").open'))
        self.assertNotIn('本机清单已更新', self.page.inner_text('#new-note'))
        self.page.click('#import-local')
        self.page.wait_for_function('!ui.busy')
        self.assertEqual(self.page.get_attribute('#import-local', 'aria-selected'), 'true')
        self.assertTrue(self.page.is_visible('#new-path'))
        self.assertFalse(self.page.is_visible('#hf-browser'))

    def test_old_service_capability_blocks_search_with_clear_instruction(self):
        self.page.click('#import-online')
        self.page.evaluate('ui.browser.reset();ui.c.connect=async()=>({kind:"snowglass.slice1-service.v1"});calls=[]')
        self.page.fill('#hf-query', 'model'); self.page.click('#hf-search')
        self.page.wait_for_function('!ui.browser.loading')
        self.assertIn('接口过旧', self.page.inner_text('#hf-note'))
        self.assertIn('重启', self.page.inner_text('#hf-note'))
        self.assertFalse(self.page.evaluate('calls.some(c=>c.path.endsWith("/search"))'))

    def test_pagination_previous_next_and_cap(self):
        self.page.click('#import-online')
        self.page.evaluate('''() => {
          ui.c.api=async(path,body)=>{calls.push({path,body});
            if(!body.page&&!body.previous)return {items:[{repo:"org/p1"}],next:"p2",previous:null,page:1,max_results:100};
            if(body.page==="p2")return {items:[{repo:"org/p2"}],next:null,previous:"p1",page:2,max_results:100};
            if(body.page==="p1")return {items:[{repo:"org/p1"}],next:"p2",previous:null,page:1,max_results:100};
            return {items:[]};};
        }''')
        self.page.fill('#hf-query', 'model'); self.page.click('#hf-search')
        self.page.wait_for_selector('.import-repo')
        self.assertEqual(self.page.inner_text('#hf-page'), '第 1 页')
        self.assertTrue(self.page.is_disabled('#hf-prev'))
        self.page.click('#hf-next')
        self.page.wait_for_function('document.querySelector("#hf-page").textContent === "第 2 页"')
        self.assertIn('org/p2', self.page.inner_text('#hf-results'))
        self.page.click('#hf-prev')
        self.page.wait_for_function('document.querySelector("#hf-page").textContent === "第 1 页"')
        self.assertIn('org/p1', self.page.inner_text('#hf-results'))
        self.assertEqual(self.page.evaluate('calls.findLast(c=>c.body.page==="p1").body.previous'), 'p2')
        self.page.select_option('#hf-max', '50')
        self.page.wait_for_function('!ui.browser.loading')
        self.assertEqual(self.page.evaluate('calls.at(-1).body.max_results'), 50)
        self.assertEqual(self.page.evaluate('ui.browser.history.length'), 0)

    def test_main_package_selection_can_be_cleared_without_losing_candidates(self):
        self.page.click('#import-online')
        self.page.evaluate('''() => {
          ui.resolved={id:'resolved',repo:'org/model',commit:'abc',candidates:[{id:'main.gguf',format:'gguf',files:['main.gguf']}]};
          ui.options(ui.resolved.candidates);
          document.getElementById('new-candidate').value='main.gguf';
          document.getElementById('new-vision-candidate').value='main.gguf';
          ui.session='checked';ui.report={status:'ready'};ui.downloaded={source:{path:'fixture'}};
        }''')
        self.page.get_by_role('button', name='取消选择').click()
        self.assertEqual(self.page.input_value('#new-candidate'), '')
        self.assertEqual(self.page.input_value('#new-vision-candidate'), '')
        self.assertIsNone(self.page.evaluate('ui.session'))
        self.assertIsNone(self.page.evaluate('ui.downloaded'))
        self.assertTrue(self.page.is_disabled('#new-download'))
        self.assertEqual(self.page.locator('.import-package').count(), 1)
        self.assertFalse(self.page.is_visible('#import-detail-empty'))
        self.assertTrue(self.page.get_by_role('button', name='选为模型主体').is_visible())


if __name__ == '__main__':
    unittest.main()
