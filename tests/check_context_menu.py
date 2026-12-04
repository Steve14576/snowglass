# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""真实右键菜单与隐藏闭环；只改独立浏览器内存，不写工程、不启动切片。"""
from playwright.sync_api import sync_playwright


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1050})
    page.set_default_timeout(12000)
    errors, writes = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: writes.append(request.url) if request.method != 'GET' else None)

    def confirm_if_open():
        if page.locator('#confirm-dialog').evaluate('dialog => dialog.open'):
            page.locator('#confirm-ok').click()

    def tree_row(object_id, view='ownership'):
        return page.locator("#tree [data-view='" + view + "'][data-id='" + object_id + "']")

    def open_tree_menu(object_id, view='ownership'):
        page.evaluate("id => uxEditor.tree.revealTo([id])", object_id)
        row = tree_row(object_id, view)
        row.click(button='right')
        page.locator('#object-context-menu').wait_for(state='visible')
        return row

    def canvas_point(object_id):
        return page.evaluate("""id => {
          const s=uxEditor.scene;s.setMode('off');s.fit([id]);s.structure();s.render();
          const p=s.screen(id),hit=s.pick({clientX:p.x,clientY:p.y,altKey:false});
          return {x:p.x,y:p.y,hit};
        }""", object_id)

    try:
        page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
        page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
        page.wait_for_timeout(1200)
        page.evaluate("() => uxEditor.setView('prepare')")
        members = page.evaluate("""() => {
          const m=uxEditor.model,counts=new Map();
          for(const n of m.nodes.values())if(n.type==='block'&&m.active(n.id))counts.set(n.parent,(counts.get(n.parent)||0)+1);
          const parent=[...counts].find(([,count])=>count>=2)[0];
          return m.children(parent).filter(n=>n.type==='block'&&m.active(n.id)).slice(0,2).map(n=>n.id);
        }""")
        assert len(members) == 2
        first, second = members
        page.evaluate("ids => {uxEditor.select([ids[0]]);uxEditor.tree.revealTo(ids);}", members)

        open_tree_menu(first)
        assert page.evaluate('uxEditor.selected.length') == 1
        page.screenshot(path='.tmp_shots/context_menu_tree.png', full_page=True)
        page.keyboard.press('Escape')
        tree_row(second).click(button='right')
        assert page.locator('#object-context-menu').is_hidden()
        assert page.evaluate('(id)=>uxEditor.selected.length===1&&uxEditor.selected[0]===id', first)

        page.evaluate('ids => uxEditor.select(ids)', members)
        open_tree_menu(first)
        assert page.evaluate('(ids)=>ids.every(id=>uxEditor.selected.includes(id))', members)
        page.locator('#context-group').click()
        confirm_if_open()
        page.wait_for_function("uxEditor.selected.length===1&&uxEditor.model.nodes.get(uxEditor.selected[0]).type==='group'")
        group_id = page.evaluate('uxEditor.selected[0]')
        open_tree_menu(group_id, 'groups')
        assert page.locator('#context-ungroup').is_visible() and page.locator('#context-ungroup-keep').is_visible()
        page.locator('#context-ungroup-keep').click()
        confirm_if_open()
        page.wait_for_function('id=>!uxEditor.model.nodes.has(id)', arg=group_id)

        page.evaluate('id=>uxEditor.select([id])', first)
        override_count = page.evaluate('id=>Object.keys(uxEditor.model.nodes.get(id).overrides).length', first)
        row = open_tree_menu(first)
        page.locator('#context-visibility').click()
        page.wait_for_function('id=>!uxEditor.model.active(id)', arg=first)
        assert 'is-hidden' in (row.get_attribute('class') or '')
        scope = page.evaluate("""id => ({
          proxy:uxEditor.scene.blockIds.includes(id),
          level1:uxEditor.slicing.blocks('work').includes(id),
          production:UXProduction.catalog(uxEditor.model,['work']).some(source=>source.id===id),
          retained:uxEditor.model.nodes.has(id)
        })""", first)
        assert scope == {'proxy': False, 'level1': False, 'production': False, 'retained': True}, scope
        open_tree_menu(first)
        assert page.locator('#context-visibility').inner_text() == '显示所选'
        page.locator('#context-visibility').click()
        page.wait_for_function('id=>uxEditor.model.active(id)', arg=first)
        assert page.evaluate('id=>Object.keys(uxEditor.model.nodes.get(id).overrides).length', first) == override_count

        page.evaluate('id=>uxEditor.select([id])', second)
        open_tree_menu(second)
        page.locator('#context-remove').click()
        page.locator('#confirm-ok').click()
        page.wait_for_function('id=>!uxEditor.model.nodes.has(id)', arg=second)
        page.locator('#undo').click()
        page.wait_for_function('id=>uxEditor.model.nodes.has(id)', arg=second)

        page.evaluate('id=>uxEditor.select([id])', first)
        point = canvas_point(first)
        assert point['hit'] == first, point
        page.mouse.click(point['x'], point['y'], button='right')
        page.locator('#object-context-menu').wait_for(state='visible')
        assert page.evaluate('(id)=>uxEditor.selected.length===1&&uxEditor.selected[0]===id', first)
        page.screenshot(path='.tmp_shots/context_menu_viewport.png', full_page=True)
        page.keyboard.press('Escape')
        assert page.locator('#object-context-menu').is_hidden()

        before = page.evaluate('uxEditor.scene.camera.position.toArray()')
        page.mouse.move(point['x'], point['y'])
        page.mouse.down(button='right')
        page.mouse.move(point['x'] + 90, point['y'] + 45, steps=8)
        page.mouse.up(button='right')
        page.wait_for_timeout(250)
        after = page.evaluate('uxEditor.scene.camera.position.toArray()')
        assert before != after and page.locator('#object-context-menu').is_hidden()
        assert page.evaluate('(id)=>uxEditor.selected.length===1&&uxEditor.selected[0]===id', first)

        point = canvas_point(second)
        assert point['hit'] == second, point
        page.mouse.click(point['x'], point['y'], button='right')
        assert page.locator('#object-context-menu').is_hidden()
        assert page.evaluate('(id)=>uxEditor.selected.length===1&&uxEditor.selected[0]===id', first)

        blank = page.evaluate("""() => {
          const s=uxEditor.scene,r=s.renderer.domElement.getBoundingClientRect();
          for(const fy of [.15,.85])for(const fx of [.12,.88]){
            const x=r.left+r.width*fx,y=r.top+r.height*fy;
            if(document.elementFromPoint(x,y)===s.renderer.domElement&&!s.pick({clientX:x,clientY:y,altKey:false}))return {x,y};
          }return null;
        }""")
        assert blank
        page.mouse.click(blank['x'], blank['y'], button='right')
        assert page.locator('#object-context-menu').is_hidden()
        assert page.evaluate('(id)=>uxEditor.selected.length===1&&uxEditor.selected[0]===id', first)

        print('树：已选才弹菜单 / 多选保持 / 打组 / 解组·保留 / 隐藏显示 / 删除撤销: OK')
        print('视口：已选块菜单 / Esc / 未选块与空白不弹 / 右键拖动仍平移: OK')
        print('隐藏范围:', scope)
        print('页面错误:', errors, '工程写请求数:', len(writes))
        assert not errors and not writes
    finally:
        browser.close()
