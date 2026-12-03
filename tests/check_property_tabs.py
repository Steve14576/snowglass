# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""真实页面的属性视图闭环；只改临时浏览器内存，不请求工程写接口。"""
import json
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1050})
    page.set_default_timeout(10000)
    errors, writes = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: writes.append(r.url) if r.method != 'GET' else None)
    try:
        page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        page.wait_for_timeout(1200)
        def visible():
            return page.evaluate("[...uxEditor.inspector.content.querySelectorAll('.prop-section')].filter(d=>!d.hidden).map(d=>d.dataset.section)")
        def visible_groups():
            return page.evaluate("[...uxEditor.inspector.content.querySelectorAll('.prop-section')].filter(d=>!d.hidden).map(d=>d.dataset.group)")
        def view(key):
            page.locator('#properties .property-tabs:not(.property-subtabs) button[data-tab="'+key+'"]').click()
        def group(key):
            page.locator('#properties .property-subtabs button[data-tab="'+key+'"]').click()
        page.evaluate("uxEditor.select(['global'])")
        group('space')
        assert page.locator('#properties .property-tabs [data-tab="all"]').get_attribute('aria-pressed') == 'true'
        print('通用分组与子格字段:', visible_groups(), page.locator('#field-subI').count(), '视图=', page.evaluate('uxEditor.inspector.view'))
        assert 'space' in visible_groups() and page.locator('#field-subI').count() == 1
        view('slice')
        assert visible() and all(key in ('slice','gray','calculation','results') for key in visible())
        assert page.locator('#field-channel').count() == 1 and page.locator('#field-windowMode').count() == 0
        block = page.evaluate("[...uxEditor.model.nodes.values()].find(n=>n.type==='block').id")
        page.evaluate("id=>uxEditor.select([id])", block)
        page.wait_for_timeout(600)
        group('statistics')
        field = page.locator('#properties #field-gridZ')
        before = page.evaluate("id=>uxEditor.model.resolve(id,'gridZ').value", block)
        field.fill('30')
        page.keyboard.press('Tab')
        page.wait_for_timeout(100)
        after = page.evaluate("id=>uxEditor.model.resolve(id,'gridZ')", block)
        print('一级 Critical 写回:', json.dumps(after))
        assert after['value'] == 30 and after['source'] == block and after['own']
        view('subcell')
        group('gray')
        assert page.locator('#field-channel').count() == 1 and page.locator('#field-windowMode').count() == 1
        group('geometry')
        assert visible() == ['subcell','structure']
        assert page.locator('#field-subI').count() == 1 and page.locator('#field-gridZ').is_hidden()
        page.screenshot(path='.tmp_shots/property_tabs.png', full_page=True)
        print('通用全部属性 / 一级与二级筛选 / 子选项卡 / 同一写回: OK')
        print('页面错误:', errors, '工程写请求数:', len(writes))
        assert not errors and not writes
    finally:
        browser.close()
