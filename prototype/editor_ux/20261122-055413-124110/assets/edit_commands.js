/* 常驻单行 CLI：工具栏每条按钮就是一条命令，命令内只推进当前命令的下一步，Esc 取消。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),commands=UXEditActions.commands;
  class Commands {
    constructor(model,scene,callbacks){this.model=model;this.scene=scene;this.callbacks=callbacks;this.geometry=new UXEditGeometry.Geometry(scene);this.active=false;this.plane='xy';this.id=null;this.input='';this.inputDirty=false;this.inputSource=null;this.error='';this.paramPath=[];this.ids=[];this.hover=null;this.measurePoint=null;scene.commandTool=this;
      this.toolbar=$('edit-tools');this.cli=$('edit-cli');this.mount();this.render();const canvas=scene.renderer.domElement;
      scene.element.addEventListener('pointerdown',e=>this.pointer(e,'down'),true);scene.element.addEventListener('pointermove',e=>this.pointer(e,'move'),true);scene.element.addEventListener('pointerup',e=>this.pointer(e,'up'),true);
      scene.element.addEventListener('pointercancel',()=>{this.drag=null;$('marquee').hidden=true;});
      document.addEventListener('keydown',e=>this.key(e),true);
      document.addEventListener('click',e=>{if(this.active&&e.target.closest?.('.file-actions,.slice-actions,.tree-actions,.header-actions,#object-context-menu')){e.preventDefault();e.stopImmediatePropagation();this.callbacks.message('按 Esc 取消当前编辑命令后再操作。');}},true);
      document.addEventListener('pointerdown',e=>{if(!e.target.closest?.('#edit-tools'))this.closeMenus();});
      canvas.addEventListener('dblclick',e=>{if(this.active||this.scene.previewReadOnly)return;const id=scene.pick(e,true);if(model.nodes.get(id)?.type==='label'){e.preventDefault();this.editText(id);}});
      $('tree').addEventListener('dblclick',e=>{if(this.active||this.scene.previewReadOnly)return;const selected=this.callbacks.selected(),id=e.target.closest?.('[data-id]')?.dataset.id||(selected.length===1?selected[0]:null);if(model.nodes.get(id)?.type==='label'){e.preventDefault();e.stopImmediatePropagation();this.editText(id);}},true);
      $('text-edit-cancel').onclick=()=>$('text-edit-dialog').close();$('text-edit-save').onclick=()=>{try{model.setLabelText(this.editId,$('text-edit-content').value);$('text-edit-dialog').close();}catch(e){$('text-edit-error').textContent=e.message;}};
    }
    mount(){this.toolbar.replaceChildren();UXEditActions.toolbar.forEach((family,i)=>{const host=document.createElement('div');host.className='edit-split';const main=document.createElement('button'),arrow=document.createElement('button'),menu=document.createElement('div');
        const mainName=family.label||commands[family.main].name;main.textContent=mainName;main.title=commands[family.main].name;main.type=arrow.type='button';arrow.textContent='▾';arrow.className='edit-arrow';arrow.setAttribute('aria-label',mainName+' 相关命令');arrow.setAttribute('aria-haspopup','menu');arrow.setAttribute('aria-expanded','false');menu.id='edit-menu-'+i;arrow.setAttribute('aria-controls',menu.id);menu.className='menu';menu.setAttribute('role','menu');menu.hidden=true;
        main.onclick=()=>this.start(family.main);arrow.onclick=()=>{const open=menu.hidden;this.closeMenus();menu.hidden=!open;arrow.setAttribute('aria-expanded',String(open));};
        for(const id of family.items){const b=document.createElement('button');b.type='button';b.dataset.command=id;b.textContent=commands[id].name;b.setAttribute('role','menuitem');b.onclick=()=>this.start(id);menu.append(b);}host.append(main,arrow,menu);this.toolbar.append(host);
      });}
    closeMenus(){this.toolbar.querySelectorAll('.menu').forEach(m=>m.hidden=true);this.toolbar.querySelectorAll('.edit-arrow').forEach(b=>b.setAttribute('aria-expanded','false'));}
    activate(){if(this.active)this.cancel(false);if(this.scene.previewReadOnly){this.callbacks.message('当前预览为冻结方案；请先选择当前工作稿，再启动编辑工具。');return false;}
      if(this.model.gesture){this.callbacks.message('请先结束当前拖动，再启动编辑工具。');return false;}
      this.saved=this.callbacks.selected().slice();this.active=true;$('hover-card').hidden=true;this.scene.gumball.detach();this.scene.boxStart=null;this.scene.down=null;this.scene.element.dataset.editCommand='active';document.querySelector('.property-panel').inert=true;this.callbacks.select([]);return true;}
    start(id){const definition=commands[id];if(!definition)return;if(!this.activate())return;this.closeMenus();this.plane='xy';this.id=id;this.definition=definition;this.index=0;this.values={...definition.defaults};this.paramPath=[];this.drag=null;
      definition.init?.(this);this.resetStep();if(id==='show')this.geometry.reveal(this.model);this.render();}
    steps(){return typeof this.definition.steps==='function'?this.definition.steps(this):this.definition.steps;}
    step(){return this.id?this.steps()[this.index]:{type:'command',prompt:'命令:'};}
    resetStep(){this.ids=[];this.input=this.step().value??'';this.inputDirty=false;this.inputSource=null;this.hover=null;this.measurePoint=null;this.error='';}
    invalidateGeometryInput(keepTyped){
      if(!keepTyped||this.inputSource!=='keyboard'){this.input='';this.inputSource=null;this.inputDirty=false;}
      this.hover=null;this.measurePoint=null;this.error='';
    }
    get parameter(){return this.paramPath.at(-1);}
    paramValue(node){return node.get?node.get(this):this.values[node.key];}
    paramChoices(node){return typeof node.choices==='function'?node.choices(this):node.choices;}
    paramLabel(node){return node.display?.(this)??this.paramChoices(node)?.find(([v])=>v===this.paramValue(node))?.[1]??this.paramValue(node);}
    enterParam(node){if(this.drag)return;this.paramPath.push({node,draft:node.input?String(this.paramValue(node)):'',error:''});this.render();}
    leaveParam(){this.paramPath.pop();this.render();}
    acceptParam(value){const frame=this.parameter;if(!frame)return;const {node}=frame;
      try{node.validate?.(value);if(node.set)node.set(this,value);else this.values[node.key]=value;}
      catch(e){frame.error=e.message;this.errorElement.textContent=frame.error;return;}
      this.leaveParam();
    }
    submitParam(){const frame=this.parameter;if(!frame)return;
      if(!frame.node.input){
        if(this.paramChoices(frame.node))this.acceptParam(this.paramValue(frame.node));else this.leaveParam();
        return;
      }
      const raw=frame.draft,value=frame.node.input==='number'?Number(raw):raw;
      if(!raw.trim()||(typeof value==='number'&&!Number.isFinite(value))){frame.error=frame.node.input==='number'?'请输入有效数值':'请输入内容';this.errorElement.textContent=frame.error;return;}
      this.acceptParam(value);
    }
    current(strict=false){const s=this.step();try{
        if(s.type==='objects')return this.ids.slice();if(s.type==='params')return null;
        if(s.type==='text'){if(!this.input.trim())throw Error('请输入内容');return this.input;}
        if(!this.input.trim()){if(strict)throw Error('尚未指定');return null;}
        if(s.type==='point')return UXEditGeometry.vector(this.input);
        if(s.type==='scalar'){
          if(/[,，;；]/.test(this.input)){const p=UXEditGeometry.vector(this.input),base=s.base?.(this)||this.values.center||[0,0,0];if(s.axis!==undefined){const i=typeof s.axis==='function'?s.axis(this):s.axis,n=(p[i]-base[i])*(s.factor||1);return s.signed?n:Math.abs(n);}this.measurePoint=p.slice();return new THREE.Vector3(...p).distanceTo(new THREE.Vector3(...base));}
          return UXEditGeometry.scalar(this.input,!s.signed);
        }return null;
      }catch(e){if(strict)throw e;return null;}}
    next(){if(!this.active||this.parameter)return;try{const s=this.step(),v=this.current(true);
        if(s.type==='objects'&&!v.length)throw Error('未选择对象');if(s.type==='scalar'&&(!Number.isFinite(v)||v===0||!s.signed&&v<0))throw Error(s.signed?'高度须为非零数值':'尺寸须为正数');
        if(s.type==='text'&&v.length>80)throw Error('文字或组名不能超过80个字符');
        if(s.key)this.values[s.key]=this.definition.accept?.(this,s,v)??v;
        if(this.index===this.steps().length-1){const result=this.definition.apply(this);this.finish(Array.isArray(result)?result:result?[result]:[]);return;}
        this.index++;this.resetStep();this.callbacks.select([]);this.render();
      }catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    close(ids){this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.drag=null;$('marquee').hidden=true;this.scene.orbit.enabled=true;
      this.id=null;this.definition=null;this.paramPath=[];this.resetStep();this.callbacks.select(ids);this.scene.syncPivot();this.render();}
    finish(ids){const name=this.definition.name;this.close(ids);this.callbacks.message(name+' 已完成');}
    cancel(report=true){if(!this.active)return;this.close(this.saved.filter(id=>this.model.nodes.has(id)));if(report)this.callbacks.message('已取消，未修改对象。');}
    selectionId(id){const d=this.definition;
      if(!this.model.nodes.has(id)||d.selectable?.(this,id)===false)return null;
      const mapped=d.map?.(this,id)||id;
      return this.model.nodes.has(mapped)&&d.selectable?.(this,mapped)!==false&&d.eligible(this,mapped)?mapped:null;
    }
    offer(ids,mode='add'){if(!this.active||this.parameter||this.step().type!=='objects')return false;const s=this.step();
      const valid=[...new Set(ids.map(id=>this.selectionId(id)).filter(id=>id!==null))];
      if(ids.length&&!valid.length){this.error='对象不适用于当前步骤';this.errorElement.textContent=this.error;return false;}
      if(s.single)this.ids=mode==='remove'?[]:valid.slice(-1);else{const set=new Set(this.ids);valid.forEach(id=>mode==='remove'||mode==='toggle'&&set.has(id)?set.delete(id):set.add(id));this.ids=[...set];}
      this.error='';this.callbacks.select(this.ids);this.readout();return true;}
    pickIds(text){const tokens=text.trim().split(/[,，;；]+/).map(v=>v.trim()).filter(Boolean),ids=[];for(const token of tokens){const matches=[...this.model.nodes.values()].filter(n=>n.id===token||n.name===token);if(matches.length!==1)throw Error('对象名不唯一或不存在：'+token);ids.push(matches[0].id);}return this.offer(ids);}
    advance(){if(this.parameter||this.drag)return;try{if(!this.active){this.executeInput();return;}if(this.step().type==='objects'&&this.input.trim()&&!this.pickIds(this.input))return;this.next();}catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    executeInput(){const raw=this.input.trim();if(!raw)return;const key=raw.toLowerCase(),id=Object.keys(commands).find(id=>id===key||commands[id].name===raw||(commands[id].aliases||[]).some(a=>a.toLowerCase()===key));if(!id)throw Error('未知命令：'+raw);this.start(id);}
    link(container,label,fn){const b=document.createElement('button');b.type='button';b.className='edit-cli-link';b.textContent=label;b.onclick=fn;container.append(b);return b;}
    renderParams(container,nodes){for(const node of nodes){
      const host=document.createElement('span'),label=this.paramLabel(node);host.className='edit-cli-node';host.append(node.label+'（');
      const button=this.link(host,String(label),()=>this.enterParam(node));button.setAttribute('aria-label',`${node.label}：${label}`);host.append('）');container.append(host);
    }}
    makeInput(label,value,update){const input=document.createElement('input');input.className='edit-cli-input';input.autocomplete='off';input.setAttribute('aria-label',label);input.value=value;input.oninput=()=>update(input.value);return input;}
    renderParam(frame,prompt,options){const {node}=frame;
      const hint=node.input?'输入'+(node.input==='number'?'数值':'内容')+'，Enter接受并返回上一级。':node.children?'点选要调整的参数；Enter返回上一级。':'选值或Enter沿用当前值，返回上一级。';
      prompt.textContent=this.paramPath.map(f=>f.node.label).join(' / ')+'： '+hint;
      if(node.children)this.renderParams(options,node.children);
      for(const [value,label] of this.paramChoices(node)||[]){const button=this.link(options,label,()=>this.acceptParam(value));if(value===this.paramValue(node))button.setAttribute('aria-current','true');}
      let input=null;
      if(node.input){input=this.makeInput(node.label,frame.draft,value=>{frame.draft=value;frame.error='';this.errorElement.textContent='';});
        if(node.input==='number')input.inputMode='decimal';options.append(input);}
      this.link(options,'返回',()=>this.leaveParam());return input;
    }
    readout(){if(!this.active||!this.id)return;const s=this.step();let text='';this.readoutElement.title='';
      if(s.type==='objects'){text=this.ids.length?'已选 '+this.ids.length:'';this.readoutElement.title=this.ids.map(id=>this.model.nodes.get(id)?.name).join('、');}
      else if(['point','scalar'].includes(s.type)&&!this.input.trim()&&this.hover!==null){if(Array.isArray(this.hover)&&this.hover.every(Number.isFinite))text=this.hover.map((v,i)=>['X','Y','Z'][i]+' '+Number(v.toFixed(3))).join(' ');else if(typeof this.hover==='number'&&Number.isFinite(this.hover))text='预览 '+Number(this.hover.toFixed(3))+' mm';}
      this.readoutElement.textContent=this.parameter?'':text;this.errorElement.textContent=this.parameter?this.parameter.error:this.error;this.geometry.show(this);}
    stepHint(s){
      if(s.type==='params')return '参数无误，空格继续。';
      if(s.type==='point')return '输入世界XYZ坐标或单击取点，空格继续（左键拖动视图）。';
      if(s.type==='scalar'){
        if(s.dimension!==undefined)return '输入完整边长（mm）或沿轴拖拉，空格继续。';
        if(s.signed)return '输入非零高度（mm）或沿轴拖拉，空格继续。';
        return '输入长度（mm）或鼠标拖拉，空格继续。';
      }
      if(s.type==='objects')return '点选'+(s.single?'一个对象':'对象')+'或输入名称／ID，空格继续。';
      if(s.type==='text')return s.value?'沿用组名可空格继续；改名后Enter继续。':'输入文本，Enter继续（空格用于文字）。';
      return '';
    }
    render(){this.cli.replaceChildren();
      const prompt=document.createElement('span');prompt.className='edit-cli-prompt';prompt.setAttribute('role','status');const options=document.createElement('span');options.className='edit-cli-options';this.cli.append(prompt,options);
      this.errorElement=document.createElement('span');this.errorElement.className='edit-cli-error';this.errorElement.setAttribute('role','alert');this.readoutElement=document.createElement('span');this.readoutElement.className='edit-cli-readout';
      const s=this.step(),frame=this.parameter;let input=null;
      if(frame)input=this.renderParam(frame,prompt,options);
      else{
        prompt.textContent=s.prompt+' '+this.stepHint(s);this.renderParams(options,s.params||[]);
        if(s.type!=='params'){
          input=this.makeInput(s.prompt,this.input,value=>{this.input=value;this.inputDirty=true;this.inputSource='keyboard';this.hover=null;this.measurePoint=null;this.error='';this.errorElement.textContent='';this.readout();});
          input.id='edit-cli-input';input.placeholder={command:'输入命令或点击工具',objects:'名称或 ID',point:'X, Y, Z mm',scalar:'mm'}[s.type]||'';this.cli.append(input);
        }
      }
      this.cli.append(this.readoutElement,this.errorElement);if(this.active)this.readout();
      this.cli.scrollLeft=0;if(this.active){(input||this.cli).focus({preventScroll:!input});if(input&&(frame||s.value&&!this.inputDirty))input.select();}
    }
    key(e){if(this.callbacks.enabled?.()===false||e.defaultPrevented||document.querySelector('dialog[open]')||e.isComposing||e.keyCode===229)return;const input=e.target.closest?.('input,textarea,select,[contenteditable=true]'),own=!!input&&this.cli.contains(input);
      if(!this.active&&!own)return;if(e.ctrlKey||e.metaKey||e.altKey){if(own)e.stopImmediatePropagation();return;}
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(this.active)this.cancel();else{this.resetStep();this.render();$('edit-cli-input').focus();}return;}
      const link=e.target.closest?.('.edit-cli-link');
      if(this.parameter){
        if(input&&!own)return;
        if(e.key===' '&&own&&this.parameter.node.input==='text')return;
        if(e.key===' '||e.key==='Enter'){
          if(e.key==='Enter'&&link&&!e.repeat)return;
          e.preventDefault();e.stopImmediatePropagation();if(e.key==='Enter'&&!e.repeat)this.submitParam();
        }
        return;
      }
      if(this.active&&!input&&!link&&e.key.length===1&&e.key!==' '){const target=$('edit-cli-input');if(target){e.preventDefault();e.stopImmediatePropagation();target.focus();target.value+=e.key;target.dispatchEvent(new Event('input'));}return;}
      if(e.key!==' '&&e.key!=='Enter')return;if(input&&!own)return;if(own&&e.key===' '&&this.step().type==='text'&&(this.inputDirty||!this.step().value))return;
      if(e.key==='Enter'&&link&&!e.repeat)return;e.preventDefault();e.stopImmediatePropagation();if(!e.repeat)this.advance();}
    pointPointer(e,phase){
      // 取点只认单击；拖动完整传给 OrbitControls，不改已有坐标或模型选区。
      if(phase==='down'){
        if(e.button!==0)return;this.drag={x:e.clientX,y:e.clientY,moved:false};
        e.target.setPointerCapture(e.pointerId);this.hover=null;this.readout();return;
      }
      if(phase==='move'){
        if(this.drag){this.drag.moved||=Math.hypot(e.clientX-this.drag.x,e.clientY-this.drag.y)>=4;return;}
        if(e.buttons)return;this.hover=this.geometry.sample(this,e);this.readout();return;
      }
      if(phase==='up'&&this.drag&&e.button===0){
        const d=this.drag;this.drag=null;this.hover=null;
        if(d.moved||Math.hypot(e.clientX-d.x,e.clientY-d.y)>=4){this.readout();return;}
        const value=this.geometry.sample(this,e,true);
        if(value!==null){this.input=value.map(n=>Number(n.toFixed(6))).join(', ');this.inputSource='pointer';$('edit-cli-input').value=this.input;this.error='';}
        else this.error='此视角无法稳定取点，请输坐标或旋转视图。';
        this.readout();
      }
    }
    pointer(e,phase){if(!this.active||e.target!==this.scene.renderer.domElement||e.button===2||e.buttons&2)return;
      if(this.parameter){e.stopImmediatePropagation();if(phase!=='move')e.preventDefault();return;}
      const s=this.step();if(s.type==='point'){this.pointPointer(e,phase);return;}
      if(!['scalar','objects'].includes(s.type))return;e.stopImmediatePropagation();if(phase!=='move')e.preventDefault();
      if(phase==='down'){if(e.button!==0)return;this.drag={x:e.clientX,y:e.clientY,remove:e.ctrlKey||e.metaKey,box:s.type==='objects'&&e.shiftKey};e.target.setPointerCapture(e.pointerId);return;}
      if(phase==='move'){if(s.type!=='objects'){if(this.drag){this.input='';this.inputSource=null;$('edit-cli-input').value='';}this.hover=this.geometry.sample(this,e);this.readout();}else if(this.drag?.box){const r=this.scene.element.getBoundingClientRect(),b=$('marquee');b.hidden=false;b.style.left=Math.min(e.clientX,this.drag.x)-r.left+'px';b.style.top=Math.min(e.clientY,this.drag.y)-r.top+'px';b.style.width=Math.abs(e.clientX-this.drag.x)+'px';b.style.height=Math.abs(e.clientY-this.drag.y)+'px';}return;}
      if(phase==='up'&&this.drag){const d=this.drag;this.drag=null;$('marquee').hidden=true;if(s.type==='objects'){
          const accept=id=>this.selectionId(id)!==null;
          let ids;if(d.box){const rect={left:Math.min(d.x,e.clientX),right:Math.max(d.x,e.clientX),top:Math.min(d.y,e.clientY),bottom:Math.max(d.y,e.clientY)};ids=this.id==='show'?this.geometry.hiddenBox(rect):this.model.leaves(['work','refs','annotations']).filter(id=>this.model.active(id)&&(!accept||accept(id))).filter(id=>{const p=this.scene.screen(id);return p.x>=rect.left&&p.x<=rect.right&&p.y>=rect.top&&p.y<=rect.bottom;});}
          else{const id=this.id==='show'?this.geometry.hiddenPick(e):this.scene.pick(e,true,accept);ids=id?[id]:[];}this.offer(ids,d.remove?'remove':'add');
        }else{const value=this.geometry.sample(this,e,true);this.hover=null;
          if(value!==null){this.input=Array.isArray(value)?value.map(n=>Number(n.toFixed(6))).join(', '):String(Number(value.toFixed(6)));this.inputSource='pointer';$('edit-cli-input').value=this.input;this.error='';}
          else this.error='此视角无法稳定取点，请输数值或旋转视图。';
          this.readout();}}}
    editText(id){this.editId=id;$('text-edit-content').value=this.model.nodes.get(id).data.text;$('text-edit-error').textContent='';$('text-edit-dialog').showModal();$('text-edit-content').focus();}
  }
  window.UXEditCommands=Commands;
})();
