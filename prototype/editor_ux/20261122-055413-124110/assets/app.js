/* 独立UX启动与联动。旧工程键、旧缓存和服务不修改。 */
(async()=>{
  'use strict';
  const $=id=>document.getElementById(id),storageKey='snowglass.editor-ux.20261122-055413-124110.v4-reset',legacyStorageKey='snowglass.editor-ux.20261122-055413-124110.v2';
  const kindName={global:'全局配置',root:'权重主体',tower:'塔',layer:'层',group:'操作组',block:'权重功能块',ghost:'毛坯',reference:'毛坯参照',project:'工程',annotationRoot:'标注',labelGroup:'标签组',label:'独立标签'};
  const message=text=>$('status').textContent=text;
  function bootFail(title,body,hint,cmd){
    const box=$('boot-error');if(!box)return;
    $('boot-title').textContent=title;$('boot-body').textContent=body;$('boot-hint').textContent=hint;
    const pre=$('boot-cmd');pre.textContent=cmd||'';pre.hidden=!cmd;
    box.hidden=false;document.body.classList.add('boot-failed');
  }
  // 文件协议下浏览器不会让页面 fetch 同目录数据，提前拦下而不是伪装成“统计缺失”。
  if(location.protocol==='file:'){
    message('未启动：当前以文件方式打开，无法读取统计。');
    bootFail('这个页面要用本地服务打开，不能双击文件',
      '当前地址是 file:// 开头。浏览器把同目录的拓扑和 124 份张量统计当成跨源请求拦掉，所以你看到空白和一串 403。数据文件都在，代码也没坏。',
      '换成下面这条本机地址即可；服务没开时先在项目根执行框里的命令。',
      'http://127.0.0.1:8128/\n\nuv run --offline --script scripts/serve_editor.py');
    return;
  }
  async function json(path){const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error(path+' HTTP '+r.status);return r.json();}
  async function libraries(){
    // 依赖自包含：优先同源 vendor 文件，CDN 只作兜底；否则 Webview 断网时整页卡死在启动。
    const local={'build/three.min.js':'assets/vendor/three.min.js','examples/js/controls/OrbitControls.js':'assets/vendor/OrbitControls.js','examples/js/controls/TransformControls.js':'assets/vendor/TransformControls.js'};
    for(const path of ['build/three.min.js','examples/js/controls/OrbitControls.js','examples/js/controls/TransformControls.js']){
      let loaded=false;for(const src of [local[path],'https://cdn.jsdelivr.net/npm/three@0.128.0/'+path,'https://unpkg.com/three@0.128.0/'+path]){
        try{message(src.startsWith('assets/')?'加载三维依赖（本机）':'加载三维依赖（CDN 兜底）：'+path);await new Promise((resolve,reject)=>{const s=document.createElement('script');s.src=src;
                    const timer=setTimeout(()=>{s.remove();reject(Error('三维依赖加载超时'));},10000);
                    s.onload=()=>{clearTimeout(timer);resolve();};s.onerror=()=>{clearTimeout(timer);s.remove();reject(Error('三维依赖请求失败'));};document.head.append(s);
                  });loaded=true;break;}catch(e){/* 依次尝试本机与备用 CDN，不让整页无限等待。 */}
      }if(!loaded)throw Error('三维依赖不可用：'+path);
    }
  }
  function download(doc,name){const u=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
  function stamp(){return new Date().toISOString().replace(/[-:.]/g,'');}
  function confirmAction(title,text){const d=$('confirm-dialog');$('confirm-title').textContent=title;$('confirm-body').textContent=text;d.returnValue='';return new Promise(resolve=>{d.addEventListener('close',()=>resolve(d.returnValue==='ok'),{once:true});d.showModal();});}

  // ---- 工程：当前打开的是哪个 .snowglass，以及它的文件从哪读 ----
  // 页面不再硬编码 data/topology.json：位置由服务告诉你（见 docs/project_format.md）。
  let project={open:false},dirty=false,token='';
  const projectApi=(path,body)=>fetch(path,{cache:'no-store',method:body?'POST':'GET',
    headers:body?{'Content-Type':'application/json','X-Snowglass-Token':token}:{},
    ...(body?{body:JSON.stringify(body)}:{})})
    .then(async response=>{const content=await response.json().catch(()=>({}));
      if(!response.ok)throw Error(content.error||('本机服务 HTTP '+response.status));return content;});
  function renderProject(){
    const el=$('project-name');if(!el)return;
    el.textContent=(dirty?'* ':'')+(project.open?project.name:'（未打开）');
    el.classList.toggle('dirty',dirty);
    el.title=project.open?(project.dir||''):'当前没有打开的工程';
  }
  function markDirty(){if(dirty)return;dirty=true;renderProject();}
  function markClean(){dirty=false;renderProject();}
  async function refreshProject(){try{project=await projectApi('/api/project');}catch(e){project={open:false};}renderProject();return project;}
  try{
    await refreshProject();
    const [topo,manifest,provenance]=await Promise.all([json((project.files||{}).topology||'data/topology.json'),json((project.files||{}).manifest||'data/manifest.json'),json((project.files||{}).provenance||'provenance.json')]);await libraries();
    const model=new UXModel.Model(topo,provenance),data=new UXData.Data(manifest);let selected=['L16.down'],preview=['L16.down'],results=[],serial=0,saveTimer,inspector,tree,scene,dataTimer=null,structPending=false,viewMode='prepare',previewLoading=false,previewResults=[],slicing=null,bootDoc=null,production=null,primary=null,secondary=null,secondaryReader=null,secondaryLoad=null,schemes=null,commands=null;
    // 工程里存着排布、覆盖与视图；打开工程时先恢复它，而不是只加载拓扑。
    let savedDoc=project.open&&project.document&&Array.isArray(project.document.nodes)&&project.document.nodes.length?project.document:null;
    if(savedDoc){try{model.load(savedDoc);}catch(e){savedDoc=null;message('工程快照未恢复（文件保留）：'+e.message);}}
    const previewLoad={loading:false,done:0,total:0,budget:false,failures:[]};
    const observed=()=>selected.length===1&&selected[0]==='global'?preview:selected;
    const snapshot=()=>({...model.snapshot(),project_dir:project.dir||null,captured_at_ms:Date.now(),slice:{...slicing?.snapshot(),...(schemes?{schemes:schemes.snapshot()}:{})},view:{schemes:{...schemes?.selected},mode:viewMode,primaryDetail:primary?.mode||'settle',secondaryDetail:secondary?.mode||'settle',selected:selected.slice(),preview:preview.slice(),isolate:scene.isolate,outline:scene.showOutline,exposure:scene.exposure,camera:scene.camera.position.toArray(),target:scene.orbit.target.toArray(),open:[...tree.open],groupOpen:[...tree.groupOpen],treeSections:[...tree.sections]}});
    const safe=fn=>{try{return fn();}catch(e){message(e.message);}};
    function saveView(){markDirty();clearTimeout(saveTimer);saveTimer=setTimeout(()=>{try{localStorage.setItem(storageKey,JSON.stringify(snapshot()));}catch(e){message('自动保存失败，请保存工程文件');}},400);}
    function restoreTrees(doc){if(Array.isArray(doc?.view?.open))tree.open=new Set(doc.view.open);tree.groupOpen=new Set(doc?.view?.groupOpen||[]);tree.sections=new Set(doc?.view?.treeSections||[]);tree.reveal=false;tree.activeKey=null;tree.anchor=null;tree.anchorKey=null;}
    // 模型卡：结构（拓扑）与数据（雪花缓存）分开说，避免"有排布没数据"被误认为矛盾。
    function renderModelCard(){
      const el=$('model-card');if(!el)return;
      const meta=topo.model||{},blocks=topo.blocks||[];
      const params=blocks.reduce((sum,b)=>sum+(b.params||0),0);
      // 量化取文件名的标签（Q4_K_M 这种），不能数张量：视觉塔大量 F32 会把文本侧 Q4_K 盖过去。
      const quant=(()=>{
        const hit=/(Q\d+(?:_K(?:_[SML])?|_\d+)?|IQ\d+_\w+|BF16|F16|F32)/i.exec(meta.name||'');
        if(hit)return hit[1].toUpperCase();
        const counts=new Map();
        for(const b of topo.blocks||[])for(const t of b.tensors||[]){if(t.file!=='text'||!t.qtype)continue;counts.set(t.qtype,(counts.get(t.qtype)||0)+1);}
        return [...counts.entries()].sort((a,b)=>b[1]-a[1])[0]?.[0]||'—';
      })();
      const have=data.manifest?.blocks?.length||0;
      const fmt=n=>n>=1e8?`${(n/1e8).toFixed(1)} 亿`:n>=1e4?`${(n/1e4).toFixed(1)} 万`:`${n}`;
      const arch=[meta.architecture||'未知',`${meta.n_layers??'?'} 层`];
      if(meta.vision_layers)arch.push(`视觉 ${meta.vision_layers} 层`);
      const rows=[
        ['架构',arch.join(' · ')],
        ['规模',`${blocks.length} 块 · ${meta.tensor_count??'?'} 张量`],
        ['参数',`${fmt(params)} · ${quant}`],
        ['雪花',`${have} / ${blocks.length} 块已有统计`],
      ];
      // L4：结构是否可画成柱。不画也得说清楚，否则散块看起来像画成功了。
      if(topo.model?.no_stack)rows.push(['结构','无层栈 · 仅平铺张量']);
      else if(topo.model?.layer_width_ratio)rows.push(['结构',`层宽不一致 ${topo.model.layer_width_ratio}×`]);
      // 塔摘要（来自 provenance.notes）：单塔也显示，多塔时必须说清“还有别的塔没排布”。
      const notes=Array.isArray(provenance?.notes)?provenance.notes:[];
      if(notes.length)rows.splice(1,0,['塔',notes.join('；')]);
      if(provenance?.topology_sha256)rows.push(['拓扑',(provenance.generated_by||'—')+' · '+provenance.topology_sha256.slice(0,8)]);
      el.textContent='';
      const title=document.createElement('h2');title.textContent=meta.name||'未命名模型';title.title=title.textContent;el.append(title);
      for(const [key,value] of rows){
        const row=document.createElement('div');row.className='mc-row'+(key==='雪花'&&have<blocks.length?' dim':'');
        const k=document.createElement('span');k.textContent=key;
        const v=document.createElement('b');v.textContent=value;v.title=value;
        row.append(k,v);el.append(row);
      }
    }
    function previewContext(level){return schemes?.context(level)||{model,data,record:null};}
    function bindPreviewModel(){const ctx=viewMode==='prepare'?{model,record:null}:previewContext(viewMode==='preview2'?2:1);scene.model=ctx.model;scene.previewReadOnly=!!ctx.record;scene.syncPivot();return ctx;}
    async function refreshSecondary(){
      const {model:previewModel,data:previewData,record}=bindPreviewModel(),encoding=previewModel.resolve('global','secondaryEncoding').value;
      secondaryLoad?.abort();const controller=secondaryLoad=new AbortController(),{signal}=controller;
      const token=++serial,current=()=>!signal.aborted&&token===serial&&viewMode==='preview2',items=record?record.secondary.slice():UXProduction.catalog(previewModel,['work']);
      const priority=new Set(model.leaves(selected));items.sort((a,b)=>Number(priority.has(b.owner))-Number(priority.has(a.owner)));
      secondary.clear();Object.assign(previewLoad,{loading:true,done:0,total:items.length,budget:false,failures:[]});secondary.begin(items.map(s=>s.id));let bytes=0;
      try{
        const available=record?new Map(items.map(r=>[r.id,r.bytes])):await secondaryReader.catalogue(signal,encoding);
        for(const item of items){if(!current())return;
          if(!available.has(item.id)){previewLoad.failures.push(item.id+'：没有二级缓存');continue;}
          if(available.get(item.id)>UXSecondary.LIMITS.loadedBytes){previewLoad.budget=true;continue;}
          try{const source=record?item:await UXProduction.source(previewModel,previewData,item);if(!current())return;const result=await secondaryReader.read(source,signal,!!record);if(!current())return;
            if(bytes+result.bytes.length>UXSecondary.LIMITS.loadedBytes){previewLoad.budget=true;continue;}bytes+=result.bytes.length;secondary.offer(result);previewLoad.done++;
          }catch(e){if(!current())return;previewLoad.failures.push(item.id+'：'+e.message);}renderViewState();
        }
      }catch(e){if(current())previewLoad.failures.push(e.message);}
      if(!current())return;previewLoad.loading=false;secondary.finish();renderViewState();
      const unit=encoding==='solid'?'个非零实心 cell':'个占用 subcell';
      $('view-caption').textContent=`二级：${encoding==='solid'?'读取尺寸缓存':'读取占用缓存'} · ${previewLoad.done}/${items.length} 源 · ${secondary.status().occupied} ${unit}；不融合、不重切。`;
      if(previewLoad.failures.length)message('二级未就绪 '+previewLoad.failures.length+' 源：'+previewLoad.failures.slice(0,2).join('；'));
      inspector.results([]);renderReport();
    }
    async function refreshData(){
      if(viewMode==='preview2')return refreshSecondary();
      const token=++serial,isPreview=viewMode==='preview',current=()=>token===serial&&isPreview===(viewMode==='preview');
      const {model:previewModel,data:previewData,record}=bindPreviewModel();
      const sourceIds=isPreview?[...previewData.groups.keys()]:model.leaves(observed());
      const priority=new Set(model.leaves(observed())),distances=new Map(sourceIds.filter(id=>previewModel.nodes.get(id)?.type==='block').map(id=>[id,previewModel.bounds([id]).getCenter(new THREE.Vector3()).distanceToSquared(scene.camera.position)]));
      const ordered=[...distances.keys()].sort((a,b)=>Number(priority.has(b))-Number(priority.has(a))||distances.get(a)-distances.get(b)),ids=isPreview?ordered:ordered.slice(0,8);
      const loaded=[],queue=ids.slice();let cells=0;
      if(isPreview){Object.assign(previewLoad,{loading:true,done:0,total:ids.length,budget:false,failures:[]});scene.progressive.begin(ids);renderViewState();}
      try{
        await Promise.all(Array.from({length:Math.min(3,ids.length)},async()=>{
          while(queue.length&&current()&&(!isPreview||!previewLoad.budget)){
            if(isPreview&&!await scene.progressive.waitActive(current))break;const id=queue.shift();if(!id)break;
            try{
              const result=await previewData.evaluate(id,previewModel,{isCurrent:current});if(!current())return;
              if(isPreview&&cells+result.count>scene.progressive.status().limits.loadedCells){previewLoad.budget=true;break;}
              cells+=result.count;loaded.push(result);
              if(isPreview){results=loaded.slice();previewResults=results;scene.progressive.offer(result);previewLoad.done=loaded.length;renderViewState();}
            }catch(e){if(e.name==='AbortError')return;if(!isPreview)throw e;previewLoad.failures.push(id+'：'+e.message);}
          }
        }));
        if(!current())return;const rank=new Map(ids.map((id,index)=>[id,index]));loaded.sort((a,b)=>rank.get(a.id)-rank.get(b.id));results=loaded;previewResults=isPreview?loaded:[];
        if(isPreview){previewLoad.loading=false;scene.progressive.finish();}else scene.drawSnow([]);
        const chosen=new Set(model.leaves(observed()));inspector.results(record?[]:results.filter(r=>chosen.has(r.id)));renderViewState();slicing?.render();renderReport();
        const coverage=slicing?.summary(),count=results.reduce((n,r)=>n+r.count,0);
        $('view-caption').textContent=`${isPreview?'预览：真实缓存，分批绘制。':'准备：不显示雪花。'}${results.length} 个功能块 · ${count} 候选格 · ${coverage?coverage.total-coverage.ready:0} 块待切片；旧统计不匹配会标明，不填模拟。`;
        if(previewLoad.failures.length)message('部分统计未载入：'+previewLoad.failures.slice(0,2).join('；'));
      }catch(e){if(current()){previewLoad.loading=false;if(isPreview)scene.progressive.finish();message(e.message+'；没有重新计算权重。');}}
    }
    function renderReport(){
      if($('report').hidden)return;
      if(viewMode==='preview2'){const root=$('report'),mode=scene.model.resolve('global','secondaryEncoding').value;root.textContent=mode==='solid'?'实心 cell：'+secondary.status().occupied+' 个非零实体；屏幕细节 '+secondary.status().built+' 个。尺寸比例不是标准CAM灰度字段；代理采样与实机效果须小样验收。':'二级缓存：'+secondary.status().occupied+' 个占用subcell；屏幕细节 '+secondary.status().built+' 个。显示预算不改缓存或导出；CAM一实体一爆点仍须实测。';return;}
      const model=scene.model,report=UXChecks.run(model),root=$('report');root.textContent='';
      const heading=document.createElement('h3');heading.textContent='后验报告 · 只提示，不阻挠';root.append(heading);
      const line=(text,tone)=>{const p=document.createElement('p');p.textContent=text;if(tone)p.className=tone;root.append(p);};
      const size=model.bounds(['work']).getSize(new THREE.Vector3());line('模型世界包围盒：'+size.toArray().map(v=>v.toFixed(3)).join(' × ')+' mm');
      line('进入作品功能块：'+report.solids+'；仿射盒重叠：'+report.overlaps.length+' 对',report.overlaps.length?'danger':null);
      for(const g of report.ghosts)line(g.name+(g.primary?'（主参照）':'')+'：'+g.outside.length+'块出界'+(g.invalid?'，内预留区域为空':'')+(g.approx?'，圆柱内偏移保守近似':''),g.outside.length?'danger':g.invalid?'warn':null);
      for(const r of results.slice(0,8)){if(!r.pieces.length)continue;const geometry=UXData.cellGeometry(r.id,model),m=geometry.centers;
        const axisSpacing=p=>p.grid.map((n,i)=>new THREE.Vector3().setFromMatrixColumn(m,i).length()*p.region.size[i]/n);
        const spacing=r.pieces.flatMap(axisSpacing),tight=r.pieces.some(p=>axisSpacing(p).some((value,axis)=>value<geometry.size[axis]));
        line(r.id+'：'+r.count+'候选格，'+r.positive+'正灰度格，'+r.masked+'显式筛除；轴向最小间距 '+Math.min(...spacing).toFixed(5)+' mm'+(tight?'，小于雪花边长，存在干涉风险':''),tight?'warn':null);
      }
      if(results.length>8)line(`其余 ${results.length-8} 块只在预览中绘制，不逐块列出。`);
      model.layoutWarnings.forEach(text=>line(text,'warn'));line('轴向间距不是全部跨块近邻检查。没有厂家灰阶标定，不据点距宣称可加工；爆点数、工时、灰度容量未核实。','warn');
    }
    function refresh(transient=false){
      selected=selected.filter(id=>model.nodes.has(id));preview=preview.filter(id=>model.nodes.has(id));scene.observation=observed();scene.select(selected);renderIdentity();
      if(transient){
        inspector.updateTransform();inspector.curveUI?.redraw();
        if(!structPending){structPending=true;requestAnimationFrame(()=>{structPending=false;scene.structure();scene.render();});}
        clearTimeout(dataTimer);if(viewMode!=='preview2')dataTimer=setTimeout(()=>refreshData(),viewMode==='preview'?260:50);
        return;
      }
      {const curveState=inspector.curveUI?{index:inspector.curveUI.index,handles:inspector.curveUI.handles}:null;inspector.ids=selected;inspector.render();if(curveState&&inspector.curveUI){Object.assign(inspector.curveUI,curveState);inspector.curveUI.redraw();}tree.selected=selected;tree.render();
        clearTimeout(saveTimer);saveTimer=setTimeout(()=>{try{localStorage.setItem(storageKey,JSON.stringify(snapshot()));}catch(e){message('自动保存失败，请保存工程文件');}},400);}
      scene.structure();
      if(viewMode==='preview2'){secondaryLoad?.abort();secondary.clear();clearTimeout(dataTimer);dataTimer=setTimeout(refreshData,160);}else refreshData();
      renderReport();$('undo').disabled=!model.history.length;$('redo').disabled=!model.future.length;
    }
    const previewIds=()=>[...data.groups.keys()].filter(id=>model.nodes.get(id)?.type==='block');
    function renderViewState(){
      $('view-prepare').setAttribute('aria-selected',String(viewMode==='prepare'));
      $('view-preview').setAttribute('aria-selected',String(viewMode==='preview'));
      $('view-secondary').setAttribute('aria-selected',String(viewMode==='preview2'));
      const always=$('preview-detail').querySelector('[value="always"]');if(!always)$('preview-detail').add(new Option('始终完整','always'));
      const badge=$('preview-state'),stale=$('preview-stale');
      stale.hidden=true;
      if(viewMode==='preview'&&previewResults.length){const st=slicing?slicing.summary():{total:0,ready:0};
        // 落点状态显式化：先说切片完成没有，再说当前视图载入了什么；两者不是同一件事。
        badge.hidden=false;badge.textContent=`一级切片${st.total?(st.ready===st.total?'完成':'未完成 '+st.ready+'/'+st.total+' 块'):'未切片'} · ${previewResults.length} 块 · ${previewResults.reduce((n,r)=>n+r.count,0)} 候选格`;
        // 过期角标：签名比对显示旧结果仍在，但不冒充当前参数的输出。
        if(slicing&&previewResults.some(r=>!slicing.fresh(r.id))){stale.hidden=false;stale.textContent='一级结果已过期：参数已变化；点「一级切片」重算';}}
      else if(viewMode==='preview2'){const items=UXProduction.catalog(model,['work']),weights=items.filter(i=>i.kind==='weight').length,owners=slicing?.secondaryIds(['work'])||[...new Set(items.map(i=>i.owner))],l2=slicing?.l2State(owners)||{recorded:0,stale:0,missing:0},done2=slicing?Math.min(slicing.ready2.size,weights):0,mode=scene.model.resolve('global','secondaryEncoding').value;
        if(!secondary.sources.size&&!previewLoad.loading){badge.hidden=false;badge.textContent='二级预览：尚无当前编码缓存或参数不匹配；点「二级切片」开始';}
        else{badge.hidden=false;badge.textContent=`二级切片${weights?(done2===weights?'完成':'未完成 '+done2+'/'+weights+' 源'):l2.recorded?(l2.stale||l2.missing?'待更新':'完成'):'未切片'} · ${secondary.status().occupied} ${mode==='solid'?'个实心cell':'个占用subcell'}`;}
        // 过期说明与剩余可显示源数量无关；全部源失配时也必须常驻，不能只剩闪现。
        if(l2.recorded===0){stale.hidden=false;stale.textContent='工程内无二级签名记录';}
        else if(l2.stale||l2.missing){stale.hidden=false;stale.textContent=(l2.stale?`二级结果已过期：${l2.stale}/${l2.recorded} 个源参数已变化`:'二级待切片')+(l2.missing?'；'+l2.missing+' 个文字源未记录':'')+'；点「二级切片」重算';}}
      else if(viewMode==='preview'&&!previewResults.length&&!previewLoad.loading){badge.hidden=false;badge.textContent='一级预览：尚无统计；点「一级切片」开始';}
      else badge.hidden=true;
      const record=viewMode==='prepare'?null:schemes?.record(viewMode==='preview2'?2:1);
      if(record){badge.hidden=false;badge.textContent=`${record.level===1?'一级':'二级'}方案：${record.name} · ${record.status==='partial'?'部分完成':'冻结结果'}`;stale.hidden=false;stale.textContent='仅预览备选；属性与导出仍属于当前工作稿';}
      badge.title=badge.textContent;stale.title=stale.textContent;
      const state=scene?.progressive?.status();$('preview-render').hidden=viewMode==='prepare';
      if(state&&viewMode!=='prepare'){
        const phase=state.failure?'渲染中断':state.mode==='overview'?'始终轻量':previewLoad.budget?'统计加载上限':state.budget?'细节预算截断'
          :state.interacting?(state.mode==='always'?'转动中仍画完整':'拖动概览'):state.settled?'细节已完成':'正在分批细化';
        $('preview-render-text').textContent=phase+' · '+(viewMode==='preview2'?'二级来源 ':'一级统计 ')+previewLoad.done+'/'+previewLoad.total+' · 细节 '+state.ready+'/'+state.pieces+' 分区'+(state.budget?'（上限 '+state.detailLimit+'）':'');
        $('preview-render').title=state.failure||(previewLoad.budget?'统计加载工作集达到上限；其余统计仍保存在磁盘。':state.budget?'细节绘制达到软上限；切片结果完整，未细化分区仍显示概览。可手调上限并本次继续，取消不会删除缓存。':'概览来自真实格子，粒度只影响显示；统计结果和加工输出不变。');
        $('preview-detail').value=state.mode;$('preview-detail-limit-label').hidden=viewMode==='prepare';
        if(viewMode!=='prepare'&&document.activeElement!==$('preview-detail-limit'))$('preview-detail-limit').value=state.detailLimit;
        $('preview-detail-limit-label').childNodes[0].textContent=viewMode==='preview2'&&scene.model.resolve('global','secondaryEncoding').value==='solid'?'实体上限':'细节上限';
        $('preview-detail').title=viewMode==='preview2'?'二级三档均只读当前编码缓存；始终完整在拖动时也显示已建立内容并继续补细节。':'一级显示粒度不改变灰度或输出。';
      }
      slicing?.render();production?.render();
    }
    function showProgress(done,total,text){$('progress').hidden=false;$('progress-text').textContent=text;$('progress-fill').style.width=(total?Math.round(done/total*100):0)+'%';}
    function hideProgress(){$('progress').hidden=true;}
    async function enterPreview(mode='preview'){
      ++serial;clearTimeout(dataTimer);secondaryLoad?.abort();primary.clear();secondary.clear();scene.progressive=mode==='preview2'?secondary:primary;scene.secondaryView=mode==='preview2';
      viewMode=mode;previewLoading=true;scene.isolate=false;$('isolate-view').classList.remove('active');$('isolate-view').setAttribute('aria-checked','false');
      bindPreviewModel();scene.observation=[...scene.model.nodes.keys()];scene.structure();hideProgress();renderViewState();
      message(mode==='preview2'?'二级预览：只读取已有当前编码缓存，不重新切片。':'一级预览：读取现成统计并分批显示。');
      try{await refreshData();}finally{previewLoading=false;}
    }
    function exitPreview(){
      ++serial;clearTimeout(dataTimer);secondaryLoad?.abort();viewMode='prepare';previewLoading=false;previewLoad.loading=false;previewResults=[];primary.clear();secondary.clear();scene.progressive=primary;scene.secondaryView=false;bindPreviewModel();scene.structure();hideProgress();renderViewState();
      data.prune(model.leaves(observed()));message('准备：结构编辑；切片结果保留，不显示雪花。');refreshData();
    }
    async function setView(mode){
      if(commands?.active)commands.cancel();
      if(mode==='prepare'){if(viewMode!=='prepare')exitPreview();return;}
      if(!['preview','preview2'].includes(mode))throw Error('视图无效');
      if(viewMode!==mode)await enterPreview(mode);
    }
    function renderIdentity(){
      const el=$('identity');el.textContent='';
      if(!selected.length){el.hidden=true;return;}
      el.hidden=false;const row=text=>{const p=document.createElement('p');p.className='id-row';p.textContent=text;el.append(p);};
      const h=document.createElement('h3');
      if(selected.length>1){
        h.textContent=`已选 ${selected.length} 个对象`;el.append(h);
        row(selected.slice(0,8).join('、')+(selected.length>8?' …':''));return;
      }
      const n=model.nodes.get(selected[0]);h.textContent=n.name+' · '+n.id;el.append(h);
      const kind=document.createElement('p');kind.className='id-kind';kind.textContent=kindName[n.type]||n.type;el.append(kind);
      if(UXAnnotationState.is(n)){UXAnnotationUI.identity(model,n).forEach(row);}
      else if(n.type==='block'){
        const src=topo.blocks.find(b=>b.id===n.sourceId)||(topo.geometry_only||[]).find(b=>b.id===n.sourceId);
        if(src){
          row(`源层 ${src.layer!=null?'L'+src.layer:src.vlayer!=null?'V'+src.vlayer:'—'} · 槽位 ${src.slot||'—'} · ${(src.tensors||[]).length} 个张量`);
          for(const t of src.tensors||[]){
            const box=document.createElement('div');box.className='id-tensor';
            box.textContent=`${t.gguf}\n${t.shape.join('×')} · ${t.qtype||'—'}${t.restore?' · 可选HF对齐规则：'+t.restore:''}`;el.append(box);
          }
        }else row('没有源张量（空框或权重未收录）');
        const real=data.groups.has(n.sourceId),fresh=slicing?.fresh(n.sourceId)??real,st=document.createElement('p');
        st.className='id-state'+(fresh?'':' muted');st.textContent=fresh?'统计状态：已有匹配真实缓存':real?'统计状态：来源／约定／网格待生成；当前保留旧结果':'统计状态：未计算／权重未收录';el.append(st);
        const size=model.bounds([n.id]).getSize(new THREE.Vector3());
        row('包络 '+size.toArray().map(v=>v.toFixed(3)).join(' × ')+' mm');
        row('当前选定约定：'+(model.resolve(n.id,'sourceConvention').value==='gguf'?'GGUF文件原值':'HF数值约定')+'；额外诊断 '+(model.resolve(n.id,'extraDiagnostics').value?'启用':'关闭'));
      }else if(n.type==='ghost'){
        const d=n.data;row(`形状 ${d.shape==='box'?'长方体':d.shape==='sphere'?'球':'圆柱'} · 向内预留 ${d.margin} mm${model.primaryGhost===n.id?' · 主参照':''}`);
      }else if(n.type==='group'){
        row(`操作组 · 成员 ${model.descendants(n.id).length} 个节点 · 覆盖 ${Object.keys(n.overrides).length} 项`);
      }else if(n.type==='global'){
        row('全局配置对象 · 没有空间变换');
      }else if(n.type==='layer'||n.type==='tower'){
        row(`包含 ${model.descendants(n.id).length} 个节点`);
      }
    }
    function select(ids,mode='replace',sourceTree=tree,commandSelection=false){
      if(commands?.active&&!commandSelection){commands.offer(mode==='range'?sourceTree.rangeTo(ids[ids.length-1]):ids,mode==='toggle'?'toggle':'add');return;}
      ids=ids.filter(id=>model.nodes.has(id));const before=selected.join('\n');
      if(mode==='toggle'){const set=new Set(selected);ids.forEach(id=>set.has(id)?set.delete(id):set.add(id));selected=[...set];if(ids.length)sourceTree.setAnchor(ids[ids.length-1]);}
      else if(mode==='range'){const last=ids[ids.length-1],scope=sourceTree.rangeTo(last);selected=scope.filter(id=>model.nodes.has(id));if(!sourceTree.anchor)sourceTree.setAnchor(last);}
      else{selected=ids;sourceTree.setAnchor(ids[ids.length-1]);}
      if(scene&&before!==selected.join('\n'))scene.selectionCenter='group';
      renderIdentity();
      if(selected.length===1&&selected[0]==='global'){
        if(!model.leaves(preview).some(id=>model.nodes.get(id).type==='block'))preview=[...model.nodes.values()].filter(n=>n.type==='block'&&data.groups.has(n.id)).slice(0,1).map(n=>n.id);
      }else preview=selected.slice();
      tree.selection(selected);inspector.selection(selected);scene.observation=observed();scene.select(selected);scene.structure();if(viewMode!=='preview2')refreshData();else scene.render();renderReport();
    }
    async function reparent(ids,parent){
      if(commands?.active){message('先完成当前命令，或按Esc取消后再拖拽迁组。');return;}
      try{ids=model.roots(ids);const changes=ids.flatMap(id=>model.changes(id,parent).map(k=>model.nodes.get(id).name+'：'+k+' 将按新上级继承'));
        if(changes.length&&!await confirmAction('迁组会改变继承值',changes.join('\n')))return;
        model.commit(()=>ids.forEach(id=>model.move(id,parent)),true);select(ids);message('已迁组：保持世界变换，未覆盖项继承新上级');
      }catch(e){message(e.message);}
    }
    function hover(id,event){const card=$('hover-card');if(!id){card.hidden=true;return;}const n=scene.model.nodes.get(id);if(!n){card.hidden=true;return;}const source=topo.blocks.find(b=>b.id===n.sourceId);card.textContent=n.name+' · '+n.id+'\n'+(source?.tensors||[]).map(t=>t.gguf+' '+t.shape.join('×')).join('\n');
      const r=$('view').getBoundingClientRect();card.style.left=Math.max(8,Math.min(event.clientX-r.left+15,r.width-370))+'px';card.style.top=Math.max(8,Math.min(event.clientY-r.top+15,r.height-100))+'px';card.hidden=false;}
    tree=new UXTree(model,data,select,reparent,{onChange:saveView,onContext:openObjectMenu});
    inspector=new UXInspector(model,message,{select:ids=>{tree.reveal=true;select(ids);},transformCenter:value=>{scene.selectionCenter=value;inspector.render();},selectionCenter:()=>scene?.selectionCenter||'group',confirm:confirmAction,message,saveAnnotations});
    scene=new UXScene($('view'),model,(ids,mode)=>{tree.reveal=true;select(ids,mode);},hover,()=>inspector.updateTransform(),openObjectMenu);
    scene.renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));scene.pixelLayers=new UXPixelLayers(scene);scene.progressive=new UXProgressiveSnow(scene,()=>renderViewState(),state=>confirmAction('一级显示达到资源上限',
      `当前已建立 ${state.allocated} 个细节格，软上限为 ${state.detailLimit}。\n继续增加细节可能导致严重掉帧、WebGL 中断或浏览器标签页退出。\n\n取消：停止继续细化，保留当前画面、完整统计和导出。\n确认：本次越过软上限继续；可手调上限，或稍后调回。`));primary=scene.progressive;secondary=new UXSecondary.Preview(scene,()=>renderViewState(),state=>confirmAction('二级显示达到资源上限',
      `当前已建立 ${state.allocated} 点，软上限为 ${state.detailLimit}。\n继续增加细节可能导致严重掉帧、WebGL 中断或浏览器标签页退出。\n\n取消：停止继续细化，保留当前画面、完整缓存和导出。\n确认：本次越过软上限继续；可手调上限，或稍后调回。`));scene.resize();
    $('preview-detail').onchange=()=>{scene.progressive.setMode($('preview-detail').value);renderViewState();};
    $('preview-detail-limit').onchange=e=>{try{(viewMode==='preview2'?secondary:primary).setDetailLimit(e.target.value);}catch(error){message(error.message);}renderViewState();};
    window.addEventListener('pagehide',()=>{scene.pixelLayers.dispose();data.reader?.close();},{once:true});model.listeners.push(refresh);
    const contentSelection=ids=>ids.filter(id=>UXEditActions.contentSelectable(model,id));
    async function group(){if(commands?.active){message('先完成当前命令，或按Esc取消。');return;}try{const ids=model.roots(contentSelection(selected)),parents=ids.map(id=>model.ancestors(id));if(!ids.length)throw Error('请选择模型或文本成员；毛坯不参与打组');
      const parent=parents[0].find(p=>parents.every(a=>a.includes(p))),changes=ids.flatMap(id=>model.changes(id,parent));
      if(changes.length&&!await confirmAction('打组将改变部分继承参数','成员移动到共同上级下的新组，以下参数的继承来源将变化：\n'+[...new Set(changes)].join('、')+'\n世界变换保留；不会复制整套参数。'))return;
      const id=model.group(ids);tree.groupOpen.add(id);tree.reveal=true;select([id]);message('组已显示在组树分支；成员仍可在权重主体分支查看，状态只有一份');}catch(e){message(e.message);}}
    async function ungroup(keep){if(commands?.active){message('先完成当前命令，或按Esc取消。');return;}const id=selected.length===1?selected[0]:null,g=model.nodes.get(id);if(!UXEditActions.contentSelectable(model,id)||!['group','labelGroup'].includes(g?.type)){message('先选一个模型操作组或标签组');return;}
      const children=model.children(id).map(n=>n.id),keys=Object.keys(g.overrides);
      if(keys.length&&!await confirmAction(keep?'解组并保留组局部设置':'解组后继续继承',keep?'仅将组实际覆盖的适用项下放为成员本地值，不盖过成员已有覆盖：\n'+keys.join('、'):'组的这些局部覆盖随组撤销，成员未覆盖项改为继承上级：\n'+keys.join('、')))return;
      safe(()=>model.ungroup(id,keep));select(children);message(keep?'已解组，明确保留了相关局部覆盖':'已解组，未覆盖项继续继承');}
    function closeObjectMenu(){$('object-context-menu').hidden=true;}
    function openObjectMenu(event){
      event.preventDefault();closePop();const ids=selected.filter(id=>model.nodes.has(id));if(!ids.length)return;
      const members=contentSelection(ids),hideable=ids.filter(id=>model.canHide(id)&&(!model.active(id)||UXEditActions.contentSelectable(model,id)));
      const annotations=members.every(id=>UXAnnotationState.is(model.nodes.get(id))),plain=members.every(id=>!UXAnnotationState.is(model.nodes.get(id)));
      const system=new Set(['project','global','work','text','vision','refs','annotations']),single=ids.length===1&&members.length===1?model.nodes.get(ids[0]):null;
      const available={
        'context-visibility':hideable.length>0,
        'context-group':members.length>0&&(annotations||plain)&&members.every(id=>!system.has(id)),
        'context-ungroup':!!single&&['group','labelGroup'].includes(single.type),
        'context-ungroup-keep':!!single&&['group','labelGroup'].includes(single.type),
        'context-focus':model.leaves(ids).length>0,
        'context-remove':ids.length>0&&ids.every(id=>!system.has(id))
      };if(!Object.values(available).some(Boolean))return;
      for(const [id,on] of Object.entries(available))$(id).hidden=!on;
      const show=hideable.length&&hideable.every(id=>!model.active(id)),visibility=$('context-visibility');visibility.textContent=show?'显示所选':'隐藏所选';visibility.dataset.value=show?'show':'hide';
      const menu=$('object-context-menu');menu.hidden=false;const w=menu.offsetWidth,h=menu.offsetHeight;
      menu.style.left=Math.max(4,Math.min(event.clientX,innerWidth-w-4))+'px';menu.style.top=Math.max(4,Math.min(event.clientY,innerHeight-h-4))+'px';
    }
    $('context-visibility').onclick=()=>{const hide=$('context-visibility').dataset.value==='hide';closePop();safe(()=>{const ids=hide?contentSelection(selected):selected;if(!ids.some(id=>model.canHide(id)))throw Error('请选择模型或文本；隐藏操作不包含毛坯');model.setHidden(ids,hide);message(hide?'已隐藏所选模型／文本；毛坯不变，对象与缓存保留':'已恢复所选显示；成员自己的隐藏状态保留');});};
    $('context-group').onclick=()=>{closePop();group();};$('context-ungroup').onclick=()=>{closePop();ungroup(false);};$('context-ungroup-keep').onclick=()=>{closePop();ungroup(true);};
    $('context-focus').onclick=()=>{closePop();isolation(false);scene.fit(selected);};$('context-remove').onclick=()=>{closePop();$('remove').click();};
    $('group').onclick=group;$('ungroup').onclick=()=>ungroup(false);$('ungroup-keep').onclick=()=>ungroup(true);
    $('remove').onclick=async()=>{const ids=model.roots(selected);if(!ids.length)return;if(await confirmAction('从当前工程删除所选及其内容',ids.map(id=>model.nodes.get(id).name).join('\n')+'\n可撤销；不删除权重或缓存。删除源块会解除相关标注跟随，并保留最后位置。'))safe(()=>{model.removeMany(ids);select([]);});};
    $('undo').onclick=()=>safe(()=>model.undo());$('redo').onclick=()=>safe(()=>model.redo());
    // 第一批只撤左栏入口；选择算法与毛坯创建仍保留，后续工具命令直接复用。
    function selectAll(){select([...model.nodes.values()].filter(n=>n.type==='block').map(n=>n.id));}
    function clearSelection(){select([]);}
    function selectLayer(layer){select(topo.blocks.filter(b=>b.layer===layer&&!b.id.startsWith('V')&&model.nodes.has(b.id)).map(b=>b.id));}
    function selectColumn(slot){select(topo.blocks.filter(b=>model.nodes.has(b.id)&&(slot==='vision'?b.id.startsWith('V'):!b.id.startsWith('V')&&b.slot===slot)).map(b=>b.id));}
    const mode=value=>{scene.setMode(value);document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===value));};document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>mode(b.dataset.mode));
    function toggleBoxSelect(){scene.boxMode=!scene.boxMode;}
    $('view-prepare').onclick=()=>setView('prepare');
    // 视图菜单与两个弹层：同一时间只开一个，点外部或 Esc 关闭。
    const pops=['view-menu-list','observe-pop','keys-pop'],popButtons=['view-menu-button','observe-button','keys-button'];
    const closePop=()=>{pops.forEach(id=>{const el=$(id);if(el)el.hidden=true;});popButtons.forEach(id=>$(id).setAttribute('aria-expanded','false'));closeObjectMenu();};
    const togglePop=(button,pop)=>{const open=!$(pop).hidden;closePop();if(!open){$(pop).hidden=false;$(button).setAttribute('aria-expanded','true');}};
    $('view-menu-button').onclick=e=>{e.stopPropagation();togglePop('view-menu-button','view-menu-list');};
    $('observe-button').onclick=e=>{e.stopPropagation();togglePop('observe-button','observe-pop');};
    $('keys-button').onclick=e=>{e.stopPropagation();togglePop('keys-button','keys-pop');};
    document.addEventListener('pointerdown',e=>{if(!(e.target instanceof Element)||e.target.closest('#object-context-menu'))return;closeObjectMenu();if(!e.target.closest('.view-tools'))closePop();});
    const isolation=value=>{scene.isolate=value;const b=$('isolate-view');b.classList.toggle('active',value);b.setAttribute('aria-checked',String(value));scene.structure();scene.render();if(viewMode!=='preview2')refreshData();};
    $('isolate-view').onclick=()=>{isolation(!scene.isolate);closePop();};
    // 定位包络：只控制“看不看得到块在哪”，不参与到切片、不改任何结果数据。
    const outlineOn=value=>{scene.showOutline=value;const b=$('outline-toggle');b.classList.toggle('active',value);b.setAttribute('aria-pressed',String(value));scene.structure();scene.render();};
    $('outline-toggle').onclick=()=>{outlineOn(!scene.showOutline);
      clearTimeout(saveTimer);saveTimer=setTimeout(()=>{try{localStorage.setItem(storageKey,JSON.stringify(snapshot()));}catch(e){}},400);};
    $('fit-all').onclick=()=>{isolation(false);scene.fit(['work']);closePop();};
    $('fit-selected').onclick=()=>{scene.fit(observed());closePop();};
    $('front-view').onclick=()=>{scene.fit(observed().length?observed():['work'],true);closePop();};
    $('exposure').oninput=()=>{scene.exposure=+$('exposure').value;$('exposure-out').textContent=scene.exposure.toFixed(2);if(viewMode!=='preview2')refreshData();};
    $('report-toggle').onclick=()=>{$('report').hidden=!$('report').hidden;renderReport();};$('focus-toggle').onclick=()=>{document.body.classList.toggle('focus');scene.resize();};
        // ---- 文件操作：保存写工程目录，不再下载 JSON；切换工程整页重载 ----
        function prepareNewDialog(){
          // 视觉塔 mmproj 不是主模型（arch=clip，没有层），选错会建出空壳工程。
          const rows=(project.models||[]).filter(m=>!/mmproj|clip/i.test(m.name||''));
          $('new-model').innerHTML=rows.length?rows.map(m=>`<option value="${m.path}">${m.name} · ${(m.size/1e9).toFixed(2)} GB</option>`).join(''):'<option value="">（data/gguf 里没有可用的主模型）</option>';
          $('new-name').value=rows[0]?rows[0].name.replace(/\.gguf$/i,''):'';
          const note=$('new-note');note.textContent='';note.classList.remove('error');
          syncNewRows();
        }
        function syncNewRows(){
          const kind=$('new-source').value;
          $('new-local-row').hidden=kind!=='local';
          $('new-path-row').hidden=kind!=='path';
          $('new-cloud-row').hidden=kind!=='cloud';
          $('new-cloud-file-row').hidden=kind!=='cloud';
        }
        function prepareOpenDialog(){
          const items=(project.projects||[]).map(p=>`<li><button type="button" data-open="${p.name}">${p.name}<span class="meta">${(p.models||[]).join(' · ')||'—'}${p.modified_at?' · '+p.modified_at:''}</span></button></li>`).join('');
          $('project-list').innerHTML=items||'<li><span class="meta">还没有工程；用「新建」开始。</span></li>';
          const note=$('open-note');note.textContent='';note.classList.remove('error');
          for(const button of $('project-list').querySelectorAll('[data-open]'))button.onclick=()=>enterProject(button.dataset.open);
        }
        async function enterProject(name){
          const note=$('open-note');note.classList.remove('error');note.textContent='正在打开 '+name+' …';
          try{
            if(dirty&&!await confirmAction('切换工程','当前改动尚未保存，切换后会丢失。继续？')){note.textContent='';return;}
            await projectApi('/api/project/open',{name});
            location.reload(); // 拓扑、场景与数据都绑在旧工程上，整页重载最稳
          }catch(e){note.textContent='打开失败：'+e.message;note.classList.add('error');}
        }
        async function waitDownload(){
          for(;;){
            await new Promise(resolve=>setTimeout(resolve,1500));
            const state=await projectApi('/api/models/fetch');
            if(state.state==='complete')return state.path;
            if(state.state==='failed')throw Error(state.error||'下载失败');
            if(state.file_count>1){
              const d=(state.done/1e6).toFixed(1),t=state.total?(state.total/1e6).toFixed(1):'?';
              $('new-note').textContent=`正在下载 ${state.file_index+1}/${state.file_count}：${state.file}（${d} / ${t} MB）`;
            }else{
              const done=(state.done/1e9).toFixed(2),total=state.total?(state.total/1e9).toFixed(2):'?';
              $('new-note').textContent=`正在下载 ${done} / ${total} GB…`;
            }
          }
        }
        async function createProject(){
          const button=$('new-ok'),note=$('new-note');button.disabled=true;note.classList.remove('error');
          try{
            const name=$('new-name').value.trim()||'未命名';
            const kind=$('new-source').value;
            const mmproj=$('new-mmproj').value.trim()||null;
            let ggufs=[];
            if(kind==='local'){
              const picked=$('new-model').value;
              if(!picked)throw Error('data/gguf 里没有可用的 .gguf；请换「本地路径」或「云端拉取」');
              ggufs=[picked];
            }else if(kind==='path'){
              const typed=$('new-path').value.trim();
              if(!typed)throw Error('要填一个 GGUF 路径');
              ggufs=[typed];
            }else{
              const repo=$('new-repo').value.trim(),file=$('new-file').value.trim();
              if(!repo)throw Error('云端要填仓库（形如 组织/仓库）');
              note.textContent='正在连接 HuggingFace…';
              // 文件名留空 → 拉整个仓库的 safetensors；填了 → 拉单个 GGUF 文件。
              await projectApi('/api/models/fetch',{repo,file:file||null});
              ggufs=[await waitDownload()];
            }
            note.textContent='正在生成拓扑…';
            project=await projectApi('/api/project/new',{name,ggufs,mmproj});
            $('new-dialog').close();
            location.reload();
          }catch(e){note.textContent='创建失败：'+e.message;note.classList.add('error');}
          finally{button.disabled=false;}
        }
        async function saveProject(){
          if(!project.open){message('没有打开的工程；先新建或打开一个');return;}
          try{await projectApi('/api/project/save',{document:snapshot()});markClean();message('已保存 → '+project.name);}
          catch(e){message('保存失败：'+e.message);}
        }
        async function saveAsProject(){
          if(!project.open){message('没有打开的工程；先新建或打开一个');return;}
          // 不用 window.prompt：内置 webview 里它可能被禁用，点下去什么都不发生
          const input=$('saveas-name'),note=$('saveas-note');
          input.value=project.name+'-副本';note.textContent='会复制块云；两份工程互不影响。';note.classList.remove('error');
          $('saveas-dialog').showModal();input.focus();input.select();
        }
        async function confirmSaveAs(){
          const name=$('saveas-name').value.trim(),note=$('saveas-note'),button=$('saveas-ok');
          if(!name){note.textContent='名字不能为空';note.classList.add('error');return;}
          button.disabled=true;
          try{project=await projectApi('/api/project/save-as',{name,document:snapshot()});markClean();
            $('saveas-dialog').close();message('已另存为 '+project.name+'；块云已复制。');}
          catch(e){note.textContent='另存为失败：'+e.message;note.classList.add('error');}
          finally{button.disabled=false;}
        }
        $('save-project').onclick=saveProject;
        $('save-as-project').onclick=saveAsProject;
        $('saveas-cancel').onclick=()=>$('saveas-dialog').close();
        $('saveas-ok').onclick=confirmSaveAs;
        $('new-project').onclick=()=>{prepareNewDialog();$('new-dialog').showModal();};
        $('open-project').onclick=()=>{prepareOpenDialog();$('open-dialog').showModal();};
        $('open-local').onclick=()=>{$('open-dialog').close();$('project-file').click();};
        $('open-cancel').onclick=()=>$('open-dialog').close();
        $('new-cancel').onclick=()=>$('new-dialog').close();
        $('new-source').onchange=syncNewRows;
        $('new-ok').onclick=createProject;
    // 工程里保存的是当时的观察方向与距离；焦点一律归到世界原点，避免旧工程带着偏高的中心把模型推出画面。
    function restoreCamera(doc){
      const camera=doc.view?.camera,target=doc.view?.target;if(!Array.isArray(camera)||camera.length!==3||!Array.isArray(target))return;
      const savedTarget=new THREE.Vector3().fromArray(target);if(![...camera,...target].every(Number.isFinite))return;
      scene.orbit.target.set(0,0,0);scene.camera.position.fromArray(camera).sub(savedTarget);scene.orbit.update();scene.render();
    }
    $('project-file').onchange=async()=>{try{const doc=UXCoordinates.prepare(JSON.parse(await $('project-file').files[0].text()));model.load(doc);restoreCamera(doc);
        restoreTrees(doc);preview=(doc.view?.preview||['L16.down']).filter(id=>model.nodes.has(id));scene.isolate=doc.view?.isolate??false;scene.exposure=doc.view?.exposure??1;scene.showOutline=doc.view?.outline??true;{const ob=document.getElementById('outline-toggle');if(ob){ob.classList.toggle('active',scene.showOutline);ob.setAttribute('aria-pressed',String(scene.showOutline));}}$('exposure').value=scene.exposure;$('exposure-out').textContent=scene.exposure.toFixed(2);$('isolate-view').classList.toggle('active',scene.isolate);$('isolate-view').setAttribute('aria-checked',String(scene.isolate));
        schemes.restore(doc);await slicing.restore(doc);select((doc.view?.selected||['work']).filter(id=>model.nodes.has(id)));message('新版工程已恢复，继承关系、覆盖与切片引用保留');}catch(e){message('打开失败：'+e.message);}finally{$('project-file').value='';}};
    function saveAnnotations(ids){try{const frozen=new UXModel.Model(topo,provenance);frozen.restore(model.snapshot());const annotations=frozen.annotations(ids);if(!annotations.length)throw Error('所选范围没有独立标注');download({kind:'snowglass.annotations.v1',coordinateSystem:UXCoordinates.SYSTEM,localGeometryBasis:'glyph-xy-plane',created_at:new Date().toISOString(),annotations,project:frozen.snapshot(),glyph_geometry:'未接入厂家可加工轮廓；这里只保存固定文字定义'},'annotations_'+stamp()+'.json');message('独立标注定义已保存，未生成厂家加工字形');}catch(e){message(e.message);}}
    $('save-mapping').onclick=async()=>{if(!selected.length){message('先选择有真实统计或标注的对象');return;}const button=$('save-mapping');button.disabled=true;
      try{const frozen=new UXModel.Model(topo,provenance);frozen.restore(model.snapshot());const scope=selected.length===1&&selected[0]==='global'?['work']:selected.slice();const doc=await data.mapping(scope,frozen);if(!doc.results.some(r=>r.pieces.length)&&!doc.annotations.length)throw Error('所选范围没有真实统计或标注，不输出空白冒充成功');doc.project=frozen.snapshot();download(doc,'gray_mapping_'+stamp()+'.json');message('灰度映射已保存为新文件；未生成厂家加工文件');}
      catch(e){message(e.message);}finally{button.disabled=false;refreshData();}};
    // 侧栏宽度与树／属性高度：各拖各的，不互相挤掉。
    const root=document.documentElement,resizer=$('sidebar-resizer'),treeSplit=$('tree-splitter');
    const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
    const dragResize=(handle,onMove,axis)=>{
      handle.addEventListener('pointerdown',e=>{e.preventDefault();handle.setPointerCapture(e.pointerId);handle.dataset.drag='1';handle.dataset.start=String(axis==='x'?e.clientX:e.clientY);
        handle.dataset.base=axis==='x'?String(parseFloat(getComputedStyle(root).getPropertyValue('--sidebar-width'))||380):String(document.querySelector('.tree-panel').clientHeight);});
      handle.addEventListener('pointermove',e=>{if(handle.dataset.drag!=='1')return;onMove(Number(handle.dataset.base),axis==='x'?e.clientX:e.clientY,Number(handle.dataset.start));});
      const stop=()=>{handle.dataset.drag='0';};handle.addEventListener('pointerup',stop);handle.addEventListener('pointercancel',stop);
      handle.addEventListener('keydown',e=>{const sign=e.key==='ArrowRight'||e.key==='ArrowDown'?1:e.key==='ArrowLeft'||e.key==='ArrowUp'?-1:0;if(!sign)return;e.preventDefault();
        if(axis==='x'){const base=parseFloat(getComputedStyle(root).getPropertyValue('--sidebar-width'))||380;root.style.setProperty('--sidebar-width',clamp(base+sign*20,200,innerWidth-300)+'px');}
        else{const base=document.querySelector('.tree-panel').clientHeight;root.style.setProperty('--tree-height',clamp(base+sign*20,180,Math.max(180,$('sidebar').clientHeight-$('model-card').clientHeight-185))+'px');}
        scene.resize();});
    };
    dragResize(resizer,(base,now,start)=>{
      root.style.setProperty('--sidebar-width',clamp(base+(now-start),200,innerWidth-300)+'px');scene.resize();
    },'x');
    dragResize(treeSplit,(base,now,start)=>{
      root.style.setProperty('--tree-height',clamp(base+(now-start),180,Math.max(180,$('sidebar').clientHeight-$('model-card').clientHeight-185))+'px');
    },'y');
    document.addEventListener('keydown',e=>{
      const typing=!!(e.target instanceof Element&&e.target.closest('input,select,textarea'));
      if(document.querySelector('dialog[open]')||commands?.active)return;
      const key=e.key.toLowerCase();
      if(e.ctrlKey&&key==='z'){e.preventDefault();e.shiftKey?model.redo():model.undo();return;}
      if(e.ctrlKey&&key==='y'){e.preventDefault();model.redo();return;}
      if(e.ctrlKey&&key==='g'){e.preventDefault();group();return;}
      if(key==='escape'){closePop();return;}
      if(typing)return;
      if(e.ctrlKey&&key==='a'){e.preventDefault();selectAll();return;}
      if(!e.ctrlKey&&!e.altKey){
        if({w:'translate',e:'rotate',r:'scale',q:'off'}[key])mode({w:'translate',e:'rotate',r:'scale',q:'off'}[key]);
        if(key==='b')toggleBoxSelect();
        if(key==='f')$('focus-toggle').click();
        if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();$('remove').click();}
      }
    });
    try{
      const stored=localStorage.getItem(storageKey)||localStorage.getItem(legacyStorageKey),raw=stored?JSON.parse(stored):null;
      const sameProject=raw&&(raw.project_dir==null||raw.project_dir===project.dir);
      const recent=!savedDoc||(raw?.captured_at_ms||0)>=(savedDoc.captured_at_ms||0);
      if(sameProject&&recent){const doc=UXCoordinates.prepare(raw);model.validate(doc);model.restore(doc);bootDoc=doc;}
    }catch(e){message('自动保存不兼容，文件保留：'+e.message);}
    slicing=new UXSlicing(model,data,{selected:()=>selected,view:()=>viewMode,message,confirm:confirmAction,progress:showProgress,hideProgress,projectDirectory:()=>project.dir,
      dataChanged:async(autoPreview)=>{++serial;scene.progressive.clear();inspector.render();tree.render();renderIdentity();renderModelCard();
        clearTimeout(saveTimer);saveTimer=setTimeout(()=>localStorage.setItem(storageKey,JSON.stringify(snapshot())),400);
        if(!autoPreview)await refreshData();},preview:async()=>{await enterPreview();},
      // 切片完成后把结果写进工程目录；不写就会刷新即丢（之前就是这个坑）。
      persist:async id=>{if(!project.open)return null;const result=await projectApi('/api/project/ingest',{job:id});
        message(`切片结果已写入工程：${result.tensors} 张量 / ${result.blocks} 块`);return result;}});
    schemes=new UXSliceSchemes(model,data,{selected:()=>selected,render:()=>slicing.render(),project:()=>projectApi('/api/project'),view:level=>setView(level===1?'preview':'preview2'),
      signatures:frozen=>slicing.l2Snapshot(['work'],frozen||model),restoreSignatures:value=>{slicing.l2Signatures={...slicing.l2Signatures,...value};},
      changed:async level=>{saveView();await enterPreview(level===1?'preview':'preview2');}});slicing.schemes=schemes;
    schemes.restore(bootDoc||savedDoc);
    // 后台完成记录以工程磁盘为准，旧浏览器兜底不能吞掉已发布方案。
    if(savedDoc?.slice?.schemes)schemes.restore(savedDoc,true);
    secondaryReader=new UXSecondary.Reader(slicing,()=>project.dir);
    production=new UXProduction.Controller(model,data,slicing,{selected:()=>selected,message,confirm:confirmAction,snapshot,projectDirectory:()=>project.dir,dirty:saveView,progress:showProgress,hideProgress,
      secondaryReady:async()=>{await slicing.restore2();if(viewMode==='preview2')await refreshSecondary();else await setView('preview2');}});slicing.production=production;
    commands=new UXEditCommands(model,scene,{selected:()=>selected,select:ids=>{tree.reveal=true;select(ids,'replace',tree,true);},message});
    $('slice-2').onclick=()=>production.prepare('slice2');
    window.uxEditor={model,data,scene,tree,inspector,slicing,production,secondary,primary,schemes,commands,setView,select,get selected(){return selected;},get results(){return results;},get viewMode(){return viewMode;},get previewStatus(){return {...scene.progressive.status(),load:{...previewLoad}};},refreshData,refresh,group,ungroup,reparent,getProject:snapshot,renderIdentity,
      loadProject:async doc=>{doc=UXCoordinates.prepare(doc);model.load(doc);schemes.restore(doc);await slicing.restore(doc);restoreCamera(doc);restoreTrees(doc);select(['work']);},mapping:ids=>data.mapping(ids.length===1&&ids[0]==='global'?['work']:ids,model),saveAnnotations,storageKey};
    const restored=bootDoc||savedDoc;
