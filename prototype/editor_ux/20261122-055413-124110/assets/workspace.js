/* 工作区只切换界面；工程、模型导入与切片任务各自保留状态。 */
(() => {
  'use strict';
  class Workspaces {
    constructor(){
      this.current='editor';this.beforeChange=null;this.onChange=null;
      this.tabs=[...document.querySelectorAll('#workspace-tabs [role="tab"]')];
      for(const tab of this.tabs){
        tab.onclick=()=>this.select(tab.dataset.workspace);
        tab.addEventListener('keydown',e=>{
          const index=this.tabs.indexOf(tab);let next;
          if(e.key==='ArrowRight')next=(index+1)%this.tabs.length;
          else if(e.key==='ArrowLeft')next=(index+this.tabs.length-1)%this.tabs.length;
          else if(e.key==='Home')next=0;else if(e.key==='End')next=this.tabs.length-1;else return;
          e.preventDefault();if(this.select(this.tabs[next].dataset.workspace))this.tabs[next].focus();
        });
      }
      this.present();
    }
    get editorActive(){return this.current==='editor';}
    present(){
      document.body.dataset.workspace=this.current;
      for(const tab of this.tabs){
        const active=tab.dataset.workspace===this.current;
        tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;
        const panel=document.getElementById(tab.getAttribute('aria-controls'));
        panel.hidden=!active;panel.inert=!active;
      }
    }
    select(name){
      if(!this.tabs.some(tab=>tab.dataset.workspace===name))return false;
      if(name===this.current)return true;
      if(this.beforeChange?.(name)===false)return false;
      this.current=name;this.present();this.onChange?.(name);return true;
    }
  }
  window.UXWorkspaces=Workspaces;
})();
