(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const node=(tag,text,cls)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;};
  class ProjectOpen {
    constructor(callbacks){
      this.c=callbacks;this.mode=callbacks.project().open?'existing':'import';
      this.projects=[];this.selected=null;this.busy=false;this.loading=false;this.loaded=false;
      $('model-mode-import-tab').onclick=()=>this.choose('import');
      $('model-mode-existing-tab').onclick=()=>this.choose('existing');
      $('model-mode-tabs').addEventListener('keydown',event=>this.keyMode(event));
      $('project-filter').oninput=()=>this.renderList();
      $('open-path-ok').onclick=()=>this.inspectPath();
      $('open-path').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();this.inspectPath();}});
      $('open-selected').onclick=()=>this.openSelected();$('open-local').onclick=()=>this.c.legacy();
      this.syncMode();
    }
    keyMode(event){
      if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
      event.preventDefault();const mode=event.key==='Home'?'import':event.key==='End'?'existing':this.mode==='import'?'existing':'import';
      this.choose(mode);$(`model-mode-${mode}-tab`).focus();
    }
    show(){this.c.show();this.activate();}
    activate(){this.syncMode();if(this.mode==='import')this.c.import();else this.load();}
    choose(mode){if(this.busy)return;this.mode=mode;this.activate();}
    syncMode(){
      const existing=this.mode==='existing';
      $('new-form').hidden=existing;$('model-mode-existing').hidden=!existing;$('import-steps').hidden=existing;
      for(const mode of ['import','existing']){
        const tab=$(`model-mode-${mode}-tab`),active=mode===this.mode;
        tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;
      }
    }
    note(text,error=false){const el=$('project-open-note');el.textContent=text;el.classList.toggle('error',error);}
    async load(){
      if(this.loading||this.loaded||this.mode!=='existing')return;
      this.loading=true;this.note('正在读取已有模型……');
      try{
        await this.c.connect();const {projects}=await this.c.api('/api/projects');
        this.projects=projects||[];this.loaded=true;
        const current=this.c.project().dir;
        this.selected=this.projects.find(item=>item.dir===this.selected?.dir)||this.projects.find(item=>item.dir===current)||this.projects.find(item=>item.available)||null;
        this.renderList();this.renderDetail();this.note(this.projects.length?'选择模型查看详情；确认后才打开。':'没有已有模型；可添加目录或切换到导入模型文件。');
      }catch(error){this.note(error.message,true);}finally{this.loading=false;}
    }
    renderList(){
      const list=$('project-list'),query=$('project-filter').value.trim().toLowerCase();list.replaceChildren();
      const items=this.projects.filter(item=>!query||[item.name,item.dir,...(item.models||[])].join(' ').toLowerCase().includes(query));
      for(const item of items){
        const button=node('button',undefined,'import-repo project-choice');button.type='button';button.dataset.selected=String(item===this.selected);
        button.append(node('strong',item.name||'未命名模型'));
        const meta=[(item.models||[]).filter(Boolean).join(' / '),item.modified_at?String(item.modified_at).replace('T',' '):''].filter(Boolean).join(' · ');
        button.append(node('span',meta));button.append(node('small',item.dir));
        const missing=item.missing_sources||[];
        button.append(node('small',!item.available?(item.error||'目录不可用'):missing.length?`缺少 ${missing.length} 个权重来源`:'工程与来源可用',missing.length||!item.available?'warning':''));
        button.onclick=()=>{this.selected=item;this.renderList();this.renderDetail();};list.append(button);
      }
    }
    renderDetail(){
      const item=this.selected,empty=$('project-detail-empty'),content=$('project-detail-content'),action=$('project-open-action');
      empty.hidden=!!item;content.hidden=!item;action.hidden=!item;if(!item)return;
      const detail=$('project-detail');detail.replaceChildren();detail.append(node('h2',item.name||'未命名模型'));
      detail.append(node('p',item.dir,'project-detail-path'));
      detail.append(node('p',(item.models||[]).filter(Boolean).join(' / ')||'未记录模型名称','project-detail-models'));
      const ready=item.ready||{},missing=item.missing_sources||[],assessment=node('div',undefined,'import-assessment project-assessment');
      const add=(title,text)=>{const section=node('section');section.append(node('h4',title),node('p',text));assessment.append(section);};
      add('工程',item.available&&item.kind==='snowglass.project.v1'?'有效 Snowglass 工程':item.error||'工程不可用');
      add('已有数据',`拓扑 ${ready.topology?'有':'无'} · 一级 ${ready.tensors||0} 份 · 清单 ${ready.manifest?'有':'无'} · 溯源 ${ready.provenance?'有':'无'}`);
      add('权重来源',missing.length?`${missing.length} 项缺失；仍可打开查看已有结果`:'来源均可定位');detail.append(assessment);
      if(missing.length){
        const sources=node('section',undefined,'project-detail-sources');sources.append(node('h3','缺失来源'));
        for(const row of missing)sources.append(node('p',`${row.model||'模型'} / ${row.role||'来源'}：${row.path||'未记录'}`));
        detail.append(sources);
      }
      $('project-open-summary').textContent=item.available?'将从上述原目录打开，不复制工程或原始权重。':'此目录当前不可打开。';
      $('open-selected').disabled=this.busy||!item.available||item.kind!=='snowglass.project.v1';
    }
    async inspectPath(){
      const path=$('open-path').value.trim();if(!path){this.note('请输入 .snowglass 目录。',true);return;}
      this.busy=true;this.note('正在只读检查目录，不切换当前模型……');this.renderDetail();
      try{
        await this.c.connect();const {project}=await this.c.api('/api/project/inspect',{path});
        const index=this.projects.findIndex(item=>item.dir===project.dir);
        if(index>=0)this.projects[index]=project;else this.projects.unshift(project);
        this.selected=project;this.renderList();this.renderDetail();this.note('目录检查完成；确认详情后再打开。');
      }catch(error){this.note('检查失败：'+error.message,true);}finally{this.busy=false;this.renderDetail();}
    }
    async openSelected(){
      const item=this.selected;if(this.busy||!item)return;
      if(this.c.isDirty()&&!await this.c.confirm('切换模型','当前改动尚未保存，切换后会丢失。继续？'))return;
      this.busy=true;this.renderDetail();this.note('正在打开所选模型……');
      try{await this.c.connect();await this.c.api('/api/project/open',{path:item.dir});await this.c.opened();}
      catch(error){this.note('打开失败：'+error.message,true);}finally{this.busy=false;this.renderDetail();}
    }
    renderProject(project){this.renderMissing(project.open?project.missing_sources||[]:[]);}
    renderMissing(rows){
      const box=$('source-warning'),list=$('source-warning-list');list.replaceChildren();box.hidden=!rows.length;
      for(const row of rows){
        const section=node('section',undefined,'source-warning-row'),role=row.role==='vision'?'视觉附件':'模型主体';
        section.append(node('strong',`${role} · ${row.model||'模型'}`),node('p','原路径：'+(row.path||'未记录'),'source-warning-path'));
        const controls=node('div',undefined,'source-warning-controls'),input=node('input');input.type='text';input.placeholder='输入同一文件／目录移动后的新路径';
        const button=node('button','校验并重定位');button.type='button';const note=node('p','仅接受大小、修改时间和类型与原记录完全一致的来源。','source-warning-note');
        button.onclick=()=>this.relink(row,input,button,note);controls.append(input,button);section.append(controls,note);list.append(section);
      }
    }
    async relink(row,input,button,note){
      const path=input.value.trim();if(!path){note.textContent='请先输入新路径。';return;}
      button.disabled=true;note.textContent='正在核对来源身份，不修改切片缓存……';
      try{await this.c.connect();await this.c.api('/api/project/relink-source',{model_id:row.model,role:row.role,path});await this.c.opened();}
      catch(error){note.textContent='重定位失败：'+error.message;}finally{button.disabled=false;}
    }
  }
  window.UXProjectOpen=ProjectOpen;
})();
