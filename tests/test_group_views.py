# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""文件树并列子树与双中心的隔离前端回归，不截图、不读权重、不改用户工程。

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
        cls.page.add_style_tag(content=(BUNDLE / "assets/base.css").read_text(encoding="utf-8"))
        cls.page.add_style_tag(content=(BUNDLE / "assets/editor.css").read_text(encoding="utf-8"))
        cls.page.add_script_tag(url="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js")
        for name in ("curve_math", "coordinates", "layout", "model", "annotation_math",
                     "annotation_state", "glyph_geometry", "annotation_view", "annotation_ui", "tree", "curve_ui", "inspector", "data", "rotation_snap", "scene", "edit_geometry", "progressive_snow", "slicing", "production"):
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
            close:(a,b,text)=>{if(a.length!==b.length||a.some((v,i)=>Math.abs(v-b[i])>1e-7))throw Error(text);},
            syntheticData:()=>{const d=new UXData.Data({blocks:[],tensors:[]});d.groups.set('embed',{id:'embed',tensors:[{file:'text',gguf:'synthetic'}]});d.fresh=()=>true;d.sources=()=>({matched:true});
              d.tensor=async()=>({name:'synthetic',key:'text:synthetic',matched:true,actualConvention:'gguf',reference_white:1,
                channel_hashes:{full:'test-data'},channel_runs:{full:'test'},spectral:{method:'direct'},windows:{full:{low:0,high:1}},
                parts:[{name:'main',grid:[2,1,2],counts:[1,1,1,1],full:[0,.25,.5,1]}]});return d;},
            bareScene:m=>{const s=Object.create(UXScene.prototype);Object.assign(s,{model:m,unit:new T.BoxGeometry(1,1,1),snow:new T.Group(),snowMeshes:new Map(),exposure:1,
              orbit:new T.EventDispatcher(),gumball:new T.EventDispatcher(),renderer:{domElement:document.createElement('canvas')},render:()=>{}});return s;}
          };
        }""")

    @classmethod
    def tearDownClass(cls):
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()

    def js(self, source):
        return self.page.evaluate(source)

    def test_rotation_snap_regions_and_quaternion(self):
        # 只用合成手势检查角度，不操作真实工程；运行须由用户授权。
        self.js("""() => {
          const H=testHelpers,T=THREE,step=Math.PI/12,snap=Object.create(UXRotationSnap.prototype);
          let outside=true,polar=0;
          const g={dragging:true,mode:'rotate',axis:'Z',space:'world',rotationAxis:new T.Vector3(0,0,1),object:new T.Object3D(),rotationAngle:0};
          snap.control=g;snap.sample=()=>({angle:polar,outside});
          H.assert(snap.projected(null,0)===null,'空参考面不能读取默认radius或抛错');
          const fresh=(outside)=>({frame:{},outside,offset:0,last:0,unwrapped:0,previous:0,start:0,acquiring:null,valid:true,quaternion:new T.Quaternion()});
          snap.state=fresh(true);
          const move=angle=>{polar=angle;g.rotationAngle=angle;g.object.quaternion.setFromAxisAngle(g.rotationAxis,angle);snap.correct();return snap.state.last;};
          const close=(a,b)=>H.assert(Math.abs(a-b)<1e-9,'旋转转角错误：'+a+' / '+b);
          close(move(.1),.1);outside=false;close(move(.11),.1);
          H.assert(snap.state.acquiring,'跨内圈没有等待刻度');
          close(move(.11+step-.1),step);
          H.assert(!snap.state.acquiring,'到刻度没有吸附');
          close(move(.11+2*step-.1),2*step);
          H.assert(g.object.quaternion.angleTo(new T.Quaternion().setFromAxisAngle(g.rotationAxis,2*step))<1e-7,'吸附仅改读数未改姿态');
          outside=true;close(move(.6),2*step);close(move(.65),2*step+.05);
          H.assert(!snap.state.acquiring,'回外圈仍有捕获状态');
          outside=false;const current=snap.state.last;close(move(.66),current);
          snap.state=fresh(false);
          close(move(-.30),-step);
          g.space='local';close(move(.30),step);
          H.assert(g.object.quaternion.angleTo(new T.Quaternion().setFromAxisAngle(g.rotationAxis,step))<1e-7,'局部轴吸附四元数错误');
          outside=true;g.space='world';g.axis='E';snap.state=fresh(true);
          close(move(3.1),3.1);close(move(-3.1),2*Math.PI-3.1);
        }""")

    def test_rotation_gizmo_cardinal_geometry_and_ticks(self):
        # 检查真实r128抓手，不只检查代理四元数；不会写用户工程。
        self.js("""() => {
          const H=testHelpers,T=THREE,world=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.01,1000),canvas=document.createElement('canvas');
          const object=new T.Object3D(),g=new T.TransformControls(camera,canvas);world.add(object,g);g.attach(object);g.setMode('rotate');
          const snap=Object.create(UXRotationSnap.prototype);snap.control=g;snap.state=null;snap.scene={element:document.documentElement};snap.installGizmo();
          const visual=g._gizmo.gizmo.rotate,picker=g._gizmo.picker.rotate,before=object.quaternion.toArray();
          H.assert(!visual.children.some(c=>c.name==='E')&&!picker.children.some(c=>c.name==='E'),'黄E圈或不可见E拾取目标仍在');
          H.assert(visual.children.filter(c=>c.userData.rotationTicks).length===3,'三轴实体刻度没有装入抓手');
          for(const position of [[4,-6,5],[-8,5,3]]){
            camera.position.set(...position);camera.lookAt(0,0,0);g.updateMatrixWorld();
            for(const [axis,v] of Object.entries({X:[0,0,1],Y:[1,0,0],Z:[0,1,0]})){
              const handle=visual.children.find(c=>c.name===axis&&c.userData.rotationGrabber);
              handle.geometry.computeBoundingBox();const direction=handle.geometry.boundingBox.getCenter(new T.Vector3()).applyMatrix4(handle.matrixWorld).normalize();
              H.assert(direction.distanceTo(new T.Vector3(...v))<1e-6,axis+'抓手仍随相机偏离正90度');
              const ticks=visual.children.find(c=>c.name===axis&&c.userData.rotationTicks);
              H.assert(ticks.visible&&ticks.geometry.attributes.position.count===48,'轴面15度刻度缺失');
            }
          }
          H.close(object.quaternion.toArray(),before,'调整抓手误转了对象');g.dispose();
        }""")

    def test_rotation_guide_reaches_layered_render_exit(self):
        # 主页面用PixelLayers接管scene.render；接线回归必须检查这个实际出口，而不只Scene.render。
        scene=(BUNDLE/'assets/scene.js').read_text(encoding='utf-8')
        layered=(BUNDLE/'assets/pixel_layers.js').read_text(encoding='utf-8')
        self.assertIn('drawRotationGuide(){',scene)
        self.assertIn('this.drawWorldAxes();this.drawRotationGuide();',scene)
        self.assertIn('s.drawWorldAxes();s.drawRotationGuide();',layered)

    def test_tree_views_preserve_identity_and_source_location(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),data={groups:new Map()},before=JSON.stringify(m.snapshot());
          const tree=new UXTree(m,data,()=>{},()=>{});tree.open=new Set(m.nodes.keys());tree.groupOpen=new Set(m.nodes.keys());tree.sections=new Set(['ownership','labels','groups']);tree.render();
          const row=(view,id)=>tree.element.querySelector('[data-view="'+view+'"][data-id="'+id+'"]');
          H.assert(document.querySelectorAll('[role="tree"]').length===1&&!document.getElementById('group-tree'),'仍有两个独立树窗口');
          const sections=[...tree.element.querySelectorAll('[data-section]')];
          H.assert(sections.map(r=>r.querySelector('.tree-name').textContent).join('|')==='权重主体|毛坯参照|文本标签树|组树','四个并列分支的名称或顺序错误');
          H.assert(!tree.entries.has('ownership:$ownership'),'默认对象树外层仍存在');
          H.assert(tree.openState(tree.entries.get('ownership:work'))===tree.open&&tree.openId(tree.entries.get('ownership:work'))==='work','权重主体未沿用真实节点展开状态');
          H.assert(tree.openState(tree.entries.get('ownership:refs'))===tree.open&&tree.openId(tree.entries.get('ownership:refs'))==='refs','毛坯参照的展开状态不独立');
          sections.forEach(r=>H.assert(tree.entries.get(r.dataset.key).parent==='main:project'&&r.getAttribute('aria-level')==='2','子树不属于同一工程根'));
          H.assert(row('groups',group)&&!row('ownership',group),'组混入归属树');
          ids.forEach(id=>H.assert(row('ownership',id)&&row('groups',id),'成员没有在并列子树显示同一身份'));
          H.assert(tree.parents.get('L16.down')==='layer-16','打组改变了归属树源层');
          H.assert(JSON.stringify(m.snapshot())===before,'渲染树修改了模型或复制身份');
          const legacy=JSON.parse(before);legacy.nodes.find(n=>n.id==='work').name='作品／模型';legacy.nodes.find(n=>n.id==='refs').name='幽灵毛坯';m.restore(legacy);
          H.assert(m.nodes.get('work').name==='权重主体'&&m.nodes.get('refs').name==='毛坯参照','旧工程系统根名称未更新');
          const labels=m.createLabels(m.planLabels('embed')),label=m.children(labels)[0].id;tree.revealTo([label]);
          H.assert(row('labels',labels)&&row('labels',label),'标签组与文字没有显示在文本标签子树');
          H.assert(!row('ownership',labels)&&!row('groups',labels)&&!row('ownership',label),'文本标签仍混入组树或归属树');
        }""")

    def test_tree_selection_and_range_use_clicked_view(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),data={groups:new Map()};let chosen=[];
          const select=(items,mode,origin)=>{if(mode==='range')chosen=origin.rangeTo(items[0]);
            else{chosen=mode==='toggle'?chosen.filter(id=>!items.includes(id)).concat(items.filter(id=>!chosen.includes(id))):items;origin.setAnchor(items.at(-1));}origin.selection(chosen);};
          const tree=new UXTree(m,data,select,()=>{});tree.open=new Set(m.nodes.keys());tree.groupOpen=new Set(m.nodes.keys());tree.sections=new Set(['ownership','groups']);tree.render();
          const row=(view,id)=>tree.element.querySelector('[data-view="'+view+'"][data-id="'+id+'"]');
          row('groups',ids[0]).click();H.assert(row('ownership',ids[0]).classList.contains('selected'),'同一对象选择未联动');
          const last=m.children(group).at(-1).id;
          row('groups',last).dispatchEvent(new MouseEvent('click',{bubbles:true,shiftKey:true}));
          H.assert(chosen.length===ids.length&&chosen.every(id=>ids.includes(id)),'Shift范围用了同id的归属条目位置');
          row('ownership',ids[0]).dispatchEvent(new MouseEvent('click',{bubbles:true,ctrlKey:true}));
          H.assert(!chosen.includes(ids[0])&&!row('groups',ids[0]).classList.contains('selected'),'Ctrl取消没有同步同一身份');
          H.assert(new Set(chosen).size===chosen.length,'重复显示产生重复选择');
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
          const outer=m.group([group,other]),tree=new UXTree(m,data,()=>{},()=>{});
          tree.groupOpen=new Set(m.nodes.keys());tree.sections=new Set(['ownership','groups']);tree.render();
          H.assert(tree.entryChildren.get('groups:$groups').length===1&&tree.entries.get('groups:'+outer).parent==='groups:$groups','嵌套组被重复列为根');
          m.rename(group,'重命名测试组');tree.render();
          H.assert(tree.element.querySelector('[data-id="'+group+'"] .tree-name').textContent==='重命名测试组','重命名没有刷新');
          const old=ids.map(id=>m.world(id).toArray());m.ungroup(group);tree.render();
          H.assert(!tree.flat.includes(group),'解组没有移除组树节点');
          ids.forEach((id,i)=>H.close(m.world(id).toArray(),old[i],'解组改变世界位置'));
        }""")

    def test_tree_and_properties_fit_sidebar(self):
        for width, height in ((1600, 1050), (1280, 720)):
            self.page.set_viewport_size({"width": width, "height": height})
            self.js("""() => {
              const H=testHelpers,s=document.getElementById('sidebar').getBoundingClientRect(),
                t=document.querySelector('.tree-panel').getBoundingClientRect(),
                p=document.querySelector('.property-panel').getBoundingClientRect(),
                tree=document.getElementById('tree');
              H.assert(t.bottom<=p.top&&p.bottom<=s.bottom+1,'文件树挤出属性区');
              H.assert(tree.clientHeight>0&&getComputedStyle(tree).overflowY==='auto','文件树没有统一滚动区');
              H.assert(!document.querySelector('.group-tree-panel'),'仍保留独立组树面板');
              H.assert(!document.querySelector('#new-box,#new-cylinder,.tree-tools,.tree-batch'),'第一批已撤的左栏入口仍存在');
              const panel=document.querySelector('.tree-panel'),search=document.getElementById('tree-search'),actions=document.querySelector('.tree-actions');
              H.assert(search.getBoundingClientRect().bottom<=actions.getBoundingClientRect().top&&actions.getBoundingClientRect().bottom<=tree.getBoundingClientRect().top,'对象操作不在搜索框与树本体之间');
              H.assert([...actions.querySelectorAll('button')].map(b=>b.id).join('|')==='group|ungroup|ungroup-keep|remove','对象按钮被合并或顺序改变');
              H.assert(document.getElementById('property-title').textContent==='属性','属性面板没有固定标题');
              H.assert(panel.querySelector('.panel-heading h2').textContent==='文件树','文件树标题改变');
            }""")
        self.page.set_viewport_size({"width": 1600, "height": 1050})

    def test_shared_search_and_independent_section_collapse(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture(),tree=new UXTree(m,{groups:new Map()},()=>{},()=>{});
          tree.open=new Set(m.nodes.keys());tree.groupOpen.add(group);tree.sections=new Set(['ownership','groups']);tree.render();
          const before=JSON.stringify(m.snapshot());tree.toggle('groups:$groups');
          H.assert(!tree.element.querySelector('[data-view="groups"][data-id="'+ids[0]+'"]'),'组子树没有折叠');
          H.assert(tree.element.querySelector('[data-view="ownership"][data-id="'+ids[0]+'"]'),'折叠组子树影响归属子树');
          const state=JSON.stringify([...tree.sections]);tree.search.value=ids[0];tree.search.oninput();
          H.assert(tree.element.querySelectorAll('[data-id="'+ids[0]+'"]').length===2,'统一搜索没有查到两处同一对象');
          H.assert(JSON.stringify([...tree.sections])===state,'搜索改写了折叠状态');
          tree.search.value='不可能匹配的搜索字符串';tree.search.oninput();
          H.assert(tree.element.querySelector('.tree-empty').textContent==='没有匹配对象','无匹配没有明确空态');
          tree.search.value='';tree.search.oninput();
          H.assert(!tree.element.querySelector('[data-view="groups"][data-id="'+ids[0]+'"]'),'清空搜索丢失原折叠状态');
          H.assert(JSON.stringify(m.snapshot())===before,'搜索或折叠修改模型');
          tree.toggle('groups:$groups');const row=tree.element.querySelector('[data-section="groups"]');row.focus();
          row.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));
          H.assert(document.activeElement.dataset.section==='groups'&&!tree.sections.has('groups'),'键盘折叠失焦或无效');
        }""")

    def test_drag_uses_real_identity_in_shared_tree(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture();let moved=null;
          const tree=new UXTree(m,{groups:new Map()},()=>{},(items,parent)=>moved={items,parent});
          tree.open=new Set(m.nodes.keys());tree.groupOpen.add(group);tree.sections=new Set(['ownership','groups']);tree.render();tree.selected=[ids[0]];
          const source=tree.element.querySelector('[data-view="ownership"][data-id="'+ids[0]+'"]'),
            target=tree.element.querySelector('[data-view="groups"][data-id="'+group+'"]'),transfer=new DataTransfer();
          source.dispatchEvent(new DragEvent('dragstart',{dataTransfer:transfer,bubbles:true}));
          target.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true}));
          H.assert(moved.parent===group&&moved.items.length===1&&moved.items[0]===ids[0],'跨子树拖拽传入显示key而非真实id');
          H.assert(!tree.element.querySelector('[data-section="groups"]').draggable,'虚拟目录可拖拽成模型节点');
        }""")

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
            page.keyboard.press("Control+a")
            expected = page.evaluate("[...uxEditor.model.nodes.values()].filter(n=>n.type==='block').length")
            self.assertGreater(expected, 0)
            self.assertEqual(page.evaluate("uxEditor.selected.length"), expected)
            page.keyboard.press("b")
            self.assertTrue(page.evaluate("uxEditor.scene.boxMode"))
            page.keyboard.press("b")
            self.assertFalse(page.evaluate("uxEditor.scene.boxMode"))
            marquee = page.evaluate("""() => {
              const s=uxEditor.scene,id=uxEditor.model.leaves(['work'])[0],b=s.screenBox(id),x=(b.left+b.right)/2,y=(b.top+b.bottom)/2;
              const inner={left:x-1,right:x+1,top:y-1,bottom:y+1};
              const window=s.boxSelection({x:inner.left,y:inner.top},{x:inner.right,y:inner.bottom},[id]);
              const crossing=s.boxSelection({x:inner.right,y:inner.bottom},{x:inner.left,y:inner.top},[id]);
              s.drawMarquee({x:10,y:10},{x:30,y:30});const solid=document.getElementById('marquee').dataset.mode;
              s.drawMarquee({x:30,y:10},{x:10,y:30});const dashed=document.getElementById('marquee').dataset.mode;
              document.getElementById('marquee').hidden=true;return {id,window,crossing,solid,dashed};
            }""")
            self.assertEqual(marquee['window'], [])
            self.assertEqual(marquee['crossing'], [marquee['id']])
            self.assertEqual((marquee['solid'], marquee['dashed']), ('window', 'crossing'))
            command = page.evaluate("""() => {
              const c=uxEditor.commands,id=uxEditor.model.leaves(['work'])[0];c.start('hide');let stopped=false;
              c.pointer({target:c.scene.renderer.domElement,button:0,buttons:0,stopImmediatePropagation(){stopped=true;}},'down');
              const delegated=!stopped&&c.drag===null;c.offer([id],'replace');const replaced=c.ids.slice();c.offer([id],'toggle');const toggled=c.ids.slice();
              c.cancel(false);return {delegated,replaced,toggled,id};
            }""")
            self.assertTrue(command['delegated'])
            self.assertEqual(command['replaced'], [command['id']])
            self.assertEqual(command['toggled'], [])
            page.evaluate("uxEditor.select(['global'])")
            self.assertEqual(page.locator("#property-title").inner_text(), "属性")
            self.assertIn("当前作用域：全局默认", page.locator("#property-summary").inner_text())
            page.evaluate("""async () => {
              const u=uxEditor,m=u.model;
              m.setLocalTRS('embed',{t:[2,1,-1],r:[.1,.2,0],s:[1.2,.9,1]});
              u.select(['embed','lm_head']);await u.group();window.testGroup=u.selected[0];
            }""")
            page.locator("#tree [data-view='groups'][data-id='" + page.evaluate("testGroup") + "']").click()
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
              if(document.querySelector('#tree [data-view="ownership"][data-id="'+testGroup+'"]'))throw Error('组仍嵌套在归属树');
              if(document.querySelectorAll('[role="tree"]').length!==1||u.groupTree)throw Error('app仍创建第二棵树');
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
              const saved=u.getProject();u.tree.groupOpen.clear();u.tree.sections.clear();await u.loadProject(saved);
              if(!u.tree.groupOpen.has(testGroup)||!u.tree.sections.has('groups'))throw Error('用户明确保存的组树展开状态没有恢复');
              const legacy={...saved,view:{...saved.view}};delete legacy.view.treeSections;await u.loadProject(legacy);
              if(!u.tree.groupOpen.has(testGroup)||u.tree.sections.size!==0)throw Error('没有段展开记录的旧快照未按新默认收起');
              u.tree.sections.clear();const folded=u.getProject();await u.loadProject(folded);
              if(u.tree.sections.size!==0)throw Error('空折叠状态被默认值覆盖');
            }""")
            page.evaluate("""() => {
              const u=uxEditor;u.select(['embed','lm_head']);u.inspector.render();
            }""")
            page.locator("#selection-transform-center").select_option("individual")
            self.assertEqual(page.evaluate("uxEditor.scene.selectionCenter"), "individual")
            self.assertEqual(writes, [], "测试误发工程写请求")
            self.assertEqual(errors, [])
            print("gumball max_centre_drift_mm=" + str(result["max_centre_drift_mm"]), flush=True)
        finally:
            context.close()

    def test_cell_dimensions_and_ijk_legacy_inheritance(self):
        self.js("""() => {
          const H=testHelpers,{m,group}=H.fixture(),doc=m.snapshot(),global=doc.nodes.find(n=>n.id==='global'),g=doc.nodes.find(n=>n.id===group);
          for(const key of ['cellA','cellB','cellC','subI','subJ','subK'])delete global.values[key];
          Object.assign(global.values,{snowSize:.019,subA:4,subB:4,subC:4});Object.assign(g.overrides,{snowSize:.023,subA:2});
          doc.nodes.find(n=>n.id==='embed').overrides.cellB=.029;const before=JSON.stringify(doc),restored=H.fresh();restored.load(doc);
          H.close(restored.cellSize('embed'),[.023,.029,.023],'旧立方体边长迁移丢值或覆盖新三边');
          H.close(restored.subcellCounts('embed'),[2,4,4],'旧子格数量迁移丢继承');
          H.assert(restored.resolve('embed','cellA').source===group&&restored.resolve('embed','cellB').own,'旧局部覆盖被拍平成全局');
          H.assert(JSON.stringify(doc)===before,'载入迁移改写输入文档');
          restored.set('embed','cellA',.031);restored.set('embed','subJ',3);const saved=restored.snapshot(),next=H.fresh();next.load(saved);
          H.close(next.cellSize('embed'),[.031,.029,.023],'新三边保存恢复失真');H.close(next.subcellCounts('embed'),[2,3,4],'ijk保存恢复失真');
          H.assert(!('snowSize' in saved.nodes.find(n=>n.id==='global').values),'新快照仍写旧立方体字段');
          for(const [key,value] of [['cellA',0],['cellB',-1],['cellC',NaN],['subI',1.5],['subK',0]]){
            let failed=false;try{next.set('embed',key,value);}catch(e){failed=true;}H.assert(failed,'尺寸或计数校验漏过'+key);}
          next.set('embed','snowSize',.02);H.close(next.cellSize('embed'),[.02,.02,.02],'旧脚本标量入口未兼容');
        }""")

    def test_cell_geometry_shared_in_full_and_progressive_paths(self):
        self.js("""async () => {
          const H=testHelpers,m=H.fresh(),d=H.syntheticData();m.setLocalTRS('work',{t:[2,-3,4],r:[.2,-.1,.3],s:[2,.8,1.4]});
          m.setLocalTRS('embed',{t:[0,0,0],r:[.3,.4,.2],s:[1.2,.9,1.1]});
          for(const [key,v] of [['cellA',.02],['cellB',.04],['cellC',.08],['snowScaleX',1.2],['snowRotZ',.2]])m.set('embed',key,v);
          const result=await d.evaluate('embed',m),shape=UXData.cellGeometry('embed',m),s=H.bareScene(m);s.drawSnow([result]);
          const full=[...s.snowMeshes.values()][0],matrix=new THREE.Matrix4();full.getMatrixAt(0,matrix);
          H.close([0,1,2].map(i=>new THREE.Vector3().setFromMatrixColumn(matrix,i).length()),[.02,.04,.08],'长方体cell三边没有实际进入绘制');
          const center=H.pos(matrix).toArray(),progressive=new UXProgressiveSnow(s);progressive.setMode('always');progressive.begin(['embed']);progressive.offer(result);progressive.step();
          const record=[...progressive.records.values()][0],detail=new THREE.Matrix4();record.chunks[0].getMatrixAt(0,detail);
          H.close(detail.toArray(),matrix.toArray(),'常规与渐进cell几何不一致');
          m.set('embed','cellB',.06);const changed=await d.evaluate('embed',m);H.assert(changed===result,'改abc重算了灰度缓存');
          const after=UXData.cellGeometry('embed',m);H.close(after.centers.toArray(),shape.centers.toArray(),'改abc改变了cell中心排布');
          progressive.offer(changed);progressive.step();const updated=[...progressive.records.values()][0];updated.chunks[0].getMatrixAt(0,detail);
          H.close(H.pos(detail).toArray(),center,'改abc移动了cell中心');
          H.close([0,1,2].map(i=>new THREE.Vector3().setFromMatrixColumn(detail,i).length()),[.02,.06,.08],'渐进几何仍是立方体或尺寸没更新');
          progressive.clear();s.unit.dispose();
        }""")

    def test_cell_abc_match_object_xyz_after_z_up(self):
        self.js("""async () => {
          const H=testHelpers,m=H.fresh(),d=H.syntheticData();for(const [key,v] of [['cellA',.02],['cellB',.04],['cellC',.08]])m.set('embed',key,v);
          const shape=UXData.cellGeometry('embed',m);H.close(shape.rotation.toArray(),[0,0,0,1],'默认cell的ABC仍未依次对应世界XYZ');
          H.assert(shape.description.size_basis==='cell-object-xyz-z-up','cell尺寸基没有显式升级');
          const result=await d.evaluate('embed',m),s=H.bareScene(m);s.drawSnow([result]);const matrix=new THREE.Matrix4();[...s.snowMeshes.values()][0].getMatrixAt(0,matrix);
          const axes=[0,1,2].map(i=>new THREE.Vector3().setFromMatrixColumn(matrix,i).normalize().toArray());
          H.close(axes[0],[1,0,0],'a没有落在世界X');H.close(axes[1],[0,1,0],'b没有落在世界Y');H.close(axes[2],[0,0,1],'c没有落在世界Z');
          m.setLocalTRS('embed',{t:[0,0,0],r:[.2,-.3,.4],s:[1,1,1]});const rotated=UXData.cellGeometry('embed',m),expected=new THREE.Quaternion();m.objectFrame('embed').decompose(new THREE.Vector3(),expected,new THREE.Vector3());
          H.close(rotated.rotation.toArray(),expected.toArray(),'对象旋转后ABC没有跟随对象XYZ');
        }""")

    def test_cell_subcell_position_geometry_is_independent_of_density(self):
        self.js("""() => {
          const H=testHelpers,m=H.fresh();for(const [key,v] of [['cellA',.02],['cellB',.04],['cellC',.08]])m.set('embed',key,v);
          const shape=UXData.cellGeometry('embed',m),p={grid:[1,1,1],region:{min:[-.1,-.2,-.3],size:[.2,.4,.6]}},center=new THREE.Vector3(...UXData.position(p,0)).applyMatrix4(shape.centers);
          const offsets=[0,1,4,16].map(index=>new THREE.Vector3(...UXData.subcellPosition(p,0,index,[4,4,4],shape)).sub(center).applyQuaternion(shape.rotation.clone().invert()).toArray());
          H.close(offsets[0],[-.0075,-.015,-.03],'subcell不在cell内部');
          H.close(offsets[1].map((v,i)=>v-offsets[0][i]),[0,0,.02],'k方向间距不是c/k');
          H.close(offsets[2].map((v,i)=>v-offsets[0][i]),[0,.01,0],'j方向间距不是b/j');
          H.close(offsets[3].map((v,i)=>v-offsets[0][i]),[.005,0,0],'i方向间距不是a/i');
        }""")

    def test_property_tabs_scope_and_preserve_object_state(self):
        self.js("""() => {
          const H=testHelpers,{m,group}=H.fixture(),ins=new UXInspector(m,text=>{throw Error(text);});
          const visible=()=>[...ins.content.querySelectorAll('.prop-section')].filter(d=>!d.hidden).map(d=>d.dataset.section);
          ins.selection(['global']);H.assert(visible().some(key=>ins.content.querySelector('[data-section="'+key+'"]').dataset.group==='space')&&ins.content.querySelector('#field-gridZ')&&ins.content.querySelector('#field-subI'),'通用不是全部适用属性');
          H.assert(ins.content.querySelector('#field-channel').closest('.prop-section').dataset.section==='slice'&&ins.content.querySelector('#field-windowMode').closest('.prop-section').dataset.section==='gray','通用仍把统计来源与灰度映射混放');
          ins.selectView('slice');H.assert(visible().every(key=>['slice','calculation','results'].includes(key))&&ins.content.querySelector('#field-gridZ'),'一级 Critical 缺字段或串分类');
          H.assert(ins.content.querySelector('#field-channel')&&!ins.content.querySelector('#field-channel').closest('.prop-section').hidden&&ins.content.querySelector('#field-windowMode').closest('.prop-section').hidden,'一级统计来源未归位或混入灰度映射');
          ins.selection([group]);const input=ins.content.querySelector('#field-gridZ');input.value='30';input.dispatchEvent(new Event('change'));
          H.assert(m.resolve(group,'gridZ').value===30&&m.resolve(group,'gridZ').own,'分组一级覆盖未写入原对象');ins.render();
          ins.content.querySelector('label[for="field-gridZ"]').parentElement.querySelector('button').click();
          H.assert(!m.resolve(group,'gridZ').own,'恢复继承写回了错误对象');
          ins.selectView('subcell');ins.selectGroup('gray');H.assert(ins.content.querySelector('#field-windowMode')&&ins.content.querySelector('#field-channel').closest('.prop-section').hidden,'二级灰度映射仍混入一级统计来源');
          ins.selectGroup('filter');H.assert(ins.content.querySelector('#field-filter')&&ins.content.querySelector('#field-cutoff'),'位置筛选未独立分组');
          ins.selectGroup('processing');H.assert(ins.content.querySelector('#field-subI')&&ins.content.querySelector('#field-gridZ').closest('.prop-section').hidden,'二级实体字段筛选或上游归类错误');
          ins.selectView('all');H.assert(ins.ids.length===1&&ins.ids[0]===group,'切换选项卡改变了对象');
          H.assert(ins.content.querySelector('#field-active')&&!ins.content.querySelector('#field-visible')&&!ins.content.querySelector('#field-include'),'显示与输出仍是两个开关');
          const active=ins.content.querySelector('#field-active');active.checked=false;active.dispatchEvent(new Event('change'));H.assert(!m.active(group),'统一属性开关未隐藏对象');m.setHidden([group],false);
          const labelGroup=m.createLabels(m.planLabels('embed')),label=m.children(labelGroup)[0].id;
          ins.selection([label]);H.assert(ins.view==='all'&&!ins.content.querySelector('#field-gridX'),'文字仍显示权重参数');
          ins.selectGroup('labels');H.assert(ins.content.querySelector('#field-labelDepth'),'标签专属属性缺失');
          ins.selection([labelGroup]);ins.selectGroup('space');H.assert(ins.content.querySelector('#label-transform-center'),'标签组双中心控件丢失');
          ins.content.querySelector('#label-transform-center').value='individual';ins.content.querySelector('#label-transform-center').dispatchEvent(new Event('change'));
          H.assert(m.nodes.get(labelGroup).data.transformCenter==='individual','标签组双中心写回断裂');
        }""")

    def test_unified_visibility_group_restore_and_production_scope(self):
        self.js("""() => {
          const H=testHelpers,{m,ids,group}=H.fixture();
          H.assert(ids.every(id=>m.active(id)),'默认对象未进入作品');
          m.set('embed','include',false);H.assert(!m.active('embed')&&!m.resolve('embed','visible').value,'旧include入口仍可只切一半状态 '+JSON.stringify({active:m.active('embed'),visible:m.resolve('embed','visible'),include:m.resolve('embed','include'),node:m.nodes.get('embed')}));
          m.set('embed','visible',true);H.assert(m.active('embed')&&m.resolve('embed','include').value,'旧visible入口没有同步恢复');
          const overrides=JSON.stringify(m.nodes.get(group).overrides);m.setHidden(['lm_head'],true);m.setHidden([group],true);H.assert(ids.every(id=>!m.active(id)),'父组隐藏没有停用全部成员');
          m.setHidden([group],false);H.assert(m.active('embed')&&!m.active('lm_head'),'恢复父组抹掉了成员自己的隐藏状态');H.assert(JSON.stringify(m.nodes.get(group).overrides)===overrides,'隐藏操作制造了参数覆盖');
          m.set('embed','visible',true);m.nodes.get(group).hidden=true;H.assert(!m.active('embed'),'子块覆盖绕过了父组停用');m.nodes.get(group).hidden=false;
          const saved=m.snapshot(),restored=H.fresh();restored.load(saved);H.assert(!restored.active('lm_head'),'隐藏状态没有随工程恢复');
          const legacy=m.snapshot();for(const n of legacy.nodes)delete n.hidden;legacy.nodes.find(n=>n.id==='embed').overrides={visible:false,include:true};
          const old=H.fresh();old.load(legacy);H.assert(!old.active('embed'),'旧工程分离字段没有按停用兼容');old.setHidden(['embed'],false);H.assert(old.active('embed'),'旧对象不能重新显示');
          const scope=H.fresh();scope.setHidden(['embed'],true);const blocks=UXSlicing.prototype.blocks.call({model:scope,callbacks:{selected:()=>[]}},'work');
          H.assert(!blocks.includes('embed')&&!UXProduction.catalog(scope,['work']).some(s=>s.id==='embed'),'隐藏块仍进入一级或生产范围');
          const labels=H.fresh(),labelGroup=labels.createLabels(labels.planLabels('embed')),children=labels.children(labelGroup).map(n=>n.id);
          labels.setHidden(['embed'],true);H.assert(children.every(id=>labels.active(id)),'隐藏源块连带停用了独立标签');
          labels.setHidden([children[0]],true);labels.setHidden([labelGroup],true);H.assert(children.every(id=>!labels.active(id)),'标签组隐藏未停用成员');
          labels.setHidden([labelGroup],false);H.assert(!labels.active(children[0])&&children.slice(1).every(id=>labels.active(id)),'标签组恢复覆盖子标签隐藏');
          H.assert(!UXProduction.catalog(labels,['work']).some(s=>s.id===children[0]),'隐藏标签仍进入生产目录');
          const solidItems=UXProduction.catalog(labels,['work'],2,'solid');
          H.assert(solidItems.some(s=>s.kind==='glyph'&&s.id===children[1]),'启用文字没有进入实心生产目录');
          H.assert(!solidItems.some(s=>s.id===children[0]||s.kind==='box'),'实心目录混入隐藏文字或框壳');
        }""")

    def test_cell_property_labels_and_density_capacity(self):
        self.js("""() => {
          const H=testHelpers,m=H.fresh(),ins=new UXInspector(m,text=>{throw Error(text);});ins.ids=['embed'];ins.selectView('all');ins.selectGroup('geometry');ins.render();
          ['cellA','cellB','cellC'].forEach(key=>H.assert(document.getElementById('field-'+key),'cell 尺寸控件缺失'+key));
          ['subI','subJ','subK'].forEach(key=>{const field=document.getElementById('field-'+key),section=field?.closest('.prop-section');H.assert(field&&section.dataset.group==='processing'&&section.hidden,'subcell 误入 cell 尺寸'+key);});
          ins.selectGroup('processing');
          ['subI','subJ','subK'].forEach(key=>H.assert(document.getElementById('field-'+key),'subcell 控件缺失'+key));
          ['snowSize','subA','subB','subC'].forEach(key=>H.assert(!document.getElementById('field-'+key),'仍显示歧义旧控件'+key));
          H.assert(ins.element.textContent.includes('64 个 subcell 位置 · 65 个密度档位'),'密度容量少算全空');
          m.set('embed','subI',2);ins.render();H.assert(ins.element.textContent.includes('32 个 subcell 位置 · 33 个密度档位'),'密度容量未跟随ijk');
        }""")

    def test_cell_parameters_do_not_request_level1_or_auto_level2(self):
        self.js("""async () => {
          const H=testHelpers,m=H.fresh(),d=H.syntheticData(),messages=[];document.getElementById('slice-scope').value='selected';
          const s=new UXSlicing(m,d,{selected:()=>['embed'],view:()=> 'prepare',message:t=>messages.push(t),confirm:async()=>true,progress:()=>{},hideProgress:()=>{}});
          s.online=true;
          const original=JSON.stringify(s.requestFor('embed')),gray=await d.evaluate('embed',m);
          s.recordL2(['embed']);const sig=s.l2Signatures['embed'];
          for(const [key,v] of [['cellA',.02],['cellB',.04],['cellC',.08],['subI',2],['subJ',3],['subK',4]])m.set('embed',key,v);
          H.assert(s.active===null,'改abc/ijk自动启动了切片');
          H.assert(JSON.stringify(s.requestFor('embed'))===original,'abc/ijk进入一级计算请求');
          H.assert(await d.evaluate('embed',m)===gray,'abc/ijk导致池化灰度缓存失效');
          H.assert(s.l2Signatures['embed']===sig,'改abc使二级签名过期；abc 只改几何不重切');
          m.set('embed','subI',5);H.assert(s.l2Signature('embed')!==sig,'ijk 变化未使二级签名过期');
          m.set('embed','subI',2);
          m.set('embed','cellA',.03);
          const mapping=await d.mapping(['embed'],m);H.close(mapping.results[0].cell_geometry.size_abc_mm,[.03,.04,.08],'保存灰度映射没有最新几何');
          document.getElementById('slice-scope').value='work';
        }""")

    def test_level1_attention_follows_freshness_not_gray_mapping(self):
        self.js("""() => {
          const H=testHelpers,m=H.fresh(),d=H.syntheticData(),button=document.getElementById('slice-1');
          d.fresh=(id,model)=>model.resolve(id,'gridX').value===16;document.getElementById('slice-scope').value='selected';
          const s=new UXSlicing(m,d,{selected:()=>['embed'],view:()=> 'prepare',message:()=>{},confirm:async()=>true,progress:()=>{},hideProgress:()=>{}});s.online=true;s.render();
          const neutral=getComputedStyle(button).color;
          H.assert(!button.classList.contains('needs-attention')&&!button.textContent.includes('*'),'匹配状态仍显示一级待更新');
          H.assert(neutral===getComputedStyle(document.getElementById('slice-2')).color,'一级按钮仍有常态特殊色');
          m.set('embed','gridX',8);H.assert(button.classList.contains('needs-attention')&&button.textContent.includes('*'),'一级Critical变化没有点亮星号');
          H.assert(getComputedStyle(button).color!==neutral&&s.active===null,'星号不是警示色或参数修改自动切片');
          m.set('embed','gridX',16);H.assert(!button.classList.contains('needs-attention'),'恢复匹配后星号未清除');
          m.set('embed','black',.2);H.assert(!button.classList.contains('needs-attention')&&!button.textContent.includes('*'),'灰度映射误点亮一级按钮');
          document.getElementById('slice-scope').value='work';
        }""")

    def test_level2_attention_tracks_level1_and_own_signature_roundtrip(self):
        self.js("""() => {
          const H=testHelpers,m=H.fresh(),d=H.syntheticData(),b1=document.getElementById('slice-1'),b2=document.getElementById('slice-2');
          d.sources=(ref,id,model)=>{const channel=model.resolve(id,'channel').value;return {matched:model.resolve(id,'gridX').value===16,providers:{full:{data_sha256:'full'},[channel]:{data_sha256:channel},signed:{data_sha256:'signed'}}};};
          d.fresh=(id,model)=>model.resolve(id,'gridX').value===16;document.getElementById('slice-scope').value='selected';
          const s=new UXSlicing(m,d,{selected:()=>['embed'],view:()=> 'prepare',message:()=>{},confirm:async()=>true,progress:()=>{},hideProgress:()=>{}});s.online=true;s.recordL2(['embed']);s.render();
          H.assert(!b2.classList.contains('needs-attention')&&!b2.textContent.includes('*'),'二级匹配时仍有星号');
          m.set('embed','gridX',8);H.assert(b1.classList.contains('needs-attention')&&b2.classList.contains('needs-attention'),'一级变化没有同时提示二级');
          m.set('embed','gridX',16);H.assert(!b1.classList.contains('needs-attention')&&!b2.classList.contains('needs-attention'),'调回一级参数后星号未同步消退');
          m.set('embed','subI',5);H.assert(!b1.classList.contains('needs-attention')&&b2.classList.contains('needs-attention'),'二级Critical没有只点亮二级');
          m.set('embed','subI',4);H.assert(!b2.classList.contains('needs-attention'),'调回二级参数后星号未消退');
          m.set('embed','black',.2);H.assert(b2.classList.contains('needs-attention')&&!b1.classList.contains('needs-attention'),'灰度变化没有只提示二级');
          m.set('embed','black',0);H.assert(!b2.classList.contains('needs-attention')&&s.active===null,'调回灰度未消退或自动启动任务');
          document.getElementById('slice-scope').value='work';
        }""")

    def test_label_pick_proxy_is_shared_without_changing_visible_geometry(self):
        scene = (BUNDLE / 'assets/scene.js').read_text(encoding='utf-8')
        self.assertIn('intersectObjects(this.annotationView.hits.filter', scene)
        self.assertNotIn('intersectObjects([...this.annotationView.meshes.values()]', scene)
        self.js("""() => {
          const H=testHelpers,T=THREE,m=H.fresh(),group=m.createLabels(m.planLabels('embed')),labels=m.children(group).map(n=>n.id),id=labels[0];
          labels.slice(1).forEach(other=>m.setHidden([other],true));m.set(id,'labelDepth',0);
          const owner={scene:new T.Scene(),model:m,selected:[id],secondaryView:false,exposure:1,highlights:new T.Group(),renderer:{capabilities:{maxTextureSize:4096}}};
          const view=new UXAnnotationView(owner),before=m.snapshot();view.update();const hit=view.pickMeshes.get(id);
          H.assert(hit&&view.hits.includes(hit)&&hit.material.visible===false,'文字没有统一的不可见拾取代理');
          H.assert(JSON.stringify(m.snapshot())===JSON.stringify(before),'初次建立拾取代理改写了工程');
          const depth=()=>new T.Vector3().setFromMatrixColumn(hit.matrix,2).length();
          H.assert(Math.abs(depth()-.1)<1e-7,'零厚度文字没有使用视图最小拾取厚度');
          const center=new T.Vector3().setFromMatrixPosition(hit.matrix),axis=new T.Vector3().setFromMatrixColumn(hit.matrix,0).normalize(),normal=new T.Vector3().setFromMatrixColumn(hit.matrix,2).normalize();
          for(const [from,to] of [[axis,axis.clone().negate()],[normal,normal.clone().negate()],[normal.clone().negate(),normal]]){
            const ray=new T.Raycaster(center.clone().addScaledVector(from,5),to);H.assert(ray.intersectObject(hit,false).length>0,'文字包络在正面／背面／面内方向不可命中');
          }
          for(const mode of ['always','settle','light']){view.applyDetail(mode,false);H.assert(view.hits.includes(hit),'显示精度切换改变了文字拾取目标');}
          m.set(id,'labelDepth',.35);const extruded=m.snapshot();view.update();H.assert(Math.abs(depth()-.35)<1e-7,'真实挤出厚度没有进入拾取体');
          H.assert(m.resolve(id,'labelDepth').value===.35&&JSON.stringify(m.snapshot())===JSON.stringify(extruded),'拾取代理改写了真实文字或工程状态');
          H.assert(owner.highlights.children.length>0&&owner.highlights.children.every(edge=>edge.geometry.attributes.position.count===8),'文字平面高亮被改成了立体盒');
        }""")

    def test_show_command_hidden_pick_and_selection_highlight(self):
        source = (BUNDLE / 'assets/edit_geometry.js').read_text(encoding='utf-8')
        self.assertIn('targets=this.hidden.children.filter', source)
        self.assertNotIn('return [...new Set(this.hits.filter', source)
        self.js("""() => {
          const H=testHelpers,T=THREE,m=H.fresh(),group=m.createLabels(m.planLabels('embed')),label=m.children(group)[0].id;
          m.set(label,'labelDepth',0);m.setHidden([label,'embed'],true);const before=JSON.stringify(m.snapshot()),canvas=document.createElement('canvas');
          canvas.getBoundingClientRect=()=>({left:0,top:0,width:100,height:100});
          const scene={scene:new T.Scene(),camera:new T.PerspectiveCamera(42,1,.001,2000),renderer:{domElement:canvas},render:()=>{},clear:group=>group.clear()};
          const geometry=new UXEditGeometry.Geometry(scene);geometry.reveal(m);
          const cross=id=>geometry.hidden.children.find(mesh=>mesh.userData.id===id&&mesh.userData.proxyRole==='cross'),outline=id=>geometry.hidden.children.find(mesh=>mesh.userData.id===id&&mesh.userData.proxyRole==='outline');
          const hit=geometry.hits.find(mesh=>mesh.userData.id===label),visual=cross(label);
          H.assert(hit&&hit!==visual&&hit.geometry.type==='BoxGeometry'&&visual.geometry.type==='PlaneGeometry','显示命令没有分离文字平面线框与实体拾取体');
          H.assert(visual.material.visible&&!outline(label).material.visible,'未选隐藏文字没有显示叉框');
          H.assert(outline(label).isLineSegments&&outline(label).geometry.attributes.position.count===8,'待显示文字不是纯平面外框');
          H.assert(Math.abs(new T.Vector3().setFromMatrixColumn(hit.matrix,2).length()-.1)<1e-7,'隐藏文字拾取体没有最小厚度');
          const center=new T.Vector3().setFromMatrixPosition(hit.matrix),axis=new T.Vector3().setFromMatrixColumn(hit.matrix,0).normalize();
          scene.camera.position.copy(center).addScaledVector(axis,5);scene.camera.lookAt(center);scene.camera.updateMatrixWorld(true);
          const others=geometry.hits.slice();geometry.hits=[hit];const picked=geometry.hiddenPick({clientX:50,clientY:50});geometry.hits=others;
          H.assert(picked===label,'显示命令面内方向仍点不到隐藏文字');
          geometry.select([label,'embed']);for(const id of [label,'embed']){
            H.assert(!cross(id).material.visible&&outline(id).material.visible&&outline(id).material.color.getHex()===0xffd24a,'待显示对象没有从叉框切换为琥珀色空框：'+id);
          }
          H.assert(geometry.hits.includes(cross('embed')),'待显示切换移除了权重块拾取目标');
          geometry.select([label]);H.assert(cross('embed').material.visible&&!outline('embed').material.visible,'取消待显示后权重块没有恢复叉框');
          H.assert(!cross(label).material.visible&&outline(label).material.visible,'保留待显示的文字状态被误清');
          geometry.select([]);H.assert(geometry.hidden.children.filter(mesh=>mesh.userData.proxyRole==='cross').every(mesh=>mesh.material.visible),'清空命令选区后仍有对象缺少叉框');
          H.assert(geometry.hidden.children.filter(mesh=>mesh.userData.proxyRole==='outline').every(mesh=>!mesh.material.visible),'清空命令选区后仍有空框高亮');
          H.assert(JSON.stringify(m.snapshot())===before,'显示代理或高亮改写了工程');
        }""")

    def test_existing_label_pivots_unchanged(self):
        self.page.evaluate("() => window.uxEditor={model:testHelpers.fresh()}")
        self.page.add_script_tag(path=str(ROOT / "tests/pivot_checks.js"))
        self.assertEqual(len(self.js("() => PivotTests.run()")), 4)


if __name__ == "__main__":
    unittest.main()
