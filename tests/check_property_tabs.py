# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""真实服务页面的面板分类闭环；只改临时浏览器内内存，不请求工程写接口。"""
import json
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport={'width': 1600, 'height': 1050})
    errors, writes = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: writes.append(r.url) if r.method != 'GET' else None)
    page.goto('http://127.0.0.1:8128', wait_until='domcontentloaded')
    page.wait_for_function('window.uxEditor && uxEditor.slicing.online')
    page.wait_for_timeout(1200)  # 等服务初始化与工程快照恢复完成；online 早于最后的选区恢复
    def selected_tab():
        return page.locator('#properties .property-tabs [data-tab][aria-pressed="true"]').inner_text()
    def visible_fields():
        return page.evaluate("[...document.querySelectorAll('#properties .prop-section')].filter(d=>!d.hidden).map(d=>d.dataset.tab)")
    page.evaluate("uxEditor.select(['global'])")
    print('全局默认选项卡:', selected_tab())
    assert selected_tab() == '通用'
    assert 'slice' not in visible_fields()
    page.locator('#properties .property-tabs button[data-tab="slice"]').click()
    assert visible_fields() and all(tab == 'slice' for tab in visible_fields())
    block = page.evaluate("[...uxEditor.model.nodes.values()].find(n=>n.type==='block').id")
    page.evaluate("id=>uxEditor.select([id])", block)
    assert page.evaluate('uxEditor.selected[0]') == block
    page.wait_for_timeout(600)  # 等选区触发的统计刷新完成，避免测试点到一个即将被替换的旧面板
    print('一级输入:', page.evaluate("[...uxEditor.inspector.content.querySelectorAll('input,select')].map(e=>e.id)"), 'errors=', errors)
    print('面板状态:', page.evaluate("({ids:uxEditor.inspector.ids,tab:uxEditor.inspector.tab,types:uxEditor.inspector.ids.map(id=>uxEditor.model.nodes.get(id)?.type),text:uxEditor.inspector.content.textContent.slice(0,200)})"))
    field = page.locator('#properties #field-gridZ')
    page.locator('#properties details[data-tab="slice"]').first.locator('summary').click()
    before = page.evaluate("id=>uxEditor.model.resolve(id,'gridZ').value", block)
    field.fill('30')
    page.keyboard.press('Tab')  # 用浏览器级键盘失焦；字段提交会重建面板，不能拿旧句柄继续按键
    page.wait_for_timeout(100)
    after = page.evaluate("id=>uxEditor.model.resolve(id,'gridZ')", block)
    print('实际字段写入:', json.dumps(after))
    print('写入前/输入框:', before, field.input_value(), 'errors=', errors)
    assert after['value'] == 30 and after['source'] == block and after['own']
    page.locator('#properties .property-tabs button[data-tab="subcell"]').click()
    assert visible_fields() and all(tab == 'subcell' for tab in visible_fields()) and page.locator('#properties #field-subI').count() == 1
    assert page.locator('#properties #field-gridZ').is_hidden()
    page.locator('#properties details[data-tab="subcell"]').first.locator('summary').click()
    page.screenshot(path='.tmp_shots/property_tabs.png', full_page=True)
    print('二级分类字段与密度读数: OK')
    print('页面错误:', errors)
    print('工程写请求数:', len(writes))
    assert not errors and not writes
    browser.close()
