/* 本机一级/二级切片任务控制。参数快照与已有结果分开，改灰度／几何不触发权重计算。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),defaults=[16,16,32];
  class Slicing {
    constructor(model,data,callbacks){
      this.model=model;this.data=data;this.callbacks=callbacks;this.online=false;this.token='';this.active=null;
      this.tasks=[];this.pollTimer=null;this.polling=false;this.errors=0;this.last=null;
      // 二级：不读权重，只把一级统计经灰度映射离散成 subcell；ready2 是工程里已有 l2 的块。
      // 灰度求值、复用判断与离散化都在生产控制器的后台任务里；这里只保留签名与徽标。
      this.ready2=new Set();
      // 二级签名：上次二级切片完成时逐块记录；参数变化后比对得「已过期」。
      this.l2Signatures={};
      $('slice-1').onclick=()=>this.start();
      // 二级与导出都由生产控制器接管（app.js 在构造后绑定）；这里不再提供旧回退路径。
      $('slice-cancel').onclick=()=>this.cancel();
      $('slice-scope').onchange=()=>this.render();
      model.listeners.push(()=>this.render());
    }
    blocks(scope='work'){
      const ids=scope==='selected'?this.callbacks.selected():['work'];
      return this.model.leaves(ids).filter(id=>this.model.nodes.get(id)?.type==='block'&&id!=='mtp'&&this.model.active(id));
    }
    secondaryIds(roots=['work'],model=this.model){
      const scope=new Set(roots.flatMap(id=>[id,...model.descendants(id)])),all=['work','project','global'].some(id=>scope.has(id)),ids=[];
      for(const n of model.nodes.values()){
        if(n.type==='block'&&n.id!=='mtp'&&model.active(n.id)&&(all||scope.has(n.id)))ids.push(n.id);
        if(n.type==='label'&&(all||scope.has(n.id)||(n.data.members||[]).some(id=>scope.has(id)))&&
          (typeof this.l2Signatures[n.id]==='string'||model.active(n.id)&&model.resolve(n.id,'labelDepth').value>0&&model.resolve(n.id,'labelGray').value>0))ids.push(n.id);
      }return ids;
    }
    l2Snapshot(roots=['work'],model=this.model){return Object.fromEntries(this.secondaryIds(roots,model).map(id=>[id,this.l2Signature(id,model)]));}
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
        labels.push([n.id,this.model.active(n.id),this.model.resolve(n.id,'labelDepth').value,
          this.model.resolve(n.id,'labelGray').value,n.data.text,this.model.resolve(n.id,'labelFont').value]);
      return {frameT:r('frameT'),shellT:r('shellT'),frameGray:r('frameGray'),shellGray:r('shellGray'),labels};
    }
    l2Signature(id,model=this.model){
      const node=model.nodes.get(id);if(node?.type==='label'){
        const r=k=>model.resolve(id,k).value,encoding=model.resolve('global','secondaryEncoding').value;
        return JSON.stringify([model.provenance.topology_sha256,id,encoding,'glyph-v1',model.active(id),node.data.text,
          r('labelFont'),node.data.fontSizing||'legacy-ink-height',r('labelDepth'),r('labelGray'),...(encoding==='solid'?[]:[model.subcellCounts(id)])]);
      }
      if(model!==this.model){const proxy=Object.create(this);proxy.model=model;return proxy.l2Signature(id);}
      const keys=['channel','sourceConvention','extraDiagnostics','windowMode','black','white','curve','filter','cutoff'];
      const params=Object.fromEntries(keys.map(k=>[k,this.model.resolve(id,k).value])),encoding=this.model.resolve('global','secondaryEncoding').value;
      return JSON.stringify([this.model.provenance.topology_sha256,id,encoding,...(encoding==='solid'?[]:[this.model.subcellCounts(id),this.structureFingerprint(id)]),params,this.l1Fingerprint(id)]);
    }
    l2State(ids){let recorded=0,stale=0,missing=0;for(const id of new Set(ids)){
      if(!['block','label'].includes(this.model.nodes.get(id)?.type))continue;
      const sig=this.l2Signatures[id];if(typeof sig!=='string'){if(this.model.nodes.get(id).type==='label')missing++;continue;}
      recorded++;if(sig!==this.l2Signature(id))stale++;
    }return {recorded,stale,missing};}
    recordL2(ids,signatures=null){for(const id of ids)if(['block','label'].includes(this.model.nodes.get(id)?.type)){
      const sig=signatures?signatures[id]:this.l2Signature(id);if(typeof sig==='string')this.l2Signatures[id]=sig;
    }}
    render(){
      const busy=!!this.active||!!this.production?.busy||!!this.starting;
      this.schemes?.busy(busy||!this.online);
      const button=$('slice-1'),scope=$('slice-scope').value,ids=this.blocks(scope);
      // 契约：切片按钮只要服务在线就不灭；签名不匹配另用星号强调，不靠禁用阻止保险重切。
      const attention=ids.some(id=>!this.fresh(id));
      button.disabled=!this.online;
      button.textContent=this.active?'切片中…':(this.schemes?.label(1)||'一级切片')+(attention?' *':'');
      button.classList.toggle('needs-attention',attention&&!this.active);
      button.title=!this.online?'请用本机计算服务启动；静态预览不能执行 Python':this.active?'一级任务正在运行；可取消，视图仍可自由查看':this.production?.busy?'生产任务进行中':attention?'当前范围有一级统计不匹配；点击后确认重切，匹配项仍复用':'随时可执行一次保险重切；点击后确认，匹配的完成块自动复用';
      const roots=scope==='selected'?this.callbacks.selected():['work'],secondaryIds=this.secondaryIds(roots);
      const b2=$('slice-2'),l2=this.l2State(secondaryIds),attention2=l2.stale>0||l2.missing>0;
      const anyL1=[...this.data.groups.keys()].some(id=>this.model.nodes.get(id)?.type==='block'&&this.data.fresh(id,this.model));
      const hasText=secondaryIds.some(id=>this.model.nodes.get(id)?.type==='label'&&this.model.active(id)&&this.model.resolve(id,'labelDepth').value>0&&this.model.resolve(id,'labelGray').value>0);
      b2.disabled=!this.online||!(anyL1||hasText);
      b2.textContent=this.production?.busy&&this.production.label==='完整作品二级切片'?'二级切片中…':(this.schemes?.label(2)||'二级切片')+(attention2?' *':'');
      b2.classList.toggle('needs-attention',attention2&&!this.production?.busy);
      b2.title=!this.online?'请用本机计算服务启动；静态预览不能执行 Python':!(anyL1||hasText)?'工程内无有效一级结果，当前范围也无启用实体文字；权重先跑一级切片':this.active?'一级任务正在运行':this.production?.busy?'生产任务进行中':attention2?`二级：${l2.stale} 个已记录源参数变化，${l2.missing} 个文字源未记录；点击后确认，匹配缓存仍复用`:'随时可执行一次保险二级重切；文字不需要权重一级统计，匹配缓存自动复用';
      const exp=$('export');
      exp.disabled=!(this.ready2.size&&!busy);
      exp.title=this.production?.busy?'生产任务进行中':this.ready2.size?'选择格式导出；导出不重切':'先跑二级切片，工程里还没有二级结果';
      $('slice-scope').disabled=busy;
      const s=this.summary(),badge=$('slice-state');
      // 0/0 不是"没有数据"，而是"当前范围里没有可切片的功能块"（例如选中为空）。
      // 全局状态看左侧模型卡的"雪花"行，不要用这个徽标去推断整个模型。
      const scopeName=scope==='selected'?'选中范围':'全模型';
      const l1Word=s.total===0?'':s.ready<s.total?' · 一级已过期':' · 一级最新';
      const l2Word=l2.recorded===0?' · 二级未切片':l2.stale?' · 二级已过期':l2.missing?' · 二级有未记录文字':' · 二级最新';
      badge.textContent=this.active?'计算任务进行中':(s.total===0?(secondaryIds.length?`${scopeName}：文字${l2Word}`:`${scopeName}没有可切片的功能块`):
        `${s.ready}/${s.total} 块统计匹配${l1Word}${l2Word}`+(this.ready2.size?` · l2 缓存 ${this.ready2.size} 块`:''));
      badge.title=badge.textContent;
      badge.classList.toggle('warning',s.total===0||s.ready<s.total||l2.stale>0||l2.missing>0);this.production?.render();
      // 落点状态直接挂在视图入口上：不进视图也能看到两级切片落到哪一步。
      $('view-preview').title='一级预览：'+(s.total?(s.ready===s.total?'一级切片完成（'+s.ready+'/'+s.total+' 块）':'一级切片未完成 '+s.ready+'/'+s.total+' 块'):'尚无统计；点「一级切片」开始');
      $('view-secondary').title='二级预览：'+(this.ready2.size?'已有二级缓存 '+this.ready2.size+' 块；当前编码需在属性中选择':'尚无二级缓存；点「二级切片」开始');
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
        this.token=capabilities.token;this.online=true;this.schemeService=capabilities.schemes===1;
        await this.restore2();
        await this.restore(doc);
        if(capabilities.active){this.active=capabilities.active;this.poll();}
      }catch(e){this.callbacks.message('当前仅静态预览；一级切片服务不可用：'+e.message);}
      this.render();
    }
    async restore2(){
      // 工程里已有的 l2 版本按发布 index 盘点；失败不打断启动，只少一个徽标。
      try{const listing=await fetch('/api/production/sources',{cache:'no-store'});if(listing.ok){const doc=await listing.json();this.ready2=new Set((doc.sources||[]).filter(s=>s.kind==='weight').map(s=>s.id));}}catch(e){/* 离线静态页跳过 */}
    }
    async restore(doc){
      const l2=doc?.slice?.l2Signatures;
      if(l2&&typeof l2==='object'&&!Array.isArray(l2))
        for(const [id,sig] of Object.entries(l2))if(['block','label'].includes(this.model.nodes.get(id)?.type)&&typeof sig==='string')this.l2Signatures[id]=sig;
      // 旧服务没有单独发布文字签名；只用已完成当前方案的冻结输入补齐，不能用当前编辑值冒充。
      const record=doc?.slice?.schemes?.current?.[2];
      if(record?.model&&['complete','partial'].includes(record.status)){
        const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(record.model);
        const scope=new Set(record.scope_ids||[]);
        for(const ref of record.secondary||[])if(ref.kind==='glyph'&&typeof this.l2Signatures[ref.owner]!=='string'&&frozen.nodes.get(ref.owner)?.type==='label'&&
          (record.scope==='work'||scope.has(ref.owner)))this.l2Signatures[ref.owner]=this.l2Signature(ref.owner,frozen);
      }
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
      if(this.active||this.production?.busy||this.starting){this.callbacks.message('已有切片／生产任务进行中；等它结束或先取消，再发起新任务。');return;}
      this.starting=true;this.render();
      try{
        const target=this.schemes?await this.schemes.target(1):undefined;if(target===null)return;
        if(target?.mode==='new'&&!this.schemeService)throw Error('本机后端尚未更新到平行方案版本，请重启 serve_editor.py；未启动切片，未生成伪备选');
        const frozen=target?new UXModel.Model(this.model.topo,this.model.provenance):this.model;if(target)frozen.restore(target.model);
        const ids=target?target.scope_ids.filter(id=>frozen.nodes.get(id)?.type==='block'&&id!=='mtp'&&frozen.active(id)):this.blocks($('slice-scope').value);
        const request={blocks:ids.map(id=>({id,grid:['gridX','gridY','gridZ'].map(k=>frozen.resolve(id,k).value),source:frozen.resolve(id,'channel').value,convention:frozen.resolve(id,'sourceConvention').value,diagnostics:frozen.resolve(id,'extraDiagnostics').value})),...(target?{scheme_target:target,project_dir:this.callbacks.projectDirectory()}: {})};
        if(!ids.length){this.callbacks.message('当前范围没有可切片的功能块');return;}
        const pending=ids.some(id=>!this.fresh(id));
        const plan=await this.api('plan',request);
        if(!await this.callbacks.confirm('执行一级切片',
          (target?(target.mode==='new'?`另切片为「${target.name}」；当前工作稿保留。\n`:'覆盖当前工作稿的一级结果指向；旧缓存和备选保留。\n'):'')+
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
      finally{this.starting=false;this.render();}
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
            if(status.scheme_target&&this.schemes){
              if(['complete','partial'].includes(status.state)){await this.schemes.completed(status);await this.callbacks.dataChanged(false);this.callbacks.message('一级'+(status.state==='partial'?'部分完成':'完成')+'：'+status.scheme_target.name+'；方案已写入工程。');}
              else this.callbacks.message('任务未完成，未发布方案；已完成匿名缓存保留。');
            }else if(status.manifest_url){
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
      try{await this.api('jobs/'+this.active+'/cancel',{});$('slice-cancel').hidden=true;}
      catch(e){this.callbacks.message('取消失败：'+e.message);}
    }
  }
  window.UXSlicing=Slicing;
})();
