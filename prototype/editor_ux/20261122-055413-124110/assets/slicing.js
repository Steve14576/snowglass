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
    render(){
      const button=$('slice-1'),scope=$('slice-scope').value,ids=this.blocks(scope),pending=ids.some(id=>!this.fresh(id));
      const preview=this.callbacks.view()==='preview';
      button.disabled=!this.online||!!this.active||this.running2||!!this.production?.busy||!ids.length||(preview&&!pending);
      button.textContent=this.active?'切片中…':'一级切片';
      button.title=!this.online?'请用本机计算服务启动；静态预览不能执行 Python':this.active?'任务正在运行':
        pending?'统计来源、约定或网格尚未生成；点击切片按需计算':'当前范围所需统计匹配，无需重新切片';
      const b2=$('slice-2'),ready=ids.length&&ids.every(id=>this.fresh(id));
      b2.disabled=this.production?(!this.production.online||this.production.busy||!!this.active||this.running2):(!this.slice2||this.running2||!!this.active||!ready);
      b2.textContent=this.running2?'二级切片中…':'二级切片';
      b2.title=!this.slice2?'本机服务未提供二级切片；请重启服务':this.running2?'二级切片进行中':this.active?'一级任务正在运行':
        !ids.length?'当前范围没有可切片的功能块':!ready?'范围内有块的一级统计未匹配；先跑一级切片':
        '把当前输出灰度（窗口／曲线／筛除后）展开成 subcell 块云写入工程 blocks/；一级结果不动';
      const exp=$('export');
      exp.disabled=!(this.ready2.size&&!this.running2);
      exp.title=this.running2?'二级切片进行中':this.ready2.size?'导出器尚未接入；OBJ/STL 导出在下一轮实现':'先跑二级切片，工程里还没有 subcell 块云';
      $('slice-scope').disabled=!!this.active||this.running2||!!this.production?.busy;
      $('view-prepare').disabled=!!this.active;$('view-preview').disabled=!!this.active;$('view-secondary').disabled=!!this.active;
      const s=this.summary(),badge=$('slice-state');
      // 0/0 不是"没有数据"，而是"当前范围里没有可切片的功能块"（例如选中为空）。
      // 全局状态看左侧模型卡的"雪花"行，不要用这个徽标去推断整个模型。
      const scopeName=scope==='selected'?'选中范围':'全模型';
      badge.textContent=this.running2?'二级切片进行中':this.active?'计算任务进行中':(s.total===0?`${scopeName}没有可切片的功能块`:`${s.ready}/${s.total} 块统计匹配`+(s.ready<s.total?' · 待切片':'')+(this.ready2.size?` · l2 ${this.ready2.size} 块`:''));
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
    snapshot(){return {tasks:this.tasks.slice(),active:this.active,production:this.production?.job||null};}
    async start(){
      if(!this.online||this.active||this.running2||this.production?.busy)return;
      try{
        const ids=this.blocks($('slice-scope').value),request={blocks:ids.map(id=>this.requestFor(id))};
        const plan=await this.api('plan',request);
        if(!await this.callbacks.confirm('执行一级切片',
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
        $('progress-note').textContent=(status.tensor||'')+' · 已用 '+(status.elapsed_seconds||0)+' 秒；10秒心跳，取消会保留已完成统计。';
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
      if(!this.slice2||this.running2||this.active)return;
      const scope=$('slice-scope').value,ids=this.blocks(scope);
      if(!ids.length){this.callbacks.message('当前范围没有可切片的功能块');return;}
      const stale=ids.filter(id=>!this.fresh(id));
      if(stale.length){this.callbacks.message('先跑一级切片：'+stale.slice(0,3).join('、')+(stale.length>3?' 等 '+stale.length+' 块':'')+' 的统计未匹配，不用旧数据冒充当前设置。');return;}
      const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(this.model.snapshot());
      const subs=new Set(ids.map(id=>frozen.subcellCounts(id).join('×')));
      if(!await this.callbacks.confirm('执行二级切片',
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
            this.ready2.add(id);done++;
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
