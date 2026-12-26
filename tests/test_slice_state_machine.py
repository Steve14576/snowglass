# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.50,<2"]
# ///
"""切片状态机回归：视图常亮、签名真源、重切确认与互斥提示。不截图、不读权重、不改用户工程。

用法：uv run --offline --script tests/test_slice_state_machine.py
轻量组在隔离页面里直接实例化 UXSlicing；完整组运行真实 app，工程接口全部路由模拟。
"""
import json
import re
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "prototype/editor_ux/20261122-055413-124110"


class SlicingUnitTests(unittest.TestCase):
    """直接实例化 UXSlicing，验证按钮推导、签名与确认文案。"""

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
                     "annotation_state", "annotation_ui", "tree", "curve_ui", "inspector", "data", "rotation_snap", "scene",
                     "progressive_snow", "slicing"):
            cls.page.add_script_tag(path=str(BUNDLE / "assets" / (name + ".js")))
        topology = json.loads((ROOT / "prototype/data/qwen35_9b.topo.json").read_text(encoding="utf-8"))
        cls.page.evaluate("topo => window.testTopo = topo", topology)
        cls.page.evaluate("""() => {
          window.testHelpers={
            assert:(ok,text)=>{if(!ok)throw Error(text);},
            model:()=>new UXModel.Model(testTopo,{topology_sha256:'test-topo',manifest_sha256:'test-manifest',bundle:'test'}),
            syntheticData:()=>{const d=new UXData.Data({blocks:[],tensors:[]});
              d.groups.set('embed',{id:'embed',tensors:[{file:'text',gguf:'synthetic'}]});
              d.fresh=()=>true;d.sources=()=>({matched:true});
              d.tensor=async()=>({name:'synthetic',key:'text:synthetic',matched:true,actualConvention:'gguf',reference_white:1,
                channel_hashes:{full:'test-data'},channel_runs:{full:'test'},spectral:{method:'direct'},windows:{full:{low:0,high:1}},
                parts:[{name:'main',grid:[2,1,2],counts:[1,1,1,1],full:[0,.25,.5,1]}]});return d;},
            makeSlicing:(m,d)=>new UXSlicing(m,d,{selected:()=>['embed'],view:()=>'prepare',message:t=>(m.__messages??=[]).push(t),
              confirm:async(title,text)=>{m.__confirms??=[];m.__confirms.push({title,text});return false;},
              progress:()=>{},hideProgress:()=>{}})
          };
        }""")

    @classmethod
    def tearDownClass(cls):
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()

    def js(self, source):
        return self.page.evaluate(source)

    def test_view_buttons_never_disabled_and_initial_gating(self):
        self.js("""() => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          s.online=true;d.fresh=()=>false;s.render();
          H.assert(!document.getElementById('slice-1').disabled,'服务在线时一级切片不应灭');
          H.assert(document.getElementById('slice-2').disabled,'没有任何有效一级结果时二级切片应灭');
          for(const id of ['view-prepare','view-preview','view-secondary'])
            H.assert(!document.getElementById(id).disabled,'视图按钮被禁用：'+id);
          d.fresh=()=>true;s.render();
          H.assert(!document.getElementById('slice-2').disabled,'有有效一级结果后二级切片应亮');
          const badge=document.getElementById('slice-state').textContent;
          H.assert(badge.includes('二级未切片'),'徽标缺二级未切片：'+badge);
        }""")

    def test_busy_click_prompts_and_view_buttons_stay_live(self):
        self.js("""() => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          s.online=true;s.render();
          s.active='slice-1';s.render();
          H.assert(!document.getElementById('view-preview').disabled,'任务运行中一级预览被禁');
          H.assert(!document.getElementById('view-secondary').disabled,'任务运行中二级预览被禁');
          H.assert(!document.getElementById('slice-1').disabled,'任务运行中切片按钮不应灭');
          return (async()=>{
            await s.start();H.assert(m.__messages.at(-1).includes('已有'),'运行中点一级切片没有提示互斥');
            s.active=null;s.production={busy:true,label:'完整作品二级切片'};
            await s.start();H.assert(m.__messages.at(-1).includes('已有'),'生产任务运行中点一级切片没有提示互斥');
            s.production=null;
            document.getElementById('slice-scope').value='selected';s.callbacks.selected=()=>[];
            await s.start();H.assert(m.__messages.at(-1).includes('没有可切片'),'空范围没有提示');
            s.callbacks.selected=()=>['embed'];document.getElementById('slice-scope').value='work';
          })();
        }""")

    def test_confirm_text_follows_signature(self):
        self.js("""async () => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          s.online=true;s.render();
          s.api=async(path)=>{if(path==='plan')return {block_count:1,tensor_count:1,note:'测试'};throw Error('未预期 '+path);};
          await s.start();
          H.assert(m.__confirms.at(-1).text.includes('参数未变'),'一级干净时确认文案应说复用');
          d.fresh=()=>false;s.render();await s.start();
          H.assert(m.__confirms.at(-1).text.includes('参数已变化'),'一级过期时确认文案应说重算');
          d.fresh=()=>true;
          H.assert(s.l2State(['embed']).recorded===0,'无记录时应为未记录');
          s.recordL2(['embed']);
          H.assert(s.l2State(['embed']).stale===0,'记录后应最新');
        }""")

    def test_secondary_signature_tracks_gray_and_ignores_pose_and_abc(self):
        self.js("""() => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          s.online=true;
          document.getElementById('slice-scope').value='selected';
          s.recordL2(['embed']);H.assert(Object.keys(s.l2Signatures).includes('embed'),'二级记录没有写入签名');
          const sig=s.l2Signatures['embed'];
          m.set('embed','cellA',.03);m.set('embed','subJ',4);
          m.setLocalTRS('embed',{t:[5,5,5],r:[.4,0,0],s:[1,1,1]});
          H.assert(s.l2Signature('embed')===sig,'位姿或 a/b/c 变化不应使二级签名过期');
          m.set('embed','subI',2);H.assert(s.l2Signature('embed')!==sig,'ijk 变化应使二级签名过期');
          m.set('embed','subI',4);m.set('embed','black',.1);
          H.assert(s.l2Signature('embed')!==sig,'灰度管线变化应使二级签名过期');
          m.set('embed','black',0);
          s.render();const badge=document.getElementById('slice-state').textContent;
          H.assert(badge.includes('二级最新'),'参数还原后徽标应回到最新：'+badge);
          m.set('embed','shellT',.002);s.render();
          H.assert(document.getElementById('slice-state').textContent.includes('二级已过期'),'框壳厚度变化没有使二级过期');
          document.getElementById('slice-scope').value='work';
        }""")

    def test_text_gray_tracks_all_encodings_and_enables_text_only_scope(self):
        self.js("""async () => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          const id=m.createFreeText('独立文字',new THREE.Matrix4(),{labelGray:.5,labelDepth:.1});
          s.online=true;d.fresh=()=>false;s.callbacks.selected=()=>[id];
          document.getElementById('slice-scope').value='selected';
          for(const encoding of ['radial','binary','solid']){
            m.set('global','secondaryEncoding',encoding);s.l2Signatures={};s.render();
            const button=document.getElementById('slice-2');
            H.assert(!button.disabled,'纯文字不应依赖权重一级结果');
            H.assert(s.l2State(s.secondaryIds([id])).missing===1,'新文字应表示未记录而非最新');
            s.recordL2([id]);s.render();H.assert(!button.classList.contains('needs-attention'),'记录后应回到最新');
            m.set(id,'labelGray',.7);s.render();
            H.assert(button.classList.contains('needs-attention')&&button.textContent.includes('*'),'文字灰度变化没有提醒：'+encoding);
            H.assert(s.l2State(s.secondaryIds(['work'])).stale===1,'作品范围漏掉独立文字');
            m.set(id,'labelGray',.5);s.render();H.assert(!button.classList.contains('needs-attention'),'灰度调回应消退');
            const frozen=new UXModel.Model(m.topo,m.provenance);frozen.restore(m.snapshot());
            const captured=s.l2Snapshot([id],frozen);m.set(id,'labelGray',.8);s.recordL2([id],captured);
            H.assert(s.l2State([id]).stale===1,'完成记录误用了任务期间的新值');
            m.set(id,'labelGray',.5);await s.restore({slice:{tasks:[],l2Signatures:captured}});
            H.assert(s.l2State([id]).stale===0,'文字签名没有恢复');
            m.setHidden([id],true);H.assert(s.l2State(s.secondaryIds([id])).stale===1,'隐藏已记录文字不应从过期检查中消失');m.setHidden([id],false);
          }
          s.online=false;s.render();H.assert(document.getElementById('slice-2').disabled,'离线不能切文字');
          document.getElementById('slice-scope').value='work';
        }""")

    def test_outline_preview_compensates_current_matrix(self):
        self.js("""() => {
          const H=testHelpers,p=Object.create(UXSecondary.Preview.prototype),old=new THREE.Matrix4().makeTranslation(1,2,3),current=old.clone().multiply(new THREE.Matrix4().makeTranslation(4,5,6));
          const delta=p.outlineTransform({matrix:current.toArray()},{header:{matrix_at_slice:old.toArray()}});
          const point=new THREE.Vector3(7,8,9).applyMatrix4(old).applyMatrix4(delta);
          H.close(point.toArray(),[11,13,15],'轮廓缓存没有从切片位置补偿到当前位置');
          const same=p.outlineTransform({matrix:old.toArray()},{header:{matrix_at_slice:old.toArray()}});
          H.close(new THREE.Vector3(1,2,3).applyMatrix4(same).toArray(),[1,2,3],'未移动文字不应再偏移');
        }""")

    def test_snapshot_restore_roundtrip(self):
        self.js("""() => {
          const H=testHelpers,m=H.model(),d=H.syntheticData(),s=H.makeSlicing(m,d);
          s.l2Signatures={embed:s.l2Signature('embed')};
          const snap=s.snapshot();H.assert(snap.l2Signatures&&snap.l2Signatures.embed,'快照缺二级签名');
          const next=H.makeSlicing(m,d);m.__messages=[];
          return next.restore({slice:{tasks:[],l2Signatures:snap.l2Signatures}}).then(()=>{
            H.assert(next.l2State(['embed']).recorded===1&&next.l2State(['embed']).stale===0,'恢复后签名应最新');
            return next.restore({slice:{tasks:[],l2Signatures:{embed:'坏签名',lm_head:42}}});
          }).then(()=>{
            H.assert(next.l2State(['embed']).recorded===1,'无效签名不应覆盖有效记录');
            H.assert(next.l2State(['lm_head']).recorded===0,'非字符串签名不应被收录');
          });
        }""")


