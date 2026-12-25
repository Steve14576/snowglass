/* 在线发现只经本机 Python 调用官方 API，搜索响应不自动创建或切换工程。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),el=UXImportView.el;
  class Browser {
    constructor(importer){
      this.ui=importer;this.sequence=0;this.loading=false;this.items=[];this.next=null;
      $('hf-search').onclick=()=>this.search(false);$('hf-next').onclick=()=>this.search(true);
      $('hf-query').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();this.search(false);}});
      for(const id of ['hf-query','hf-format','hf-sort'])$(id).addEventListener('input',()=>{this.sequence++;this.loading=false;this.next=null;this.items=[];this.render();this.note('搜索条件已改变，点击搜索取得新结果。');this.sync();if(id!=='hf-query')this.search(false);});
    }
    note(text,error=false){$('hf-note').textContent=text;$('hf-note').classList.toggle('danger',error);}
    sync(){const locked=this.ui.busy||this.loading;$('hf-search').disabled=locked;$('hf-next').disabled=locked||!this.next;
      for(const button of $('hf-results').querySelectorAll('button'))button.disabled=this.ui.busy;
      $('hf-browser').hidden=$('new-source').value!=='cloud';}
    reset(keepPage=false){this.sequence++;this.loading=false;if(!keepPage)this.next=null;if(!keepPage)this.note('搜索 Hugging Face 模型；这里只读取元信息，不自动下载。');this.sync();}
    async search(more){
      if(this.ui.busy||this.loading||more&&!this.next)return;
      const seq=++this.sequence,epoch=this.ui.epoch;this.loading=true;this.failed=false;if(!more){this.items=[];this.render();}this.sync();this.note('正在从 Hugging Face 搜索模型……');
      const body={query:$('hf-query').value.trim(),format:$('hf-format').value,sort:$('hf-sort').value,page:more?this.next:null};
      try{const caps=await this.ui.c.connect();if(seq!==this.sequence||epoch!==this.ui.epoch)return;
        if(caps&&caps.import_features?.search!==1)throw Error('当前本机服务接口过旧，尚未加载模型搜索。请结束当前任务后重启 serve_editor.py，再刷新页面。');
        const result=await this.ui.c.api('/api/import/hf/search',body);
        if(seq!==this.sequence||epoch!==this.ui.epoch||$('new-source').value!=='cloud')return;
        const merged=new Map((more?this.items:[]).map(v=>[v.repo,v]));for(const item of result.items||[])merged.set(item.repo,item);this.items=[...merged.values()];this.next=result.next||null;this.render();
        this.note(`${this.items.length} 个已加载结果${this.next?'，可加载下一页':''}。${result.note||'候选未做文件检查。'}`);
      }catch(e){if(seq===this.sequence&&epoch===this.ui.epoch){this.failed=true;if(!more){this.items=[];this.next=null;this.render();}this.note(/未知接口|^本机服务 HTTP 404$/.test(e.message)?'当前本机服务未加载模型搜索接口。请结束当前任务后重启 serve_editor.py，再刷新页面；这不是没有搜索结果。':e.message,true);}}
      finally{if(seq===this.sequence){this.loading=false;if(!this.items.length)this.render();this.sync();}}
    }
    render(){
      const box=$('hf-results');box.replaceChildren();
      if(!this.items.length){box.append(el('p',this.loading?'正在读取源站模型列表……':this.failed?'模型列表未能加载。请按上方提示重试，或使用手动仓库入口。':'暂无搜索结果；可换关键词或手动填写仓库。','import-hint'));return;}
      for(const r of this.items){const b=el('button',null,'import-repo');b.type='button';b.dataset.repo=r.repo;b.dataset.selected=String(r.repo===$('new-repo').value);
        b.append(el('strong',r.repo),el('span',r.description||r.pipeline||'源站未提供简介'),el('small',`${(r.formats||[]).join(' / ')||'格式待查看'} · 下载 ${r.downloads??'未知'} · 喜欢 ${r.likes??'未知'} · ${r.updated||'更新时间未知'}`));
        b.onclick=()=>{if(this.ui.busy)return;$('new-repo').value=r.repo;$('new-revision').value='main';this.ui.resetSource(true);this.ui.resolve();this.render();};box.append(b);
      }
      this.sync();
    }
  }
  window.UXImportBrowser=Browser;
})();
