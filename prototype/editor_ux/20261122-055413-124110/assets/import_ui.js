/* 导入交互：选择/下载、检查、确认创建三个独立动作；迟到响应不切换工程。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),size=n=>n?`${(n/1e6).toFixed(1)} MB`:'未知大小';
  const element=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e;};
  const emptyOption=text=>{const o=element('option',text);o.value='';return o;};
  class ImportUI {
    constructor(callbacks){
      this.c=callbacks;this.epoch=0;this.busy=false;this.creating=false;this.session=null;this.report=null;this.job=null;
      this.dialog=$('new-dialog');this.inline=this.dialog.tagName!=='DIALOG';this.opened=false;
      $('new-project').onclick=()=>this.open();$('new-form').onsubmit=e=>e.preventDefault();
      $('new-refresh')?.addEventListener('click',()=>this.loadModels());
      $('new-cancel').onclick=()=>this.cancel();$('new-inspect').onclick=()=>this.inspect();
      $('new-resolve').onclick=()=>this.resolve();$('new-download').onclick=()=>this.download();
      $('new-ok').onclick=()=>this.create();$('new-export-report').onclick=()=>this.exportReport();
      this.dialog.addEventListener('cancel',e=>{e.preventDefault();this.cancel();});
      for(const id of ['new-source','new-model','new-path','new-mmproj','new-repo','new-revision'])$(id).addEventListener('input',()=>{
        this.invalidate();this.choice={};this.chooseRole=null;this.resolved=null;this.downloaded=null;this.sync();
      });
      for(const id of ['new-candidate','new-vision-candidate'])$(id).onchange=()=>{
        this.invalidate();this.downloaded=null;
        if(this.chooseRole)this.choice[this.chooseRole]={path:this.chooseRoot,selection:$('new-candidate').value};
        this.sync();
      };
      $('new-name').oninput=()=>this.sync();
      this.sync();
    }
    invalidate(){this.session=null;this.report=null;$('new-report').replaceChildren();$('new-ok').disabled=true;}
    note(text,error=false){$('new-note').textContent=text;$('new-note').classList.toggle('error',error);}
    sync(){
      const cloud=$('new-source').value==='cloud',local=$('new-source').value==='local';
      $('new-local-row').hidden=!local;$('new-path-row').hidden=local||cloud;
      $('new-cloud-row').hidden=!cloud;$('new-revision-row').hidden=!cloud;$('new-resolve').hidden=!cloud;
      $('new-candidates-row').hidden=!(this.resolved||this.chooseRole);$('new-vision-choice-row').hidden=!this.resolved;
      $('new-download').hidden=!cloud;$('new-mmproj-row').hidden=cloud;
      for(const input of this.dialog.querySelectorAll('input,select'))input.disabled=this.busy;
      for(const id of ['new-resolve','new-inspect'])$(id).disabled=this.busy;
      $('new-download').disabled=this.busy||!this.resolved||!$('new-candidate').value;
      if($('new-refresh'))$('new-refresh').disabled=this.busy;
      $('new-ok').disabled=this.busy||!this.session||!$('new-name').value.trim();
      $('new-export-report').disabled=!this.report;$('new-cancel').disabled=this.creating;
      for(const id of ['new-project','open-project','import-back'])if($(id))$(id).disabled=this.creating;
      this.dialog.setAttribute('aria-busy',String(this.busy));
    }
    async open(){
      if(this.c.show?.()===false)return;
      if(this.inline&&this.opened)return;
      this.opened=true;this.epoch++;this.busy=false;this.creating=false;this.resolved=null;this.downloaded=null;
      this.chooseRole=null;this.choice={};this.invalidate();this.note('选择一个模型包：多塔/分片可以属于同一个模型，量化版本不能合并。');
      if(!this.inline)this.dialog.showModal();this.sync();await this.loadModels();
    }
    async loadModels(){return this.action(async epoch=>{
      if($('new-source').value==='local'){this.invalidate();this.choice={};this.chooseRole=null;}
      const previous=$('new-model').value,{models}=await this.c.api('/api/models');if(epoch!==this.epoch)return;
      $('new-model').replaceChildren(emptyOption(models?.length?'请选择一个模型包':'没有已发现模型；请切换为本机路径'));
      for(const m of models||[]){const o=element('option',`${m.name} · ${m.format||'GGUF'} · ${size(m.size)}`);o.value=m.path;if(m.package)o.dataset.package=JSON.stringify(m.package);$('new-model').append(o);}
      if([...$('new-model').options].some(o=>o.value===previous))$('new-model').value=previous;
      this.note(`本机清单已更新：${models?.length||0} 个条目。选择主模型后检查；视觉附件不单独创建工程。`);
    });}
    inputs(){
      if($('new-source').value==='cloud'){
        if(!this.downloaded)throw Error('先列文件集并下载，再检查');return this.downloaded;
      }
      const path=$('new-source').value==='local'?$('new-model').value:$('new-path').value.trim();
      if(!path)throw Error('请输入模型文件或目录路径');
      const vision=$('new-mmproj').value.trim();
      const packed=$('new-source').value==='local'&&$('new-model').selectedOptions[0]?.dataset.package;
      if(packed){const saved=JSON.parse(packed);return {source:this.choice.text||saved.source,vision:this.choice.vision||(vision?{path:vision}:saved.vision),origin:saved.origin};}
      return {source:this.choice.text||{path},vision:this.choice.vision||(vision?{path:vision}:null)};
    }
    options(choices){
      $('new-candidate').replaceChildren(emptyOption('请选择一个文件集'));
      for(const item of choices){const o=element('option',`${item.id} · ${item.format} · ${item.files.length} 文件${item.error?' · '+item.error:''}`);
        o.value=item.id;o.disabled=!!item.error;$('new-candidate').append(o);}
    }
    async action(fn){
      if(this.busy)return;this.busy=true;this.sync();const epoch=this.epoch;
      try{await this.c.connect();if(epoch===this.epoch)await fn(epoch);}catch(e){if(epoch===this.epoch)this.note(e.message,true);}
      finally{if(epoch===this.epoch){this.busy=false;this.creating=false;this.sync();}}
    }
    async resolve(){return this.action(async epoch=>{
      this.invalidate();this.chooseRole=null;this.choice={};this.resolved=null;this.downloaded=null;this.note('正在解析仓库并固定 commit，仅读取元信息……');
      const result=await this.c.api('/api/import/hf/resolve',{repo:$('new-repo').value.trim(),revision:$('new-revision').value.trim()});
      if(epoch!==this.epoch)return;this.resolved=result;this.downloaded=null;this.options(result.candidates);
      $('new-vision-candidate').replaceChildren(emptyOption('不添加独立视觉附件'));
      for(const item of result.candidates){const o=element('option',item.id);o.value=item.id;o.disabled=!!item.error;$('new-vision-candidate').append(o);}
      this.note(`已固定 ${result.repo} @ ${result.commit}。选择主文件集，可选视觉附件；只下载所选文件。`);
    });}
    async download(){return this.action(async epoch=>{
      this.invalidate();this.note('正在开始独立下载任务；不会自动创建工程……');
      const j=await this.c.api('/api/import/hf/download',{resolution:this.resolved.id,main:$('new-candidate').value,vision:$('new-vision-candidate').value||null});
      if(epoch!==this.epoch){await this.c.api(`/api/import/hf/jobs/${j.id}/cancel`,{});return;}this.job=j.id;
      for(;;){
        const state=await this.c.api(`/api/import/hf/jobs/${j.id}`);if(epoch!==this.epoch)return;
        this.note(`${state.state==='cancelling'?'取消中':'下载'} ${state.file_index}/${state.file_count} · ${state.file} · ${size(state.done)} / ${size(state.total)}`);
        if(state.state==='complete'){
          this.downloaded={source:state.source,vision:state.vision,origin:state.origin};this.job=null;
          this.note('下载及文件校验完成；请点击「检查模型包」，不会自动创建。');return;
        }
        if(['failed','cancelled'].includes(state.state)){this.job=null;throw Error(state.error||state.note||'下载取消');}
        await new Promise(r=>setTimeout(r,700));
      }
    });}
    async inspect(){return this.action(async epoch=>{
      this.invalidate();this.note('检查文件集、张量表和架构规则；不执行切片或推理……');
      const result=await this.c.api('/api/import/inspect',this.inputs());if(epoch!==this.epoch)return;
      this.report=result.report;this.session=result.session;this.renderReport();
      if(result.report.status==='choose'){
        this.chooseRole=result.report.choose_role;this.chooseRoot=result.report.root;this.options(result.report.candidates);
        this.note(`请选择 ${this.chooseRole==='vision'?'视觉附件':'主模型'} 文件集，然后再次检查`);return;
      }
      this.chooseRole=null;
      this.note(this.session?'检查完成。确认报告后创建；首次切片仍需另外执行。':'检查未通过；修正阻断问题后重试。',!this.session);
    });}
    renderReport(){
      const box=$('new-report');box.replaceChildren();const r=this.report;if(!r)return;
      box.append(element('h3',`检查结果 · ${r.status==='blocked'?'阻断':r.status==='choose'?'需要选择':r.status==='warning'?'含警告':'就绪'}`));
      for(const c of r.components||[]){const section=element('section','');section.append(element('h4',`${c.role} · ${c.format} · ${c.raw_architecture||'未声明架构'}`));
        section.append(element('p',`规则 ${c.rule}；${c.tensors} 张量，${c.arranged} 已排布；${Object.entries(c.dtypes||{}).map(([k,v])=>`${k} × ${v}`).join('、')}`));
        section.append(element('p',`读取能力：${c.value_status}；未读取真实数值。${c.unarranged?.length||0} 未排布，${c.unreadable?.length||0} 不可读。`));box.append(section);}
      for(const [title,items] of [['阻断',r.errors],['警告',r.warnings],['检查范围',r.checks]]){
        if(!items?.length)continue;box.append(element('h4',title));const ul=document.createElement('ul');for(const t of items)ul.append(element('li',t));box.append(ul);}
      if(r.tensors?.length){const details=document.createElement('details');details.append(element('summary',`${r.tensors.length} 个张量明细（可导出完整报告）`));
        const pre=element('pre',r.tensors.map(t=>`${t.role} · ${t.name} [${t.shape.join('×')}] ${t.dtype} · ${t.arranged?'已排布':'未排布'} · ${t.readable?'可读':'仅元信息'}`).join('\n'));details.append(pre);box.append(details);}
    }
    async create(){return this.action(async epoch=>{
      const expected=this.c.project().dir||null;
      if(this.c.isDirty()&&!await this.c.confirm('导入并切换工程','当前修改未保存，创建新工程后将切换页面。继续并放弃未保存修改？'))return;
      if(epoch!==this.epoch)return;this.creating=true;this.sync();this.note('再次核对源文件并事务创建工程……');
      try{await this.c.api('/api/import/create',{session:this.session,name:$('new-name').value.trim(),expected_project:expected});}
      catch(e){if(/重新检查|失效|过期/.test(e.message))this.session=null;throw e;}
      if(epoch===this.epoch)location.reload();
    });}
    async cancel(){
      if(this.creating)return;this.epoch++;if(!this.inline)this.dialog.close();this.busy=false;this.invalidate();
      this.choice={};this.chooseRole=null;this.resolved=null;this.downloaded=null;this.sync();this.note('已取消当前操作；输入保留，需重新检查后才能创建。');
      if(this.job){const id=this.job;this.job=null;
        try{await this.c.api(`/api/import/hf/jobs/${id}/cancel`,{});this.c.message('已请求取消下载；网络读取返回或超时后生效，不会创建工程。');}
        catch(e){this.c.message('取消请求未送达：'+e.message+'；下载可能继续，但不会自动建工程。');}
      }
    }
    exportReport(){
      const url=URL.createObjectURL(new Blob([JSON.stringify(this.report,null,2)],{type:'application/json'}));
      const a=document.createElement('a');a.href=url;a.download='model-import-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }
  }
  window.UXImportUI=ImportUI;
})();
