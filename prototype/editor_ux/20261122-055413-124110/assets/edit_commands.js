/* 常驻单行 CLI：工具栏每条按钮就是一条命令，命令内只推进当前命令的下一步，Esc 取消。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),commands=UXEditActions.commands;
  class Commands {
    constructor(model,scene,callbacks){this.model=model;this.scene=scene;this.callbacks=callbacks;this.geometry=new UXEditGeometry.Geometry(scene);this.active=false;this.plane='xy';this.id=null;this.input='';this.inputDirty=false;this.error='';this.expanded=null;this.ids=[];this.hover=null;this.measurePoint=null;scene.commandTool=this;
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
        const mainName=commands[family.main].name;main.textContent=mainName;main.type=arrow.type='button';arrow.textContent='▾';arrow.className='edit-arrow';arrow.setAttribute('aria-label',mainName+' 相关命令');arrow.setAttribute('aria-haspopup','menu');arrow.setAttribute('aria-expanded','false');menu.id='edit-menu-'+i;arrow.setAttribute('aria-controls',menu.id);menu.className='menu';menu.setAttribute('role','menu');menu.hidden=true;
        main.onclick=()=>this.start(family.main);arrow.onclick=()=>{const open=menu.hidden;this.closeMenus();menu.hidden=!open;arrow.setAttribute('aria-expanded',String(open));};
        for(const id of family.items){const b=document.createElement('button');b.type='button';b.dataset.command=id;b.textContent=commands[id].name;b.setAttribute('role','menuitem');b.onclick=()=>this.start(id);menu.append(b);}host.append(main,arrow,menu);this.toolbar.append(host);
      });}
    closeMenus(){this.toolbar.querySelectorAll('.menu').forEach(m=>m.hidden=true);this.toolbar.querySelectorAll('.edit-arrow').forEach(b=>b.setAttribute('aria-expanded','false'));}
    activate(){if(this.active)this.cancel(false);if(this.scene.previewReadOnly){this.callbacks.message('当前预览为冻结方案；请先选择当前工作稿，再启动编辑工具。');return false;}
      if(this.model.gesture){this.callbacks.message('请先结束当前拖动，再启动编辑工具。');return false;}
      this.saved=this.callbacks.selected().slice();this.active=true;$('hover-card').hidden=true;this.scene.gumball.detach();this.scene.boxStart=null;this.scene.down=null;this.scene.element.dataset.editCommand='active';document.querySelector('.property-panel').inert=true;this.callbacks.select([]);return true;}
    start(id){const definition=commands[id];if(!definition)return;if(!this.activate())return;this.closeMenus();this.plane='xy';this.id=id;this.definition=definition;this.index=0;this.values={boxMode:'center',axis:'z',mode:2,side:'',gap:1};this.ids=[];this.input='';this.inputDirty=false;this.hover=null;this.error='';this.choice=null;this.expanded=null;this.measurePoint=null;this.drag=null;
      for(const key of ['labelFont','labelSize','labelDepth','labelGray'])this.values[key]=this.model.resolve('global',key).value;
      if(id==='show')this.geometry.reveal(this.model);this.render();}
    steps(){return typeof this.definition.steps==='function'?this.definition.steps(this):this.definition.steps;}
    step(){if(!this.id)return {type:'command',prompt:'命令:'};const steps=this.steps();return steps[this.index]||steps[steps.length-1];}
    setMode(mode){if(!this.active||this.values.boxMode===mode)return;this.definition.switchMode?.(this,mode);this.index=0;this.ids=[];this.input='';this.inputDirty=false;this.hover=null;this.measurePoint=null;this.choice=null;this.error='';this.expanded=null;this.render();}
    current(strict=false){const s=this.step();try{
        if(s.type==='objects')return this.ids.slice();if(s.type==='recipe')return null;if(s.type==='choice')return this.choice??s.value;
        if(s.type==='text'){if(!this.input.trim())throw Error('请输入内容');return this.input;}
        if(!this.input.trim()){if(strict)throw Error('尚未指定');return null;}
        if(s.type==='point')return UXEditGeometry.vector(this.input);
        if(s.type==='scalar'){
          if(/[,，;；]/.test(this.input)){const p=UXEditGeometry.vector(this.input),base=s.base?.(this)||this.values.center||[0,0,0];if(s.axis!==undefined){const i=typeof s.axis==='function'?s.axis(this):s.axis,n=(p[i]-base[i])*(s.factor||1);return s.signed?n:Math.abs(n);}this.measurePoint=p.slice();return new THREE.Vector3(...p).distanceTo(new THREE.Vector3(...base));}
          return UXEditGeometry.scalar(this.input,!s.signed);
        }return null;
      }catch(e){if(strict)throw e;return null;}}
    next(){if(!this.active||!this.id)return;try{const s=this.step(),v=s.type==='recipe'?null:this.current(true);
        if(s.type==='objects'&&!v.length)throw Error('未选择对象');if(s.type==='scalar'&&(!Number.isFinite(v)||v===0||!s.signed&&v<0))throw Error(s.signed?'高度须为非零数值':'尺寸须为正数');
        if(s.type==='text'&&v.length>80)throw Error('文字或组名不能超过80个字符');if(s.styles)for(const key of ['labelFont','labelSize','labelDepth','labelGray'])UXModel.validParam(key,this.values[key]);
        if(s.type!=='recipe'){this.definition.accept?.(this,s,v);if(!(s.key==='source'&&this.id==='text-labels'))this.values[s.key]=v;}
        if(this.index>=this.steps().length-1){const result=this.definition.apply(this);this.finish(Array.isArray(result)?result:result?[result]:[]);return;}
        this.index++;this.ids=[];this.input=this.step().value||'';this.inputDirty=false;this.expanded=null;this.choice=null;this.hover=null;this.measurePoint=null;this.error='';this.callbacks.select([]);this.render();
      }catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    finish(ids){const name=this.definition.name;this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.drag=null;this.callbacks.select(ids);this.callbacks.message(name+' 已完成');this.id=null;this.definition=null;this.input='';this.error='';this.expanded=null;this.hover=null;this.measurePoint=null;this.ids=[];this.scene.syncPivot();this.render();}
    cancel(report=true){if(!this.active)return;this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.drag=null;$('marquee').hidden=true;this.scene.orbit.enabled=true;const saved=(this.saved||[]).filter(id=>this.model.nodes.has(id));this.callbacks.select(saved);this.id=null;this.definition=null;this.input='';this.error='';this.expanded=null;this.hover=null;this.measurePoint=null;this.ids=[];this.scene.syncPivot();this.render();if(report)this.callbacks.message('已取消，未修改对象。');}
    offer(ids,mode='add'){if(!this.active||this.step().type!=='objects')return false;const s=this.step();let valid=[];
      for(let id of ids){id=this.definition.map?.(this,id)||id;if(this.model.nodes.has(id)&&this.definition.eligible(this,id))valid.push(id);}valid=[...new Set(valid)];
      if(ids.length&&!valid.length){this.error='对象不适用于当前步骤';this.errorElement.textContent=this.error;return false;}
      if(s.single)this.ids=mode==='remove'?[]:valid.slice(-1);else{const set=new Set(this.ids);valid.forEach(id=>mode==='remove'||mode==='toggle'&&set.has(id)?set.delete(id):set.add(id));this.ids=[...set];}
      this.error='';this.callbacks.select(this.ids);this.readout();return true;}
    pickIds(text){const tokens=text.trim().split(/[,，;；]+/).map(v=>v.trim()).filter(Boolean),ids=[];for(const token of tokens){const matches=[...this.model.nodes.values()].filter(n=>n.id===token||n.name===token);if(matches.length!==1)throw Error('对象名不唯一或不存在：'+token);ids.push(matches[0].id);}return this.offer(ids);}
    advance(){try{if(!this.active){this.executeInput();return;}if(this.step().type==='objects'&&this.input.trim()&&!this.pickIds(this.input))return;this.next();}catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    executeInput(){const raw=this.input.trim();if(!raw)return;const key=raw.toLowerCase(),id=Object.keys(commands).find(id=>id===key||commands[id].name===raw||(commands[id].aliases||[]).some(a=>a.toLowerCase()===key));if(!id)throw Error('未知命令：'+raw);this.start(id);}
    link(container,label,fn,pressed=false){const b=document.createElement('button');b.type='button';b.className='edit-cli-link';b.textContent=label;b.setAttribute('aria-pressed',String(pressed));b.onclick=fn;container.append(b);return b;}
    sep(container){if(container.childNodes.length)container.append(' ');}
    optionGroup(container,items,value,change){this.sep(container);container.append('(');items.forEach(([v,text],i)=>{if(i)container.append(' ');this.link(container,text,()=>change(v),String(v)===String(value));});container.append(')');}
    expandedChoice(container,label,currentText,currentValue,items,change,key){const open=this.expanded===key;this.sep(container);this.link(container,open?label:label+currentText,()=>{this.expanded=open?null:key;this.render();},open);
      if(open){container.append('(');items.forEach(([v,text],i)=>{if(i)container.append(' ');this.link(container,text,()=>{change(v);this.expanded=null;this.render();},String(v)===String(currentValue));});container.append(')');}}
    needsPlane(s){return s.type==='point'||(s.type==='scalar'&&(s.axis===undefined||s.key==='height'));}
    readout(){if(!this.active||!this.id)return;const s=this.step();let text='';this.readoutElement.title='';
      if(s.type==='objects'){text=this.ids.length?'已选 '+this.ids.length:'';this.readoutElement.title=this.ids.map(id=>this.model.nodes.get(id)?.name).join('、');}
      else if(['point','scalar'].includes(s.type)&&!this.input.trim()&&this.hover!==null){if(Array.isArray(this.hover)&&this.hover.every(Number.isFinite))text=this.hover.map((v,i)=>['X','Y','Z'][i]+' '+Number(v.toFixed(3))).join(' ');else if(typeof this.hover==='number'&&Number.isFinite(this.hover))text='预览 '+Number(this.hover.toFixed(3))+' mm';}
      this.readoutElement.textContent=text;this.errorElement.textContent=this.error;this.geometry.show(this);}
    render(){this.cli.hidden=false;this.cli.replaceChildren();this.cli.dataset.active=String(this.active);
      const prompt=document.createElement('span');prompt.className='edit-cli-prompt';prompt.setAttribute('role','status');const options=document.createElement('span');options.className='edit-cli-options';this.cli.append(prompt,options);
      this.errorElement=document.createElement('span');this.errorElement.className='edit-cli-error';this.errorElement.setAttribute('role','alert');this.readoutElement=document.createElement('span');this.readoutElement.className='edit-cli-readout';
      const s=this.active?this.step():{type:'command',prompt:'命令:'};prompt.textContent=s.prompt;
      if(this.active){const d=this.definition;
        if(d.modes&&this.index===0)this.optionGroup(options,d.modes,this.values.boxMode,mode=>this.setMode(mode));
        if(this.needsPlane(s)&&!(this.values.center||this.values.corner||this.values.position))this.optionGroup(options,[['xy','XY'],['xz','XZ'],['yz','YZ']],this.plane,plane=>{this.plane=plane;this.hover=null;this.measurePoint=null;this.render();});
        if(s.type==='choice')this.optionGroup(options,s.options,this.choice??s.value,value=>{this.choice=value;this.render();});
        if(s.styles){this.sep(options);options.append('(');this.link(options,'样式',()=>{this.expanded=this.expanded==='styles'?null:'styles';this.render();},this.expanded==='styles');options.append(')');if(this.expanded==='styles')this.styleFields(options);}
        if(s.type==='recipe')this.recipeOptions(options);
      }
      if(['point','scalar','text','objects','command'].includes(s.type)){const input=document.createElement('input');input.id='edit-cli-input';input.className='edit-cli-input';input.autocomplete='off';input.setAttribute('aria-label',s.prompt);input.value=this.input||s.value||'';this.input=input.value;
        input.placeholder=s.type==='command'?'输入命令或点击工具':s.type==='objects'?'名称或 ID':s.type==='point'?'X, Y, Z mm':s.type==='scalar'?'mm':'';
        input.oninput=()=>{this.input=input.value;this.inputDirty=true;this.hover=null;this.measurePoint=null;this.error='';this.errorElement.textContent='';this.readout();};this.cli.append(input);
      }
      this.cli.append(this.readoutElement,this.errorElement);if(this.active)this.readout();
      const input=$('edit-cli-input');if(this.active){if(input&&!this.expanded){input.focus({preventScroll:true});if(s.value&&!this.inputDirty)input.select();}else this.cli.focus({preventScroll:true});}if(!input||!this.active)this.cli.scrollLeft=0;}
    styleFields(container){for(const [key,label] of [['labelFont','字体'],['labelSize','字号'],['labelDepth','厚度'],['labelGray','灰度']]){this.sep(container);container.append(label);const input=document.createElement('input');input.className='edit-cli-param';input.type=key==='labelFont'?'text':'number';input.step='any';input.setAttribute('aria-label',label);input.value=key==='labelFont'?this.values[key]:(Number.isFinite(this.values[key])?this.values[key]:'');input.oninput=()=>{this.values[key]=key==='labelFont'?input.value:(input.value.trim()?Number(input.value):NaN);this.readout();};container.append(input);}}
    recipeOptions(container){const v=this.values,mode=UXAnnotationMath.MODES[v.axis]?.[v.mode],modeText=mode?mode.name.split(' · ')[0]:'';
      this.expandedChoice(container,'轴',v.axis.toUpperCase(),v.axis,[['x','X'],['y','Y'],['z','Z']],x=>{v.axis=x;v.side='';},'recipe-axis');
      this.expandedChoice(container,'聚合',modeText,v.mode,UXAnnotationMath.MODES[v.axis].map((m,i)=>[String(i),m.name]),x=>{v.mode=Number(x);},'recipe-mode');
      const sideText=v.side?v.side[0].replace('-','−')+v.side.slice(1).toUpperCase():'自动';
      this.expandedChoice(container,'侧',sideText,v.side,[['','自动'],...['x','y','z'].filter(a=>a!==v.axis).flatMap(a=>[['-'+a,'−'+a.toUpperCase()],['+'+a,'+'+a.toUpperCase()]])],x=>{v.side=x;},'recipe-side');
      this.sep(container);container.append('间距');const gap=document.createElement('input');gap.className='edit-cli-param';gap.type='number';gap.step='any';gap.setAttribute('aria-label','间距 mm');gap.value=Number.isFinite(v.gap)?v.gap:'';gap.oninput=()=>{v.gap=gap.value.trim()?Number(gap.value):NaN;this.readout();};container.append(gap);}
    key(e){if(e.defaultPrevented||document.querySelector('dialog[open]')||e.isComposing||e.keyCode===229)return;const input=e.target.closest?.('input,textarea,select,[contenteditable=true]'),own=!!input&&this.cli.contains(input);
      if(!this.active&&!own)return;if(e.ctrlKey||e.metaKey||e.altKey){if(own)e.stopImmediatePropagation();return;}
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(this.active)this.cancel();else{this.input='';this.error='';this.render();}return;}
      if(this.active&&!input&&e.key.length===1&&e.key!==' '){const target=$('edit-cli-input');if(target){e.preventDefault();e.stopImmediatePropagation();target.focus();target.value+=e.key;target.dispatchEvent(new Event('input'));}return;}
      if(e.key!==' '&&e.key!=='Enter')return;if(input&&!own)return;if(own&&input.type==='text'&&e.key===' '&&(input.id!=='edit-cli-input'||this.step().type==='text'&&(this.inputDirty||!this.step().value)))return;
      if((e.key===' '||e.key==='Enter')&&e.target.closest?.('.edit-cli-link'))return;e.preventDefault();e.stopImmediatePropagation();if(!e.repeat)this.advance();}
    pointer(e,phase){if(!this.active||!this.id||e.target!==this.scene.renderer.domElement||e.button===2||e.buttons&2)return;const s=this.step();if(!['point','scalar','objects'].includes(s.type))return;e.stopImmediatePropagation();if(phase!=='move')e.preventDefault();
      if(phase==='down'){if(e.button!==0)return;this.drag={x:e.clientX,y:e.clientY,remove:e.ctrlKey||e.metaKey,box:s.type==='objects'&&e.shiftKey};e.target.setPointerCapture(e.pointerId);return;}
      if(phase==='move'){if(s.type!=='objects'){if(this.drag){this.input='';$('edit-cli-input').value='';}this.hover=this.geometry.sample(this,e);this.readout();}else if(this.drag?.box){const r=this.scene.element.getBoundingClientRect(),b=$('marquee');b.hidden=false;b.style.left=Math.min(e.clientX,this.drag.x)-r.left+'px';b.style.top=Math.min(e.clientY,this.drag.y)-r.top+'px';b.style.width=Math.abs(e.clientX-this.drag.x)+'px';b.style.height=Math.abs(e.clientY-this.drag.y)+'px';}return;}
      if(phase==='up'&&this.drag){const d=this.drag;this.drag=null;$('marquee').hidden=true;if(s.type==='objects'){
          let ids;if(d.box){const rect={left:Math.min(d.x,e.clientX),right:Math.max(d.x,e.clientX),top:Math.min(d.y,e.clientY),bottom:Math.max(d.y,e.clientY)};ids=this.id==='show'?this.geometry.hiddenBox(rect):this.model.leaves(['work','refs','annotations']).filter(id=>this.model.active(id)).filter(id=>{const p=this.scene.screen(id);return p.x>=rect.left&&p.x<=rect.right&&p.y>=rect.top&&p.y<=rect.bottom;});}
          else{const id=this.id==='show'?this.geometry.hiddenPick(e):this.scene.pick(e,true);ids=id?[id]:[];}this.offer(ids,d.remove?'remove':'add');
        }else{const value=this.geometry.sample(this,e,true);if(value!==null){this.input=Array.isArray(value)?value.map(n=>Number(n.toFixed(6))).join(', '):String(Number(value.toFixed(6)));$('edit-cli-input').value=this.input;this.hover=null;this.readout();}else{this.error='此视角无法稳定取点，请输数值或切换平面。';this.errorElement.textContent=this.error;}}}}
    editText(id){this.editId=id;$('text-edit-content').value=this.model.nodes.get(id).data.text;$('text-edit-error').textContent='';$('text-edit-dialog').showModal();$('text-edit-content').focus();}
  }
  window.UXEditCommands=Commands;
})();
