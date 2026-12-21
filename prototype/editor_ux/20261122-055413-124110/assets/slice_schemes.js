/* 命名方案只读；预览选择、切片目标和当前工作参数相互独立。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),copy=v=>JSON.parse(JSON.stringify(v));
  class Schemes {
    constructor(model,data,callbacks){
      this.model=model;this.data=data;this.callbacks=callbacks;this.state={schema:'snowglass.slice-schemes.v1',current:{},alternatives:[]};
      this.selected={1:'current',2:'current'};this.modes={1:'replace',2:'replace'};this.contexts=new Map();
      for(const level of [1,2]){
        const preview=$(level===1?'view-preview':'view-secondary');
        preview.onclick=()=>{const open=$('preview-options-'+level).hidden;this.closeMenus();$('preview-options-'+level).hidden=!open;preview.setAttribute('aria-expanded',String(open));this.callbacks.view(level);};
        const button=$('slice-menu-'+level),menu=$('slice-options-'+level);
        button.onclick=e=>{e.stopPropagation();const open=menu.hidden;this.closeMenus();menu.hidden=!open;button.setAttribute('aria-expanded',String(open));if(open)menu.querySelector('button').focus();};
        menu.querySelectorAll('[data-slice-mode]').forEach(item=>item.onclick=()=>{this.modes[level]=item.dataset.sliceMode;this.closeMenus();this.render();this.callbacks.render();button.focus();});
      }
      document.addEventListener('pointerdown',e=>{if(!e.target.closest('.slice-split,.preview-choice'))this.closeMenus();});
      document.addEventListener('keydown',e=>{if(e.key==='Escape')this.closeMenus();});
      this.render();
    }
    closeMenus(){for(const level of [1,2]){$('slice-options-'+level).hidden=true;$('slice-menu-'+level).setAttribute('aria-expanded','false');$('preview-options-'+level).hidden=true;$(level===1?'view-preview':'view-secondary').setAttribute('aria-expanded','false');}}
    restore(doc,preserveSelection=false){
      for(const ctx of this.contexts.values())ctx.data.reader?.close();this.contexts.clear();
      this.state=copy(doc?.slice?.schemes||{schema:'snowglass.slice-schemes.v1',current:{},alternatives:[]});
      if(this.state.schema!=='snowglass.slice-schemes.v1'||!Array.isArray(this.state.alternatives))throw Error('切片方案格式不兼容');
      if(!preserveSelection)this.selected={1:'current',2:'current',...doc?.view?.schemes};
      for(const level of [1,2])if(this.selected[level]!=='current'&&!this.state.alternatives.some(r=>r.level===level&&r.id===this.selected[level]))this.selected[level]='current';
      this.render();
    }
    snapshot(){return copy(this.state);}
    record(level){return this.state.alternatives.find(r=>r.level===level&&r.id===this.selected[level])||null;}
    context(level){
      const record=this.record(level);if(!record)return {model:this.model,data:this.data,record:null};
      if(!this.contexts.has(record.id)){const model=new UXModel.Model(this.model.topo,this.model.provenance);model.load(record.model);this.contexts.set(record.id,{model,data:new UXData.Data(copy(record.primary)),record});}
      return this.contexts.get(record.id);
    }
    label(level){return this.modes[level]==='new'?(level===1?'一级另切片为':'二级另切片为'):(level===1?'一级切片':'二级切片');}
    render(){for(const level of [1,2]){
      const values=[['current','当前工作稿'],...this.state.alternatives.filter(r=>r.level===level).map(r=>[r.id,r.name+(r.status==='partial'?'（部分完成）':'')])];
      const menu=$('preview-options-'+level);menu.replaceChildren(...values.map(([value,text])=>{const item=document.createElement('button');item.type='button';item.dataset.scheme=value;item.textContent=text;item.setAttribute('role','menuitemradio');item.setAttribute('aria-checked',String(value===this.selected[level]));item.onclick=()=>{this.selected[level]=value;this.closeMenus();this.render();this.callbacks.changed(level);};return item;}));
      const selectedText=values.find(([value])=>value===this.selected[level])?.[1]||'当前工作稿';
      const preview=$(level===1?'view-preview':'view-secondary');preview.title=selectedText+'；点击展开平行方案，属性与导出仍属于当前工作稿';
      const caption=$('preview-scheme-caption-'+level);caption.textContent=selectedText;caption.title=selectedText;
      $('slice-options-'+level).querySelectorAll('[data-slice-mode]').forEach(b=>b.setAttribute('aria-checked',String(b.dataset.sliceMode===this.modes[level])));
    }}
    busy(value){for(const level of [1,2])$('slice-menu-'+level).disabled=value;}
    async name(level){
      const dialog=$('scheme-dialog'),input=$('scheme-name'),note=$('scheme-note');input.value='';note.textContent='保留当前工作稿，生成冻结的平行备选。';
      $('scheme-title').textContent=(level===1?'一级':'二级')+'另切片为';dialog.returnValue='';dialog.showModal();input.focus();
      return new Promise(resolve=>{
        $('scheme-ok').onclick=()=>{const value=input.value.trim();if(!value||value.length>80){note.textContent='请输入1–80个字符的方案名';return;}
          if(this.state.alternatives.some(r=>r.level===level&&r.name.toLocaleLowerCase()===value.toLocaleLowerCase())){note.textContent='该级已有同名方案，请换一个名字';return;}dialog.close('ok');};
        dialog.addEventListener('close',()=>resolve(dialog.returnValue==='ok'?input.value.trim():null),{once:true});
      });
    }
    async target(level){
      const mode=this.modes[level],name=mode==='new'?await this.name(level):'当前工作稿';if(name===null)return null;
      const model=new UXModel.Model(this.model.topo,this.model.provenance);model.restore(this.model.snapshot());
      const scope=$('slice-scope').value,roots=scope==='selected'?this.callbacks.selected():['work'];
      const scope_ids=[...new Set(roots.flatMap(id=>[id,...model.descendants(id)]))],geometries={};
      for(const item of UXProduction.catalog(model,['work'])){
        if(item.kind==='weight')geometries[item.id]={geometry:UXData.cellGeometry(item.id,model).description};
        else if(item.kind==='box')geometries[item.id]={geometry:UXProduction.geometry(new THREE.Matrix4().fromArray(item.matrix),model.cellSize(item.owner)),matrix:item.matrix};
        else{const source=await UXProduction.source(model,this.data,item);geometries[item.id]={geometry:source.geometry,matrix:source.matrix};}
      }
      return {id:'scheme-'+crypto.randomUUID().replaceAll('-',''),level,mode,name,scope,scope_ids,model:model.snapshot(),primary:this.data.snapshot(),geometries,
        l2Signatures:copy(this.callbacks.signatures?.(model)||{})};
    }
    async completed(status){
      const project=await this.callbacks.project();this.restore(project.document,true);
      const target=status.scheme_target,record=target.mode==='new'?this.state.alternatives.find(r=>r.id===target.id):this.state.current[target.level];
      if(!record)throw Error('任务已结束，但方案尚未发布；完成缓存保留');
      if(target.mode==='replace'&&target.level===1)this.data.restore(record.primary);
      if(target.level===2){
        // 旧服务只发布权重签名：成功文字用方案冻结模型补齐，不读取用户任务期间的新值。
        const frozen=new UXModel.Model(this.model.topo,this.model.provenance);frozen.restore(record.model);
        const signatures=this.callbacks.signatures?.(frozen)||{},scope=new Set(record.scope_ids);
        record.l2Signatures||={};
        const successful=status.result?.versions||(record.secondary||[]).filter(ref=>record.scope==='work'||scope.has(ref.owner));
        for(const ref of successful)if(ref.kind==='glyph'&&typeof signatures[ref.owner]==='string')record.l2Signatures[ref.owner]=signatures[ref.owner];
        if(target.mode==='replace')this.callbacks.restoreSignatures(record.l2Signatures);
      }
      this.selected[target.level]=target.mode==='new'?record.id:'current';this.render();await this.callbacks.changed(target.level);return record;
    }
  }
  window.UXSliceSchemes=Schemes;
})();
