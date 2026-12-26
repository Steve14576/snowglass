/* 完整作品生产描述：布局/框壳/字形真源在前端；切片与导出共享同一冻结描述。 */
(() => {
  'use strict';
  function geometry(matrix,size){const q=new THREE.Quaternion();matrix.decompose(new THREE.Vector3(),q,new THREE.Vector3());q.normalize();return {size_abc_mm:size,orientation_xyzw:q.toArray(),centers_matrix_mm:matrix.toArray(),coordinateSystem:UXCoordinates.SYSTEM,center_order:'x-major-y-middle-z-fast'};}
  const ENCODING_NAMES={radial:'径向 subcell',binary:'二进制 subcell',solid:'实心 cell 大小'};
  function catalog(M,ids,level=2,encoding=null){
    const mode=encoding||M.resolve('global','secondaryEncoding').value;
    const scope=new Set(ids.flatMap(id=>[id,...M.descendants(id)])),all=scope.has('work')||scope.has('project')||scope.has('global'),out=[];
    for(const n of M.nodes.values())if(n.type==='block'&&(all||scope.has(n.id))&&M.active(n.id)){
      if(n.id!=='mtp')out.push({id:n.id,owner:n.id,kind:'weight'});
      if(level===1||mode!=='solid')out.push(...UXData.structures(M,n.id).filter(s=>level===1||s.gray>0));
    }
    for(const n of M.nodes.values())if(n.type==='label'&&M.active(n.id)&&M.resolve(n.id,'labelDepth').value>0&&(level===1||M.resolve(n.id,'labelGray').value>0)&&(all||scope.has(n.id)||n.data.members.some(id=>scope.has(id))))out.push({id:n.id,owner:n.id,kind:'glyph'});
    return out;
  }
  // 权重源只提交配方（统计文件＋通道＋灰度映射参数），灰度由服务端 gray_eval 计算；页面不上传灰度。
  async function source(M,D,item,encoding=null){
    const common={id:item.id,owner:item.owner,kind:item.kind,topology_sha256:M.provenance.topology_sha256,encoding:encoding||M.resolve('global','secondaryEncoding').value,solid_shape:M.resolve('global','solidShape').value,solid_segments:M.resolve('global','solidSegments').value,ijk:M.subcellCounts(item.owner),geometry:UXData.cellGeometry(item.owner,M).description};
    if(item.kind==='weight'){
      if(!D.fresh(item.id,M))throw Error(item.id+'：一级统计未匹配，请先一级切片；不会自动计算。');
      return {...common,recipe:D.recipe(item.id,M)};
    }
    if(item.kind==='box')return {...item,...common,geometry:geometry(new THREE.Matrix4().fromArray(item.matrix),M.cellSize(item.owner))};
    const node=M.nodes.get(item.id),shape=UXAnnotationMath.shape(M,node),depth=M.resolve(item.id,'labelDepth').value,built=UXGlyph.geometry(shape.metric,depth).geometry;
    if(!built)throw Error(item.id+'：启用文字缺少字形实体，不能静默漏掉');
    const verts=[],faces=[],seen=new Map(),positions=built.attributes.position,indices=built.index;
    const idAt=i=>{const v=[positions.getX(i),positions.getY(i),positions.getZ(i)],key=v.join(',');if(!seen.has(key)){seen.set(key,verts.length);verts.push(v);}return seen.get(key);};
    const length=indices?indices.count:positions.count;
    for(let i=0;i<length;i+=3)faces.push([0,1,2].map(k=>idAt(indices?indices.getX(i+k):i+k)));
    built.dispose();
    const mat=M.chain(item.id).multiply(UXCoordinates.basis()).multiply(new THREE.Matrix4().makeScale(shape.metric.canvasWidth*shape.factor,shape.metric.canvasHeight*shape.factor,1));
    return {...common,gray:M.resolve(item.id,'labelGray').value,matrix:mat.toArray(),geometry:geometry(mat,M.cellSize(item.owner)),vertices:verts,faces,
      contours:UXGlyph.outline(shape.metric).rings,shape_key:JSON.stringify([node.data.text,M.resolve(item.id,'labelFont').value,depth,shape.metric.canvasWidth,shape.metric.canvasHeight])};
  }
  class Controller {
    constructor(M,D,slicing,callbacks){this.model=M;this.data=D;this.slicing=slicing;this.callbacks=callbacks;this.job=null;this.busy=false;this.catalogue=[];this.online=false;this.timer=null;
      document.getElementById('export').onclick=()=>this.openExport();document.getElementById('export-start').onclick=()=>{const format=document.getElementById('export-format').value,obj_group=document.getElementById('export-obj-group').value;document.getElementById('export-dialog').close();this.prepare('export',format,{obj_group});};
      document.getElementById('export-close').onclick=()=>document.getElementById('export-dialog').close();
      document.getElementById('export-format').onchange=()=>this.exportOptions();document.getElementById('export-obj-group').onchange=()=>this.exportOptions();
      document.getElementById('production-cancel').onclick=()=>this.cancel();
    }
    async api(path,body){const r=await fetch('/api/production/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Snowglass-Token':this.slicing.token}:{},...(body?{body:JSON.stringify(body)}:{})});const v=await r.json();if(!r.ok)throw Error(v.error||'生产服务 HTTP '+r.status);return v;}
    async initialize(){try{const c=await this.api('capabilities');this.online=c.kind==='snowglass.production.v1'&&c.open!==false;this.schemesOnline=c.schemes===2;this.encodingsOnline=Array.isArray(c.encodings)&&['radial','binary','solid'].every(v=>c.encodings.includes(v));if(c.active){this.job=c.active;this.busy=true;this.poll();}else if(c.latest_export?.download_url)this.showDownload(c.latest_export);}catch(e){this.callbacks.message('导出/二级恢复接口尚未更新：'+e.message);}this.render();}
    render(){const busy=this.busy||!!this.slicing.active;const e=document.getElementById('export');e.disabled=!this.online||busy;e.title='一级3MF；二级PLY纯点或OBJ/STL/STEP几何；不自动重切';document.getElementById('production-panel').hidden=true;document.getElementById('export-start').disabled=busy;}
    showDownload(result){const a=document.getElementById('production-download');a.href=result.download_url;a.hidden=false;a.textContent='下载最近导出与清单';}
    openExport(){if(this.busy)return;const mode=this.model.resolve('global','secondaryEncoding').value,select=document.getElementById('export-format');
      const ply=select.querySelector('[value="ply"]');ply.disabled=mode==='solid';if(mode==='solid'&&!['obj','stl','step'].includes(select.value))select.value='obj';
      this.exportOptions();document.getElementById('export-dialog').showModal();}
    exportOptions(){const format=document.getElementById('export-format').value,group=document.getElementById('export-obj-group').value,mode=this.model.resolve('global','secondaryEncoding').value;
      document.getElementById('export-obj-group-label').hidden=format!=='obj';
      const note=mode==='solid'?'当前为实心 cell：OBJ/STL/STEP按灰度缩放权重实体；100%文字直接复用轮廓挤出并保留字洞，其他灰度沿用 cell 采样；纯点PLY已禁用。框和壳不进入此模式。':'PLY只写二级占用中心，无面、无实体；3MF保留一级体积灰度；OBJ/STL/STEP保留独立实体作检查。下游兼容均需验证。';
      document.getElementById('export-note').textContent=note+(format==='obj'?(group==='source'?' OBJ只按内容源合并对象声明，顶点、面、字洞和独立闭合壳全部保留，不做布尔融合。':' OBJ保留每实体一个对象；实体很多时 Rhino 可能长时间无响应。'):'');}
    async prepare(action,format,options={}){
      if(this.busy||this.slicing.active||this.slicing.starting){this.callbacks.message('已有切片／生产任务进行中；等它结束或先取消，再发起新任务。');return;}
      let job=null;this.job=null;this.cancelRequested=false;this.busy=true;this.lastOwners=null;this.lastSignatures=null;this.rejectedIds=null;
      this.label=action==='slice2'?'完整作品二级切片':format.toUpperCase()+' 导出';
      this.noteText=action==='slice2'?'逐源写入工程；取消在当前源完成后停止，已完成源保留。':'取消后不生成交付包；已上传的源缓存保留。';
      document.getElementById('production-download').hidden=true;this.slicing.render();
      try{
        const target=action==='slice2'&&this.slicing.schemes?await this.slicing.schemes.target(2):undefined;
        if(target===null){this.busy=false;this.slicing.render();return;}
        if(target?.mode==='new'&&!this.schemesOnline)throw Error('本机后端尚未更新到平行方案版本，请重启 serve_editor.py；未启动切片，未生成伪备选');
        const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(target?.model||this.model.snapshot());
        const scope=target?.scope||document.getElementById('slice-scope').value;
        const ids=target?target.scope_ids:(scope==='selected'?this.callbacks.selected():['work']),level=action==='export'&&format==='3mf'?1:2,mode=frozen.resolve('global','secondaryEncoding').value,items=catalog(frozen,ids,level);
        if(level===2&&mode!=='radial'&&!this.encodingsOnline)throw Error('本机后端尚未支持二级编码分叉，请重启 serve_editor.py；未启动任务，也未把新编码降级成径向');
        if(!items.length)throw Error('当前范围没有生产内容');
        if(action==='export'&&format==='ply'&&mode==='solid')throw Error('实心 cell 的数值在尺寸里，纯点 PLY 会丢失尺寸；请改选 OBJ/STL/STEP');
        const excluded=action==='slice2'&&mode==='solid'?catalog(frozen,ids,2,'radial').length-items.length:0;
        const owners=[...new Set(items.map(i=>i.owner))];this.lastOwners=owners;
        this.lastSignatures=this.slicing.l2Snapshot(ids,frozen);
        // 第一道确认在一切重活之前：与一级同为「先确认后干活」；导出额外保留预估后的终确认。
        const l2=action==='slice2'?this.slicing.l2State(owners):null;
        const objNote=action==='export'&&format==='obj'?(options.obj_group==='solid'?'OBJ：每实体一个对象，对象数量很大时 Rhino 可能很慢。\n':'OBJ：按内容源分组；只减少对象记录，不改变几何。\n'):'';
        const firstText=action==='slice2'
          ?(target?(target.mode==='new'?`另切片为「${target.name}」；当前工作稿保留。\n`:'覆盖当前工作稿的二级结果指向；旧缓存和备选保留。\n'):'')+(l2.recorded===0?'二级未切片：将首次展开写入工程。\n':l2.stale||l2.missing?`参数已变化：${l2.stale}/${l2.recorded} 个已记录源不一致，${l2.missing} 个文字源未记录；匹配缓存仍复用。\n`:'二级参数未变：内容相同的缓存自动复用。\n')+
            `${items.length} 个内容源（${mode==='solid'?'权重 cell 和启用文字':'权重cell、启用框壳和文字'}）；范围：${scope==='selected'?'所选对象':'作品范围'}。\n`+
            '灰度由本机 Python 服务按一级统计计算，与缓存一致的源直接复用；后台逐源落盘，关掉页面也不中断。\n'+
            '结果另存工程目录，旧完成版本不覆盖；可取消，已完成源保留。\n'+
            `二级编码：${ENCODING_NAMES[mode]}。`+(mode==='solid'?`权重与文字采样格按灰度生成同比缩放实体；文字保留轮廓和洞，明确排除 ${excluded} 个框/壳源，不生成 subcell。尺寸映射不是标准CAM灰度字段。`:mode==='binary'?'每个 subcell 一 bit，按高位在前编码灰度；点数不代表视觉明暗。框壳文字仍按格中心判内。':'只将已有灰度离散为0/1；框壳文字使用格中心判内的体素化近似，边界不能当作厂家加工仿真。')
          :objNote+`${items.length} 个内容源；先核验输入并预估${format==='ply'?'点数':'实体数'}与体量，预估后弹最终确认。\n`+
            (format==='ply'?'只读二级占用中心写纯点 PLY，不重切、不实体化、不融合；完整作品也流式写出，下游尚未验收。':mode==='solid'?'只读实心尺寸缓存，按当前a/b/c写出独立闭合实体；不重切，不把尺寸当成标准CAM灰度。':'只读相应层结果，不重切；不融合subcell。');
        if(!await this.callbacks.confirm(action==='slice2'?'执行完整作品二级切片':'执行 '+format.toUpperCase()+' 导出',firstText)){
          this.busy=false;this.slicing.render();this.render();return;}
        document.getElementById('progress-note').textContent=this.noteText;
        document.getElementById('slice-cancel').hidden=false;
        // 单请求冻结（对齐一级）：先在本地构建全部内容源描述——权重是配方（几百字节）、
        // 框壳是几何、文字是字形网格——随 prepare 一次提交；灰度求值与离散化都在后台任务里。
        const payloads=[];
        for(let i=0;i<items.length;i++){
          if(this.cancelRequested)throw Error('已取消输入准备');
          this.callbacks.progress?.(i,items.length,`${this.label} · 准备内容源 ${i+1}/${items.length} · ${items[i].id}`);
          payloads.push(await source(frozen,this.data,items[i],level===1?'radial':null));
        }
        const base={action,format,obj_group:action==='export'&&format==='obj'?(options.obj_group||'source'):null,scheme_target:target,topology_sha256:frozen.provenance.topology_sha256,source_ids:items.map(s=>s.id),document:target?.model||this.callbacks.snapshot(),warnings:action==='export'?{...UXChecks.run(frozen),layout:frozen.layoutWarnings}:null,project_dir:this.callbacks.projectDirectory(),scope};
        try{
          job=await this.api('prepare',{...base,sources:payloads});
          // 护栏：旧版服务会静默忽略 sources 字段（completed 仍为 0）。新后端 completed=有效源数，
          // 被拒源单独报告（不劫持批量）；两者之和≠提交数才说明服务版本过旧，退回逐源兑底。
          const rej=job.rejected||[];
          if(job.completed+rej.length!==payloads.length)throw Error('服务未接受单请求冻结（completed='+job.completed+'）');
          if(rej.length){this.rejectedIds=rej.map(r=>r.id);this.callbacks.message(`已跳过 ${rej.length} 个几何退化/非法的内容源（如 ${rej.slice(0,3).map(r=>r.id+'：'+r.error).join('；')}）；其余照常切片。`);}
        }catch(single){
          // 兜底：单请求被拒（如体积超限或个别源非法）才回退逐源上传；单个源失败重试三次，
          // 仍失败则跳过并记录，其余照常，缺的下次重切自动补齐。原因必须显式报告，不能静默。
          this.callbacks.message('单请求冻结被拒，已退回逐源上传；原因：'+single.message);
          job=await this.api('prepare',base);
          const skipped=[];
          for(let i=0;i<payloads.length;i++){
            if(this.cancelRequested)throw Error('已取消输入准备');
            this.callbacks.progress?.(i,payloads.length,`${this.label} · 提交参数 ${i+1}/${payloads.length} · ${items[i].id}`);
            let done=false,lastErr=null;
            for(let a=0;a<3&&!done;a++){
              if(a)await new Promise(r=>setTimeout(r,400*a));
              try{await this.api('jobs/'+job.id+'/source',payloads[i]);done=true;}
              catch(e){lastErr=e;}
            }
            if(!done)skipped.push(items[i].id+'：'+lastErr.message);
          }
          if(skipped.length)this.callbacks.message(`提交跳过 ${skipped.length} 个源（如 ${skipped[0].split('：')[0]}）；其余照常，稍后重新二级切片会补齐。`);
        }
        this.job=job.id;
        this.callbacks.progress?.(items.length,items.length,`${this.label} · 核对输入${action==='export'?'并预估体量':''}`);
        const p=await this.api('jobs/'+job.id+'/plan',{}),size=(p.bytes/1e9).toFixed(3);
        if(action==='export'){
          const ok=await this.callbacks.confirm('确认 '+format.toUpperCase()+' 导出',
            `${p.sources} 个内容源；${p.solids} ${format==='ply'?'个 XYZ 点（无面、无实体）':'个独立实体'}；体量 ${size} GB（${p.exact_bytes?'精确原文件':'量级估算'}）。\n`+
            '结果写入工程外 out/exports，旧完成版本不覆盖；可取消，已上传的源缓存保留。');
          if(!ok||this.cancelRequested){await this.api('jobs/'+job.id+'/cancel',{});this.busy=false;this.slicing.render();this.render();this.callbacks.hideProgress?.();document.getElementById('slice-cancel').hidden=true;return;}
        }
        await this.api('jobs/'+job.id+'/start',{});this.callbacks.progress?.(0,p.sources,this.label+' · 已确认，开始执行');this.poll();
      }catch(e){if(job)await this.api('jobs/'+job.id+'/cancel',{}).catch(()=>{});this.busy=false;this.lastOwners=null;document.getElementById('slice-cancel').hidden=true;this.callbacks.hideProgress?.();this.slicing.render();this.render();
        // 参数被拒这类启动失败必须模态弹窗：只写底栏用户看不见，会误以为任务凭空消失。
        await this.callbacks.confirm(this.label+'未启动',e.message).catch(()=>{});}
    }
    async poll(){if(!this.job)return;try{const s=await this.api('jobs/'+this.job+'/status');
      document.getElementById('progress-note').textContent=this.noteText;
      const count=s.action==='slice2'?`${s.completed}/${s.total} 源 · 复用 ${s.reused||0}`+(s.failed?` · 失败 ${s.failed}`:''):`${s.completed}/${s.total}`;
      this.callbacks.progress?.(s.completed,s.total,`${this.label} · ${s.stage} · ${count} · 已用 ${s.elapsed_seconds||0} 秒`);
      document.getElementById('slice-cancel').hidden=false;
      if(['complete','partial','failed','cancelled','interrupted'].includes(s.state)){
        this.busy=false;document.getElementById('slice-cancel').hidden=true;this.callbacks.hideProgress?.();this.slicing.render();this.render();
        if(s.action==='slice2'&&(s.state==='complete'||s.state==='partial')){
          const failed=new Set([...(s.result?.failures||[]).map(f=>f.id),...this.rejectedIds||[]]);
          if(s.scheme_target&&this.slicing.schemes){await this.slicing.schemes.completed(s);await this.slicing.restore2();}
          else if(this.lastOwners)this.slicing.recordL2(this.lastOwners.filter(id=>!failed.has(id)),this.lastSignatures);this.lastOwners=null;this.lastSignatures=null;this.callbacks.dirty?.();
          const fail=failed.size?`；${failed.size} 源失败或被跳过：`+((s.result?.failures||[]).slice(0,3).map(f=>f.id+'：'+f.error).join('；')||'几何退化/非法，详见上方消息'):'';
          const partial=s.state==='partial';
          this.callbacks.message(`二级${partial?'部分完成':'完成'}：${s.result?.sources??'?'} 源写入，其中复用 ${s.result?.reused??0}${fail}；进入二级预览。`);if(!s.scheme_target)await this.callbacks.secondaryReady().catch(e=>this.callbacks.message('二级已写入；预览未载入：'+e.message));}
        else if(s.state==='complete'){this.showDownload(s.result);this.callbacks.message('导出完成：'+(s.result.points?s.result.points+' 个 XYZ 点':s.result.solids+' 个独立实体')+'；文件和清单已保存。');}
        else{this.lastOwners=null;this.callbacks.message(s.error||(s.stage==='完成'?'':s.stage));}return;}
    }catch(e){this.callbacks.message('任务连接中断，正在重连；后台不因页面断线而停止。');}this.timer=setTimeout(()=>this.poll(),1000);}
    async cancel(){
      if(!this.busy)return;
      this.cancelRequested=true;
      try{if(this.job)await this.api('jobs/'+this.job+'/cancel',{});this.callbacks.message('正在取消；完成源缓存保留，未完成导出不交付。');}
      catch(e){this.callbacks.message('取消请求未确认：'+e.message);}
    }
  }
  window.UXProduction={catalog,source,geometry,Controller};
})();
