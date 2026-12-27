# /// script
# requires-python = ">=3.12"
# ///
"""静态盘点主界面说明文案；不启动浏览器，不修改前端。--json 输出完整清单。"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'prototype/editor_ux/20261122-055413-124110'
TARGET_CLASSES = {'import-hint', 'dialog-note', 'import-detail-empty', 'progress-note',
                  'preview-scheme-caption', 'view-state', 'statusbar', 'tree-empty', 'prop-note'}


class HTMLInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items: list[dict] = []
        self.capture: dict | None = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = set((values.get('class') or '').split())
        line = self.getpos()[0]
        if values.get('title'):
            self.items.append({'kind': 'title', 'line': line, 'tag': tag, 'id': values.get('id'),
                               'text': values['title']})
        if classes & TARGET_CLASSES:
            self.capture = {'kind': 'static-note', 'line': line, 'tag': tag, 'id': values.get('id'),
                            'class': values.get('class'), 'parts': []}

    def handle_data(self, data):
        if self.capture is not None:
            self.capture['parts'].append(data)

    def handle_endtag(self, tag):
        if self.capture is not None and self.capture['tag'] == tag:
            item = self.capture
            item['text'] = re.sub(r'\s+', ' ', ' '.join(item.pop('parts'))).strip()
            self.items.append(item)
            self.capture = None


def inventory() -> list[dict]:
    parser = HTMLInventory()
    parser.feed((BUNDLE / 'index.html').read_text(encoding='utf-8'))
    items = [{'source': 'index.html', **item} for item in parser.items]
    note_call = re.compile(r'\b(?:this|ins)\.note\(')
    for path in sorted((BUNDLE / 'assets').glob('*.js')):
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if note_call.search(line) or ('textContent' in line and any(key in line for key in (
                    'property-summary', 'prop-note', 'prop-source', 'prop-impact', 'section-heading'))):
                items.append({'source': f'assets/{path.name}', 'kind': 'dynamic-note', 'line': number,
                              'text': line.strip()})
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='输出完整 JSON；默认只打印数量摘要')
    args = parser.parse_args()
    items = inventory()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    print('总数:', len(items))
    for key, count in Counter(item['kind'] for item in items).most_common():
        print(f'{key}: {count}')
    print('\n按来源:')
    for key, count in Counter(item['source'] for item in items).most_common():
        print(f'{key}: {count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
