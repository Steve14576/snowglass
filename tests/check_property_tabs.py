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
    page.on('request', lambda r: writes.append(r.url) if r.method != 'GET' and '/api/production/match' not in r.url else None)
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
        assert page.locator('#field-channel').count() == 1 and page.locator('#field-windowMode').count() == 0
        view('subcell')
        group('gray')
        assert page.locator('#field-channel').is_hidden() and page.locator('#field-windowMode').count() == 1
        group('filter')
        assert page.locator('#field-filter').count() == 1 and page.locator('#field-cutoff').count() == 1
        group('geometry')
        assert visible() == ['subcell','structure']
        assert page.locator('#field-subI').count() == 1 and page.locator('#field-gridZ').is_hidden()
        page.screenshot(path='.tmp_shots/property_tabs.png', full_page=True)
        attention = page.evaluate("""id => {
          const a=uxEditor,original=a.model.resolve(id,'gridX').value;
          for(const value of [3,5,7,9,11,13]){a.model.set(id,'gridX',value);if(!a.slicing.fresh(id))return {value,original,text:document.getElementById('slice-1').textContent,attention:document.getElementById('slice-1').classList.contains('needs-attention'),secondaryText:document.getElementById('slice-2').textContent,secondaryAttention:document.getElementById('slice-2').classList.contains('needs-attention'),l2:a.slicing.l2State(a.slicing.blocks(document.getElementById('slice-scope').value)),active:a.slicing.active};}return null;
        }""", block)
        assert attention and attention['attention'] and '*' in attention['text'] and attention['active'] is None, attention
        assert attention['l2']['recorded'] == 0 or (attention['l2']['stale'] > 0 and attention['secondaryAttention'] and '*' in attention['secondaryText']), attention
        page.screenshot(path='.tmp_shots/slice_attention.png', full_page=True)
        page.evaluate("({id,x,z})=>{uxEditor.model.set(id,'gridX',x);uxEditor.model.set(id,'gridZ',z);}", {'id': block, 'x': attention['original'], 'z': before})
        page.wait_for_function("!document.getElementById('slice-1').classList.contains('needs-attention')&&!document.getElementById('slice-2').classList.contains('needs-attention')")
        secondary = page.evaluate("""id => {
          const a=uxEditor,before=a.model.resolve(id,'subI').value;a.model.set(id,'subI',before===16?15:before+1);
          return {before,state:a.slicing.l2State(a.slicing.blocks(document.getElementById('slice-scope').value)),text:document.getElementById('slice-2').textContent,attention:document.getElementById('slice-2').classList.contains('needs-attention'),level1Attention:document.getElementById('slice-1').classList.contains('needs-attention')};
        }""", block)
        assert secondary['state']['recorded'] == 0 or (secondary['state']['stale'] > 0 and secondary['attention'] and not secondary['level1Attention']), secondary
        page.evaluate("({id,value})=>uxEditor.model.set(id,'subI',value)", {'id': block, 'value': secondary['before']})
        page.wait_for_function("!document.getElementById('slice-1').classList.contains('needs-attention')&&!document.getElementById('slice-2').classList.contains('needs-attention')")
        print('一级 Critical 星号、二级联动与调回消退:', attention)
        print('二级 Critical 独立星号与调回消退:', secondary)
        page.evaluate("() => uxEditor.setView('preview2')")
        page.evaluate("""() => {
          const a=uxEditor,owners=[...new Set(UXProduction.catalog(a.model,['work']).map(i=>i.owner))];a.slicing.recordL2(owners);
          const used=new Set([...a.model.nodes.values()].filter(n=>n.type==='block').map(n=>a.model.resolve(n.id,'subI').value));
          const value=[7,9,11,13,15].find(v=>!used.has(v));a.select(['global']);
          a.model.commit(()=>{for(const n of a.model.nodes.values())if(n.type==='block')a.model.put(n.id,'subI',value);});
        }""")
        page.wait_for_timeout(500)
        early = page.evaluate("() => ({l2:uxEditor.slicing.l2State([...new Set(UXProduction.catalog(uxEditor.model,['work']).map(i=>i.owner))]),hidden:document.getElementById('preview-stale').hidden,text:document.getElementById('preview-stale').textContent,loading:uxEditor.previewStatus.load.loading,sources:uxEditor.secondary.sources.size})")
        page.wait_for_timeout(1800)
        late = page.evaluate("() => ({l2:uxEditor.slicing.l2State([...new Set(UXProduction.catalog(uxEditor.model,['work']).map(i=>i.owner))]),hidden:document.getElementById('preview-stale').hidden,text:document.getElementById('preview-stale').textContent,loading:uxEditor.previewStatus.load.loading,sources:uxEditor.secondary.sources.size,fresh:[...new Set(UXProduction.catalog(uxEditor.model,['work']).map(i=>i.owner))].filter(id=>uxEditor.slicing.l2Signatures[id]===uxEditor.slicing.l2Signature(id)).map(id=>({id,subI:uxEditor.model.resolve(id,'subI').value,has:uxEditor.slicing.l2Signatures[id]!==undefined}))})")
        print('二级过期提醒持续状态（0.5s / 2.3s）:', early, late)
        page.screenshot(path='.tmp_shots/secondary_stale_persistent.png', full_page=True)
        assert not late['hidden'] and '二级结果已过期' in late['text'] and late['l2']['stale'] > 0 and late['sources'] == 0, late
        print('通用全部属性 / 一级与二级筛选 / 子选项卡 / 同一写回: OK')
        print('页面错误:', errors, '工程写请求数:', len(writes))
        assert not errors and not writes
    finally:
        browser.close()