await slicing.initialize(restored);
await production.initialize();
token=slicing.token||'';  // 令牌由 capabilities 下发，必须等 initialize 之后才有
model.listeners.push(()=>markDirty());
    $('coverage').textContent='已有统计可预览 · 一级切片须显式确认';renderModelCard();renderViewState();
    if(project.open)message(`已从工程文件加载「${project.name}」的磁盘状态；本会话的修改在保存前只存在于内存，刷新即回磁盘状态。`);
    if(restored){
      restoreTrees(restored);
      preview=(restored.view?.preview||preview).filter(id=>model.nodes.has(id));
      scene.isolate=restored.view?.isolate??false;scene.exposure=restored.view?.exposure??1;scene.showOutline=restored.view?.outline??true;
      $('outline-toggle').classList.toggle('active',scene.showOutline);$('outline-toggle').setAttribute('aria-pressed',String(scene.showOutline));
      $('exposure').value=scene.exposure;$('exposure-out').textContent=scene.exposure.toFixed(2);
      $('isolate-view').classList.toggle('active',scene.isolate);$('isolate-view').setAttribute('aria-checked',String(scene.isolate));
      restoreCamera(restored);
    }
    select((restored?.view?.selected||selected).filter(id=>model.nodes.has(id)));mode('translate');scene.fit(['work']);markClean();
    if(restored?.view?.primaryDetail&&['overview','settle','always'].includes(restored.view.primaryDetail))primary.setMode(restored.view.primaryDetail);
    if(restored?.view?.secondaryDetail&&['overview','settle','always'].includes(restored.view.secondaryDetail))secondary.setMode(restored.view.secondaryDetail);
    if(['preview','preview2'].includes(restored?.view?.mode))await setView(restored.view.mode);
  }catch(e){
    message('启动失败：'+e.message);console.error(e);
    bootFail('启动失败',e.message,
      '先确认地址是 http://127.0.0.1:8128/ 而不是 file://，再看状态栏和浏览器网络面板里的具体请求。',
      'http://127.0.0.1:8128/');
  }
})();