class AppStateMachineTests(unittest.TestCase):
    """运行真实 app（接口全部模拟），验证预览过期角标与空态引导。"""

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="msedge", headless=True)
        cls.context = cls.browser.new_context(viewport={"width": 1600, "height": 1050})
        cls.page = cls.context.new_page()
        cls.page.set_default_timeout(15000)
        cls.errors = []

    @classmethod
    def tearDownClass(cls):
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()

    def test_app_preview_chips_and_empty_guidance(self):
        context, page = self.context, self.page
        errors = self.errors
        page.on("pageerror", lambda error: errors.append(str(error)))
        topo = json.loads((ROOT / "prototype/data/qwen35_9b.topo.json").read_text(encoding="utf-8"))

        def route_request(route):
            request = route.request
            if not request.url.startswith("http://snowglass.test:8128/"):
                route.continue_()
                return
            path = request.url.split("http://snowglass.test:8128", 1)[1].split("?", 1)[0]
            if request.method != "GET":
                route.abort()
                return
            payloads = {
                "/api/project": {"open": True, "name": "状态机测试工程", "files": {
                    "topology": "/p/topology.json", "manifest": "/p/manifest.json", "provenance": "/p/provenance.json"}},
                "/p/topology.json": topo,
                "/p/manifest.json": {"blocks": [], "tensors": []},
                "/p/provenance.json": {"topology_sha256": "test-topo", "manifest_sha256": "test-manifest", "bundle": "test"},
                "/api/slice1/capabilities": {"kind": "snowglass.slice1-service.v1", "recipe": "on-demand-v1", "token": "test"},
                "/api/production/capabilities": {"kind": "snowglass.production.v1", "open": True},
                "/api/production/sources": {"sources": []},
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
            page.locator("#view-secondary").click()
            page.wait_for_timeout(300)
            guidance = page.evaluate("() => document.getElementById('preview-state').textContent")
            self.assertIn("尚无当前编码缓存", guidance)
            for button in ("view-prepare", "view-preview", "view-secondary"):
                self.assertFalse(page.evaluate(f"document.getElementById('{button}').disabled"), button + " 被禁用")
            # 无签名记录的角标
            chip = page.evaluate("() => document.getElementById('preview-stale').textContent")
            self.assertIn("无二级签名记录", chip)
            # 伪造一条过期签名，切走再切回触发重渲染
            page.evaluate("() => {uxEditor.slicing.l2Signatures['embed']='旧签名';}")
            page.locator("#view-prepare").click()
            page.locator("#view-secondary").click()
            page.wait_for_timeout(300)
            chip = page.evaluate("() => document.getElementById('preview-stale').textContent")
            self.assertIn("已过期", chip)
            # 任务运行中：视图与一级切片按钮仍可点
            page.evaluate("() => {uxEditor.slicing.active='fake';uxEditor.slicing.render();}")
            for button in ("view-prepare", "view-preview", "view-secondary", "slice-1"):
                self.assertFalse(page.evaluate(f"document.getElementById('{button}').disabled"), button + " 运行中被禁用")
            page.evaluate("() => {uxEditor.slicing.active=null;uxEditor.slicing.render();}")
            # 无任何有效一级时二级切片灭
            self.assertTrue(page.evaluate("document.getElementById('slice-2').disabled"), "无一级时二级切片应灭")
            # 布局：徽标文案再长也不能把按钮挤出窗口或压成折行；过期角标在视口内。
            for width in (1600, 1280, 1100):
                page.set_viewport_size({"width": width, "height": 900})
                layout = page.evaluate("""() => {
                  const long='369/369 块统计匹配 · 一级已过期 · 二级已过期 · l2 缓存 369 块 · 再加一段很长的说明文字';
                  const s=document.getElementById('slice-state'),p=document.getElementById('preview-state');
                  s.textContent=long;p.hidden=false;p.textContent=long;
                  const W=document.documentElement.clientWidth,out=[];
                  for(const sel of ['.slice-actions','.header-actions','.file-actions','.view-switch'])
                    if(document.querySelector(sel).getBoundingClientRect().right>W+0.5)out.push(sel+' 超出窗口');
                  for(const b of document.querySelectorAll('.app-header button')){
                    const r=b.getBoundingClientRect(),line=parseFloat(getComputedStyle(b).lineHeight)||14;
                    if(r.height>line*1.9+8)out.push(b.id+' 按钮折行');}
                  const chip=document.getElementById('preview-stale');
                  if(!chip.closest('#preview-render'))out.push('过期角标不在视口悬浮层内');
                  return out;
                }""")
                self.assertEqual(layout, [], f"{width}px 宽顶栏布局异常")
            page.set_viewport_size({"width": 1600, "height": 1050})
            self.assertEqual(errors, [])
        finally:
            context.unroute("**/*")


if __name__ == "__main__":
    unittest.main()
