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
        layout = page.evaluate("""() => {
          const search=document.getElementById('tree-search').getBoundingClientRect(),actions=document.querySelector('.tree-actions').getBoundingClientRect(),tree=document.getElementById('tree').getBoundingClientRect();
          return {removed:!document.querySelector('#new-box,#new-cylinder,.tree-tools,.tree-batch'),ordered:search.bottom<=actions.top&&actions.bottom<=tree.top,buttons:[...document.querySelectorAll('.tree-actions button')].map(b=>b.id),title:document.getElementById('property-title').textContent,extraLines:[getComputedStyle(document.querySelector('.tree-actions')).borderBottomWidth,getComputedStyle(document.querySelector('.property-tabs')).borderBottomWidth],mainLine:getComputedStyle(document.querySelector('.panel-heading')).borderBottomWidth};
        }""")
        assert layout['removed'] and layout['ordered'] and layout['title'] == '属性', layout
        assert layout['buttons'] == ['group', 'ungroup', 'ungroup-keep', 'remove'], layout
        assert layout['extraLines'] == ['0px', '0px'] and layout['mainLine'] == '1px', layout
        page.keyboard.press('Control+a')
        assert page.evaluate("uxEditor.selected.length === [...uxEditor.model.nodes.values()].filter(n=>n.type==='block').length")
        page.keyboard.press('b')
        assert page.evaluate('uxEditor.scene.boxMode')
        page.keyboard.press('b')
        assert not page.evaluate('uxEditor.scene.boxMode')
        print('左栏第一批布局与 Ctrl+A / B:', layout)
        members = page.evaluate("""() => {
          const m=uxEditor.model,counts=new Map();
          for(const n of m.nodes.values())if(n.type==='block')counts.set(n.parent,(counts.get(n.parent)||0)+1);
          const parent=[...counts].find(([,count])=>count>=2)[0];
          return m.children(parent).filter(n=>n.type==='block').slice(0,2).map(n=>n.id);
        }""")
        page.evaluate("ids=>uxEditor.select(ids)", members)
        page.locator('#group').click()
        if page.locator('#confirm-dialog').evaluate('d=>d.open'):
            page.locator('#confirm-ok').click()
        page.wait_for_function("uxEditor.selected.length===1&&uxEditor.model.nodes.get(uxEditor.selected[0]).type==='group'")
        group_id = page.evaluate('uxEditor.selected[0]')
        page.locator('#ungroup-keep').click()
        if page.locator('#confirm-dialog').evaluate('d=>d.open'):
            page.locator('#confirm-ok').click()
        page.wait_for_function("id=>!uxEditor.model.nodes.has(id)", arg=group_id)
        assert page.evaluate('(ids)=>ids.every(id=>uxEditor.selected.includes(id))', members)
        page.evaluate("ids=>uxEditor.select(ids)", members)
        page.locator('#group').click()
        if page.locator('#confirm-dialog').evaluate('d=>d.open'):
            page.locator('#confirm-ok').click()
        page.wait_for_function("uxEditor.selected.length===1&&uxEditor.model.nodes.get(uxEditor.selected[0]).type==='group'")
        group_id = page.evaluate('uxEditor.selected[0]')
        page.locator('#ungroup').click()
        if page.locator('#confirm-dialog').evaluate('d=>d.open'):
            page.locator('#confirm-ok').click()
        page.wait_for_function("id=>!uxEditor.model.nodes.has(id)", arg=group_id)
        page.locator('#remove').click()
        page.locator('#confirm-ok').click()
        page.wait_for_function('(ids)=>ids.every(id=>!uxEditor.model.nodes.has(id))', arg=members)
        page.locator('#undo').click()
        page.wait_for_function('(ids)=>ids.every(id=>uxEditor.model.nodes.has(id))', arg=members)
        print('打组 / 解组·保留 / 解组 / 删除 / 撤销实际按钮: OK')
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
