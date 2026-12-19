/* 只载入独立复制的已完成统计。没有计算接口，不制造未计算纹理。 */
(() => {
  'use strict';
  const clip=CurveMath.clip,yieldUI=()=>globalThis.scheduler?.yield?globalThis.scheduler.yield():new Promise(resolve=>setTimeout(resolve,0));
  class CacheReader {
    constructor(){this.worker=new Worker(new URL('assets/stat_cache_worker.js',document.baseURI));this.seq=0;this.pending=new Map();
      this.worker.onmessage=({data})=>{const task=this.pending.get(data.id);if(!task)return;this.pending.delete(data.id);data.error?task.reject(Error(data.error)):task.resolve(data.value);};
      this.worker.onerror=()=>{for(const task of this.pending.values())task.reject(Error('统计读取线程失败'));this.pending.clear();};}
    read(url,key){return new Promise((resolve,reject)=>{const id=++this.seq;this.pending.set(id,{resolve,reject});this.worker.postMessage({id,url:new URL(url,document.baseURI).href,key});});}
    close(){this.worker.terminate();for(const task of this.pending.values())task.reject(Error('统计读取已关闭'));this.pending.clear();}
  }
  function region(index,total){
    const cols=Math.min(3,total),rows=Math.ceil(total/cols),width=.90/cols,height=.90/rows;
    return {min:[-.45+(index%cols)*width+.03*width,-.45+Math.floor(index/cols)*height+.03*height,-.44],
      size:[width*.94,height*.94,.88]};
  }
  function position(piece,i){const d=piece.grid,r=piece.region,x=Math.floor(i/(d[1]*d[2])),y=Math.floor(i/d[2])%d[1],z=i%d[2];
    return [x,y,z].map((v,a)=>r.min[a]+(v+.5)*r.size[a]/d[a]);}
  // cell 实体尺寸和中心排布是两件事；统计网格不参与尺寸设置。
  function cellGeometry(id,model){
    const T=THREE,world=model.world(id),frame=model.objectFrame(id),rotation=new T.Quaternion();frame.decompose(new T.Vector3(),rotation,new T.Vector3());rotation.normalize();
    const scale=['snowScaleX','snowScaleY','snowScaleZ'].map(key=>model.resolve(id,key).value),angles=['snowRotX','snowRotY','snowRotZ'].map(key=>model.resolve(id,key).value);
    const pose=new T.Matrix4().makeRotationFromEuler(new T.Euler(...angles,'XYZ')).multiply(new T.Matrix4().makeScale(...scale));
    const centers=world.clone().multiply(pose),size=model.cellSize(id);
    return {centers,rotation,size,description:{size_abc_mm:size.slice(),orientation_xyzw:rotation.toArray(),centers_matrix_mm:centers.toArray(),
      coordinateSystem:UXCoordinates.SYSTEM,localGeometryBasis:UXCoordinates.GEOMETRY,center_order:'x-major-y-middle-z-fast',size_basis:'cell-object-xyz-z-up'}};
  }
  // 框壳的毫米实体与灰度：场景与生产快照共用同一套几何，不依赖当前视图。
  function structures(M,id){
    const T=THREE,m=M.world(id),dims=[0,1,2].map(i=>new T.Vector3().setFromMatrixColumn(m,i).length()),[x,y,z]=dims;
    const t=Math.min(M.resolve(id,'frameT').value,Math.min(...dims)/2),sh=Math.min(M.resolve(id,'shellT').value,Math.min(...dims)/2);
    const basis=m.clone().multiply(new T.Matrix4().makeScale(...dims.map(v=>1/v))),out=[],seq={frame:0,shell:0};
    const box=(kind,c,d,g)=>out.push({id:id+':'+kind+':'+seq[kind]++,owner:id,kind:'box',structure:kind,gray:g,
      matrix:basis.clone().multiply(new T.Matrix4().makeTranslation(...c)).multiply(new T.Matrix4().makeScale(...d)).toArray(),shape_key:kind+':'+(kind==='frame'?t:sh)});
    const fg=M.resolve(id,'frameGray').value,sg=M.resolve(id,'shellGray').value;
    if(t>0){for(const yy of [-y/2+t/2,y/2-t/2])for(const zz of [-z/2+t/2,z/2-t/2])box('frame',[0,yy,zz],[x,t,t],fg);
      for(const xx of [-x/2+t/2,x/2-t/2])for(const zz of [-z/2+t/2,z/2-t/2])box('frame',[xx,0,zz],[t,Math.max(.00001,y-2*t),t],fg);
      for(const xx of [-x/2+t/2,x/2-t/2])for(const yy of [-y/2+t/2,y/2-t/2])box('frame',[xx,yy,0],[t,t,Math.max(.00001,z-2*t)],fg);}
    if(id!=='mtp'&&sh>0){for(const yy of [-y/2+sh/2,y/2-sh/2])box('shell',[0,yy,0],[x,sh,z],sg);
      for(const zz of [-z/2+sh/2,z/2-sh/2])box('shell',[0,0,zz],[x,Math.max(.00001,y-2*sh),sh],sg);
      for(const xx of [-x/2+sh/2,x/2-sh/2])box('shell',[xx,0,0],[sh,Math.max(.00001,y-2*sh),Math.max(.00001,z-2*sh)],sg);}
    return out;
  }
  function subcellPosition(piece,cellIndex,subcellIndex,ijk,geometry){
    if(!Array.isArray(ijk)||ijk.length!==3||ijk.some(v=>!Number.isInteger(v)||v<1)||!Number.isInteger(subcellIndex)||subcellIndex<0||subcellIndex>=ijk[0]*ijk[1]*ijk[2])throw Error('subcell 索引或 i/j/k 无效');
    const local=[Math.floor(subcellIndex/(ijk[1]*ijk[2])),Math.floor(subcellIndex/ijk[2])%ijk[1],subcellIndex%ijk[2]];
    const offset=new THREE.Vector3(...local.map((v,axis)=>((v+.5)/ijk[axis]-.5)*geometry.size[axis])).applyQuaternion(geometry.rotation);
    return new THREE.Vector3(...position(piece,cellIndex)).applyMatrix4(geometry.centers).add(offset).toArray();
  }
  class Data {
    constructor(manifest){this.manifest=manifest;this.groups=new Map(manifest.blocks.map(b=>[b.id,b]));this.tensors=new Map();this.providers=new Map();this.cache=new Map();this.combined=new Map();this.luts=new Map();this.evaluated=new Map();this.pendingFiles=new Map();this.reader=null;manifest.tensors.forEach(t=>this.register({...t,source_run:t.source_run||manifest.source_run}));for(const [key,variants] of manifest.providerSnapshot||[])this.providers.set(key,new Map(variants));}
    snapshot(){return JSON.parse(JSON.stringify({...this.manifest,blocks:[...this.groups.values()],tensors:[...this.tensors.values()],providerSnapshot:[...this.providers].map(([key,variants])=>[key,[...variants]])}));}
    restore(manifest){this.reader?.close();Object.assign(this,new Data(JSON.parse(JSON.stringify(manifest))));}
    compatibility(index){return JSON.stringify([index.grid||[16,16,32],index.sourceConvention||'hf']);}
    desired(id,model){return JSON.stringify([['gridX','gridY','gridZ'].map(k=>model.resolve(id,k).value),model.resolve(id,'sourceConvention').value]);}
    register(index){
      const key=index.key,compat=this.compatibility(index);if(!this.providers.has(key))this.providers.set(key,new Map());
      const variants=this.providers.get(key);if(!variants.has(compat))variants.set(compat,{});let providers=variants.get(compat);
      if(providers.full?.packed_sha256&&index.packed_sha256&&providers.full.packed_sha256!==index.packed_sha256){providers={};variants.set(compat,providers);}
      for(const c of ['full','feature','residual','rowcol'])if(!index.channel_status||['ready','not_applicable'].includes(index.channel_status[c]))providers[c]=index;
      if(index.extraDiagnostics!==false)providers.signed=index;
      this.tensors.set(key,index);this.combined.clear();
    }
    sources(ref,id,model){
      const key=ref.file+':'+ref.gguf,variants=this.providers.get(key);if(!variants)return null;
      const desired=id&&model?this.desired(id,model):this.compatibility(this.tensors.get(key));
      return {providers:variants.get(desired)||variants.get(this.compatibility(this.tensors.get(key))),matched:variants.has(desired)};
    }
    fresh(id,model){
      const group=this.groups.get(id);if(!group)return false;const channel=model.resolve(id,'channel').value;
      return group.tensors.every(ref=>{const s=this.sources(ref,id,model);const same=index=>!!index&&(!s.providers.full?.packed_sha256||!index.packed_sha256||index.packed_sha256===s.providers.full.packed_sha256);return s?.matched&&same(s.providers[channel])&&(!model.resolve(id,'extraDiagnostics').value||same(s.providers.signed));});
    }
    merge(manifest){
      if(!Array.isArray(manifest.blocks)||!Array.isArray(manifest.tensors))throw Error('切片清单无效');
      const completeKeys=new Set(manifest.blocks.flatMap(b=>b.tensors.map(t=>t.file+':'+t.gguf)));
      for(const t of manifest.tensors.filter(t=>completeKeys.has(t.key)))this.register({...t,source_run:manifest.source_run});
      for(const b of manifest.blocks){this.groups.set(b.id,b);this.evaluated.delete(b.id);}
      this.manifest={...this.manifest,blocks:[...this.groups.values()],tensors:[...this.tensors.values()],
        source_runs:[...new Set([...(this.manifest.source_runs||[this.manifest.source_run]),manifest.source_run])]};
    }
    async file(index,key){
      const url=index.url||('data/tensors/'+index.data_file);
      if(!this.cache.has(url)){
        if(!this.pendingFiles.has(url))this.pendingFiles.set(url,(async()=>{
          let t;
          if(typeof Worker!=='undefined'){if(!this.reader)this.reader=new CacheReader();t=await this.reader.read(url,key);}
          else{const response=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(30000)});if(!response.ok)throw Error('统计载入失败 '+response.status);t=await response.json();}
          if(t.key!==key||!t.parts?.length)throw Error('张量缓存身份无效');
          if(this.cache.size>=128)this.cache.delete(this.cache.keys().next().value);this.cache.set(url,t);return t;
        })());
        try{await this.pendingFiles.get(url);}finally{this.pendingFiles.delete(url);}
      }
      const t=this.cache.get(url);if(t.packed_sha256)index.packed_sha256=t.packed_sha256;return t;
    }
    prune(ids){const keep=new Set(ids);for(const id of this.evaluated.keys())if(!keep.has(id))this.evaluated.delete(id);this.combined.clear();this.cache.clear();}

    async tensor(ref,model=null,id=null){
      const key=ref.file+':'+ref.gguf,s=this.sources(ref,id,model);if(!s)throw Error('缺少已完成张量 '+key);
      const channel=id&&model?model.resolve(id,'channel').value:'full',providers=s.providers;
      if(!providers[channel])throw Error(key+'：所选统计尚未生成，请点击一级切片；不会用full冒充。');
      const diagnostic=id&&model&&model.resolve(id,'extraDiagnostics').value?providers.signed:null;
      const signature=JSON.stringify([key,channel,providers.full.data_sha256,providers[channel].data_sha256,diagnostic?.data_sha256,s.matched]);
      if(this.combined.has(signature))return this.combined.get(signature);
      if(this.combined.size>=128)this.combined.delete(this.combined.keys().next().value);
      const full=await this.file(providers.full,key),chosen=await this.file(providers[channel],key),diag=diagnostic?await this.file(diagnostic,key):null;
      if(full.packed_sha256!==chosen.packed_sha256){delete providers[channel];throw Error('通道来自不同原张量，拒绝混用，请重新切片。');}
      if(diag&&diag.packed_sha256!==full.packed_sha256){delete providers.signed;throw Error('诊断来自不同原张量，请重新切片。');}
      const parts=full.parts.map(p=>{const c=chosen.parts.find(v=>v.name===p.name);if(!c||JSON.stringify(c.grid)!==JSON.stringify(p.grid)||p.counts.some((v,i)=>v!==c.counts[i]))throw Error('通道网格或合并计数不匹配');return {...p,[channel]:c[channel]};});
      const t={...full,parts,windows:{...full.windows,[channel]:chosen.windows[channel]},statistics:diag?.statistics||full.statistics,
        spectral:['feature','residual'].includes(channel)?chosen.spectral:full.spectral,actualConvention:providers.full.sourceConvention||'hf',
        matched:s.matched,channel_hashes:{full:providers.full.data_sha256,[channel]:providers[channel].data_sha256},
                channel_runs:{full:providers.full.source_run,[channel]:providers[channel].source_run}};
      this.combined.set(signature,t);return t;
    }
    // 二级／导出用的权重配方：只说明用哪份统计文件、哪个通道、哪组灰度映射参数；
    // 按与 evaluate() 相同的来源解析，灰度本身由服务端 scripts/gray_eval.py 计算。
    recipe(id,model){
      const group=this.groups.get(id);if(!group)throw Error(id+'：没有一级统计');
      const keys=['channel','windowMode','black','white','curve','filter','cutoff'];
      const params=Object.fromEntries(keys.map(k=>[k,model.resolve(id,k).value]));
      if(params.white<=params.black)throw Error('白端必须高于黑端');
      // 两种定位形态都原样上交：工程清单条目带 data_file，切片任务发布条目只有 /api/slice1/files/ 地址。
      const channel=params.channel;
      // 任务发布条目的 data_file 是产物内相对名（如 result.json），此时 url 才是权威定位。
      const loc=i=>i.url&&i.url.startsWith('/api/slice1/files/')?{url:i.url,data_sha256:i.data_sha256}
        :{...(i.data_file?{data_file:i.data_file}:{}),...(i.url?{url:i.url}:{}),data_sha256:i.data_sha256};
      return {params,tensors:group.tensors.map(ref=>{
        const key=ref.file+':'+ref.gguf,s=this.sources(ref,id,model);
        if(!s?.matched||!s.providers.full||!s.providers[channel])throw Error(key+'：所选统计尚未生成，请先一级切片');
        return {key,full:loc(s.providers.full),chosen:loc(s.providers[channel])};
      })};
    }
    async evaluate(id,model,options={}){
      const group=this.groups.get(id);if(!group)return {id,status:id==='mtp'?'权重未收录':'该层尚未计算',pieces:[],count:0,positive:0};
      const tensors=await Promise.all(group.tensors.map(t=>this.tensor(t,model,id)));
      const keys=['channel','sourceConvention','extraDiagnostics','gridX','gridY','gridZ','windowMode','black','white','curve','filter','cutoff'];
      const p=Object.fromEntries(keys.map(k=>[k,model.resolve(id,k).value])),signature=JSON.stringify(p);
      if(p.white<=p.black)throw Error('白端必须高于黑端，保留上一个有效设置');
      if(this.evaluated.get(id)?.signature===signature)return this.evaluated.get(id);
      const curveKey=JSON.stringify(p.curve);if(!this.luts.has(curveKey)){this.luts.set(curveKey,CurveMath.table(p.curve));if(this.luts.size>32)this.luts.delete(this.luts.keys().next().value);}const lut=this.luts.get(curveKey);
      let pieces=[],count=0,positive=0,masked=0,sourceZeros=0,caveats=[];
      for(const t of tensors){if(!t.matched)caveats.push(t.name+'：当前展示既有旧约定／网格统计，尚未应用选定计算设置。');}
      for(const t of tensors)for(const part of t.parts){
        let used=p.channel;if(!part[used]){used='full';caveats.push(t.name+'：所选统计不适用，使用完整幅度');}
        if(used==='feature'&&t.spectral.method==='direct')caveats.push(t.name+'：谱不适用，特征为直接幅度');
        if(used==='feature'&&t.spectral.rank_capped)caveats.push(t.name+'：谱方向达到原批次上限，仍为截断结果');
        const w=t.windows[used],raw=part[used],gray=new Float64Array(raw.length),mask=new Uint8Array(raw.length),reference=t.reference_white;
        for(let i=0;i<raw.length;i++){
          if(i%8192===0){if(options.isCurrent&&!options.isCurrent())throw new DOMException('显示任务已替换','AbortError');await yieldUI();}
          const u=p.windowMode==='range'&&w.high>w.low?(raw[i]-w.low)/(w.high-w.low):(reference>0?raw[i]/reference:0);
          const x=clip((u-p.black)/(p.white-p.black)),keep=!p.filter||x>p.cutoff;
          gray[i]=keep?CurveMath.lookup(lut,x):0;mask[i]=keep?1:0;
          count++;if(gray[i]>0)positive++;if(!keep)masked++;if(raw[i]===0)sourceZeros++;
        }
        if(w.constant)caveats.push(t.name+'：源统计恒定，不增加随机纹理');
        pieces.push({name:part.name,tensor:t.name,key:t.key,used,grid:part.grid,raw,gray,mask,counts:part.counts,window:w,reference,
          data_sha256:t.channel_hashes[used],source_convention:t.actualConvention,source_run:t.channel_runs[used],spectral:t.spectral});
      }
      pieces.forEach((p,i)=>p.region=region(i,pieces.length));
      const result={id,signature,settings:p,status:tensors.every(t=>t.matched)?'真实统计已载入':'既有旧约定／网格结果（待切片）',pieces,count,positive,masked,sourceZeros,caveats:[...new Set(caveats)],lut_size:lut.length};
      this.evaluated.set(id,result);return result;
    }
    async mapping(ids,model){
      const results=[];
      for(const id of model.leaves(ids).filter(id=>model.nodes.get(id).type==='block')){
        const group=this.groups.get(id);if(group&&group.tensors.some(ref=>!this.sources(ref,id,model)?.matched))throw Error(id+'：选定约定／网格尚未生成，不保存旧数据冒充当前设置。');
        const r=await this.evaluate(id,model);
        results.push({id,status:r.status,include_in_work:model.active(id),matrix_mm:model.world(id).toArray(),
          cell_geometry:cellGeometry(id,model).description,subcell_counts_ijk:model.subcellCounts(id),
          statistics_source:this.groups.get(id)?.slice_signature||this.manifest.source_run,settings:r.settings||null,
          pieces:r.pieces.map(p=>({tensor:p.key,name:p.name,channel:p.used,grid:p.grid,region:p.region,gray:Array.from(p.gray),mask:Array.from(p.mask),
            counts:p.counts,window:p.window,reference_white:p.reference,data_sha256:p.data_sha256,source_convention:p.source_convention,source_run:p.source_run}))});
      }
      return {kind:'snowglass.ux-gray-mapping.v1',coordinateSystem:UXCoordinates.SYSTEM,localGeometryBasis:UXCoordinates.GEOMETRY,created_at:new Date().toISOString(),source_run:this.manifest.source_run,
        topology_sha256:model.provenance.topology_sha256,manifest_sha256:model.provenance.manifest_sha256,
        source_runs:this.manifest.source_runs||[this.manifest.source_run],
        approximation:{lut_size:4097,lookup:'linear',note:'贝塞尔数值映射使用查找表近似；预览与此文件共用同一求值规则'},
        annotationPolicy:UXCoordinates.LABEL_POLICY,annotations:model.annotations(ids).filter(a=>a.enabled),
        label_pipeline:'只输出启用的新版独立标注，显示与输出共用状态。停用对象留在工程／标注定义中，不进入切片内容。字形轮廓与厂家读取契约未接入。',
        disclaimer:'这是统计与灰度映射记录，不是已核实的厂家加工文件；未计算块没有补模拟数据。',results};
    }
  }
  window.UXData={Data,position,region,cellGeometry,subcellPosition,structures};
})();
