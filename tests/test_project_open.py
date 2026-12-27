# /// script
# requires-python = ">=3.12"
# ///
"""工程打开与重定位隔离测试；只使用临时目录，不读取真实权重或工程。"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import projects


class ProjectOpenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.saved = (projects.ROOT, projects.PROJECTS, projects.LAST, projects.RECENTS)
        projects.ROOT = self.root
        projects.PROJECTS = self.root / 'projects'
        projects.LAST = self.root / 'cache/last_project.txt'
        projects.RECENTS = self.root / 'cache/recent_projects.json'
        projects.PROJECTS.mkdir()

    def tearDown(self):
        projects.ROOT, projects.PROJECTS, projects.LAST, projects.RECENTS = self.saved
        self.temp.cleanup()

    def source(self, name='model.gguf', data=b'weights'):
        path = self.root / 'models' / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return path

    def project(self, path, source=None, kind=projects.KIND):
        path.mkdir(parents=True)
        if source is None:
            source = self.source(path.name + '.gguf')
        identity = projects.source_identity(source, path)
        identity.update(format='gguf', selection='fixture')
        project = projects.Project(path)
        project.doc = {'kind': kind, 'name': path.name.removesuffix(projects.SUFFIX),
                       'models': [{'id': 'm1', 'name': 'fixture', 'sources': {'text': identity}}],
                       'search_roots': []}
        project.save()
        (path / 'manifest.json').write_text('{"history":"manifest"}', encoding='utf-8')
        (path / 'provenance.json').write_text('{"history":"provenance"}', encoding='utf-8')
        return project, source

    def test_legacy_name_and_external_absolute_path_open_without_copy(self):
        internal, _ = self.project(projects.PROJECTS / 'inside.snowglass')
        external, weights = self.project(self.root / 'elsewhere/outside.snowglass')
        self.assertEqual(projects.open_project('inside').dir, internal.dir)
        before = sorted(p.name for p in projects.PROJECTS.iterdir())
        self.assertEqual(projects.open_project(str(external.dir)).dir, external.dir)
        self.assertEqual(sorted(p.name for p in projects.PROJECTS.iterdir()), before)
        self.assertTrue(weights.is_file())

    def test_invalid_kind_is_rejected(self):
        project, _ = self.project(self.root / 'bad.snowglass', kind='other.project')
        with self.assertRaises(ValueError):
            projects.open_project(str(project.dir))

    def test_inspect_external_directory_has_no_open_side_effect(self):
        project, _ = self.project(self.root / 'candidate.snowglass')
        item = projects.inspect_project(str(project.dir))
        self.assertTrue(item['available'])
        self.assertTrue(item['ready']['manifest'])
        self.assertFalse(projects.LAST.exists())
        self.assertFalse(projects.RECENTS.exists())

    def test_remember_full_path_recents_dedup_and_unavailable(self):
        inside, _ = self.project(projects.PROJECTS / 'inside.snowglass')
        outside, _ = self.project(self.root / 'outside.snowglass')
        projects.remember(outside)
        self.assertEqual(projects.last_name(), str(outside.dir))
        projects.remember(inside)
        projects.remember(outside)
        rows = projects._recent_records()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['path'], str(outside.dir))
        listed = projects.list_projects()
        self.assertEqual(listed[0]['dir'], str(outside.dir))
        moved = self.root / 'moved.snowglass'
        outside.dir.rename(moved)
        item = next(row for row in projects.list_projects() if row['dir'] == str(outside.dir))
        self.assertFalse(item['available'])

    def test_missing_source_does_not_block_open(self):
        project, source = self.project(self.root / 'missing.snowglass')
        source.rename(source.with_name('elsewhere.gguf'))
        opened = projects.open_project(str(project.dir))
        self.assertEqual(len(opened.missing_sources()), 1)
        self.assertEqual(projects.status(opened)['missing_sources'][0]['role'], 'text')

    def test_relink_moved_file_preserves_history_and_selection(self):
        project, source = self.project(self.root / 'relink.snowglass')
        moved = source.with_name('moved.gguf')
        source.rename(moved)
        before = (project.dir / 'manifest.json').read_bytes(), (project.dir / 'provenance.json').read_bytes()
        result = projects.relink_source(project, 'm1', 'text', str(moved))
        self.assertEqual(result['source']['selection'], 'fixture')
        self.assertEqual(projects.open_project(str(project.dir)).missing_sources(), [])
        self.assertEqual((project.dir / 'manifest.json').read_bytes(), before[0])
        self.assertEqual((project.dir / 'provenance.json').read_bytes(), before[1])
        self.assertEqual(project.doc['models'][0]['sources']['text']['path'],
                         projects.relative(moved, project.dir)[0])

    def test_relink_mismatch_is_zero_write(self):
        project, source = self.project(self.root / 'mismatch.snowglass')
        source.rename(source.with_name('old.gguf'))
        candidate = self.source('different.gguf', b'different weights')
        before = project.file.read_bytes()
        with self.assertRaisesRegex(ValueError, '身份不一致'):
            projects.relink_source(project, 'm1', 'text', str(candidate))
        self.assertEqual(project.file.read_bytes(), before)

    def test_relink_directory_checks_file_count(self):
        folder = self.root / 'hf'
        folder.mkdir()
        (folder / 'model.safetensors').write_bytes(b'abc')
        (folder / 'config.json').write_text('{}', encoding='utf-8')
        project, _ = self.project(self.root / 'directory.snowglass', source=folder)
        entry = project.doc['models'][0]['sources']['text']
        entry['kind'] = 'directory'
        project.save()
        moved = self.root / 'moved-hf'
        folder.rename(moved)
        projects.relink_source(project, 'm1', 'text', str(moved))
        self.assertEqual(project.doc['models'][0]['sources']['text']['files'], 2)


if __name__ == '__main__':
    unittest.main()
