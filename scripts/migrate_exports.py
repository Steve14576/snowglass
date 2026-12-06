# /// script
# requires-python = ">=3.12"
# ///
"""把工程内旧 export/ 迁移到 out/exports/<工程名>/<任务号>/。

默认只打印计划。--apply 才移动目录并更新 project.json 的导出记录；
同名目标存在会在任何移动前拒绝，不覆盖内容，不递归删除，只清理空 export 目录。
"""
from __future__ import annotations
import argparse
import json
import os
import re
from pathlib import Path

TASK = re.compile(r'task-[0-9]{8}-[0-9]{6}-[a-f0-9]{8}')


def migration_plan(root):
    root = Path(root).resolve()
    moves, leftovers = [], []
    for project in sorted((root / 'projects').glob('*.snowglass')):
        if not project.is_dir():
            continue
        source_root = project / 'export'
        if not source_root.exists():
            continue
        name = project.name.removesuffix('.snowglass')
        for source in sorted(source_root.iterdir()):
            if source.is_dir() and TASK.fullmatch(source.name):
                target = root / 'out' / 'exports' / name / source.name
                if target.exists():
                    raise FileExistsError(f'目标已存在，拒绝覆盖：{target}')
                moves.append({'project': name, 'source': str(source), 'target': str(target)})
            else:
                leftovers.append(str(source))
    return {'root': str(root), 'moves': moves, 'leftovers': leftovers}


def _update_record(project, moves):
    path = project / 'project.json'
    if not path.is_file():
        return
    document = json.loads(path.read_text(encoding='utf-8'))
    by_id = {Path(row['target']).name: Path(row['target']) for row in moves}
    changed = False
    for row in document.get('exports') or []:
        target = by_id.get(row.get('id'))
        if target is not None and isinstance(row.get('result'), dict):
            row['result']['directory'] = str(target)
            changed = True
    if changed:
        temp = project / '.project.json.export-migration.tmp'
        temp.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temp, path)


def migrate(root, apply=False):
    report = migration_plan(root)
    root = Path(report['root'])
    if not apply:
        return report
    moved, removed_empty = [], 0
    for project in sorted((root / 'projects').glob('*.snowglass')):
        source_root = project / 'export'
        rows = [row for row in report['moves'] if Path(row['source']).parent == source_root]
        for row in rows:
            source, target = Path(row['source']), Path(row['target'])
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)  # 同卷目录移动；目标已由完整预检保证不存在。
            moved.append(row)
        if rows:
            _update_record(project, rows)
        if source_root.is_dir() and not any(source_root.iterdir()):
            source_root.rmdir()
            removed_empty += 1
    return {**report, 'applied': True, 'moved': len(moved), 'removed_empty': removed_empty}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--apply', action='store_true', help='执行迁移；默认只输出计划')
    args = parser.parse_args()
    report = migrate(args.root, args.apply)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
