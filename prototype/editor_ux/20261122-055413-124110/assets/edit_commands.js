/* 动词先行 CLI：待确认状态与正式对象分离，空格推进，Esc取消。 */
(() => {
  'use strict';
  const $=id=>document.getElementById(id),families=[
    ['插入毛坯',[['box-center','盒状·中心定位'],['box-three','盒状·三点定位'],['sphere','球']]],
    ['显示／隐藏',[['hide','隐藏'],['show','显示']]],
    ['组',[['group-new','新建组'],['group-break','炸开组'],['group-add','向组加入'],['group-remove','从组移出']]],
    ['插入文本',[['text-free','自由文本'],['text-labels','生成标签文本'],['text-detach','解绑文本']]]
  ];
  class Commands {
    constructor(model,scene,callbacks){this.model=model;this.scene=scene;this.callbacks=callbacks;this.geometry=new UXEditGeometry.Geometry(scene);this.active=false;this.plane='xy';this.id=null;this.input='';this.inputDirty=false;this.error='';this.note='';this.expanded=null;scene.commandTool=this;
      this.toolbar=$('edit-tools');this.cli=$('edit-cli');this.mount();this.render();const canvas=scene.renderer.domElement;

      scene.element.addEventListener('pointerdown',e=>this.pointer(e,'down'),true);scene.element.addEventListener('pointermove',e=>this.pointer(e,'move'),true);scene.element.addEventListener('pointerup',e=>this.pointer(e,'up'),true);
      scene.element.addEventListener('pointercancel',()=>{this.drag=null;$('marquee').hidden=true;});
      document.addEventListener('keydown',e=>this.key(e),true);
      document.addEventListener('click',e=>{if(this.active&&e.target.closest?.('.file-actions,.slice-actions,.tree-actions,.header-actions,#object-context-menu')){e.preventDefault();e.stopImmediatePropagation();this.callbacks.message('请先空格完成当前编辑命令，或按Esc取消。');}},true);
      document.addEventListener('pointerdown',e=>{if(!e.target.closest?.('#edit-tools'))this.closeMenus();});
      canvas.addEventListener('dblclick',e=>{if(this.active||this.scene.previewReadOnly)return;const id=scene.pick(e,true);if(model.nodes.get(id)?.type==='label'){e.preventDefault();this.editText(id);}});
      $('tree').addEventListener('dblclick',e=>{if(this.active||this.scene.previewReadOnly)return;const selected=this.callbacks.selected(),id=e.target.closest?.('[data-id]')?.dataset.id||(selected.length===1?selected[0]:null);if(model.nodes.get(id)?.type==='label'){e.preventDefault();e.stopImmediatePropagation();this.editText(id);}},true);
      $('text-edit-cancel').onclick=()=>$('text-edit-dialog').close();$('text-edit-save').onclick=()=>{try{model.setLabelText(this.editId,$('text-edit-content').value);$('text-edit-dialog').close();}catch(e){$('text-edit-error').textContent=e.message;}};
    }
    mount(){this.toolbar.replaceChildren();families.forEach(([title,items],i)=>{const host=document.createElement('div');host.className='edit-split';const main=document.createElement('button'),arrow=document.createElement('button'),menu=document.createElement('div');
        main.textContent=title;main.type=arrow.type='button';arrow.textContent='▾';arrow.className='edit-arrow';arrow.setAttribute('aria-label',title+'命令');arrow.setAttribute('aria-haspopup','menu');arrow.setAttribute('aria-expanded','false');menu.id='edit-menu-'+i;arrow.setAttribute('aria-controls',menu.id);menu.className='menu';menu.setAttribute('role','menu');menu.hidden=true;
        main.onclick=()=>this.family(title,items);arrow.onclick=()=>{const open=menu.hidden;this.closeMenus();menu.hidden=!open;arrow.setAttribute('aria-expanded',String(open));};
        for(const [id,label] of items){const b=document.createElement('button');b.type='button';b.dataset.command=id;b.textContent=label;b.setAttribute('role','menuitem');b.onclick=()=>this.start(id);menu.append(b);}host.append(main,arrow,menu);this.toolbar.append(host);
      });}
    closeMenus(){this.toolbar.querySelectorAll('.menu').forEach(m=>m.hidden=true);this.toolbar.querySelectorAll('.edit-arrow').forEach(b=>b.setAttribute('aria-expanded','false'));}
    activate(){if(this.active)this.cancel(false);if(this.scene.previewReadOnly){this.callbacks.message('当前预览为冻结方案；请先选择当前工作稿，再启动编辑工具。');return false;}
      if(this.model.gesture){this.callbacks.message('请先结束当前拖动，再启动编辑工具。');return false;}
      this.saved=this.callbacks.selected().slice();this.active=true;$('hover-card').hidden=true;this.scene.gumball.detach();this.scene.boxStart=null;this.scene.down=null;this.scene.element.dataset.editCommand='active';document.querySelector('.property-panel').inert=true;this.callbacks.select([]);return true;}
    family(title,items){this.start(items[0][0]);}
    start(id){const definition=UXEditActions.commands[id];if(!definition)return;if(!this.activate())return;this.closeMenus();this.plane='xy';this.id=id;this.definition=definition;this.index=0;this.values={axis:'z',mode:2,side:'',gap:1};this.ids=[];this.input='';this.inputDirty=false;this.hover=null;this.error='';this.choice=null;this.expanded=null;this.measurePoint=null;
      for(const key of ['labelFont','labelSize','labelDepth','labelGray'])this.values[key]=this.model.resolve('global',key).value;
      if(id==='show')this.geometry.reveal(this.model);this.render();}
    step(){return this.id?(this.definition.steps[this.index]||{type:'confirm',prompt:'核对以下内容，空格确认执行；Esc取消。'}):{type:'family'};}
    current(strict=false){const s=this.step();try{
        if(s.type==='objects')return this.ids.slice();if(s.type==='recipe')return null;if(s.type==='choice')return this.choice??s.value;
        if(s.type==='text'){if(!this.input.trim())throw Error('请输入内容');return this.input;}
        if(!this.input.trim()){if(strict)throw Error('请取点、拖拉或输入数值后再推进');return null;}
        if(s.type==='point')return UXEditGeometry.vector(this.input);
        if(s.type==='scalar'){
          if(/[,，;；]/.test(this.input)){const p=UXEditGeometry.vector(this.input),base=s.base?.(this)||this.values.center||[0,0,0];if(s.axis!==undefined){const i=typeof s.axis==='function'?s.axis(this):s.axis,n=(p[i]-base[i])*(s.factor||1);return s.signed?n:Math.abs(n);}this.measurePoint=p.slice();return new THREE.Vector3(...p).distanceTo(new THREE.Vector3(...base));}
          return UXEditGeometry.scalar(this.input,!s.signed);
        }return null;
      }catch(e){if(strict)throw e;return null;}}
    next(){if(!this.active||!this.id)return;try{const s=this.step();if(s.type==='confirm'){this.definition.summary(this);const result=this.definition.apply(this),ids=Array.isArray(result)?result:result?[result]:[];this.finish(ids);return;}
        const v=this.current(true);if(s.type==='objects'&&!v.length)throw Error('请至少选择一个适用对象');if(s.type==='scalar'&&(!Number.isFinite(v)||v===0||!s.signed&&v<0))throw Error('尺寸必须有效且非零');
        if(s.type==='text'&&v.length>80)throw Error('文字或组名不能超过80个字符');if(s.styles)for(const key of ['labelFont','labelSize','labelDepth','labelGray'])UXModel.validParam(key,this.values[key]);
        this.definition.accept?.(this,s,v);if(s.type!=='recipe'&&!(this.id==='text-labels'&&s.key==='source'))this.values[s.key]=v;
        this.index++;this.ids=[];this.input=this.step().value||'';this.inputDirty=false;this.expanded=null;this.choice=null;this.hover=null;this.measurePoint=null;this.error='';this.callbacks.select(this.step().type==='confirm'?(this.values.objects||this.values.target||(typeof this.values.source==='string'?[this.values.source]:[])):[]);this.render();
      }catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    back(){if(!this.active||!this.id||!this.index)return;this.index--;const s=this.step();this.input=s.type==='text'?this.values[s.key]||s.value||'':'';this.ids=s.type==='objects'?(this.id==='text-labels'&&s.key==='source'?[this.values.source]:this.values[s.key]||[]):[];this.choice=s.type==='choice'?this.values[s.key]:null;this.inputDirty=false;this.expanded=null;this.measurePoint=null;this.error='';this.callbacks.select(this.ids);this.render();}
    finish(ids){this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.callbacks.select(ids);this.callbacks.message(this.definition.name+'已完成；可在属性中继续编辑。');this.id=null;this.input='';this.error='';this.note='已完成 '+this.definition.name;this.scene.syncPivot();this.render();}
    cancel(report=true){if(!this.active)return;this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.drag=null;$('marquee').hidden=true;this.scene.orbit.enabled=true;this.callbacks.select((this.saved||[]).filter(id=>this.model.nodes.has(id)));this.id=null;this.input='';this.error='';this.note=report?'已取消，未提交修改':'';this.scene.syncPivot();this.render();if(report)this.callbacks.message('命令已取消；没有提交对象或修改。');}
    offer(ids,mode='add'){if(!this.active||this.step().type!=='objects')return;const s=this.step();let valid=[];
      for(let id of ids){id=this.definition.map?.(this,id)||id;if(this.model.nodes.has(id)&&this.definition.eligible(this,id))valid.push(id);}valid=[...new Set(valid)];
      if(ids.length&&!valid.length){this.error='这些对象不适用于当前步骤；请按CLI提示选取。';this.errorElement.textContent=this.error;return false;}
      if(s.single)this.ids=mode==='remove'?[]:valid.slice(-1);else{const set=new Set(this.ids);valid.forEach(id=>mode==='remove'||mode==='toggle'&&set.has(id)?set.delete(id):set.add(id));this.ids=[...set];}
      this.error='';this.callbacks.select(this.ids);this.readout();return true;}
    pickIds(text){const tokens=text.trim().split(/[,，;；]+/).map(v=>v.trim()).filter(Boolean),ids=[];for(const token of tokens){const matches=[...this.model.nodes.values()].filter(n=>n.id===token||n.name===token);if(matches.length!==1)throw Error('对象名不唯一或不存在：'+token+'；可输入对象ID');ids.push(matches[0].id);}return this.offer(ids);}
    advance(){try{if(!this.active){this.executeInput();return;}if(this.step().type==='objects'&&this.input.trim()&&!this.pickIds(this.input))return;this.next();}catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    executeInput(){const raw=this.input.trim();if(!raw)return;const family=families.find(([title])=>title===raw);if(family){this.family(...family);return;}
      const id=Object.keys(UXEditActions.commands).find(id=>id===raw||UXEditActions.commands[id].name===raw)||families.flatMap(([,items])=>items).find(([,label])=>label===raw)?.[0];
      if(!id)throw Error('未知命令：'+raw+'；可输入球、隐藏、新建组、自由文本等。');this.start(id);}
    link(container,label,fn,pressed=false){const b=document.createElement('button');b.type='button';b.className='edit-cli-link';b.textContent=label;b.setAttribute('aria-pressed',String(pressed));b.onclick=fn;container.append(b);return b;}
    enumText(container,label,value,items,change,disabled=false){const current=items.find(([v])=>String(v)===String(value))?.[1]??value;
      const b=this.link(container,label+'='+current,()=>{this.expanded=this.expanded===label?null:label;this.render();},false);b.disabled=disabled;
      if(this.expanded===label&&!disabled){container.append(document.createTextNode('['));for(const [v,text] of items)this.link(container,text,()=>{change(v);this.expanded=null;this.render();},String(value)===String(v));container.append(document.createTextNode(']'));}}
    readout(){if(!this.active||!this.id)return;const s=this.step();this.readoutElement.textContent=s.type==='objects'?'已选 '+this.ids.length+' 个':!this.input.trim()&&this.hover!==null&&['point','scalar'].includes(s.type)?'预览 '+this.hover+' mm':'';
      this.readoutElement.title=this.ids.map(id=>this.model.nodes.get(id)?.name).join('、');this.errorElement.textContent=this.error;this.geometry.show(this);}
    render(){this.cli.hidden=false;this.cli.replaceChildren();this.cli.dataset.active=String(this.active);const title=document.createElement('span');title.className='edit-cli-title';title.textContent=this.active?this.definition.name+'：':'命令：';this.cli.append(title);
      const prompt=document.createElement('span');prompt.className='edit-cli-prompt';prompt.setAttribute('role','status');this.cli.append(prompt);const options=document.createElement('span');options.className='edit-cli-options';this.cli.append(options);
      this.errorElement=document.createElement('span');this.errorElement.className='edit-cli-error';this.errorElement.setAttribute('role','alert');this.readoutElement=document.createElement('span');this.readoutElement.className='edit-cli-readout';
      const s=this.active?this.step():{type:'command',prompt:'输入命令，或点击编辑工具。'};prompt.textContent=s.prompt;
      if(this.active){const family=families.find(([,items])=>items.some(([id])=>id===this.id));if(family)this.enumText(options,'类型',this.id,family[1],id=>this.start(id));
        if(['point','scalar'].includes(s.type)||this.id==='text-free')this.enumText(options,'平面',this.plane,[['xy','XY'],['xz','XZ'],['yz','YZ']],plane=>{this.plane=plane;this.hover=null;},!!(this.values.center||this.values.corner||this.values.position));
        if(s.type==='choice')this.enumText(options,'处理',this.choice??s.value,s.options,value=>this.choice=value);
        if(s.styles){this.link(options,'样式',()=>{this.expanded=this.expanded==='styles'?null:'styles';this.render();});if(this.expanded==='styles')this.styleFields();}
        if(s.type==='recipe')this.recipeFields();if(s.type==='confirm'){try{prompt.textContent=this.definition.summary(this).replace(/\n/g,'；');}catch(e){this.error=e.message;}}
      }
      if(['point','scalar','text','objects','command'].includes(s.type)){const input=document.createElement('input');input.id='edit-cli-input';input.className='edit-cli-input';input.autocomplete='off';input.setAttribute('aria-label',s.prompt);input.value=this.input||s.value||'';this.input=input.value;
        input.placeholder=s.type==='command'?'球 / 隐藏 / 新建组 / 自由文本':s.type==='objects'?'名称或ID，逗号分隔':s.type==='point'?'X,Y,Z（mm）':s.type==='scalar'?'长度mm':'';
        input.oninput=()=>{this.input=input.value;this.inputDirty=true;this.hover=null;this.measurePoint=null;this.error='';this.errorElement.textContent='';this.readout();};this.cli.append(input);
      }
      const hint=document.createElement('span');hint.className='edit-cli-readout';hint.textContent=this.active?(s.type==='text'?(s.value&&!this.inputDirty?'空格使用默认名称；Enter提交改名':'Enter完成文字输入'):'空格'+(s.type==='confirm'?'确认':'继续'))+' · Esc取消':this.note;this.cli.append(this.readoutElement,this.errorElement,hint);
      if(this.active){if(this.index)this.link(this.cli,'返回',()=>this.back());this.link(this.cli,'取消',()=>this.cancel());this.readout();}
      const input=$('edit-cli-input');if(this.active){if(input&&!this.expanded){input.focus({preventScroll:true});if(s.value&&!this.inputDirty)input.select();}else this.cli.focus({preventScroll:true});}if(!input||!this.active)this.cli.scrollLeft=0;}
    field(container,label,value,type,change){const row=document.createElement('label');row.append(document.createTextNode(label+'='));const input=document.createElement('input');input.className='edit-cli-param';input.type=type;input.step='any';input.value=value;
      input.oninput=()=>{change(type==='text'?input.value:input.value.trim()?Number(input.value):NaN);this.readout();};row.append(input);container.append(row);return input;}
    styleFields(){const box=document.createElement('span');box.className='edit-cli-fields';this.cli.append(box);for(const [key,label] of [['labelFont','字体'],['labelSize','字号mm'],['labelDepth','厚度mm'],['labelGray','灰度']])this.field(box,label,this.values[key],key==='labelFont'?'text':'number',v=>this.values[key]=v);}
    recipeFields(){const v=this.values,box=document.createElement('span');box.className='edit-cli-fields';this.cli.append(box);this.enumText(box,'轴',v.axis,[['x','X'],['y','Y'],['z','Z']],x=>{v.axis=x;v.side='';});
      this.enumText(box,'聚合',v.mode,UXAnnotationMath.MODES[v.axis].map((m,i)=>[String(i),m.name]),x=>v.mode=Number(x));this.enumText(box,'侧',v.side,[['','自动'],...['x','y','z'].filter(a=>a!==v.axis).flatMap(a=>[['-'+a,'−'+a.toUpperCase()],['+'+a,'+'+a.toUpperCase()]])],x=>v.side=x);this.field(box,'间距mm',v.gap,'number',x=>v.gap=x);}
    key(e){if(e.defaultPrevented||document.querySelector('dialog[open]')||e.isComposing||e.keyCode===229)return;const input=e.target.closest?.('input,textarea,select,[contenteditable=true]'),own=!!input&&this.cli.contains(input);
      if(!this.active&&!own)return;if(e.ctrlKey||e.metaKey||e.altKey){if(own)e.stopImmediatePropagation();return;}
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(this.active)this.cancel();else{this.input='';this.error='';this.render();}return;}
      if(this.active&&!input&&e.key.length===1&&e.key!==' '){const target=$('edit-cli-input');if(target){e.preventDefault();e.stopImmediatePropagation();target.focus();target.value+=e.key;target.dispatchEvent(new Event('input'));}return;}
      if(e.key!==' '&&e.key!=='Enter')return;if(input&&!own)return;if(own&&input.type==='text'&&e.key===' '&&(input.id!=='edit-cli-input'||this.step().type==='text'&&(this.inputDirty||!this.step().value)))return;
      if(e.key==='Enter'&&e.target.closest?.('.edit-cli-link'))return;e.preventDefault();e.stopImmediatePropagation();if(!e.repeat)this.advance();}
    pointer(e,phase){if(!this.active||!this.id||e.target!==this.scene.renderer.domElement||e.button===2||e.buttons&2)return;const s=this.step();if(!['point','scalar','objects'].includes(s.type))return;e.stopImmediatePropagation();if(phase!=='move')e.preventDefault();
      if(phase==='down'){if(e.button!==0)return;this.drag={x:e.clientX,y:e.clientY,remove:e.ctrlKey||e.metaKey,box:s.type==='objects'&&e.shiftKey};e.target.setPointerCapture(e.pointerId);return;}
      if(phase==='move'){if(s.type!=='objects'){if(this.drag){this.input='';$('edit-cli-input').value='';}this.hover=this.geometry.sample(this,e);this.readout();}else if(this.drag?.box){const r=this.scene.element.getBoundingClientRect(),b=$('marquee');b.hidden=false;b.style.left=Math.min(e.clientX,this.drag.x)-r.left+'px';b.style.top=Math.min(e.clientY,this.drag.y)-r.top+'px';b.style.width=Math.abs(e.clientX-this.drag.x)+'px';b.style.height=Math.abs(e.clientY-this.drag.y)+'px';}return;}
      if(phase==='up'&&this.drag){const d=this.drag;this.drag=null;$('marquee').hidden=true;if(s.type==='objects'){
          let ids;if(d.box){const rect={left:Math.min(d.x,e.clientX),right:Math.max(d.x,e.clientX),top:Math.min(d.y,e.clientY),bottom:Math.max(d.y,e.clientY)};ids=this.id==='show'?this.geometry.hiddenBox(rect):this.model.leaves(['work','refs','annotations']).filter(id=>this.model.active(id)).filter(id=>{const p=this.scene.screen(id);return p.x>=rect.left&&p.x<=rect.right&&p.y>=rect.top&&p.y<=rect.bottom;});}
          else{const id=this.id==='show'?this.geometry.hiddenPick(e):this.scene.pick(e,true);ids=id?[id]:[];}this.offer(ids,d.remove?'remove':'add');
        }else{const value=this.geometry.sample(this,e,true);if(value!==null){this.input=Array.isArray(value)?value.map(n=>Number(n.toFixed(6))).join(', '):String(Number(value.toFixed(6)));$('edit-cli-input').value=this.input;this.hover=null;this.readout();}else{this.error='当前视角无法稳定取点／拉该轴；可输入数值，或旋转视图／切换平面。';this.errorElement.textContent=this.error;}}}}
    editText(id){this.editId=id;$('text-edit-content').value=this.model.nodes.get(id).data.text;$('text-edit-error').textContent='';$('text-edit-dialog').showModal();$('text-edit-content').focus();}
  }
  window.UXEditCommands=Commands;
})();
