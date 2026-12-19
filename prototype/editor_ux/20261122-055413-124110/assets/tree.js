/* 对象树只改变操作归属，源层号／张量身份不变。 */
(() => {
  'use strict';
  class Tree {
    constructor(model,data,select,reparent,options={}){this.model=model;this.data=data;this.select=select;this.reparent=reparent;this.onChange=options.onChange||(()=>{});this.onContext=options.onContext||(()=>{});this.open=new Set(['project']);this.groupOpen=new Set();this.sections=new Set();this.selected=[];this.flat=[];this.anchor=null;this.anchorKey=null;this.activeKey=null;this.reveal=false;
      this.element=document.getElementById(options.element||'tree');this.search=document.getElementById(options.search||'tree-search');this.search.oninput=()=>this.render();this.rebuild();}
    // 并列子树只引用节点 id；操作父级仍由 Model 管理，不能为显示而复制或迁移节点。
    rebuild(){
      const M=this.model,isGroup=n=>['group','labelGroup'].includes(n?.type),sources=new Map([...M.topo.blocks,...(M.topo.geometry_only||[])].map(b=>[b.id,b]));
      this.parents=new Map();this.childIds=new Map();this.rootIds=[];
      for(const n of M.nodes.values()){
        if(isGroup(n)||['annotationRoot','label'].includes(n.type))continue;
        let parent=n.parent;
        if(n.type==='block'){
          const b=sources.get(n.sourceId),vision=n.id.startsWith('V');
          parent=vision?(Number.isInteger(b?.vlayer)?'vlayer-'+b.vlayer:'vision'):(Number.isInteger(b?.layer)?'layer-'+b.layer:'text');
        }else if(n.type==='layer')parent=n.id.startsWith('vlayer-')?'vision':'text';
        else while(isGroup(M.nodes.get(parent)))parent=M.nodes.get(parent).parent;
        this.parents.set(n.id,parent);
      }
      for(const [id,parent] of this.parents){
        if(parent===null||!this.parents.has(parent)){this.rootIds.push(id);continue;}
        if(!this.childIds.has(parent))this.childIds.set(parent,[]);this.childIds.get(parent).push(id);
      }
      // 显示条目与模型节点分开：同一 id 可出现在不同子树，模型及操作父级仍只有一份。
      this.entries=new Map();this.entryChildren=new Map();
      const put=(n,view,parent,section=false,virtual=false)=>{const key=view+':'+n.id;
        this.entries.set(key,{key,id:n.id,n,view,parent,section,virtual});
        if(parent){if(!this.entryChildren.has(parent))this.entryChildren.set(parent,[]);this.entryChildren.get(parent).push(key);}return key;};
      const visit=(id,view,parent,children)=>{const n=M.nodes.get(id);if(!n)return;const section=parent==='main:project'&&['work','refs'].includes(id),key=put(n,view,parent,section);children(id).forEach(child=>visit(child,view,key,children));};
      const project=put(M.nodes.get('project'),'main',null);put(M.nodes.get('global'),'main',project);
      const source=id=>this.childIds.get(id)||[];
      [...source('project'),...this.rootIds.filter(id=>id!=='project')].filter(id=>id!=='global').forEach(id=>visit(id,'ownership',project,source));
      const labels=put({...M.nodes.get('annotations'),name:'文本标签树'},'labels',project,true);
      const groups=put({id:'$groups',name:'组树',type:'section',overrides:{}},'groups',project,true,true);
      const actual=id=>M.children(id).map(n=>n.id);
      [...M.nodes.values()].filter(n=>n.type==='group'&&!M.ancestors(n.id).some(id=>isGroup(M.nodes.get(id)))).forEach(n=>visit(n.id,'groups',groups,actual));
      actual('annotations').forEach(id=>visit(id,'labels',labels,actual));
    }
    ancestors(id){const out=[];let p=this.parents?.get(id);while(p){out.push(p);p=this.parents.get(p);}return out;}
    entryAncestors(key){const out=[];let parent=this.entries.get(key)?.parent;while(parent){out.push(parent);parent=this.entries.get(parent)?.parent;}return out;}
    openState(entry){return entry.section&&!['work','refs'].includes(entry.id)?this.sections:entry.view==='groups'?this.groupOpen:this.open;}
    openId(entry){return entry.section&&!['work','refs'].includes(entry.id)?entry.view:entry.id;}
    expand(key){const entry=this.entries.get(key);if(entry)this.openState(entry).add(this.openId(entry));}
    toggle(key){const entry=this.entries.get(key),state=this.openState(entry),id=this.openId(entry);state.has(id)?state.delete(id):state.add(id);this.render();this.onChange();}
    setAnchor(id){this.anchor=id||null;if(!id){this.anchorKey=null;return;}const active=this.entries.get(this.activeKey);this.anchorKey=active&&active.id===id?active.key:[...this.entries.values()].find(e=>e.id===id&&e.view===active?.view)?.key||[...this.entries.values()].find(e=>e.id===id)?.key||null;}
    selectionTargets(ids,view='ownership'){
      if(view!=='ownership')return ids;
      const M=this.model,leaves=id=>['block','ghost','label'].includes(M.nodes.get(id)?.type)?[id]:(this.childIds.get(id)||[]).flatMap(leaves);
      return [...new Set(ids.flatMap(id=>{
        if(!['root','tower','layer'].includes(M.nodes.get(id)?.type))return [id];
        const displayed=leaves(id),actual=new Set(M.leaves([id]));
        // 原始层在打组后仍显示它的源成员；点击时选这些真实 id，不能只选已空的操作父级。
        return displayed.length===actual.size&&displayed.every(child=>actual.has(child))?[id]:displayed;
      }))];
    }
    render(){
      const M=this.model,query=this.search.value.trim().toLowerCase(),shown=new Set();this.rebuild();
      if(query)for(const [key,{n}] of this.entries){const source=M.topo.blocks.find(b=>b.id===n.sourceId);if((n.id+' '+n.name+' '+JSON.stringify(source?.tensors||[])+' '+(n.data?.members||[]).join(' ')).toLowerCase().includes(query)){shown.add(key);this.entryAncestors(key).forEach(key=>shown.add(key));}}
      const scroll=this.element.scrollTop,focused=document.activeElement?.closest('.tree-row')?.dataset.key;this.element.textContent='';this.flat=[];this.rowKeys=[];
      const append=(key,depth)=>{
        if(query&&!shown.has(key))return;const entry=this.entries.get(key),{id,n,view,virtual}=entry,children=this.entryChildren.get(key)||[],row=document.createElement('div');
        if(!virtual)this.flat.push(id);this.rowKeys.push(key);
        row.className='tree-row'+(entry.section?' tree-section':'')+(this.selected.includes(id)?' selected':'')+(!virtual&&!M.active(id)?' is-hidden':'');if(!virtual)row.dataset.id=id;row.dataset.key=key;row.dataset.view=view;if(entry.section)row.dataset.section=['work','refs'].includes(id)?id:view;row.setAttribute('role','treeitem');if(!virtual)row.setAttribute('aria-selected',String(this.selected.includes(id)));row.setAttribute('aria-level',String(depth+1));row.tabIndex=this.selected.includes(id)||id==='project'?0:-1;row.style.paddingLeft=depth*13+'px';
        const expanded=query||this.openState(entry).has(this.openId(entry));if(children.length||entry.section)row.setAttribute('aria-expanded',String(!!expanded));
        const disclose=document.createElement('button');disclose.className='disclose';disclose.textContent=children.length||entry.section?(expanded?'▾':'▸'):'';disclose.tabIndex=-1;disclose.setAttribute('aria-label','展开／折叠 '+n.name);
        disclose.onclick=e=>{e.stopPropagation();this.toggle(key);};row.append(disclose);
        const state=document.createElement('span');state.className='tree-state'+(n.type==='block'&&this.data.groups.has(n.sourceId)?' real':'');state.title=n.type==='block'?(this.data.groups.has(n.sourceId)?'已有真实统计缓存':'未计算／权重未收录'):n.type;row.append(state);
        const name=document.createElement('span');name.className='tree-name';name.textContent=n.name;name.title=n.id;row.append(name);
        if(['global','group','ghost','annotationRoot','labelGroup','label'].includes(n.type)){const tag=document.createElement('span');tag.className='tree-kind';tag.textContent={global:'全局',group:'组',ghost:'毛坯',annotationRoot:'标注',labelGroup:'标签组',label:'字'}[n.type];row.append(tag);}
        if(!virtual&&!M.active(id)){const tag=document.createElement('span');tag.className='tree-kind';tag.textContent='隐';tag.title='已隐藏：不显示、不切片、不导出';row.append(tag);}
        const count=Object.keys(n.overrides).length;if(count||M.primaryGhost===id){const tag=document.createElement('span');tag.className='tree-badge';tag.textContent=M.primaryGhost===id?'主参照':count+'项覆盖';row.append(tag);}
        const choose=e=>{e.stopPropagation();if(virtual){this.toggle(key);return;}this.activeKey=key;this.reveal=true;const mode=e.ctrlKey||e.metaKey?'toggle':e.shiftKey?'range':'replace';this.select(mode==='range'?[id]:this.selectionTargets([id],view),mode,this);};row.onclick=choose;row.ondblclick=()=>{if(!virtual)this.toggle(key);};
        row.oncontextmenu=e=>{e.preventDefault();if(!virtual&&this.selected.includes(id))this.onContext(e,id);};
        row.draggable=!virtual&&!['project','global','work','text','vision','refs','annotations'].includes(id);
        row.ondragstart=e=>{e.dataTransfer.setData('text/plain',JSON.stringify(M.roots(this.selectionTargets(this.selected.includes(id)?this.selected:[id],view))));e.dataTransfer.effectAllowed='move';};
        row.ondragover=e=>{if(['root','tower','layer','group','reference','annotationRoot','labelGroup'].includes(n.type)){e.preventDefault();row.classList.add('dragover');}};
        row.ondragleave=()=>row.classList.remove('dragover');row.ondrop=e=>{e.preventDefault();row.classList.remove('dragover');if(virtual)return;try{this.reparent(JSON.parse(e.dataTransfer.getData('text/plain')),id);}catch(error){document.getElementById('status').textContent=error.message;}};
        row.onkeydown=e=>{const rows=[...this.element.querySelectorAll('.tree-row')],i=rows.indexOf(row);if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();rows[Math.max(0,Math.min(rows.length-1,i+(e.key==='ArrowDown'?1:-1)))].focus();}
          if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(e);}if(e.key==='ArrowRight'){e.preventDefault();this.expand(key);this.render();this.onChange();}if(e.key==='ArrowLeft'){e.preventDefault();this.openState(entry).delete(this.openId(entry));this.render();this.onChange();}};
        this.element.append(row);if(children.length&&expanded)children.forEach(child=>append(child,depth+1));
      };append('main:project',0);
      if(!this.rowKeys.length){const note=document.createElement('p');note.className='tree-empty';note.textContent='没有匹配对象';this.element.append(note);}
      this.element.scrollTop=scroll;if(focused)this.element.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
    }
    selection(ids){this.selected=ids;this.rebuild();if(ids.length&&!ids.includes(this.anchor))this.setAnchor(ids[0]);if(this.reveal)this.revealEntries(ids);this.render();if(ids.length===1&&this.reveal){const active=this.entries.get(this.activeKey),selector=active?.id===ids[0]?`[data-key="${CSS.escape(active.key)}"]`:`[data-id="${CSS.escape(ids[0])}"]`;this.element.querySelector(selector)?.scrollIntoView({block:'nearest'});}}
    revealEntries(ids){for(const [key,entry] of this.entries)if(ids.includes(entry.id))this.entryAncestors(key).forEach(key=>this.expand(key));}
    revealTo(ids){this.reveal=true;this.rebuild();this.revealEntries(ids);this.render();}
    rangeTo(id){const a=this.rowKeys.indexOf(this.anchorKey),b=this.rowKeys.indexOf(this.activeKey);if(a<0||b<0)return [id];return [...new Set(this.rowKeys.slice(Math.min(a,b),Math.max(a,b)+1).flatMap(key=>{const e=this.entries.get(key);return e.virtual?[]:this.selectionTargets([e.id],e.view);}))];}
  }
  window.UXTree=Tree;
})();
