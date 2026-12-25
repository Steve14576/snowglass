/* 原型的操作层次：左侧浏览，右侧选包、检查、最后创建；只读真实状态。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),V=UXImportView;
  class Presentation {
    constructor(ui){
      this.ui=ui;this.models=[];
      $('import-online').onclick=()=>ui.chooseSource('cloud');$('import-local').onclick=()=>ui.chooseSource('local');
      const tabs=[$('import-online'),$('import-local')];for(const tab of tabs)tab.onkeydown=e=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();const next=e.key==='Home'?tabs[0]:e.key==='End'?tabs[1]:tabs[1-tabs.indexOf(tab)];if(!next.disabled)next.click();next.focus();}};
      $('new-scan').onclick=()=>{if(!ui.busy){if($('new-source').value!=='local')$('new-source').value='path';ui.resetSource();ui.inspect();}};
      $('new-path').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('new-scan').click();}});
      $('local-query').oninput=()=>this.localList();$('local-format').oninput=()=>this.localList();
      for(const host of document.querySelectorAll('[data-format-target]'))for(const button of host.querySelectorAll('[data-format]'))button.onclick=()=>{const input=$(host.dataset.formatTarget);input.value=button.dataset.format;input.dispatchEvent(new Event('input'));input.dispatchEvent(new Event('change'));this.sync();};
    }
    localList(models){
      if(models)this.models=models;const q=$('local-query').value.trim().toLowerCase(),fmt=$('local-format').value;
      const format=m=>m.format==='model-package'?/\.gguf$/.test(m.package?.source?.selection||'')?'gguf':/\.safetensors(?:\.index\.json)?$/.test(m.package?.source?.selection||'')?'safetensors':m.format:m.format;
      const items=this.models.filter(m=>(m.name+' '+m.path).toLowerCase().includes(q)&&(fmt==='all'||format(m)===fmt)),box=$('local-results');box.replaceChildren();
      for(const m of items){const b=V.el('button',null,'import-repo');b.type='button';b.disabled=this.ui.busy;b.dataset.selected=String($('new-source').value==='local'&&$('new-model').value===m.path);
        b.append(V.el('strong',m.name),V.el('span',m.path),V.el('small',`${format(m)||'格式待检查'} · ${V.size(m.size)}${m.package?' · 已下载模型包':''}`));
        b.onclick=()=>{if(this.ui.busy)return;$('new-source').value='local';$('new-model').value=m.path;$('new-path').value=m.path;this.ui.resetSource();this.localList();};box.append(b);}
      if(!items.length)box.append(V.el('p',this.models.length?'没有匹配的本机条目。':'尚无已发现模型；可以输入文件或目录路径扫描。','import-hint'));
      $('local-note').textContent=`本机清单 ${this.models.length} 项 · 当前显示 ${items.length} 项；选择后检查，不自动创建。`;
    }
    sync(){
      const u=this.ui,cloud=$('new-source').value==='cloud',path=cloud?$('new-repo').value.trim():$('new-source').value==='local'?$('new-model').value:$('new-path').value.trim();
      const has=!!(path||u.report||u.resolved),main=$('new-candidate').value,ready=cloud?!!u.downloaded:!!path,checked=!!u.session;
      $('new-local-row').hidden=cloud;$('import-manual').hidden=!cloud;if(!cloud)$('import-manual').open=false;$('new-path-row').hidden=cloud;
      $('import-online').setAttribute('aria-selected',String(cloud));$('import-local').setAttribute('aria-selected',String(!cloud));$('import-online').tabIndex=cloud?0:-1;$('import-local').tabIndex=cloud?-1:0;
      for(const button of [$('import-online'),$('import-local')])button.disabled=u.busy;$('new-scan').disabled=u.busy||!path;
      for(const host of document.querySelectorAll('[data-format-target]'))for(const b of host.querySelectorAll('button')){b.disabled=u.busy;b.setAttribute('aria-pressed',String(b.dataset.format===$(host.dataset.formatTarget).value));}
      for(const b of $('local-results').querySelectorAll('button'))b.disabled=u.busy;
      $('import-detail-empty').hidden=has;$('import-detail-content').hidden=!has;$('import-action-dock').hidden=!has;
      $('new-report').hidden=!u.report;$('import-create').hidden=!checked;$('import-attachment').hidden=cloud||!path;
      $('new-resolve').hidden=!cloud||!!u.resolved||u.busy&&u.operation!=='resolve';
      $('new-download').hidden=!cloud||!u.resolved||!!u.downloaded||checked;
      $('new-inspect').hidden=!ready||checked;$('new-ok').hidden=!checked;$('new-export-report').hidden=!u.report||u.busy;
      $('new-cancel').hidden=!u.busy&&!u.job;
      const phase=checked||u.creating?4:u.chooseRole&&!main?2:ready||cloud&&main?3:u.resolved||u.busy&&u.operation==='resolve'?2:1;
      for(const item of $('import-steps').children){const n=Number(item.dataset.step);item.classList.toggle('is-done',n<phase);item.classList.toggle('is-current',n===phase);if(n===phase)item.setAttribute('aria-current','step');else item.removeAttribute('aria-current');}
      $('import-action-summary').textContent=u.busy?$('new-note').textContent:checked?'检查完成。确认报告和工程名后创建；切片另行执行。':cloud?u.downloaded?'所选文件已下载，请检查模型包。':u.resolved?main?'所选文件包已准备，可以下载到本机。':'请选择一套主权重文件集，可添加视觉附件。':'查看仓库，选择可用文件集。':'本机文件已选定，检查文件组成、架构与读取能力。';
      if(cloud&&path&&!u.resolved&&!$('import-repository').children.length)$('import-repository').append(V.el('h2',path),V.el('p','查看仓库并固定版本后，选择主权重与可选附件。','import-hint'));
      if(!cloud&&path&&!u.resolved){const m=this.models.find(m=>m.path===path),repo=$('import-repository');if(repo.dataset.path!==path||repo.dataset.mode!=='local'){repo.replaceChildren(V.el('h2',m?.name||path.split(/[\\/]/).pop()),V.el('p',path,'import-hint'),V.el('p','本机来源 · 文件完整性、塔和层级将在检查后确认。','import-hint'));repo.dataset.path=path;repo.dataset.mode='local';}}
    }
  }
  window.UXImportPresentation=Presentation;
})();
