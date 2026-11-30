# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""双树与双中心的隔离前端回归，不截图、不读权重、不改用户工程。

用法：uv run --offline --script tests/test_group_views.py
浏览器只在新建的临时 context 内加载脚本和拓扑；不访问工程写接口。
"""
import json
import re
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "prototype/editor_ux/20261122-055413-124110"


class FrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="msedge", headless=True)
        cls.context = cls.browser.new_context(viewport={"width": 1600, "height": 1050})
        cls.page = cls.context.new_page()
        cls.page.set_default_timeout(15000)
        html = (BUNDLE / "index.html").read_text(encoding="utf-8")
        html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)
        html = re.sub(r"<link\b[^>]*>", "", html)
        cls.page.set_content(html)
        cls.page.add_style_tag(content=(BUNDLE / "assets/editor.css").read_text(encoding="utf-8"))
        cls.page.add_script_tag(url="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js")
        for name in ("curve_math", "coordinates", "layout", "model", "annotation_math",
                     "annotation_state", "tree", "inspector", "data", "scene"):
            cls.page.add_script_tag(path=str(BUNDLE / "assets" / (name + ".js")))
        topology = json.loads((ROOT / "prototype/data/qwen35_9b.topo.json").read_text(encoding="utf-8"))
        cls.page.evaluate("topo => window.testTopo = topo", topology)
        cls.page.evaluate("""() => {
          const T=THREE;
          window.testHelpers={
            assert:(ok,text)=>{if(!ok)throw Error(text);},
            pos:m=>new T.Vector3().setFromMatrixPosition(m),
            fresh:()=>new UXModel.Model(testTopo,{topology_sha256:'test-topo',manifest_sha256:'test-manifest',bundle:'test'}),
            fixture:()=>{const m=testHelpers.fresh(),ids=['embed','lm_head','L16.down'];
              m.setLocalTRS('work',{t:[2,-3,5],r:[.2,-.1,.3],s:[1.1,.9,1.2]});
              m.setLocalTRS('embed',{t:[1,2,-1],r:[.1,.2,0],s:[1.2,.8,1]});
              const group=m.group(ids);return {m,ids,group};},
            around:(center,linear)=>new T.Matrix4().makeTranslation(...center.toArray())
              .multiply(linear).multiply(new T.Matrix4().makeTranslation(...center.clone().negate().toArray())),
            close:(a,b,text)=>{if(a.length!==b.length||a.some((v,i)=>Math.abs(v-b[i])>1e-7))throw Error(text);}
          };
        }""")

    @classmethod
    def tearDownClass(cls):
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()

    def js(self, source):
        return self.page.evaluate(source)

    def test_tree_views_preserve_identity_and_source_location(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),data={groups:new Map()},before=JSON.stringify(m.snapshot());
          const own=new UXTree(m,data,()=>{},()=>{}),groups=new UXTree(m,data,()=>{},()=>{},
            {view:'groups',element:'group-tree',search:'group-tree-search'});
          own.open=new Set(m.nodes.keys());groups.open=new Set(m.nodes.keys());own.render();groups.render();
          H.assert(!own.flat.includes(group)&&groups.flat.includes(group),'组没有单独出现在组树');
          ids.forEach(id=>H.assert(own.flat.includes(id)&&groups.flat.includes(id),'成员没有在两树同时出现'));
          H.assert(own.parents.get('L16.down')==='layer-16','打组改变了归属树源层');
          H.assert(JSON.stringify(m.snapshot())===before,'渲染树修改了模型或复制身份');
          const labels=m.createLabels(m.planLabels('embed')),label=m.children(labels)[0].id;
          own.render();groups.render();H.assert(!own.flat.includes(labels)&&groups.flat.includes(labels),'标签组仍藏在归属树');
          own.revealTo([label]);groups.revealTo([label]);
          H.assert(own.flat.includes(label)&&groups.flat.includes(label),'标签成员未在两树重复显示');
        }""")

    def test_tree_selection_and_range_use_clicked_view(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),data={groups:new Map()};let chosen=[];
          let own,groups;const select=(items,mode,origin)=>{chosen=mode==='range'?origin.rangeTo(items[0]):items;
            origin.anchor ||= items[0];own.selection(chosen);groups.selection(chosen);};
          own=new UXTree(m,data,select,()=>{});groups=new UXTree(m,data,select,()=>{},
            {view:'groups',element:'group-tree',search:'group-tree-search'});
          own.open=new Set(m.nodes.keys());groups.open=new Set(m.nodes.keys());own.render();groups.render();
          const row=(tree,id)=>tree.element.querySelector('[data-id="'+id+'"]');
          row(groups,ids[0]).click();H.assert(row(own,ids[0]).classList.contains('selected'),'组树选择未同步归属树');
          const last=groups.flat.filter(id=>ids.includes(id)).at(-1);
          row(groups,last).dispatchEvent(new MouseEvent('click',{bubbles:true,shiftKey:true}));
          H.assert(chosen.every(id=>groups.flat.includes(id))&&chosen.length>1,'组树Shift范围用了另一树索引');
        }""")

    def test_ownership_layer_selects_displayed_grouped_members(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),tree=new UXTree(m,{groups:new Map()},()=>{},()=>{});
          tree.render();const targets=tree.selectionTargets(['layer-16']);
          H.assert(targets.includes('L16.down'),'归属树原层选择遗漏已打组成员');
          H.assert(!targets.includes(group),'归属树操作复制或引入了组身份');
        }""")

    def test_group_tree_rename_nested_and_ungroup(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),data={groups:new Map()},other=m.group(['L00.up']);
          const outer=m.group([group,other]),groups=new UXTree(m,data,()=>{},()=>{},
            {view:'groups',element:'group-tree',search:'group-tree-search'});
          groups.open=new Set(m.nodes.keys());groups.render();H.assert(groups.rootIds.length===1&&groups.rootIds[0]===outer,'嵌套组被重复列为根');
          m.rename(group,'重命名测试组');groups.render();
          H.assert(groups.element.querySelector('[data-id="'+group+'"] .tree-name').textContent==='重命名测试组','重命名没有刷新');
          const old=ids.map(id=>m.world(id).toArray());m.ungroup(group);groups.render();
          H.assert(!groups.flat.includes(group),'解组没有移除组树节点');
          ids.forEach((id,i)=>H.close(m.world(id).toArray(),old[i],'解组改变世界位置'));
        }""")

    def test_tree_and_properties_fit_sidebar(self):
        for width, height in ((1600, 1050), (1280, 720)):
            self.page.set_viewport_size({"width": width, "height": height})
            self.js("""() => {
              const H=testHelpers,s=document.getElementById('sidebar').getBoundingClientRect(),
                t=document.querySelector('.tree-panel').getBoundingClientRect(),
                g=document.querySelector('.group-tree-panel').getBoundingClientRect(),
                p=document.querySelector('.property-panel').getBoundingClientRect();
              H.assert(t.bottom<=g.top+1&&g.bottom<=p.top&&p.bottom<=s.bottom+1,'组树挤出属性区');
              H.assert(document.getElementById('group-tree').clientHeight>0,'组树无可滚动高度');
            }""")
        self.page.set_viewport_size({"width": 1600, "height": 1050})

    def test_individual_rotation_repeated_and_nested(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),other=m.group(['L00.up']),outer=m.group([group,other]);
          const leaves=m.leaves([outer]);m.setGroupCenter(outer,'individual');
          for(let step=0;step<3;step++){
            const old=leaves.map(id=>m.world(id)),center=m.bounds([outer]).getCenter(new THREE.Vector3()),
              linear=new THREE.Matrix4().makeRotationY(.23),d=H.around(center,linear);
            m.transform([outer],d,'rotate');
            leaves.forEach((id,i)=>H.close(m.world(id).toArray(),linear.clone().multiply(old[i]).setPosition(H.pos(old[i])).toArray(),'各自旋转丢旧local、漂移或嵌套父链错误'));
          }
        }""")

    def test_group_scale_translation_and_switch(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture();m.setGroupCenter(group,'individual');
          const old=ids.map(id=>m.world(id)),linear=new THREE.Matrix4().makeScale(1.4,.7,1.2),d=H.around(m.bounds([group]).getCenter(new THREE.Vector3()),linear);
          m.transform([group],d,'scale');ids.forEach((id,i)=>H.close(m.world(id).toArray(),linear.clone().multiply(old[i]).setPosition(H.pos(old[i])).toArray(),'各自缩放移动中心'));
          const before=ids.map(id=>m.world(id));m.transform([group],new THREE.Matrix4().makeTranslation(1,2,3),'translate');
          ids.forEach((id,i)=>H.close(H.pos(m.world(id)).toArray(),H.pos(before[i]).add(new THREE.Vector3(1,2,3)).toArray(),'各自模式破坏平移'));
          const fixed=ids.map(id=>m.world(id).toArray());m.setGroupCenter(group,'group');ids.forEach((id,i)=>H.close(m.world(id).toArray(),fixed[i],'切换模式跳变'));
          const delta=H.around(m.bounds([group]).getCenter(new THREE.Vector3()),new THREE.Matrix4().makeRotationZ(.2));m.transform([group],delta,'rotate');
          ids.forEach((id,i)=>H.close(m.world(id).toArray(),delta.clone().multiply(new THREE.Matrix4().fromArray(fixed[i])).toArray(),'总体模式被破坏'));
        }""")

    def test_numeric_individual_undo_save_and_legacy(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture();m.setGroupCenter(group,'individual');const old=ids.map(id=>H.pos(m.world(id))),before=m.snapshot();
          const trs=m.localTRS(group);trs.r[2]+=.35;trs.s[1]*=1.4;m.setLocalTRS(group,trs);
          ids.forEach((id,i)=>H.close(H.pos(m.world(id)).toArray(),old[i].toArray(),'数字旋缩绕过各自'));
          const after=m.snapshot();m.undo();H.assert(JSON.stringify(m.snapshot())===JSON.stringify(before),'撤销丢状态');m.redo();H.assert(JSON.stringify(m.snapshot())===JSON.stringify(after),'重做丢状态');
          const parent=m.chain(m.nodes.get(group).parent),shift=new THREE.Vector3(.4,.5,.6).applyMatrix3(new THREE.Matrix3().setFromMatrix4(parent)),next=m.localTRS(group);
          next.t=next.t.map((v,i)=>v+[.4,.5,.6][i]);next.r[0]+=.1;m.setLocalTRS(group,next);
          ids.forEach((id,i)=>H.close(H.pos(m.world(id)).toArray(),old[i].clone().add(shift).toArray(),'显式平移与pivot补偿混淆'));
          const restored=H.fresh();restored.load(m.snapshot());ids.forEach(id=>H.close(restored.world(id).toArray(),m.world(id).toArray(),'保存恢复丢各自变换'));
          const legacy=m.snapshot();delete legacy.nodes.find(n=>n.id===group).data;restored.load(legacy);H.assert(restored.groupCenter(group)==='group','旧工程默认不是总体');
        }""")

    def test_temporary_multi_selection_individual(self):
        self.js("""() => {
          const H=testHelpers,m=H.fresh(),ids=['embed','lm_head'],old=ids.map(id=>m.world(id)),linear=new THREE.Matrix4().makeRotationX(.3);
          const d=H.around(m.bounds(ids).getCenter(new THREE.Vector3()),linear);
          m.transform(ids,d,'rotate','individual');ids.forEach((id,i)=>H.close(m.world(id).toArray(),linear.clone().multiply(old[i]).setPosition(H.pos(old[i])).toArray(),'临时多选没有各自模式'));
        }""")

    def test_app_controls_gumball_and_tree_state(self):
        # 运行完整 app，所有工程 API 在隔离 context 中模拟，不切换正在使用的服务工程。
        context = self.browser.new_context(viewport={"width": 1600, "height": 1050})
        page = context.new_page()
        page.set_default_timeout(15000)
        errors, writes = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        topo = self.page.evaluate("() => testTopo")
        def route_request(route):
            request = route.request
            if not request.url.startswith("http://snowglass.test:8128/"):
                route.continue_()
                return
            path = request.url.split("http://snowglass.test:8128", 1)[1].split("?", 1)[0]
            if request.method != "GET":
                writes.append(path)
                route.abort()
                return
            payloads = {
                "/api/project": {"open": True, "name": "隔离测试工程", "files": {
                    "topology": "/p/topology.json", "manifest": "/p/manifest.json", "provenance": "/p/provenance.json"}},
                "/p/topology.json": topo,
                "/p/manifest.json": {"blocks": [], "tensors": []},
                "/p/provenance.json": {"topology_sha256": "test-topo", "manifest_sha256": "test-manifest", "bundle": "test"},
                "/api/slice1/capabilities": {"kind": "snowglass.slice1-service.v1", "recipe": "on-demand-v1", "token": "test"},
            }
            if path in payloads:
                route.fulfill(json=payloads[path])
                return
            file = (BUNDLE / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if not file.is_relative_to(BUNDLE) or not file.is_file():
                route.fulfill(status=404, body="测试资源不存在")
                return
            content_type = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}.get(file.suffix, "text/plain")
            route.fulfill(body=file.read_bytes(), content_type=content_type)
        context.route("**/*", route_request)
        try:
            page.goto("http://snowglass.test:8128/", wait_until="domcontentloaded")
            page.wait_for_function("window.uxEditor && uxEditor.slicing.online")
            page.evaluate("""async () => {
              const u=uxEditor,m=u.model;u.inspector.open.add('transform');
              m.setLocalTRS('embed',{t:[2,1,-1],r:[.1,.2,0],s:[1.2,.9,1]});
              u.select(['embed','lm_head']);await u.group();window.testGroup=u.selected[0];
            }""")
            page.locator("#group-tree [data-id='" + page.evaluate("testGroup") + "']").click()
            page.locator("#group-transform-center").select_option("individual")
            result = page.evaluate("""() => {
              const u=uxEditor,m=u.model,s=u.scene,ids=m.leaves([testGroup]),old=ids.map(id=>m.world(id));
              const pos=w=>new THREE.Vector3().setFromMatrixPosition(w),close=(a,b)=>{if(a.some((v,i)=>Math.abs(v-b[i])>1e-7))throw Error('gumball事件后中心漂移或位姿错误');};
              s.setMode('rotate');s.gumball.dragging=true;
              for(let i=0;i<2;i++){
                s.pivot.rotateZ(.2);s.pivot.updateMatrixWorld();
                const delta=s.pivot.matrixWorld.clone().multiply(s.startPivot.clone().invert());
                s.gumball.dispatchEvent({type:'objectChange'});
                ids.forEach((id,k)=>close(m.world(id).toArray(),delta.clone().multiply(old[k]).setPosition(pos(old[k])).toArray()));
              }
              s.gumball.dragging=false;
              const drift=Math.max(...ids.map((id,k)=>pos(m.world(id)).distanceTo(pos(old[k]))));
              const saved=u.getProject();if(!saved.view.groupOpen.includes(testGroup))throw Error('组树展开状态未保存');
              if(document.querySelector('#tree [data-id="'+testGroup+'"]'))throw Error('组仍嵌套在归属树');
              return {max_centre_drift_mm:drift,group_open_saved:true};
            }""")
            self.assertLess(result["max_centre_drift_mm"], 1e-7)
            page.evaluate("""() => {
              window.numericCentres=uxEditor.model.leaves([testGroup]).map(id=>({id,position:new THREE.Vector3().setFromMatrixPosition(uxEditor.model.world(id)).toArray()}));
            }""")
            page.locator("#properties [data-trs='r'][data-axis='1']").fill("15")
            page.locator("#properties [data-trs='r'][data-axis='1']").press("Tab")
            page.wait_for_timeout(100)
            page.evaluate("""async () => {
              const u=uxEditor;
              for(const {id,position} of numericCentres){const current=new THREE.Vector3().setFromMatrixPosition(u.model.world(id)).toArray();if(current.some((v,i)=>Math.abs(v-position[i])>1e-7))throw Error('属性面板数字旋转改变各自中心');}
              const saved=u.getProject();u.groupTree.open.clear();await u.loadProject(saved);
              if(!u.groupTree.open.has(testGroup))throw Error('组树展开状态没有恢复');
            }""")
            page.evaluate("""() => {
              const u=uxEditor;u.select(['embed','lm_head']);u.inspector.open.add('transform');u.inspector.render();
            }""")
            page.locator("#selection-transform-center").select_option("individual")
            self.assertEqual(page.evaluate("uxEditor.scene.selectionCenter"), "individual")
            self.assertEqual(writes, [], "测试误发工程写请求")
            self.assertEqual(errors, [])
            print("gumball max_centre_drift_mm=" + str(result["max_centre_drift_mm"]), flush=True)
        finally:
            context.close()

    def test_existing_label_pivots_unchanged(self):
        self.page.evaluate("() => window.uxEditor={model:testHelpers.fresh()}")
        self.page.add_script_tag(path=str(ROOT / "tests/pivot_checks.js"))
        self.assertEqual(len(self.js("() => PivotTests.run()")), 4)


if __name__ == "__main__":
    unittest.main()
