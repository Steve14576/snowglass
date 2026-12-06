# /// script
# requires-python = ">=3.12"
# ///
"""独立导出目录迁移：只动临时目录；不覆盖、记录可更新、空目录才清理。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from migrate_exports import migrate
import projects

TASK = 'task-20261206-165100-ecf508cb'


class MigrationTests(unittest.TestCase):
    def test_export_dir_removes_project_suffix_for_path_and_object(self):
        target = projects.export_dir(self.root / 'demo.snowglass', TASK, self.root / 'exports')
        self.assertEqual(target, self.root / 'exports' / 'demo' / TASK)
        project = projects.Project(self.root / 'other.snowglass')
        self.assertEqual(projects.export_dir(project, TASK, self.root / 'exports'),
                         self.root / 'exports' / 'other' / TASK)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def fixture(self):
        project = self.root / 'projects' / 'demo.snowglass'
        source = project / 'export' / TASK
        source.mkdir(parents=True)
        (source / 'points.ply').write_bytes(b'ply\npoints\n')
        (source / 'delivery.zip').write_bytes(b'PK-test')
        (project / 'project.json').write_text(json.dumps({
            'kind': 'snowglass.project.v1',
            'exports': [{'id': TASK, 'result': {'directory': f'export/{TASK}',
                         'download_url': f'/p/export/{TASK}/delivery.zip'}}]
        }), encoding='utf-8')
        return project, source

    def test_dry_run_then_move_and_update_record(self):
        project, source = self.fixture()
        before = (source / 'points.ply').read_bytes()
        plan = migrate(self.root)
        self.assertEqual(len(plan['moves']), 1)
        self.assertTrue(source.exists())
        result = migrate(self.root, apply=True)
        target = self.root / 'out' / 'exports' / 'demo' / TASK
        self.assertEqual(result['moved'], 1)
        self.assertFalse((project / 'export').exists())
        self.assertEqual((target / 'points.ply').read_bytes(), before)
        doc = json.loads((project / 'project.json').read_text(encoding='utf-8'))
        self.assertEqual(doc['exports'][0]['result']['directory'], str(target))
        self.assertEqual(doc['exports'][0]['result']['download_url'], f'/p/export/{TASK}/delivery.zip')

    def test_collision_aborts_before_moving(self):
        project, source = self.fixture()
        target = self.root / 'out' / 'exports' / 'demo' / TASK
        target.mkdir(parents=True)
        (target / 'keep.txt').write_text('do not overwrite', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            migrate(self.root, apply=True)
        self.assertTrue(source.exists())
        self.assertEqual((target / 'keep.txt').read_text(encoding='utf-8'), 'do not overwrite')

    def test_unrecognized_content_is_left_not_deleted(self):
        project, source = self.fixture()
        note = project / 'export' / 'notes.txt'
        note.write_text('keep', encoding='utf-8')
        result = migrate(self.root, apply=True)
        self.assertTrue(note.is_file())
        self.assertTrue((project / 'export').is_dir())
        self.assertEqual(result['moved'], 1)
        self.assertIn(str(note), result['leftovers'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
