/* 本机一级/二级切片任务控制。参数快照与已有结果分开，改灰度／几何不触发权重计算。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),defaults=[16,16,32];
  // 灰度量化到 0–255 后分块转 base64；一次性展开超过参数数量上限会抛 RangeError。
  const b64=bytes=>{let text='';for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(text);};
  class Slicing {
    constructor(model,data,callbacks){
      this.model=model;this.data=data;this.callbacks=callbacks;this.online=false;this.token='';this.active=null;
      this.tasks=[];this.pollTimer=null;this.polling=false;this.errors=0;this.last=null;
      // 二级：不读权重，只把编辑器输出灰度展开成 subcell；ready2 是工程里已有 l2 的块。
      this.slice2=false;this.running2=false;this.cancel2=false;this.ready2=new Set();
      // 二级签名：上次二级切片完成时逐块记录；参数变化后比对得「已过期」。
      this.l2Signatures={};
      $('slice-1').onclick=()=>this.start();
      $('slice-2').onclick=()=>this.start2();
      $('export').onclick=()=>this.callbacks.message('导出器尚未接入：OBJ/STL 导出在下一轮实现；二级块云已在工程 blocks/ 里。');
      $('slice-cancel').onclick=()=>this.cancel();
      $('slice-scope').onchange=()=>this.render();
      model.listeners.push(()=>this.render());
    }
    blocks(scope='work'){
      const ids=scope==='selected'?this.callbacks.selected():['work'];
      return this.model.leaves(ids).filter(id=>this.model.nodes.get(id)?.type==='block'&&id!=='mtp'&&this.model.resolve(id,'include').value);
    }
    grid(id){return ['gridX','gridY','gridZ'].map(k=>this.model.resolve(id,k).value);}
    fresh(id){return this.data.fresh(id,this.model);}
    requestFor(id){return {id,grid:this.grid(id),source:this.model.resolve(id,'channel').value,
      convention:this.model.resolve(id,'sourceConvention').value,diagnostics:this.model.resolve(id,'extraDiagnostics').value};}
    summary(){const ids=this.blocks();return {total:ids.length,ready:ids.filter(id=>this.fresh(id)).length};}
    // ---- 切片签名：唯一真源。重切结果会不一样的参数才进签名；位姿与 a/b/c 不进 ----
    // 一级部分用张量内容哈希：一级重切后灰度逐位相同则二级不陪绑过期。
    l1Fingerprint(id){
      const group=this.data.groups.get(id);if(!group)return ['no-stats'];
      const channel=this.model.resolve(id,'channel').value,sha=i=>i?.data_sha256||null;
      return group.tensors.map(ref=>{const s=this.data.sources(ref,id,this.model);
        return [ref.file,ref.gguf,!!s?.matched,sha(s?.providers?.full),sha(s?.providers?.[channel]),sha(s?.providers?.signed)];});
    }
    // 框壳／文字在二级是按当时几何体素化的，厚度与灰度进签名；毫米三边不进（占用按位复用）。
    structureFingerprint(id){
      const r=k=>this.model.resolve(id,k).value;
      const labels=[];
      for(const n of this.model.nodes.values())if(n.type==='label'&&Array.isArray(n.data.members)&&n.data.members.includes(id))
        labels.push([n.id,this.model.resolve(n.id,'labelEnabled').value,this.model.resolve(n.id,'labelDepth').value,
          this.model.resolve(n.id,'labelGray').value,n.data.text,this.model.resolve(n.id,'labelFont').value]);
      return {frameT:r('frameT'),shellT:r('shellT'),frameGray:r('frameGray'),shellGray:r('shellGray'),labels};
    }
    l2Signature(id){
      const keys=['channel','sourceConvention','extraDiagnostics','windowMode','black','white','curve','filter','cutoff'];
      const params=Object.fromEntries(keys.map(k=>[k,this.model.resolve(id,k).value]));
      return JSON.stringify([this.model.provenance.topology_sha256,id,this.model.subcellCounts(id),params,this.structureFingerprint(id),this.l1Fingerprint(id)]);
    }
    l2State(ids){let recorded=0,stale=0;for(const id of ids){const sig=this.l2Signatures[id];
      if(typeof sig!=='string')continue;recorded++;if(sig!==this.l2Signature(id))stale++;}return {recorded,stale};}
    recordL2(ids){for(const id of ids)if(this.model.nodes.get(id)?.type==='block')this.l2Signatures[id]=this.l2Signature(id);}
    render(){
      const busy=!!this.active||this.running2||!!this.production?.busy;
      const button=$('slice-1'),scope=$('slice-scope').value,ids=this.blocks(scope);
      // 契约：切片按钮只要服务在线就不灭；任务互斥与「是否过期」都走提示与确认框，不靠禁用。
      button.disabled=!this.online;
      button.textContent=this.active?'切片中…':'一级切片';
      button.title=!this.online?'请用本机计算服务启动；静态预览不能执行 Python':this.active?'一级任务正在运行；可取消，视图仍可自由查看':this.running2?'二级任务正在运行':this.production?.busy?'生产任务进行中':'随时可执行一次保险重切；点击后确认，匹配的完成块自动复用';
      const b2=$('slice-2');
      const anyL1=[...this.data.groups.keys()].some(id=>this.model.nodes.get(id)?.type==='block'&&this.data.fresh(id,this.model));
      b2.disabled=!this.online||!this.slice2||!anyL1;
      b2.textContent=this.running2?'二级切片中…':'二级切片';
      b2.title=!this.online?'请用本机计算服务启动；静态预览不能执行 Python':!this.slice2?'本机服务未提供二级切片；请重启服务':!anyL1?'工程内还没有任何有效一级结果；先跑一级切片':this.running2?'二级切片进行中':this.active?'一级任务正在运行':this.production?.busy?'生产任务进行中':'随时可执行一次保险二级重切；点击后确认，内容相同的缓存自动复用';
      const exp=$('export');
      exp.disabled=!(this.ready2.size&&!this.running2);
      exp.title=this.running2?'二级切片进行中':this.ready2.size?'选择格式导出；导出不重切':'先跑二级切片，工程里还没有 subcell 块云';
      $('slice-scope').disabled=busy;
      const s=this.summary(),badge=$('slice-state'),l2=this.l2State(ids);
      // 0/0 不是"没有数据"，而是"当前范围里没有可切片的功能块"（例如选中为空）。
      // 全局状态看左侧模型卡的"雪花"行，不要用这个徽标去推断整个模型。
      const scopeName=scope==='selected'?'选中范围':'全模型';
      const l1Word=s.total===0?'':s.ready<s.total?' · 一级已过期':' · 一级最新';
      const l2Word=l2.recorded===0?' · 二级未切片':l2.stale?' · 二级已过期':' · 二级最新';
      badge.textContent=this.running2?'二级切片进行中':this.active?'计算任务进行中':(s.total===0?`${scopeName}没有可切片的功能块`:
        `${s.ready}/${s.total} 块统计匹配${l1Word}${l2Word}`+(this.ready2.size?` · l2 缓存 ${this.ready2.size} 块`:''));
      badge.title=badge.textContent;
      badge.classList.toggle('warning',s.total===0||s.ready<s.total);this.production?.render();
    }
    async api(path,body){
      const response=await fetch('/api/slice1/'+path,{cache:'no-store',method:body?'POST':'GET',
        headers:body?{'Content-Type':'application/json','X-Snowglass-Token':this.token}:{},
        ...(body?{body:JSON.stringify(body)}:{})});
      const content=await response.json();
      if(!response.ok)throw Error(content.error||'计算服务 HTTP '+response.status);
      return content;
    }
    async initialize(doc){
      try{
        const capabilities=await this.api('capabilities');
        if(capabilities.kind!=='snowglass.slice1-service.v1'||capabilities.recipe!=='on-demand-v1')throw Error('本机服务尚未更新到可选处理版本，请重启服务；不会启动旧预算管线');
        this.token=capabilities.token;this.online=true;
        this.slice2=capabilities.slice2?.kind==='snowglass.slice2-service.v1';
        if(this.slice2)await this.restore2();
        await this.restore(doc);
        if(capabilities.active){this.active=capabilities.active;this.poll();}
      }catch(e){this.callbacks.message('当前仅静态预览；一级切片服务不可用：'+e.message);}
      this.render();
    }
    async restore2(){
      // 工程里已有的 l2 产物按头文件盘点；失败不打断启动，只少一个徽标。
      try{const listing=await fetch('/api/slice2/list',{cache:'no-store'});if(listing.ok){const doc=await listing.json();this.ready2=new Set((doc.blocks||[]).map(b=>b.block));}}catch(e){/* 离线静态页跳过 */}
    }
    async restore(doc){
      const l2=doc?.slice?.l2Signatures;
      if(l2&&typeof l2==='object'&&!Array.isArray(l2))
        for(const [id,sig] of Object.entries(l2))if(this.model.nodes.get(id)?.type==='block'&&typeof sig==='string')this.l2Signatures[id]=sig;
      for(const id of doc?.slice?.tasks||[]){
        if(typeof id!=='string'||!/^slice-[0-9-]+$/.test(id))throw Error('工程切片编号无效');
        if(this.tasks.includes(id))continue;
        const manifest=await this.api('jobs/'+id+'/manifest');
        this.install(manifest,id);
      }
    }
    install(manifest,id){
      if(manifest.schema!=='snowglass.slice1.v1'||manifest.topology_sha256!==this.model.provenance.topology_sha256)
        throw Error('切片结果与当前拓扑不匹配');
      this.data.merge(manifest);
      if(!this.tasks.includes(id))this.tasks.push(id);
    }
    snapshot(){return {tasks:this.tasks.slice(),active:this.active,production:this.production?.job||null,l2Signatures:{...this.l2Signatures}};}
    async start(){
      if(!this.online)return;
      if(this.active||this.running2||this.production?.busy){this.callbacks.message('已有切片／生产任务进行中；等它结束或先取消，再发起新任务。');return;}
      try{
        const ids=this.blocks($('slice-scope').value),request={blocks:ids.map(id=>this.requestFor(id))};
        if(!ids.length){this.callbacks.message('当前范围没有可切片的功能块');return;}
        const pending=ids.some(id=>!this.fresh(id));
        const plan=await this.api('plan',request);
        if(!await this.callbacks.confirm('执行一级切片',
          (pending?'参数已变化：将重新计算；匹配的完成块自动复用。\n':'参数未变：将复用已有缓存；不会重复计算。\n')+
          `本次范围：${plan.block_count} 个块，${plan.tensor_count} 个张量。\n`+
          `按快照计算：谱来源 ${request.blocks.filter(b=>['feature','residual'].includes(b.source)).length} 块；行列来源 ${request.blocks.filter(b=>b.source==='rowcol').length} 块；额外诊断 ${request.blocks.filter(b=>b.diagnostics).length} 块。\n`+
          'full只做直接池化；谱来源才运行SVD。GGUF原值／HF约定按各块选项处理。大张量仍需分块读取。\n'+
          plan.note+'\n'+
          '新结果另存 out/slices；匹配的完成张量复用，旧缓存不覆盖。\n'+
          '网格记录的是分区各轴上限，实际合并数保存在 counts；包络、灰度和小块毫米尺寸不参加重算。'))return;
        const job=await this.api('start',request);this.active=job.id;this.last=job;this.errors=0;
        this.render();this.poll();
      }catch(e){this.callbacks.message('切片未启动：'+e.message);}
    }
    async poll(){
      if(!this.active||this.polling)return;
      this.polling=true;
      try{
        const status=await this.api('jobs/'+this.active+'/status');this.last=status;this.errors=0;
        this.callbacks.progress(status.completed+status.failed,status.total,
          `${status.stage} · ${status.completed}/${status.total} 张量 · 复用 ${status.reused||0} · 失败 ${status.failed||0}`);
        $('progress-note').textContent=(status.tensor?status.tensor+' · ':'')+'已用 '+(status.elapsed_seconds||0)+' 秒；10秒心跳，取消会保留已完成统计。';
        $('slice-cancel').hidden=false;
        if(['complete','partial','cancelled','failed','interrupted'].includes(status.state)){
          const id=this.active;this.active=null;$('slice-cancel').hidden=true;
          // 终态清理必须放 finally：拉 manifest 或 install 一旦抛错，
          // 以前会直接跳到 catch、跳过 hideProgress，而 active 已置空不再轮询，
          // 页面就永久停在进度条上（取消后最明显）。
          try{
            if(status.manifest_url){
              const manifest=await this.api('jobs/'+id+'/manifest');
              if(manifest.blocks.length){this.install(manifest,id);await this.callbacks.dataChanged(status.state==='complete');}
              if(status.state==='complete'){
                // 先落盘再报完成：页面的雪花是内存的，不写进工程刷新就没了。
                if(this.callbacks.persist){
                  try{await this.callbacks.persist(id);}
                  catch(e){this.callbacks.message('切片完成，但写入工程失败：'+e.message+'；结果仍在 out/slices。');}
                }
                this.callbacks.message(`一级切片完成：${manifest.blocks.length} 块，${status.total} 张量；复用 ${status.reused||0}。`);
                await this.callbacks.preview();
              }else this.callbacks.message(`任务${status.state==='cancelled'?'已取消':'部分完成'}：成功块已保留；再次执行会校验后复用。`);
            }else this.callbacks.message('任务未完成：'+(status.error||status.stage)+'；旧结果保留。');
          }catch(e){
            this.callbacks.message('任务已结束但结果未能载入：'+e.message+'；已完成张量已保留，下次切片会复用。');
          }finally{
            this.callbacks.hideProgress();this.render();
          }
          return;
        }
      }catch(e){
        this.errors++;this.callbacks.message('任务连接中断：'+e.message+'；计算不因页面断线而停止，正在重连。');
      }finally{this.polling=false;}
      if(this.active)this.pollTimer=setTimeout(()=>this.poll(),this.errors?3000:1000);
    }
    async cancel(){
      // 生产任务（完整二级／导出）复用同一个居中进度条与取消按钮，按当前任务转发。
      if(this.production?.busy){this.production.cancel();return;}
      if(this.running2){this.cancel2=true;$('slice-cancel').hidden=true;this.callbacks.message('正在取消二级切片；当前块完成后停止，已完成块保留。');return;}
      try{await this.api('jobs/'+this.active+'/cancel',{});$('slice-cancel').hidden=true;}
      catch(e){this.callbacks.message('取消失败：'+e.message);}
    }
    async post2(path,body){
      const response=await fetch('/api/slice2/'+path,{cache:'no-store',method:'POST',
        headers:{'Content-Type':'application/json','X-Snowglass-Token':this.token},body:JSON.stringify(body)});
      const content=await response.json();
      if(!response.ok)throw Error(content.error||'二级服务 HTTP '+response.status);
      return content;
    }
    async start2(){
      if(this.production)return this.production.prepare('slice2');
      // 兼容旧调用方；主编辑器经生产任务控制器执行完整作品。
      // 二级不读权重：输入是编辑器按当前输出映射算好的灰度（D7 同一求值规则），
      // 服务端只做展开与打包（D5c）。逐块 POST，块间可取消。
      if(!this.slice2){this.callbacks.message('本机服务未提供二级切片；请重启服务');return;}
      if(this.running2||this.active||this.production?.busy){this.callbacks.message('已有切片／生产任务进行中；等它结束或先取消，再发起新任务。');return;}
      const scope=$('slice-scope').value,ids=this.blocks(scope);
      if(!ids.length){this.callbacks.message('当前范围没有可切片的功能块');return;}
      const stale=ids.filter(id=>!this.fresh(id));
      if(stale.length){this.callbacks.message('先跑一级切片：'+stale.slice(0,3).join('、')+(stale.length>3?' 等 '+stale.length+' 块':'')+' 的统计未匹配，不用旧数据冒充当前设置。');return;}
      const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(this.model.snapshot());
      const subs=new Set(ids.map(id=>frozen.subcellCounts(id).join('×')));
      const l2=this.l2State(ids);
      if(!await this.callbacks.confirm('执行二级切片',
        (l2.recorded===0?'二级未切片：将首次展开写入工程。\n':l2.stale?`参数已变化：${l2.stale}/${l2.recorded} 个块与上次二级签名不一致，将重新计算。\n`:'二级参数未变：内容相同的缓存自动复用。\n')+
        `本次范围：${ids.length} 个块。\n`+
        `每 cell 的 subcell 数量 i×j×k：${[...subs].join('；')}；填充 round(g×i×j×k) 个位置，g=0 整格消失。\n`+
        'a/b/c 是 cell 三边 mm，只参与空间尺寸，不参与池化或占用计算。\n'+
        '灰度取当前输出映射：窗口／曲线／黑白端／显式筛除之后的最终值，与预览同一套规则。\n'+
        '结果写入工程 blocks/（l2 新文件），一级结果与已缓存的统计不动；不在导出时偷偷改雪花。\n'+
        '计算只展开不读权重，通常很快；可中途取消，已完成块保留。'))return;
      this.running2=true;this.cancel2=false;this.render();const failures=[];let done=0;
      this.callbacks.progress(0,ids.length,'二级切片 · 展开 subcell');$('slice-cancel').hidden=false;
      try{
        for(const id of ids){
          if(this.cancel2)break;
          this.callbacks.progress(done,ids.length,`二级切片 · ${id}（${done}/${ids.length}）`);
          $('progress-note').textContent='灰度来自当前输出映射；g=0 的格整格消失。可取消，已完成块保留。';
          try{
            const result=await this.data.evaluate(id,frozen);
            const ijk=frozen.subcellCounts(id);
            const body={block:id,ijk,cell_geometry:UXData.cellGeometry(id,frozen).description,topology_sha256:frozen.provenance.topology_sha256,
              pieces:result.pieces.map(p=>({tensor:p.key,name:p.name,grid:p.grid,region:p.region,data_sha256:p.data_sha256,channel:p.used,
                gray:b64(new Uint8Array(Array.from(p.gray,g=>Math.round(Math.max(0,Math.min(1,g))*255))))}))};
            const written=await this.post2('write',body);
            this.ready2.add(id);this.recordL2([id]);done++;
          }catch(e){failures.push(id+'：'+e.message);}
        }
      }finally{
        this.running2=false;$('slice-cancel').hidden=true;this.callbacks.hideProgress();this.render();
      }
      const cancelled=this.cancel2;
      if(failures.length===ids.length)this.callbacks.message('二级切片未写入任何块：'+failures[0]);
      else this.callbacks.message(`二级切片${cancelled?'已取消':'完成'}：${done}/${ids.length} 块写入工程 blocks/`
        +(failures.length?'；失败 '+failures.length+' 块：'+failures.slice(0,2).join('；'):'')+'。一级结果未动；导出器下一轮接入。');
    }
  }
  window.UXSlicing=Slicing;
})();
