from playwright.sync_api import sync_playwright

JS = """() => {
  const t = id => document.getElementById(id);
  const btn = t('generate-annotations');
  const panel = document.getElementById('properties');
  const r = btn ? btn.getBoundingClientRect() : null;
  const cs = btn ? getComputedStyle(btn) : null;
  return {
    selected: window.uxEditor?.selected,
    buttonExists: !!btn,
    buttonText: btn ? btn.textContent : null,
    disabled: btn ? btn.disabled : null,
    rect: r ? {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)} : null,
    display: cs ? cs.display : null,
    visibility: cs ? cs.visibility : null,
    pointerEvents: cs ? cs.pointerEvents : null,
    panelScroll: panel ? {scrollH: panel.scrollHeight, clientH: panel.clientHeight} : null,
    previewText: t('annotation-preview') ? t('annotation-preview').textContent : null,
  };
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    logs = []
    page.on("pageerror", lambda e: logs.append("PAGEERROR " + str(e)))
    page.goto("http://127.0.0.1:8128/", wait_until="load", timeout=30000)
    page.wait_for_timeout(6000)

    print("initial:", page.evaluate(JS))
    page.evaluate("() => window.uxEditor.select(['L16.down'])")
    page.wait_for_timeout(800)
    print("after select L16.down:", page.evaluate(JS))

    if page.locator("#generate-annotations").count():
        try:
            page.click("#generate-annotations", timeout=3000)
            page.wait_for_timeout(800)
            print("after click:", page.evaluate("""() => {
              const t = id => document.getElementById(id);
              const d = t('confirm-dialog');
              return {dialogOpen: d ? d.open : null, dialogBody: t('confirm-body') ? t('confirm-body').textContent.slice(0,160) : null,
                      status: t('status') ? t('status').textContent : null};
            }"""))
        except Exception as exc:
            print("click failed:", str(exc)[:200])
    print("errors:", logs[:4])
    browser.close()
