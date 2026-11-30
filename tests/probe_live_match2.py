# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""一次性只读：确认重启后配方（含任务发布形态的统计位置）能被 /match 求值并匹配。用完删除。"""
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True); page = b.new_page(); page.set_default_timeout(180000)
    page.goto("http://127.0.0.1:8128/", wait_until="domcontentloaded")
    page.wait_for_function("window.uxEditor && uxEditor.slicing.online", timeout=60000)
    print(page.evaluate("""async () => {
      const u=uxEditor,M=new UXModel.Model(u.model.topo,u.model.provenance);M.restore(u.model.snapshot());
      const items=UXProduction.catalog(M,['work'],2).filter(i=>i.kind==='weight');let hit=0,miss=0,err=[];
      for(const it of items){let s;try{s=await UXProduction.source(M,u.data,it);}catch(e){err.push(it.id+':'+e.message);continue;}
        const r=await fetch('/api/production/match',{method:'POST',headers:{'Content-Type':'application/json','X-Snowglass-Token':u.slicing.token},body:JSON.stringify({...s,project_dir:u.getProject().project_dir})});
        const v=await r.json();if(!r.ok)err.push(it.id+':'+(v.error||r.status));else v.matched?hit++:miss++;}
      const sample=await UXProduction.source(M,u.data,items[0]);
      return {sources:items.length,hit,miss,errors:err.slice(0,3),firstTensor:sample.recipe.tensors[0]};}"""))
    b.close()
