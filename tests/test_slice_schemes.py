# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0", "threadpoolctl>=3,<4", "psutil>=6,<8", "lib3mf==2.5.0", "cadquery-ocp-novtk==8.0.1.1.0", "playwright>=1.50,<2"]
# ///
"""平行切片方案的合成数据回归；不读真实权重、不写现有工程。"""
import copy
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import secondary_cache as cache
import slice_schemes as schemes
import projects
from production_jobs import ProductionJobs
from test_production import fixture_source, run_server, request


class SchemeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'topology.json').write_text('{"blocks":[{"id":"A"}]}', encoding='utf-8')
        self.sha = cache.sha(self.root / 'topology.json')
        self.source = fixture_source(self.sha)

    def tearDown(self):
        self.temp.cleanup()

    def project(self):
        project = projects.Project(self.root)
        model = {'topology_sha256': self.sha, 'nodes': [{'id': 'live'}]}
        project.doc = {'document': {**model, 'slice': {}}}
        project.save()
        return project

    def target(self, project, level=1, mode='new', name='方案 A', primary=None):
        return {'id': 'scheme-' + 'a' * 32, 'level': level, 'mode': mode, 'name': name,
                'scope': 'work', 'scope_ids': ['A'],
                'model': {'topology_sha256': self.sha, 'nodes': []},
                'primary': primary or {'blocks': [], 'tensors': []}, 'geometries': {}, 'l2Signatures': {}}

    def primary_manifest(self):
        (self.root / 'tensors').mkdir(exist_ok=True)
        payload = {'key': 'text:a', 'parts': [{'name': 'main', 'grid': [1, 1, 1], 'counts': [1], 'full': [.5]}]}
        (self.root / 'tensors/a.json').write_text(json.dumps(payload), encoding='utf-8')
        block = {'id': 'A', 'tensors': [{'file': 'text', 'gguf': 'a'}]}
        index = {'key': 'text:a', 'file': 'text', 'name': 'a', 'data_file': 'a.json',
                 'url': '/p/tensors/a.json', 'data_sha256': 'synthetic', 'grid': [1, 1, 1],
                 'sourceConvention': 'gguf', 'extraDiagnostics': False}
        return {'blocks': [block], 'tensors': [index], 'source_run': 'synthetic'}

    def test_primary_scheme_pins_content_and_preserves_live_document(self):
        project = self.project()
        manifest = self.primary_manifest()
        raw = self.target(project, primary=manifest)
        frozen = schemes.freeze(project, raw, self.root / 'unused', 1)
        folder = self.root / 'slice-1'
        folder.mkdir()
        cache.atomic(folder / 'scheme.json', {'project_dir': str(self.root), 'target': frozen})
        cache.atomic(folder / 'status.json', {'state': 'complete'})
        cache.atomic(folder / 'manifest.json', frozen['primary'])
        record = schemes.finish_primary(project, folder, self.root / 'unused')
        self.assertEqual(record['status'], 'complete')
        self.assertEqual(project.doc['document']['nodes'], [{'id': 'live'}])
        url = record['primary']['tensors'][0]['url']
        self.assertTrue(url.startswith('/p/tensors/scheme-'))
        pinned = self.root / url.removeprefix('/p/')
        before = pinned.read_bytes()
        (self.root / 'tensors/a.json').write_text('{"key":"text:a","parts":[{"name":"changed"}]}', encoding='utf-8')
        self.assertEqual(pinned.read_bytes(), before)
        self.assertIsNone(schemes.publish(project, frozen, 'slice-cancelled', 'cancelled', primary=frozen['primary']))
        with self.assertRaisesRegex(ValueError, '同名'):
            schemes.freeze(project, raw, self.root / 'unused', 1)
        replacement = self.target(project, mode='replace', name='ignored', primary=manifest)
        replacement['id'] = 'scheme-' + 'b' * 32
        frozen_replace = schemes.freeze(project, replacement, self.root / 'unused', 1)
        schemes.publish(project, frozen_replace, 'slice-2', 'complete', primary=frozen_replace['primary'])
        self.assertEqual(len(schemes.state(project)['alternatives']), 1)
        self.assertEqual(pinned.read_bytes(), before)

    def test_secondary_publish_records_frozen_text_only_after_success(self):
        project = self.project()
        for mode in ('replace', 'new'):
            target = self.target(project, level=2, mode=mode, name='文字方案')
            target['secondary'] = []
            target['l2Signatures'] = {'A': '冻结权重', 'text-ok': '冻结文字灰度', 'text-failed': '失败输入'}
            secondary = [{'id': 'A', 'owner': 'A', 'kind': 'weight'},
                         {'id': 'text-ok', 'owner': 'text-ok', 'kind': 'glyph'}]
            record = schemes.publish(project, target, 'text-job-' + mode, 'partial', secondary=secondary)
            self.assertEqual(record['l2Signatures']['text-ok'], '冻结文字灰度')
            self.assertNotIn('text-failed', record['l2Signatures'])
            if mode == 'replace':
                self.assertEqual(project.doc['document']['slice']['l2Signatures']['text-ok'], '冻结文字灰度')

    def test_secondary_publishes_idle_glyph_without_cache(self):
        project = self.project()
        target = self.target(project, level=2)
        ids = ['text-ok', 'text-failed', 'text-hidden', 'text-zero']
        target['model']['nodes'] = [{'id': id_, 'type': 'label'} for id_ in ids]
        def signature(id_, active=True, depth=.1, gray=1):
            return json.dumps(['sha', id_, 'solid', 'glyph-v1', active, '文字', 'Microsoft YaHei', 'font-reference.v1', depth, gray], separators=(',', ':'))
        target['l2Signatures'] = {
            'text-ok': signature('text-ok'), 'text-failed': signature('text-failed'),
            'text-hidden': signature('text-hidden', active=False), 'text-zero': signature('text-zero', gray=0)}
        record = schemes.publish(project, target, 'idle-text-job', 'partial', secondary=[{'id': 'text-ok', 'owner': 'text-ok', 'kind': 'glyph'}])
        self.assertEqual(record['l2Signatures']['text-ok'], target['l2Signatures']['text-ok'])
        self.assertEqual(record['l2Signatures']['text-hidden'], target['l2Signatures']['text-hidden'])
        self.assertEqual(record['l2Signatures']['text-zero'], target['l2Signatures']['text-zero'])
        self.assertNotIn('text-failed', record['l2Signatures'])

    def test_secondary_partial_cancel_and_explicit_version(self):
        project = self.project()
        records = []
        jobs = ProductionJobs(lambda job: records.append(schemes.publish(
            project, job['scheme_target'], job['id'], job['state'], secondary=job['result']['versions'])))
        raw = self.target(project, level=2)
        bad = copy.deepcopy(self.source)
        bad['id'] = 'bad'
        bad['parts'][0]['gray64'] = 'bad'
        prepared = jobs.prepare(project, {'action': 'slice2', 'format': None, 'topology_sha256': self.sha,
            'source_ids': ['A', 'bad'], 'document': raw['model'], 'scope': 'work',
            'scheme_target': raw, 'sources': [self.source, bad]})
        ident = prepared['id']
        jobs.plan(ident)
        jobs.start(ident)
        for _ in range(200):
            status = jobs.status(ident)
            if status['state'] not in ('queued', 'running'):
                break
            time.sleep(.01)
        self.assertEqual(status['state'], 'partial', status)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['status'], 'partial')
        reference = records[0]['secondary'][0]
        old = cache.explicit_entry(self.root, reference['id'], reference['source_signature'], self.sha)
        old_bytes = (self.root / old['bin_url'].removeprefix('/p/')).read_bytes()
        changed = copy.deepcopy(self.source)
        changed['ijk'] = [3, 2, 2]
        cache.write_source(self.root, changed)
        self.assertNotEqual(cache.listing(self.root)['sources'][0]['source_signature'], reference['source_signature'])
        self.assertEqual(cache.explicit_entry(self.root, reference['id'], reference['source_signature'], self.sha)['header']['bin_sha256'], old['header']['bin_sha256'])
        self.assertEqual((self.root / old['bin_url'].removeprefix('/p/')).read_bytes(), old_bytes)
        recovered = ProductionJobs()
        recovered.recover(project)
        self.assertIn('primary', recovered.job(ident)['scheme_target'])
        with self.assertRaises(ValueError):
            cache.explicit_entry(self.root, 'A', '0' * 64, self.sha)
        raw_cancel = self.target(project, level=2, name='取消方案')
        cancelled = jobs.prepare(project, {'action': 'slice2', 'format': None, 'topology_sha256': self.sha,
            'source_ids': ['A'], 'document': raw_cancel['model'], 'scope': 'work',
            'scheme_target': raw_cancel, 'sources': [self.source]})
        jobs.cancel(cancelled['id'])
        with self.assertRaises(ValueError):
            jobs.prepare(project, {'action': 'slice2', 'format': None, 'topology_sha256': self.sha,
                'source_ids': ['bad'], 'document': raw['model'], 'scope': 'work',
                'scheme_target': self.target(project, level=2, name='全失败'), 'sources': [bad]})
        self.assertEqual(len(schemes.state(project)['alternatives']), 1)

    def synthetic_project(self):
        project = projects.Project(self.root)
        project.save()
        ref = {'file': 'text', 'gguf': 'a.weight', 'shape': [2, 2], 'qtype': 'F32'}
        block = {'id': 'embed', 'label': 'Synthetic', 'params': 4, 'tensors': [ref]}
        topo = {'model': {'name': 'synthetic', 'architecture': 'synthetic', 'n_layers': 0, 'vision_layers': 0}, 'blocks': [block]}
        def write(path, value):
            path.write_text(json.dumps(value), encoding='utf-8')
        write(self.root / 'topology.json', topo)
        topology = cache.sha(self.root / 'topology.json')
        (self.root / 'tensors').mkdir(exist_ok=True)
        write(self.root / 'manifest.json', {'blocks': [block], 'tensors': [{'key': 'text:a.weight', 'data_file': 'a.json',
            'url': '/p/tensors/a.json', 'data_sha256': 'test-gray', 'sourceConvention': 'gguf',
            'extraDiagnostics': False, 'channel_status': {'full': 'ready'}}]})
        write(self.root / 'provenance.json', {'topology_sha256': topology, 'manifest_sha256': 'synthetic', 'bundle': 'synthetic'})
        write(self.root / 'tensors/a.json', {'key': 'text:a.weight', 'name': 'a.weight', 'packed_sha256': 'synthetic',
            'parts': [{'name': 'main', 'grid': [2, 1, 2], 'counts': [1, 1, 1, 1], 'full': [0, .25, .5, 1]}],
            'windows': {'full': {'low': 0, 'high': 1}}, 'reference_white': 1, 'spectral': {'method': 'direct'}})
        return project

    def test_browser_primary_frozen_preview_and_menu(self):
        from playwright.sync_api import sync_playwright
        project = self.synthetic_project()
        alternative = {'key': 'text:a.weight', 'name': 'a.weight', 'packed_sha256': 'synthetic',
            'parts': [{'name': 'main', 'grid': [2, 1, 2], 'counts': [1, 1, 1, 1], 'full': [1, 1, 1, 1]}],
            'windows': {'full': {'low': 0, 'high': 1}}, 'reference_white': 1, 'spectral': {'method': 'direct'}}
        (self.root / 'tensors/alternative.json').write_text(json.dumps(alternative), encoding='utf-8')
        server, thread, state, token = run_server(project)
        base = 'http://127.0.0.1:' + str(server.server_port)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel='msedge', headless=True)
                page = browser.new_page()
                page.goto(base, wait_until='domcontentloaded')
                page.wait_for_function('window.uxEditor?.production.online')
                def choose_preview(level, value):
                    page.locator('#view-preview' if level == 1 else '#view-secondary').click()
                    page.locator('#preview-options-' + str(level) + ' [data-scheme="' + value + '"]').click()
                page.evaluate('''() => {const u=uxEditor,primary=u.data.snapshot();
                  const pin=i=>{i.url='/p/tensors/alternative.json';i.data_file='alternative.json';};
                  primary.tensors.forEach(pin);for(const [,variants] of primary.providerSnapshot)for(const [,providers] of variants)Object.values(providers).forEach(pin);
                  u.schemes.state.alternatives.push({id:'scheme-'+'a'.repeat(32),level:1,name:'一级备选',status:'complete',
                    model:u.model.snapshot(),primary,secondary:[]});u.schemes.render();}''')
                choose_preview(1, 'scheme-' + 'a' * 32)
                page.wait_for_function("uxEditor.viewMode==='preview' && !uxEditor.previewStatus.load.loading && uxEditor.results[0]?.positive===4")
                self.assertEqual(page.evaluate("uxEditor.results[0].pieces[0].gray.every(v=>v===1)"), True)
                self.assertTrue(page.evaluate('uxEditor.scene.model!==uxEditor.model'))
                choose_preview(1, 'current')
                page.wait_for_function("!uxEditor.previewStatus.load.loading && uxEditor.results[0]?.positive===3")
                self.assertTrue(page.evaluate('uxEditor.scene.model===uxEditor.model'))
                page.locator('#slice-menu-1').click()
                page.locator('#slice-options-1 [data-slice-mode="new"]').click()
                self.assertEqual(page.locator('#slice-1').inner_text(), '一级另切片为')
                page.evaluate('() => {uxEditor.slicing.schemeService=false;uxEditor.slicing.render();}')
                page.locator('#slice-1').click()
                page.wait_for_selector('#scheme-dialog[open]')
                page.locator('#scheme-name').fill('旧后端不应生成')
                page.locator('#scheme-ok').click()
                page.wait_for_function("document.getElementById('status').textContent.includes('后端尚未更新')")
                self.assertEqual(page.evaluate('uxEditor.schemes.state.alternatives.length'), 1)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)

    def test_browser_parallel_choices_and_overwrite(self):
        from playwright.sync_api import sync_playwright
        project = self.synthetic_project()
        server, thread, state, token = run_server(project)
        base = 'http://127.0.0.1:' + str(server.server_port)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel='msedge', headless=True)
                page = browser.new_page(accept_downloads=True, viewport={'width': 2000, 'height': 1253})
                page.set_default_timeout(20000)
                errors, preparations = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda req: preparations.append(json.loads(req.post_data)) if req.url.endswith('/api/production/prepare') else None)
                page.goto(base, wait_until='domcontentloaded')
                page.wait_for_function('window.uxEditor?.production.online')
                def choose_preview(level, value):
                    page.locator('#view-preview' if level == 1 else '#view-secondary').click()
                    page.locator('#preview-options-' + str(level) + ' [data-scheme="' + value + '"]').click()
                page.evaluate('''() => {const m=uxEditor.model;uxEditor.select(['embed']);
                  for(const [k,v] of [['cellA',.5],['cellB',.4],['cellC',.3],['subI',1],['subJ',1],['subK',1],['frameGray',0],['shellGray',0]])m.set('global',k,v);}''')
                def choose_mode(mode):
                    page.locator('#slice-menu-2').click()
                    page.locator('#slice-options-2 [data-slice-mode="' + mode + '"]').click()
                def slice2(name=None):
                    page.locator('#slice-2').click()
                    if name is not None:
                        page.wait_for_selector('#scheme-dialog[open]')
                        page.locator('#scheme-name').fill(name)
                        page.locator('#scheme-ok').click()
                    page.wait_for_selector('#confirm-dialog[open]')
                    page.locator('#confirm-ok').click()
                slice2()
                page.wait_for_function("uxEditor.schemes.state.current['2']?.secondary.length===1")
                self.assertEqual(page.locator('#preview-options-2 [data-scheme]').count(), 1)
                page.evaluate("uxEditor.model.set('global','subI',2)")
                choose_mode('new')
                self.assertEqual(page.locator('#slice-2').inner_text(), '二级另切片为 *')
                slice2('方案 A')
                page.wait_for_function("uxEditor.schemes.state.alternatives.length===1 && !uxEditor.previewStatus.load.loading")
                first = page.evaluate("uxEditor.schemes.state.alternatives[0].id")
                page.evaluate("uxEditor.model.set('global','subI',3)")
                slice2('方案 B')
                page.wait_for_function("uxEditor.schemes.state.alternatives.length===2 && !uxEditor.previewStatus.load.loading")
                second = page.evaluate("uxEditor.schemes.state.alternatives[1].id")
                page.locator('#slice-2').click()
                page.wait_for_selector('#scheme-dialog[open]')
                page.locator('#scheme-name').fill('方案 A')
                page.locator('#scheme-ok').click()
                self.assertIn('同名', page.locator('#scheme-note').inner_text())
                page.locator('#scheme-dialog button[value="cancel"]').click()
                before = page.evaluate("uxEditor.model.resolve('embed','subI').value")
                choose_preview(2, first)
                page.wait_for_function("!uxEditor.previewStatus.load.loading && uxEditor.secondary.sources.size===1")
                state_a = page.evaluate('''() => ({main:uxEditor.model.resolve('embed','subI').value,
                  frozen:uxEditor.scene.model.resolve('embed','subI').value,
                  ijk:[...uxEditor.secondary.sources.values()][0].entry.ijk,
                  caption:document.getElementById('preview-scheme-caption-2').textContent,
                  topButtons:document.querySelectorAll('.view-switch>button,.preview-choice>button').length})''')
                self.assertEqual(state_a['main'], before)
                self.assertEqual(state_a['frozen'], 2)
                self.assertEqual(state_a['ijk'][0], 2)
                self.assertEqual(state_a['caption'], '方案 A')
                self.assertEqual(state_a['topButtons'], 3)
                self.assertEqual(page.locator('.app-header').bounding_box()['height'], 40)
                page.screenshot(path=str(ROOT / '.tmp_shots' / 'slice_schemes.png'), full_page=True)
                page.locator('#view-secondary').click()
                self.assertTrue(page.locator('#preview-options-2').is_visible())
                self.assertGreaterEqual(page.locator('#preview-options-2').bounding_box()['y'], page.locator('#view-secondary').bounding_box()['y'] + page.locator('#view-secondary').bounding_box()['height'])
                page.screenshot(path=str(ROOT / '.tmp_shots' / 'slice_schemes_dropdown.png'), full_page=True)
                page.locator('#preview-options-2 [data-scheme="' + first + '"]').click()
                page.set_viewport_size({'width': 1000, 'height': 700})
                self.assertEqual(page.locator('.app-header').bounding_box()['height'], 40)
                page.screenshot(path=str(ROOT / '.tmp_shots' / 'slice_schemes_narrow.png'), full_page=True)
                page.set_viewport_size({'width': 2000, 'height': 1253})
                choose_preview(2, second)
                page.wait_for_function("[...uxEditor.secondary.sources.values()][0]?.entry.ijk[0]===3")
                alternatives = page.evaluate("JSON.stringify(uxEditor.schemes.state.alternatives.map(r=>r.secondary))")
                choose_preview(2, 'current')
                self.assertEqual(page.locator('#preview-scheme-caption-2').inner_text(), '当前工作稿')
                page.evaluate("uxEditor.model.set('global','subI',4)")
                choose_mode('replace')
                slice2()
                page.wait_for_function("uxEditor.schemes.state.current['2'].secondary[0].ijk[0]===4")
                self.assertEqual(page.evaluate("JSON.stringify(uxEditor.schemes.state.alternatives.map(r=>r.secondary))"), alternatives)
                page.locator('#save-project').click()
                page.wait_for_function("document.getElementById('status').textContent.startsWith('已保存')")
                page.reload(wait_until='domcontentloaded')
                page.wait_for_function("window.uxEditor?.production.online && uxEditor.schemes.state.alternatives.length===2")
                choose_preview(2, first)
                page.wait_for_function("[...uxEditor.secondary.sources.values()][0]?.entry.ijk[0]===2")
                page.locator('#export').click()
                page.locator('#export-format').select_option('ply')
                page.locator('#export-start').click()
                page.wait_for_selector('#confirm-dialog[open]')
                page.locator('#confirm-ok').click()
                page.wait_for_selector('#confirm-dialog[open]')
                page.locator('#confirm-ok').click()
                page.wait_for_selector('#production-download:not([hidden])')
                export_input = preparations[-1]
                self.assertIsNone(export_input.get('scheme_target'))
                global_node = next(n for n in export_input['document']['nodes'] if n['id'] == 'global')
                self.assertEqual(global_node['values']['subI'], 4)
                self.assertEqual(page.evaluate("uxEditor.scene.model.resolve('embed','subI').value"), 2)
                self.assertEqual(errors, [])
                browser.close()
        finally:
            active = state.production.active()
            if active:
                state.production.cancel(active)
            server.shutdown()
            server.server_close()
            thread.join(3)


    def test_browser_three_encoding_forks(self):
        from playwright.sync_api import sync_playwright
        project = self.synthetic_project()
        server, thread, state, token = run_server(project)
        base = 'http://127.0.0.1:' + str(server.server_port)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel='msedge', headless=True)
                page = browser.new_page(viewport={'width': 1600, 'height': 1000})
                page.set_default_timeout(20000)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(base, wait_until='domcontentloaded')
                page.wait_for_function('window.uxEditor?.production.online')
                page.evaluate('''() => {const u=uxEditor,m=u.model;u.select(['embed']);
                  for(const [k,v] of [['cellA',.5],['cellB',.4],['cellC',.3],['subI',2],['subJ',3],['subK',1],['frameGray',0],['shellGray',0]])m.set('global',k,v);
                  u.inspector.selectView('subcell');u.inspector.selectGroup('processing');}''')
                self.assertTrue(page.locator('#field-secondaryEncoding').is_visible())
                self.assertEqual(page.locator('#field-secondaryEncoding option').count(), 3)
                processing_signature = page.evaluate('''() => [...document.querySelectorAll('.prop-section[data-group="processing"]')].map(d=>({section:d.dataset.section,fields:[...d.querySelectorAll('input,select')].map(x=>x.id)}))''')
                subtabs = page.locator('.property-subtabs button').all_inner_texts()
                self.assertIn('数据到灰度', subtabs)
                self.assertIn('灰度到加工', subtabs)
                self.assertNotIn('灰度映射', subtabs)
                self.assertNotIn('cell 与子格', subtabs)
                self.assertFalse(page.locator('#field-cellA').is_visible())
                self.assertIn('当前 cell 包络（只读）', page.locator('[data-section="encoding"]').inner_text())
                page.evaluate("uxEditor.inspector.selectView('all');uxEditor.inspector.selectGroup('geometry')")
                self.assertTrue(page.locator('#field-cellA').is_visible())
                self.assertFalse(page.locator('#field-subI').is_visible())
                self.assertIn('cell 尺寸', page.locator('.property-subtabs button').all_inner_texts())
                page.evaluate("uxEditor.inspector.selectGroup('processing')")
                self.assertTrue(page.locator('#field-secondaryEncoding').is_visible())
                self.assertTrue(page.locator('#field-subI').is_visible())
                self.assertEqual(page.evaluate('''() => [...document.querySelectorAll('.prop-section[data-group="processing"]')].map(d=>({section:d.dataset.section,fields:[...d.querySelectorAll('input,select')].map(x=>x.id)}))'''), processing_signature)
                page.evaluate("uxEditor.inspector.selectView('subcell');uxEditor.inspector.selectGroup('processing')")
                page.locator('#slice-menu-2').click()
                page.locator('#slice-options-2 [data-slice-mode="new"]').click()

                def set_encoding(value):
                    page.locator('#field-secondaryEncoding').select_option(value)
                    page.wait_for_function('uxEditor.model.resolve("global","secondaryEncoding").value==="' + value + '"')

                def slice2(name):
                    page.locator('#slice-2').click()
                    page.wait_for_selector('#scheme-dialog[open]')
                    page.locator('#scheme-name').fill(name)
                    page.locator('#scheme-ok').click()
                    page.wait_for_selector('#confirm-dialog[open]')
                    page.locator('#confirm-ok').click()

                # 合成页沿用现有24次二分曲线求值；0.5 的实际输入落在127/255，
                # 因而二进制 6 bit 字节为 00/40/7c/fc，总占用12。核心位序另由 test_slice2 精确验收。
                expected = [('radial', '径向方案', 11), ('binary', '二进制方案', 12), ('solid', '实心方案', 3)]
                for index, (encoding, name, occupied) in enumerate(expected, 1):
                    set_encoding(encoding)
                    if encoding == 'solid':
                        self.assertTrue(page.locator('[data-section="subcell"]').is_visible())
                        self.assertTrue(page.locator('#field-solidShape').is_visible())
                        self.assertEqual(page.locator('#field-solidShape option').count(), 2)
                        self.assertFalse(page.locator('#field-subI').is_visible())
                        self.assertIn('不创建 subcell', page.locator('[data-section="subcell"]').inner_text())
                        page.evaluate("uxEditor.inspector.selectGroup('labels')")
                        self.assertTrue(page.locator('[data-section="structure"]').is_visible())
                        self.assertIn('不包含框与包络壳', page.locator('[data-section="structure"]').inner_text())
                        self.assertTrue(page.locator('#properties [data-section="labels"]').is_visible())
                        self.assertIn('尺寸采样格', page.locator('#properties [data-section="labels"]').inner_text())
                        self.assertTrue(page.locator('#field-labelGray').is_visible())
                        page.evaluate("uxEditor.inspector.selectGroup('output')")
                        self.assertTrue(page.locator('[data-section="compose"]').is_visible())
                        page.evaluate("uxEditor.inspector.selectGroup('processing')")
                    slice2(name)
                    page.wait_for_function('uxEditor.schemes.state.alternatives.length===' + str(index) + ' && !uxEditor.previewStatus.load.loading')
                    page.wait_for_function('[...uxEditor.secondary.sources.values()][0]?.entry.encoding==="' + encoding + '"')
                    try:
                        page.wait_for_function('uxEditor.secondary.status().occupied===' + str(occupied))
                    except Exception:
                        raise AssertionError(page.evaluate('''() => ({status:uxEditor.secondary.status(),sources:[...uxEditor.secondary.sources.values()].map(s=>({encoding:s.entry.encoding,on:s.entry.on,bytes:[...s.bytes],pieces:s.entry.header.pieces})),errors:uxEditor.previewStatus.load.failures})'''))

                records = page.evaluate('''() => uxEditor.schemes.state.alternatives.map(r=>({
                  encoding:r.model.nodes.find(n=>n.id==='global').values.secondaryEncoding,
                  refs:r.secondary.map(s=>s.encoding),name:r.name}))''')
                self.assertEqual([(r['encoding'], r['refs']) for r in records], [('radial', ['radial']), ('binary', ['binary']), ('solid', ['solid'])])

                def choose_preview(ident):
                    page.locator('#view-secondary').click()
                    page.locator('#preview-options-2 [data-scheme="' + ident + '"]').click()

                for record, (encoding, name, occupied) in zip(records, expected):
                    ident = page.evaluate('uxEditor.schemes.state.alternatives.find(r=>r.name==="' + name + '").id')
                    choose_preview(ident)
                    page.wait_for_function('!uxEditor.previewStatus.load.loading && [...uxEditor.secondary.sources.values()][0]?.entry.encoding==="' + encoding + '"')
                    self.assertEqual(page.evaluate('uxEditor.secondary.status().occupied'), occupied)
                    if encoding == 'solid':
                        page.wait_for_function('[...uxEditor.secondary.records.values()].every(r=>r.ready)')
                        solid = page.evaluate('''() => {const rows=[...uxEditor.secondary.records.values()];return {
                          flags:rows.every(r=>r.solid&&r.light.isInstancedMesh&&r.chunks.every(m=>m.isInstancedMesh)),
                          scales:rows.flatMap(r=>[...r.bits].filter(v=>v>0)),count:uxEditor.secondary.status().built};}''')
                        self.assertTrue(solid['flags'])
                        self.assertEqual(solid['scales'], [64, 127, 255])
                        self.assertEqual(solid['count'], 3)
                        page.screenshot(path=str(ROOT / '.tmp_shots' / 'slice2_solid_encoding.png'), full_page=True)
                choose_preview('current')
                page.wait_for_function('!uxEditor.previewStatus.load.loading')
                page.locator('#field-solidShape').select_option('ellipsoid')
                page.locator('#field-solidSegments').fill('8')
                page.locator('#field-solidSegments').dispatch_event('change')
                page.wait_for_function('''() => !uxEditor.previewStatus.load.loading && uxEditor.secondary.records.size>0 && [...uxEditor.secondary.records.values()].every(r=>r.light.geometry.type==='SphereGeometry')''')
                ellipsoid_state = page.evaluate('''() => ({status:uxEditor.secondary.status(),encoding:uxEditor.model.resolve('global','secondaryEncoding').value,failures:uxEditor.previewStatus.load.failures,sources:[...uxEditor.secondary.sources.values()].map(s=>s.entry.encoding)})''')
                self.assertEqual(ellipsoid_state['status']['occupied'], 3, ellipsoid_state)
                page.evaluate("uxEditor.inspector.selectView('all');uxEditor.inspector.selectGroup('processing')")
                self.assertTrue(page.locator('#field-solidShape').is_visible())
                self.assertEqual(page.locator('#field-solidShape').input_value(), 'ellipsoid')
                page.screenshot(path=str(ROOT / '.tmp_shots' / 'slice2_solid_ellipsoid.png'), full_page=True)
                page.evaluate("uxEditor.inspector.selectView('subcell');uxEditor.inspector.selectGroup('processing')")
                page.locator('#save-project').click()
                page.wait_for_function("document.getElementById('status').textContent.startsWith('已保存')")
                page.reload(wait_until='domcontentloaded')
                page.wait_for_function('window.uxEditor?.production.online && uxEditor.schemes.state.alternatives.length===3')
                page.locator('#export').click()
                self.assertTrue(page.locator('#export-format [value="ply"]').is_disabled())
                self.assertEqual(page.locator('#export-format').input_value(), 'obj')
                # 实心只限制二级；一级 3MF 仍须包含完整结构，不能被实心权重过滤误伤。
                page.locator('#export-format').select_option('3mf')
                page.locator('#export-start').click()
                page.wait_for_selector('#confirm-dialog[open]')
                page.locator('#confirm-ok').click()
                page.wait_for_selector('#confirm-dialog[open]')
                page.locator('#confirm-ok').click()
                page.wait_for_selector('#production-download:not([hidden])')
                self.assertEqual(errors, [])
                browser.close()
        finally:
            active = state.production.active()
            if active:
                state.production.cancel(active)
            server.shutdown()
            server.server_close()
            thread.join(3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
