/* 对象树只改变操作归属，源层号／张量身份不变。 */
(() => {
  'use strict';
  class Tree {
    constructor(model,data,select,reparent,options={}){this.model=model;this.data=data;this.select=select;this.reparent=reparent;this.view=options.view||'ownership';this.onChange=options.onChange||(()=>{});this.open=new Set();this.selected=[];this.flat=[];this.anchor=null;this.reveal=false;
      this.element=document.getElementById(options.element||'tree');this.search=document.getElementById(options.search||'tree-search');this.search.oninput=()=>this.render();}
    // 两个视图只引用节点 id；操作父级仍由 Model 管理，不能为显示而复制或迁移节点。
    rebuild(){
      const M=this.model,isGroup=n=>['group','labelGroup'].includes(n?.type),sources=new Map([...M.topo.blocks,...(M.topo.geometry_only||[])].map(b=>[b.id,b]));
      this.parents=new Map();this.childIds=new Map();this.rootIds=[];
      if(this.view==='groups'){
        const roots=[...M.nodes.values()].filter(n=>isGroup(n)&&!M.ancestors(n.id).some(id=>isGroup(M.nodes.get(id))));
        const add=(id,parent)=>{this.parents.set(id,parent);M.children(id).forEach(n=>add(n.id,id));};
        roots.forEach(n=>add(n.id,null));
      }else{
        for(const n of M.nodes.values()){
          if(isGroup(n))continue;
          let parent=n.parent;
          if(n.type==='block'){
            const b=sources.get(n.sourceId),vision=n.id.startsWith('V');
            parent=vision?(Number.isInteger(b?.vlayer)?'vlayer-'+b.vlayer:'vision'):(Number.isInteger(b?.layer)?'layer-'+b.layer:'text');
          }else if(n.type==='layer')parent=n.id.startsWith('vlayer-')?'vision':'text';
          else if(n.type==='label')parent='annotations';
          else while(isGroup(M.nodes.get(parent)))parent=M.nodes.get(parent).parent;
          this.parents.set(n.id,parent);
        }
      }
      for(const [id,parent] of this.parents){
        if(parent===null||!this.parents.has(parent)){this.rootIds.push(id);continue;}
        if(!this.childIds.has(parent))this.childIds.set(parent,[]);this.childIds.get(parent).push(id);
      }
    }
    ancestors(id){const out=[];let p=this.parents?.get(id);while(p){out.push(p);p=this.parents.get(p);}return out;}
    selectionTargets(ids){
      if(this.view!=='ownership')return ids;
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
      if(query)for(const id of this.parents.keys()){const n=M.nodes.get(id),source=M.topo.blocks.find(b=>b.id===n.sourceId);if((n.id+' '+n.name+' '+JSON.stringify(source?.tensors||[])+' '+(n.data?.members||[]).join(' ')).toLowerCase().includes(query)){shown.add(n.id);this.ancestors(n.id).forEach(id=>shown.add(id));}}
      const scroll=this.element.scrollTop;this.element.textContent='';this.flat=[];
      const append=(id,depth)=>{
        if(query&&!shown.has(id))return;const n=M.nodes.get(id),children=(this.childIds.get(id)||[]).map(id=>M.nodes.get(id)),row=document.createElement('div');
        this.flat.push(id);
        row.className='tree-row'+(this.selected.includes(id)?' selected':'');row.dataset.id=id;row.setAttribute('role','treeitem');row.setAttribute('aria-selected',String(this.selected.includes(id)));row.setAttribute('aria-level',String(depth+1));row.tabIndex=this.selected.includes(id)?0:-1;row.style.paddingLeft=depth*13+'px';
        const expanded=query||this.open.has(id);if(children.length)row.setAttribute('aria-expanded',String(!!expanded));
        const disclose=document.createElement('button');disclose.className='disclose';disclose.textContent=children.length?(expanded?'▾':'▸'):'';disclose.tabIndex=-1;disclose.setAttribute('aria-label','展开／折叠 '+n.name);
        disclose.onclick=e=>{e.stopPropagation();if(this.open.has(id))this.open.delete(id);else this.open.add(id);this.render();this.onChange();};row.append(disclose);
        const state=document.createElement('span');state.className='tree-state'+(n.type==='block'&&this.data.groups.has(n.sourceId)?' real':'');state.title=n.type==='block'?(this.data.groups.has(n.sourceId)?'已有真实统计缓存':'未计算／权重未收录'):n.type;row.append(state);
        const name=document.createElement('span');name.className='tree-name';name.textContent=n.name;name.title=n.id;row.append(name);
        if(['global','group','ghost','annotationRoot','labelGroup','label'].includes(n.type)){const tag=document.createElement('span');tag.className='tree-kind';tag.textContent={global:'全局',group:'组',ghost:'毛坯',annotationRoot:'标注',labelGroup:'标签组',label:'字'}[n.type];row.append(tag);}
        const count=Object.keys(n.overrides).length;if(count||M.primaryGhost===id){const tag=document.createElement('span');tag.className='tree-badge';tag.textContent=M.primaryGhost===id?'主参照':count+'项覆盖';row.append(tag);}
        row.onclick=e=>{e.stopPropagation();this.reveal=true;const mode=e.ctrlKey||e.metaKey?'toggle':e.shiftKey?'range':'replace';this.select(mode==='range'?[id]:this.selectionTargets([id]),mode,this);};row.ondblclick=()=>{this.open.has(id)?this.open.delete(id):this.open.add(id);this.render();this.onChange();};
        row.draggable=!['project','global','work','text','vision','refs','annotations'].includes(id);
        row.ondragstart=e=>{e.dataTransfer.setData('text/plain',JSON.stringify(M.roots(this.selectionTargets(this.selected.includes(id)?this.selected:[id]))));e.dataTransfer.effectAllowed='move';};
        row.ondragover=e=>{if(['root','tower','layer','group','reference','annotationRoot','labelGroup'].includes(n.type)){e.preventDefault();row.classList.add('dragover');}};
        row.ondragleave=()=>row.classList.remove('dragover');row.ondrop=e=>{e.preventDefault();row.classList.remove('dragover');try{this.reparent(JSON.parse(e.dataTransfer.getData('text/plain')),id);}catch(error){document.getElementById('status').textContent=error.message;}};
        row.onkeydown=e=>{const rows=[...this.element.querySelectorAll('.tree-row')],i=rows.indexOf(row);if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();rows[Math.max(0,Math.min(rows.length-1,i+(e.key==='ArrowDown'?1:-1)))].focus();}
          if(e.key==='Enter'||e.key===' '){e.preventDefault();this.select(e.shiftKey?[id]:this.selectionTargets([id]),e.shiftKey?'range':(e.ctrlKey||e.metaKey)?'toggle':'replace',this);}if(e.key==='ArrowRight'){this.open.add(id);this.render();this.onChange();}if(e.key==='ArrowLeft'){this.open.delete(id);this.render();this.onChange();}};
        this.element.append(row);if(children.length&&expanded)children.forEach(c=>append(c.id,depth+1));
      };this.rootIds.forEach(id=>append(id,0));
      if(!this.flat.length){const note=document.createElement('p');note.className='tree-empty';note.textContent=query?'没有匹配对象':'还没有组；在归属树或视口多选后打组。';this.element.append(note);}
      this.element.scrollTop=scroll;
    }
    selection(ids){this.selected=ids;this.rebuild();if(ids.length&&!ids.includes(this.anchor))this.anchor=ids.find(id=>this.parents.has(id))||null;if(this.reveal)ids.forEach(id=>this.ancestors(id).forEach(a=>this.open.add(a)));this.render();if(ids.length===1&&this.reveal)this.element.querySelector(`[data-id="${CSS.escape(ids[0])}"]`)?.scrollIntoView({block:'nearest'});}
    revealTo(ids){this.reveal=true;this.rebuild();ids.forEach(id=>this.ancestors(id).forEach(a=>this.open.add(a)));this.render();}
    rangeTo(id){const a=this.flat.indexOf(this.anchor),b=this.flat.indexOf(id);if(a<0||b<0)return [id];return this.flat.slice(Math.min(a,b),Math.max(a,b)+1);}
  }
  window.UXTree=Tree;
})();
