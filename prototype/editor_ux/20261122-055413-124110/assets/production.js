/* 完整作品生产描述：布局/框壳/字形真源在前端；切片与导出共享同一冻结描述。 */
(() => {
  'use strict';
  const b64=bytes=>{let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(s);};
  function geometry(matrix,size){const q=new THREE.Quaternion();matrix.decompose(new THREE.Vector3(),q,new THREE.Vector3());q.normalize();return {size_abc_mm:size,orientation_xyzw:q.toArray(),centers_matrix_mm:matrix.toArray(),coordinateSystem:UXCoordinates.SYSTEM,center_order:'x-major-y-middle-z-fast'};}
  function catalog(M,ids,level=2){
    const scope=new Set(ids.flatMap(id=>[id,...M.descendants(id)])),all=scope.has('work')||scope.has('project')||scope.has('global'),out=[];
    for(const n of M.nodes.values())if(n.type==='block'&&(all||scope.has(n.id))&&M.resolve(n.id,'include').value){
      if(n.id!=='mtp')out.push({id:n.id,owner:n.id,kind:'weight'});
      out.push(...UXData.structures(M,n.id).filter(s=>level===1||s.gray>0));
    }
    for(const n of M.nodes.values())if(n.type==='label'&&M.resolve(n.id,'labelEnabled').value&&M.resolve(n.id,'labelDepth').value>0&&(level===1||M.resolve(n.id,'labelGray').value>0)&&(all||scope.has(n.id)||n.data.members.some(id=>scope.has(id))))out.push({id:n.id,owner:n.id,kind:'glyph'});
    return out;
  }
  const fingerprints=new WeakMap();
  const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
  function fingerprint(result){
    if(!fingerprints.has(result))fingerprints.set(result,(async()=>{
      const all=new Uint8Array(result.count),parts=[];let offset=0;
      for(const p of result.pieces){const values=Uint8Array.from(p.gray,(v,i)=>p.mask[i]?Math.round(v*255):0);
        all.set(values,offset);offset+=values.length;parts.push(await sha(values));}
      return {combined:await sha(all),parts};
    })());
    return fingerprints.get(result);
  }
  function gray64(values){const out=new Uint8Array(values.length*8),view=new DataView(out.buffer);values.forEach((v,i)=>view.setFloat64(i*8,v,true));return b64(out);}
  async function source(M,D,item,compact=false,options={}){
    const common={id:item.id,owner:item.owner,kind:item.kind,topology_sha256:M.provenance.topology_sha256,ijk:M.subcellCounts(item.owner),geometry:UXData.cellGeometry(item.owner,M).description};
    if(item.kind==='weight'){
      if(!D.fresh(item.id,M))throw Error(item.id+'：一级统计未匹配，请先一级切片；不会自动计算。');
      const result=await D.evaluate(item.id,M,options);
      const identity=compact?await fingerprint(result):null;
      return {...common,...(identity?{gray_sha256:identity.combined}:{}),parts:result.pieces.map((p,i)=>({name:p.name,tensor:p.key,grid:p.grid,region:p.region,data_sha256:p.data_sha256,channel:p.used,
        ...(identity?{gray_sha256:identity.parts[i]}:{gray64:gray64(p.gray),mask:b64(p.mask)})}))};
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
      document.getElementById('export').onclick=()=>this.openExport();document.getElementById('export-start').onclick=()=>{const format=document.getElementById('export-format').value;document.getElementById('export-dialog').close();this.prepare('export',format);};
      document.getElementById('export-close').onclick=()=>document.getElementById('export-dialog').close();
      document.getElementById('production-cancel').onclick=()=>this.cancel();
    }
    async api(path,body){const r=await fetch('/api/production/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Snowglass-Token':this.slicing.token}:{},...(body?{body:JSON.stringify(body)}:{})});const v=await r.json();if(!r.ok)throw Error(v.error||'生产服务 HTTP '+r.status);return v;}
    async initialize(){try{const c=await this.api('capabilities');this.online=c.kind==='snowglass.production.v1'&&c.open!==false;if(c.active){this.job=c.active;this.busy=true;this.poll();}else if(c.latest_export?.download_url)this.showDownload(c.latest_export);}catch(e){this.callbacks.message('导出/二级恢复接口尚未更新：'+e.message);}this.render();}
    render(){const busy=this.busy||!!this.slicing.active||this.slicing.running2;const e=document.getElementById('export');e.disabled=!this.online||busy;e.title='选择格式：一级灰度3MF，二级占用OBJ/STL/STEP；不自动重切';document.getElementById('production-panel').hidden=true;document.getElementById('export-start').disabled=busy;}
    showDownload(result){const a=document.getElementById('production-download');a.href=result.download_url;a.hidden=false;a.textContent='下载最近导出与清单';}
    openExport(){if(this.busy)return;document.getElementById('export-note').textContent='3MF保留一级体积灰度；OBJ/STL/STEP要求匹配二级缓存，每个1为独立封闭实体。不融合、不抽点；下游CAM一实体一爆点需验证。';document.getElementById('export-dialog').showModal();}
    async prepare(action,format){
      if(this.busy||this.slicing.active||this.slicing.running2){this.callbacks.message('已有切片／生产任务进行中；等它结束或先取消，再发起新任务。');return;}
      let job=null;this.job=null;this.cancelRequested=false;this.busy=true;this.lastOwners=null;
      this.label=action==='slice2'?'完整作品二级切片':format.toUpperCase()+' 导出';
      this.noteText=action==='slice2'?'逐源写入工程；取消在当前源完成后停止，已完成源保留。':'取消后不生成交付包；已上传的源缓存保留。';
      document.getElementById('production-download').hidden=true;this.slicing.render();
      try{
        const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(this.model.snapshot());
        const scope=document.getElementById('slice-scope').value,ids=scope==='selected'?this.callbacks.selected():['work'],items=catalog(frozen,ids,action==='export'&&format==='3mf'?1:2);
        if(!items.length)throw Error('当前范围没有生产内容');
        const owners=[...new Set(items.map(i=>i.owner))];this.lastOwners=owners;
        // 第一道确认在一切重活之前：与一级同为「先确认后干活」；导出额外保留预估后的终确认。
        const l2=action==='slice2'?this.slicing.l2State(owners):null;
        const firstText=action==='slice2'
          ?(l2.recorded===0?'二级未切片：将首次展开写入工程。\n':l2.stale?`参数已变化：${l2.stale}/${l2.recorded} 个源与上次二级签名不一致，将重新计算。\n`:'二级参数未变：内容相同的缓存自动复用。\n')+
            `${items.length} 个内容源（权重cell、启用框壳和文字）；范围：${scope==='selected'?'所选对象':'作品范围'}。\n`+
            '结果另存工程目录，旧完成版本不覆盖；可取消，已完成源保留。\n'+
            '只将已有灰度离散为0/1；框壳文字使用格中心判内的体素化近似，边界不能当作厂家加工仿真。'
          :`${items.length} 个内容源；先核验输入并预估实体数与体量，预估后弹最终确认。\n`+
            '只读相应层结果，不重切；不融合subcell。';
        if(!await this.callbacks.confirm(action==='slice2'?'执行完整作品二级切片':'执行 '+format.toUpperCase()+' 导出',firstText)){
          this.busy=false;this.slicing.render();this.render();return;}
        document.getElementById('progress-note').textContent=this.noteText;
        this.callbacks.progress?.(0,items.length,`${this.label} · 冻结输入；不读取权重、不启动切片`);
        document.getElementById('slice-cancel').hidden=false;
        job=await this.api('prepare',{action,format,topology_sha256:frozen.provenance.topology_sha256,source_ids:items.map(s=>s.id),document:this.callbacks.snapshot(),warnings:action==='export'?{...UXChecks.run(frozen),layout:frozen.layoutWarnings}:null,project_dir:this.callbacks.projectDirectory(),scope});this.job=job.id;
        for(let i=0;i<items.length;i++){
          if(this.cancelRequested)throw Error('已取消输入准备');
          this.callbacks.progress?.(i,items.length,`${this.label} · 准备已有数据 ${i+1}/${items.length} · ${items[i].id}`);
          const payload=await source(frozen,this.data,items[i],action==='export'&&format!=='3mf',{isCurrent:()=>!this.cancelRequested});
          if(this.cancelRequested)throw Error('已取消输入准备');
          await this.api('jobs/'+job.id+'/source',payload);
        }
        const p=await this.api('jobs/'+job.id+'/plan',{}),size=(p.bytes/1e9).toFixed(3);
        if(action==='export'){
          const ok=await this.callbacks.confirm('确认 '+format.toUpperCase()+' 导出',
            `${p.sources} 个内容源；${p.solids} 个独立实体；体量 ${size} GB（${p.exact_bytes?'精确原文件':'量级估算'}）。\n`+
            '结果另存工程目录，旧完成版本不覆盖；可取消，已上传的源缓存保留。');
          if(!ok||this.cancelRequested){await this.api('jobs/'+job.id+'/cancel',{});this.busy=false;this.slicing.render();this.render();this.callbacks.hideProgress?.();document.getElementById('slice-cancel').hidden=true;return;}
        }
        await this.api('jobs/'+job.id+'/start',{});this.callbacks.progress?.(0,p.sources,this.label+' · 已确认，开始执行');this.poll();
      }catch(e){if(job)await this.api('jobs/'+job.id+'/cancel',{}).catch(()=>{});this.busy=false;this.lastOwners=null;document.getElementById('slice-cancel').hidden=true;this.callbacks.hideProgress?.();this.slicing.render();this.render();this.callbacks.message('未启动：'+e.message);}
    }
    async poll(){if(!this.job)return;try{const s=await this.api('jobs/'+this.job+'/status');
      document.getElementById('progress-note').textContent=this.noteText;
      this.callbacks.progress?.(s.completed,s.total,`${this.label} · ${s.stage} · ${s.completed}/${s.total} · 已用 ${s.elapsed_seconds||0} 秒`);
      document.getElementById('slice-cancel').hidden=false;
      if(['complete','failed','cancelled','interrupted'].includes(s.state)){
        this.busy=false;document.getElementById('slice-cancel').hidden=true;this.callbacks.hideProgress?.();this.slicing.render();this.render();if(s.state==='complete'){
          if(s.action==='slice2'){
            if(this.lastOwners)this.slicing.recordL2(this.lastOwners);this.lastOwners=null;this.callbacks.dirty?.();
            this.callbacks.message('二级完成：匹配缓存已存进工程，进入二级预览。');await this.callbacks.secondaryReady().catch(e=>this.callbacks.message('二级已写入；预览未载入：'+e.message));}
          else{this.showDownload(s.result);this.callbacks.message('导出完成：'+s.result.solids+' 个独立实体；文件和清单已保存。');}
        }else{this.lastOwners=null;this.callbacks.message(s.error||s.stage);}return;}
    }catch(e){this.callbacks.message('任务连接中断，正在重连；后台不因页面断线而停止。');}this.timer=setTimeout(()=>this.poll(),1000);}
    async cancel(){
      if(!this.busy)return;
      this.cancelRequested=true;
      try{if(this.job)await this.api('jobs/'+this.job+'/cancel',{});this.callbacks.message('正在取消；完成源缓存保留，未完成导出不交付。');}
      catch(e){this.callbacks.message('取消请求未确认：'+e.message);}
    }
  }
  window.UXProduction={catalog,source,Controller};
})();
