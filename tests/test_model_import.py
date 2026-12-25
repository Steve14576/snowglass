# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0", "psutil>=6,<8", "threadpoolctl>=3,<4"]
# ///
"""导入隔离检查。仅合成文件和 mock 网络，不接 8128、不下载、不重切用户工程。"""
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.error import HTTPError
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import model_package as package
import model_import as importer
import model_hub as hub
import projects
from safetensors_source import SafetensorsSet


def safe_file(path, entries=None, raw=None):
    """不用第三方写入器构造格式 fixture，可独立改变 header/字节。"""
    entries = entries or {'model.layers.0.self_attn.q_proj.weight': ('F32', [2, 2], b'\0' * 16)}
    header, data = {}, b''
    for name, (dtype, shape, blob) in entries.items():
        header[name] = {'dtype': dtype, 'shape': shape, 'data_offsets': [len(data), len(data) + len(blob)]}
        data += blob
    encoded = raw if raw is not None else json.dumps(header).encode()
    path.write_bytes(len(encoded).to_bytes(8, 'little') + encoded + data)
    return path


class ImportTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'out').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='import-test-', dir=ROOT / 'out')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / 'model'; self.model.mkdir()
        self.file = safe_file(self.model / 'model.safetensors')
        self.projects = self.root / 'projects'
        self.patch = patch.object(projects, 'PROJECTS', self.projects)
        self.patch.start(); self.addCleanup(self.patch.stop)
        self.env = patch.dict(os.environ, {'SNOWGLASS_SAFETENSORS_SELECTION': '{}'})
        self.env.start(); self.addCleanup(self.env.stop)

    def checked(self, source=None, **extra):
        result = importer.inspect({'source': str(source or self.file), **extra})
        self.assertIn(result['report']['status'], ('ready', 'warning'), result['report'])
        return result

    def test_single_file_missing_config_is_not_rejected(self):
        result = self.checked()
        self.assertFalse(result['report']['values_verified'])
        self.assertEqual(result['report']['components'][0]['value_status'], 'readable')
        self.assertIn('缺少 config', ' '.join(result['report']['warnings']))
        self.assertEqual(result['topology']['policy']['source']['text'], 'safetensors')

    def test_unknown_arch_and_no_stack_keep_real_tensors(self):
        (self.model / 'config.json').write_text('{"model_type":"unknown"}', encoding='utf-8')
        safe_file(self.file, {'foo.weight': ('F32', [2], b'\0' * 8)})
        result = self.checked()
        self.assertTrue(result['topology']['model']['no_stack'])
        self.assertEqual(result['report']['components'][0]['arranged'], 1)

    def test_multiple_independent_files_require_choice(self):
        safe_file(self.model / 'another.safetensors')
        result = importer.inspect({'source': str(self.model)})
        self.assertEqual(result['report']['status'], 'choose')
        self.assertEqual(len(result['report']['candidates']), 2)
        self.checked({'path': str(self.model), 'selection': self.file.name})

    def test_two_independent_models_are_not_accepted_as_list(self):
        with self.assertRaises(ValueError):
            importer.inspect({'ggufs': [str(self.file), str(self.file)]})
        result = importer.inspect({'source': [str(self.file), str(self.file)]})
        self.assertEqual(result['report']['status'], 'blocked')

    def test_index_and_shards_exact_membership(self):
        other = safe_file(self.model / 's2.safetensors', {'model.norm.weight': ('F32', [2], b'\0' * 8)})
        index = self.model / 'variant.safetensors.index.json'
        index.write_text(json.dumps({'weight_map': {'model.layers.0.self_attn.q_proj.weight': self.file.name,
                                                    'model.norm.weight': other.name}}), encoding='utf-8')
        result = self.checked(index)
        self.assertEqual(result['report']['components'][0]['tensors'], 2)
        self.assertEqual(package.resolve(self.model)['selection'], index.name)
        index.write_text('{"weight_map":{"missing":"s2.safetensors"}}', encoding='utf-8')
        self.assertEqual(importer.inspect({'source': str(index)})['report']['status'], 'blocked')

    def test_missing_shard_and_path_escape(self):
        index = self.model / 'model.safetensors.index.json'
        for value in ['missing.safetensors', '../outside.safetensors', 'C:/escape.safetensors']:
            index.write_text(json.dumps({'weight_map': {'x': value}}), encoding='utf-8')
            self.assertEqual(importer.inspect({'source': str(index)})['report']['status'], 'blocked')

    def test_duplicate_json_keys_rejected(self):
        raw = b'{"x":{"shape":[1],"dtype":"F32","data_offsets":[0,4]},"x":{"shape":[1],"dtype":"F32","data_offsets":[0,4]}}'
        safe_file(self.file, raw=raw)
        with self.assertRaises(ValueError):
            package.header(self.file)

    def test_shape_length_offset_and_trailing_bytes(self):
        for info in [{'shape': [-1], 'dtype': 'F32', 'data_offsets': [0, 16]},
                     {'shape': [1], 'dtype': 'F32', 'data_offsets': [0, 16]},
                     {'shape': [4], 'dtype': 'F32', 'data_offsets': [0, 99]},
                     {'shape': [4], 'dtype': 'F32', 'data_offsets': [1, 17]}]:
            safe_file(self.file, raw=json.dumps({'x': info}).encode())
            with self.assertRaises(ValueError):
                package.header(self.file)
        safe_file(self.file)
        self.file.write_bytes(self.file.read_bytes() + b'\0')
        with self.assertRaises(ValueError):
            package.header(self.file)

    def test_empty_directory_and_incomplete_named_shard_rejected(self):
        empty = self.root / 'empty'; empty.mkdir()
        self.assertEqual(importer.inspect({'source': str(empty)})['report']['status'], 'blocked')
        shard = safe_file(self.model / 'model-00001-of-00002.safetensors')
        self.assertEqual(importer.inspect({'source': str(shard)})['report']['status'], 'blocked')

    def test_new_binding_uses_actual_bytes_but_old_identity_is_preserved(self):
        legacy = SafetensorsSet(self.file, 'text').tensor('model.layers.0.self_attn.q_proj.weight')
        st = self.file.stat()
        expected = hashlib.sha256(f'{self.file.name}:{st.st_size}:{st.st_mtime_ns}:{legacy.start}:{legacy.end}'.encode()).hexdigest()
        self.assertEqual(legacy.sha, expected)
        selection = json.dumps({'text:' + str(self.model.resolve()): self.file.name})
        with patch.dict(os.environ, {'SNOWGLASS_SAFETENSORS_SELECTION': selection}):
            current = SafetensorsSet(self.model, 'text').tensor(legacy.name)
        self.assertEqual(current.sha, hashlib.sha256(b'\0' * 16).hexdigest())

    def test_dtype_unsupported_is_metadata_only_and_blocks_slice(self):
        safe_file(self.file, {'foo.weight': ('F8_E4M3', [16], b'\0' * 16)})
        result = self.checked()
        self.assertEqual(result['report']['components'][0]['value_status'], 'metadata-only')
        self.assertTrue(result['report']['blocked_blocks'])
        (self.model / 'config.json').write_text('{"quantization_config":{"quant_method":"gptq"}}', encoding='utf-8')
        self.assertTrue(self.checked()['report']['components'][0]['quantization_config'])

    def test_f32_and_bf16_rows_do_not_call_read_all(self):
        import numpy as np
        values = np.arange(12, dtype='<f4').reshape(3, 4)
        safe_file(self.file, {'x': ('F32', [3, 4], values.tobytes())})
        tensor = SafetensorsSet(self.file, 'text').tensor('x')
        with patch.object(tensor, 'read', side_effect=AssertionError('不能先整块读')):
            np.testing.assert_array_equal(tensor.read_rows(1, 3), values[1:3])
        raw = (values.view('<u4') >> 16).astype('<u2').tobytes()
        safe_file(self.file, {'x': ('BF16', [3, 4], raw)})
        np.testing.assert_array_equal(SafetensorsSet(self.file, 'text').tensor('x').read_rows(1, 2), values[1:2])

    def test_same_file_multi_tower_qwen_keeps_original_names(self):
        names = ['model.language_model.layers.0.self_attn.q_proj.weight',
                 'model.visual.blocks.0.attn.qkv.weight', 'model.visual.blocks.0.norm1.weight']
        safe_file(self.file, {n: ('F32', [2, 2], b'\0' * 16) for n in names})
        (self.model / 'config.json').write_text('{"model_type":"qwen3_5","vision_config":{}}', encoding='utf-8')
        result = self.checked()
        self.assertEqual(len(result['report']['components']), 2)
        refs = [r for b in result['topology']['blocks'] for r in b['tensors']]
        self.assertEqual({r['gguf'] for r in refs}, set(names))
        self.assertEqual({r['file'] for r in refs}, {'text'})
        self.assertEqual(result['topology']['model']['vision_layers'], 1)

    def test_gguf_main_plus_mmproj(self):
        import numpy as np
        from gguf import GGUFWriter
        paths = []
        for filename, arch, name in [('main.gguf', 'qwen35', 'blk.0.attn_q.weight'),
                                     ('mmproj.gguf', 'clip', 'v.blk.0.attn_qkv.weight')]:
            path = self.model / filename
            writer = GGUFWriter(str(path), arch)
            writer.add_tensor(name, np.zeros((4, 4), dtype=np.float32))
            writer.write_header_to_file(); writer.write_kv_data_to_file(); writer.write_tensors_to_file(); writer.close()
            paths.append(path)
        result = self.checked(paths[0], vision=str(paths[1]))
        self.assertEqual(len(result['report']['components']), 2)
        self.assertEqual(result['topology']['model']['vision_layers'], 1)

    def test_preview_counts_sparse_layers_and_links_tensor_files(self):
        names = ['model.layers.2.self_attn.q_proj.weight', 'model.layers.7.self_attn.q_proj.weight']
        safe_file(self.file, {n: ('F32', [2, 2], b'\0' * 16) for n in names})
        (self.model / 'config.json').write_text('{"model_type":"llama","num_hidden_layers":8}', encoding='utf-8')
        report = self.checked()['report']
        tower = next(t for t in report['structure']['towers'] if t['tower'] == 'text')
        self.assertEqual(tower['layer_indices'], [2, 7])
        self.assertEqual(tower['detected_layers'], 2)
        self.assertEqual(tower['expected_layers']['count'], 8)
        self.assertEqual(report['assessment']['architecture']['status'], 'degraded')
        self.assertEqual({t['file_path'] for t in report['tensors']}, {str(self.file)})
        self.assertTrue(all(t['blocks'] for t in report['tensors']))
        self.assertEqual(report['assessment']['integrity']['status'], 'checked')
        self.assertFalse(report['values_verified'])

    def test_preview_separates_towers_from_single_file_component(self):
        names = ['model.language_model.layers.0.self_attn.q_proj.weight', 'model.visual.blocks.0.attn.qkv.weight']
        safe_file(self.file, {n: ('F32', [2, 2], b'\0' * 16) for n in names})
        (self.model / 'config.json').write_text('{"model_type":"qwen3_5","text_config":{"num_hidden_layers":1},"vision_config":{"num_hidden_layers":1}}', encoding='utf-8')
        report = self.checked()['report']
        self.assertEqual({t['tower'] for t in report['structure']['towers']}, {'text', 'vision'})
        self.assertEqual({t['file_path'] for t in report['tensors']}, {str(self.file)})
        self.assertEqual(len([f for f in report['package_files'] if f['role'] == 'weight']), 1)
        self.assertTrue(all(t['detected_layers'] == 1 for t in report['structure']['towers']))

    def test_choose_candidates_include_missing_files_and_config(self):
        (self.model / 'config.json').write_text('{}', encoding='utf-8')
        index = self.model / 'bad.safetensors.index.json'
        index.write_text('{"weight_map":{"x":"missing.safetensors"}}', encoding='utf-8')
        report = importer.inspect({'source': str(self.model)})['report']
        self.assertEqual(report['status'], 'choose')
        candidate = next(c for c in report['candidates'] if c['id'] == index.name)
        self.assertTrue(candidate['error'])
        self.assertFalse(next(f for f in candidate['file_details'] if f['name'] == 'missing.safetensors')['present'])
        self.assertIn('config.json', [f['name'] for f in candidate['file_details']])
        self.assertEqual(report['assessment']['readability']['status'], 'pending')

    def test_unknown_parameter_is_not_silently_dropped(self):
        (self.model / 'config.json').write_text('{"model_type":"llama"}', encoding='utf-8')
        safe_file(self.file, {'model.layers.0.unusual.weight': ('F32', [2, 2], b'\0' * 16)})
        result = self.checked()
        self.assertEqual(result['report']['components'][0]['rule_matched_tensors'], 0)
        self.assertEqual(result['report']['components'][0]['arranged'], 1)
        self.assertTrue(result['report']['components'][0]['unclassified'])

    def test_old_project_open_does_not_rebuild_or_rewrite(self):
        old = self.root / 'old.snowglass'; old.mkdir()
        doc = {'kind': projects.KIND, 'models': [], 'legacy': {'provenance': 'old-path'}, 'document': {}}
        data = json.dumps(doc).encode('utf-8')
        (old / 'project.json').write_bytes(data)
        opened = projects.open_project(str(old))
        self.assertEqual(opened.doc, doc)
        self.assertEqual((old / 'project.json').read_bytes(), data)
        self.assertFalse((old / 'import-report.json').exists())

    def test_create_is_atomic_and_writes_empty_statistics(self):
        service = importer.Imports()
        checked = service.inspect({'source': str(self.file)})
        self.assertFalse(self.projects.exists())
        project = service.create(checked['session'], 'fresh')
        self.assertEqual(len(project.doc['models']), 1)
        self.assertTrue((project.dir / 'import-report.json').exists())
        self.assertEqual(json.loads((project.dir / 'manifest.json').read_text(encoding='utf-8'))['tensors'], [])
        self.assertFalse(any(self.projects.glob('.import-*')))
        self.assertEqual(json.loads(importer.selection_environment(project))['text:' + str(self.model.resolve())], self.file.name)
        topology_bytes = (project.dir / 'topology.json').read_bytes()
        self.assertNotIn(b'\r\n', topology_bytes)
        self.assertEqual(project.provenance['topology_sha256'], hashlib.sha256(topology_bytes).hexdigest())
        self.assertEqual(project.doc['document']['topology_sha256'], hashlib.sha256(topology_bytes).hexdigest())

    def test_changed_config_requires_reinspect_and_duplicate_name_does_not_overwrite(self):
        service = importer.Imports()
        checked = service.inspect({'source': str(self.file)})
        (self.model / 'config.json').write_text('{"model_type":"llama"}', encoding='utf-8')
        with self.assertRaises(ValueError):
            service.create(checked['session'], 'fresh')
        self.assertFalse(self.projects.exists())
        checked = service.inspect({'source': str(self.file)})
        first = service.create(checked['session'], 'fresh')
        before = (first.dir / 'project.json').read_bytes()
        checked = service.inspect({'source': str(self.file)})
        with self.assertRaises(FileExistsError):
            service.create(checked['session'], 'fresh')
        self.assertEqual((first.dir / 'project.json').read_bytes(), before)

    def test_transaction_failure_cleans_only_new_staging(self):
        result = self.checked()
        with patch.object(Path, 'rename', side_effect=OSError('磁盘模拟故障')):
            with self.assertRaises(OSError):
                importer.create_project('fresh', result)
        self.assertEqual(list(self.projects.iterdir()), [])
        self.assertTrue(self.file.exists())

    def test_stale_and_multiple_consumption_session_rejected(self):
        service = importer.Imports()
        with self.assertRaises(ValueError):
            service.create('none', 'x')
        checked = service.inspect({'source': str(self.file)})
        service.sessions[checked['session']]['time'] -= 3601
        with self.assertRaises(ValueError):
            service.create(checked['session'], 'x')

    def test_service_guard_current_project_and_unreadable_block(self):
        import serve_editor
        previous_topo, previous_files = serve_editor.slice1.d.TOPO, serve_editor.slice1.d.FILES
        self.addCleanup(setattr, serve_editor.slice1.d, 'TOPO', previous_topo)
        self.addCleanup(setattr, serve_editor.slice1.d, 'FILES', previous_files)
        state = serve_editor.ProjectState()
        jobs = type('Jobs', (), {'active': lambda s: None})()
        checked = state.imports.inspect({'source': str(self.file)})
        with self.assertRaises(ValueError):
            state.create_import({'session': checked['session'], 'name': 'fresh', 'expected_project': 'other'}, jobs)
        with patch.object(projects, 'remember'), patch.dict(os.environ):
            project = state.create_import({'session': checked['session'], 'name': 'fresh', 'expected_project': None}, jobs)
            self.assertEqual(state.project.dir, project.dir)
            self.assertEqual(serve_editor.slice1.d.FILES['text'], self.model.resolve())
            state.adopt(None)
            self.assertEqual(serve_editor.slice1.d.FILES, {})


class HubTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'out').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='hub-test-', dir=ROOT / 'out')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.hub = hub.Hub(self.root)
        self.commit = 'a' * 40

    def test_resolve_fixes_commit_and_uses_index_not_all_shards(self):
        metadata = {'sha': self.commit, 'siblings': [{'rfilename': n} for n in ['model.safetensors.index.json', 'a.safetensors', 'b.safetensors', 'variant.safetensors', 'config.json']]}
        calls = []
        def get(url):
            calls.append(url)
            return metadata if '/api/models/' in url else {'weight_map': {'x': 'a.safetensors', 'y': 'b.safetensors'}}
        with patch.object(hub, 'small_json', get):
            result = self.hub.resolve('org/repo', 'main')
        self.assertEqual(result['commit'], self.commit)
        self.assertEqual(len(result['candidates']), 2)
        self.assertIn('/resolve/' + self.commit + '/', calls[-1])
        self.assertFalse(self.root.exists() and any(self.root.iterdir()))

    def test_search_official_parameters_and_pagination_condition_binding(self):
        calls = []
        class Response(io.BytesIO):
            headers = {'Link': '<https://huggingface.co/api/models?cursor=next>; rel="next"'}
        def fetch(url):
            calls.append(url)
            return Response(json.dumps([{'id': 'org/repo', 'tags': ['gguf'], 'downloads': 8, 'likes': 2}]).encode())
        with patch.object(hub, 'fetch', fetch):
            result = self.hub.search('Qwen', 'gguf', 'downloads')
            self.assertEqual(result['items'][0]['repo'], 'org/repo')
            self.assertIsNone(result['items'][0]['description'])
            query = parse_qs(urlsplit(calls[0]).query)
            self.assertEqual(query['filter'], ['gguf'])
            self.assertEqual(query['sort'], ['downloads'])
            self.assertEqual(query['direction'], ['-1'])
            self.assertEqual(query['search'], ['Qwen'])
            self.hub.search('Qwen', 'gguf', 'downloads', result['next'])
            self.assertIn('cursor=next', calls[-1])
            with self.assertRaises(ValueError):
                self.hub.search('another', 'gguf', 'downloads', result['next'])
        self.assertFalse(any(self.root.iterdir()))

    def test_pagination_forward_back_and_result_cap(self):
        calls = []
        class Response(io.BytesIO):
            headers = {'Link': '<https://huggingface.co/api/models?cursor=next>; rel="next"'}
        with patch.object(hub, 'fetch', lambda url: (calls.append(url) or Response(b'[]'))):
            first = self.hub.search('q', 'all', 'relevance')
            second = self.hub.search('q', 'all', 'relevance', first['next'], first['previous'])
            self.assertEqual((first['page'], second['page']), (1, 2))
            self.assertEqual(first['next'], second['previous'])
            back = self.hub.search('q', 'all', 'relevance', second['next'], second['previous'])
            self.assertEqual(back['page'], 1)
            self.assertEqual(back['next'], second['previous'])
            for value in (0, 50, 50.0, '100', 300, None):
                with self.assertRaises(ValueError):
                    self.hub.search('q', 'all', 'relevance', max_results=value)
            limited = self.hub.search('q', 'all', 'relevance', max_results=50)
            self.assertEqual(limited['max_results'], 50)
            self.hub.search('q', 'all', 'relevance', max_results=50)
            with self.assertRaisesRegex(ValueError, '结果数量上限'):
                self.hub.search('q', 'all', 'relevance', limited['next'], None, max_results=50)

    def test_search_rejects_external_pagination_and_reports_rate_limit(self):
        class Response(io.BytesIO):
            headers = {'Link': '<https://other.example/api/models>; rel="next"'}
        with patch.object(hub, 'fetch', lambda url: Response(b'[]')):
            self.assertIsNone(self.hub.search()['next'])
        with patch.object(hub, 'fetch', side_effect=HTTPError('https://huggingface.co/api/models', 429, 'rate', {}, None)):
            with self.assertRaisesRegex(ValueError, '429'):
                self.hub.search()

    def test_repository_details_include_file_roles_and_unsupported_empty_state(self):
        meta = {'sha': self.commit, 'id': 'org/repo', 'likes': 3, 'siblings': [
            {'rfilename': 'main.gguf', 'size': 200}, {'rfilename': 'mmproj.gguf', 'size': 100}]}
        with patch.object(hub, 'small_json', lambda url: meta):
            result = self.hub.resolve('org/repo', 'main')
        self.assertEqual(result['repository']['likes'], 3)
        self.assertEqual(len(result['files']), 2)
        candidate = next(c for c in result['candidates'] if c['id'] == 'mmproj.gguf')
        self.assertTrue(candidate['attachment_hint'])
        self.assertEqual(candidate['file_details'][0]['role'], 'weight')
        with patch.object(hub, 'small_json', lambda url: {'sha': self.commit, 'siblings': [{'rfilename': 'model.onnx'}]}):
            result = self.hub.resolve('org/repo', 'main')
        self.assertEqual(result['candidates'], [])
        self.assertEqual(result['files'][0]['name'], 'model.onnx')
        self.assertIn('没有当前支持', result['note'])

    def run_download(self, data, expected=None, cancel=False):
        resolution = {'repo': 'org/repo', 'requested_revision': 'main', 'commit': self.commit,
                      'members': {'main.gguf': {'size': len(data), 'lfs': {'size': len(data), 'sha256': expected or hashlib.sha256(data).hexdigest()}}}}
        chosen = [{'id': 'main.gguf', 'files': ['main.gguf'], 'format': 'gguf'}]
        event = threading.Event()
        if cancel:event.set()
        self.hub.jobs['test'] = {'state': 'running'}
        class Response(io.BytesIO):
            headers = {'Content-Length': str(len(data))}
        with patch.object(hub, 'fetch', lambda url: Response(data)):
            self.hub._run('test', resolution, chosen, ['main.gguf'], self.root / 'job', event)
        return self.hub.status('test')

    def test_download_checksum_and_complete_marker(self):
        state = self.run_download(b'GGUF fixture')
        self.assertEqual(state['state'], 'complete')
        self.assertTrue((self.root / 'job/model-package.json').is_file())
        self.assertNotIn('project', state)
        self.assertEqual(state['origin']['files'][0]['verification'], 'sha256')

    def test_checksum_failure_never_publishes_marker(self):
        state = self.run_download(b'broken', expected='b' * 64)
        self.assertEqual(state['state'], 'failed')
        self.assertFalse((self.root / 'job/model-package.json').exists())

    def test_cancel_never_creates_project_or_marker(self):
        self.assertEqual(self.run_download(b'fixture', cancel=True)['state'], 'cancelled')
        self.assertFalse((self.root / 'job/model-package.json').exists())

    def test_invalid_repo_and_revision_rejected_without_network(self):
        for repo, revision in [('http://evil', 'main'), ('org/repo', ''), ('../org/repo', 'main')]:
            with self.assertRaises(ValueError):
                self.hub.resolve(repo, revision)


if __name__ == '__main__':
    unittest.main()
