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
    constructor(model,scene,callbacks){this.model=model;this.scene=scene;this.callbacks=callbacks;this.geometry=new UXEditGeometry.Geometry(scene);this.active=false;this.plane='xy';scene.commandTool=this;
      this.toolbar=$('edit-tools');this.cli=$('edit-cli');this.mount();this.render();const canvas=scene.renderer.domElement;
            this.resizeObserver=new ResizeObserver(()=>{const top=this.toolbar.offsetTop+this.toolbar.offsetHeight+8;$('preview-render').style.top=top+'px';for(const id of ['production-panel','production-download'])$(id).style.top=(top+$('preview-render').offsetHeight+8)+'px';});this.resizeObserver.observe(this.toolbar);this.resizeObserver.observe($('preview-render'));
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
    family(title,items){if(!this.activate())return;this.id=null;this.familyTitle=title;this.familyItems=items;this.input='';this.error='';this.render();}
    start(id){const definition=UXEditActions.commands[id];if(!definition)return;if(!this.activate())return;this.closeMenus();this.plane='xy';this.id=id;this.definition=definition;this.index=0;this.values={axis:'z',mode:2,side:'',gap:1};this.ids=[];this.input='';this.hover=null;this.error='';this.choice=null;
      for(const key of ['labelFont','labelSize','labelDepth','labelGray'])this.values[key]=this.model.resolve('global',key).value;
      if(id==='show')this.geometry.reveal(this.model);this.render();}
    step(){return this.id?(this.definition.steps[this.index]||{type:'confirm',prompt:'核对以下内容，空格确认执行；Esc取消。'}):{type:'family'};}
    current(strict=false){const s=this.step();try{
        if(s.type==='objects')return this.ids.slice();if(s.type==='recipe')return null;if(s.type==='choice')return this.choice??s.value;
        if(s.type==='text'){if(!this.input.trim())throw Error('请输入内容');return this.input;}
        if(!this.input.trim()){if(strict)throw Error('请取点、拖拉或输入数值后再推进');return null;}
        if(s.type==='point')return UXEditGeometry.vector(this.input);
        if(s.type==='scalar'){
          if(/[,，;；]/.test(this.input)){const p=UXEditGeometry.vector(this.input),base=s.base?.(this)||this.values.center||[0,0,0];if(s.axis!==undefined){const i=typeof s.axis==='function'?s.axis(this):s.axis,n=(p[i]-base[i])*(s.factor||1);return s.signed?n:Math.abs(n);}return new THREE.Vector3(...p).distanceTo(new THREE.Vector3(...base));}
          return UXEditGeometry.scalar(this.input,!s.signed);
        }return null;
      }catch(e){if(strict)throw e;return null;}}
    next(){if(!this.active||!this.id)return;try{const s=this.step();if(s.type==='confirm'){this.definition.summary(this);const result=this.definition.apply(this),ids=Array.isArray(result)?result:result?[result]:[];this.finish(ids);return;}
        const v=this.current(true);if(s.type==='objects'&&!v.length)throw Error('请至少选择一个适用对象');if(s.type==='scalar'&&(!Number.isFinite(v)||v===0||!s.signed&&v<0))throw Error('尺寸必须有效且非零');
        if(s.type==='text'&&v.length>80)throw Error('文字或组名不能超过80个字符');if(s.styles)for(const key of ['labelFont','labelSize','labelDepth','labelGray'])UXModel.validParam(key,this.values[key]);
        this.definition.accept?.(this,s,v);if(s.type!=='recipe'&&!(this.id==='text-labels'&&s.key==='source'))this.values[s.key]=v;
        this.index++;this.ids=[];this.input=this.step().value||'';this.choice=null;this.hover=null;this.error='';this.callbacks.select(this.step().type==='confirm'?(this.values.objects||this.values.target||(typeof this.values.source==='string'?[this.values.source]:[])):[]);this.render();
      }catch(e){this.error=e.message;this.errorElement.textContent=this.error;}}
    back(){if(!this.active||!this.id||!this.index)return;this.index--;const s=this.step();this.input=s.type==='text'?this.values[s.key]||s.value||'':'';this.ids=s.type==='objects'?(this.id==='text-labels'&&s.key==='source'?[this.values.source]:this.values[s.key]||[]):[];this.choice=s.type==='choice'?this.values[s.key]:null;this.error='';this.callbacks.select(this.ids);this.render();}
    finish(ids){this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.callbacks.select(ids);this.callbacks.message(this.definition.name+'已完成；可在属性中继续编辑。');this.id=null;this.scene.syncPivot();this.render();}
    cancel(report=true){if(!this.active)return;this.active=false;this.geometry.reset();delete this.scene.element.dataset.editCommand;document.querySelector('.property-panel').inert=false;this.drag=null;$('marquee').hidden=true;this.scene.orbit.enabled=true;this.callbacks.select((this.saved||[]).filter(id=>this.model.nodes.has(id)));this.id=null;this.scene.syncPivot();this.render();if(report)this.callbacks.message('命令已取消；没有提交对象或修改。');}
    offer(ids,mode='add'){if(!this.active||this.step().type!=='objects')return;const s=this.step();let valid=[];
      for(let id of ids){id=this.definition.map?.(this,id)||id;if(this.model.nodes.has(id)&&this.definition.eligible(this,id))valid.push(id);}valid=[...new Set(valid)];
      if(ids.length&&!valid.length){this.error='这些对象不适用于当前步骤；请按CLI提示选取。';this.errorElement.textContent=this.error;return false;}
      if(s.single)this.ids=mode==='remove'?[]:valid.slice(-1);else{const set=new Set(this.ids);valid.forEach(id=>mode==='remove'||mode==='toggle'&&set.has(id)?set.delete(id):set.add(id));this.ids=[...set];}
      this.error='';this.callbacks.select(this.ids);this.readout();return true;}
    pickIds(text){const tokens=text.trim().split(/[,，;；]+/).map(v=>v.trim()).filter(Boolean),ids=[];for(const token of tokens){const matches=[...this.model.nodes.values()].filter(n=>n.id===token||n.name===token);if(matches.length!==1)throw Error('对象名不唯一或不存在：'+token+'；可输入对象ID');ids.push(matches[0].id);}return this.offer(ids);}
    readout(){if(!this.active||!this.id)return;const s=this.step(),current=this.current();this.readoutElement.textContent=s.type==='objects'?'已选 '+this.ids.length+' 个：'+this.ids.map(id=>this.model.nodes.get(id)?.name).join('、'):s.type==='point'||s.type==='scalar'?'当前输入 '+(current??this.hover??'—')+' mm；空格下一步，Esc取消。':'';this.errorElement.textContent=this.error;this.geometry.show(this);}
    render(){this.cli.hidden=!this.active;this.cli.replaceChildren();this.cli.dataset.active=String(this.active);const title=document.createElement('div');title.className='edit-cli-title';const strong=document.createElement('strong'),hint=document.createElement('span');strong.textContent=this.active?(this.id?this.definition.name:this.familyTitle):'编辑命令';hint.textContent=this.active?'空格推进／确认 · Esc取消':'先点工具，再选对象或取点';title.append(strong,hint);this.cli.append(title);
      const prompt=document.createElement('p');prompt.className='edit-cli-prompt';prompt.setAttribute('role','status');this.cli.append(prompt);const options=document.createElement('div');options.className='edit-cli-options';this.cli.append(options);
      const option=(label,fn,pressed=false)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.setAttribute('aria-pressed',String(pressed));b.onclick=fn;options.append(b);return b;};
      if(!this.active){prompt.textContent='工具与输入都在编辑区；长度／位置可输入数值，也可鼠标取点或拖拉。';return;}
      if(!this.id){prompt.textContent='点击选择具体命令：';this.familyItems.forEach(([id,label])=>option(label,()=>this.start(id)));option('取消',()=>this.cancel());return;}
      const s=this.step();prompt.textContent=s.prompt;this.errorElement=document.createElement('div');this.errorElement.className='edit-cli-error';this.errorElement.setAttribute('role','alert');this.readoutElement=document.createElement('div');this.readoutElement.className='edit-cli-readout';
      if(s.type==='confirm'){try{prompt.textContent+='\n'+this.definition.summary(this);}catch(e){this.error=e.message;} }
      if(s.type==='point'||s.type==='scalar'||this.id==='text-free'){for(const plane of ['xy','xz','yz']){const b=option(plane.toUpperCase(),()=>{this.plane=plane;this.hover=null;this.render();},plane===this.plane);b.disabled=!!(this.values.center||this.values.corner||this.values.position);}}
      if(s.type==='choice')for(const [value,label] of s.options)option(label,()=>{this.choice=value;this.render();},(this.choice??s.value)===value);
      if(s.styles)this.styleFields();if(s.type==='recipe')this.recipeFields();
      const entry=document.createElement('div');entry.className='edit-cli-entry';if(['point','scalar','text','objects'].includes(s.type)){const input=document.createElement('input');input.id='edit-cli-input';input.className='edit-cli-input';input.autocomplete='off';input.setAttribute('aria-label',s.prompt);input.value=this.input||s.value||'';this.input=input.value;input.placeholder=s.type==='objects'?'可输入唯一名称或ID，用逗号分隔':s.type==='point'?'X, Y, Z（mm）':s.type==='scalar'?'长度（mm），也可拖拉':s.key==='text'?'自由文本':'';
        input.oninput=()=>{this.input=input.value;this.hover=null;this.error='';this.readout();};entry.append(input);}
      const next=document.createElement('button');next.type='button';next.id='edit-cli-next';next.textContent=s.type==='confirm'?'确认执行':'下一步';next.onclick=()=>{if(s.type==='objects'&&this.input.trim()){try{if(!this.pickIds(this.input))return;}catch(e){this.errorElement.textContent=e.message;return;}}this.next();};entry.append(next);
      if(this.index)option('上一步',()=>this.back());option('取消',()=>this.cancel());this.cli.append(entry,this.readoutElement,this.errorElement);this.readout();}
    field(container,label,value,type,change,items=null){const row=document.createElement('label');row.textContent=label;const input=document.createElement(items?'select':'input');if(items)for(const [v,text] of items)input.add(new Option(text,v));else{input.type=type;input.step='any';}input.value=value;input.onchange=()=>{change(items||type==='text'?input.value:input.value.trim()?Number(input.value):NaN);this.readout();if(items)$('edit-cli-next')?.focus();};row.append(input);container.append(row);return input;}
    styleFields(){const box=document.createElement('div');box.className='edit-cli-fields';this.cli.append(box);for(const [key,label] of [['labelFont','字体'],['labelSize','字号mm'],['labelDepth','厚度mm'],['labelGray','灰度']])this.field(box,label,this.values[key],key==='labelFont'?'text':'number',v=>this.values[key]=v);}
    recipeFields(){const v=this.values,box=document.createElement('div');box.className='edit-cli-fields';this.cli.append(box);this.field(box,'排列轴',v.axis,'text',x=>{v.axis=x;this.render();},[['x','X'],['y','Y'],['z','Z']]);this.field(box,'聚合',v.mode,'number',x=>v.mode=Number(x),UXAnnotationMath.MODES[v.axis].map((m,i)=>[String(i),m.name]));
      this.field(box,'放置侧',v.side,'text',x=>v.side=x,[['','自动'],...['x','y','z'].filter(a=>a!==v.axis).flatMap(a=>[['-'+a,'−'+a.toUpperCase()],['+'+a,'+'+a.toUpperCase()]])]);this.field(box,'间距mm',v.gap,'number',x=>v.gap=x);}
    key(e){if(e.defaultPrevented||!this.active||document.querySelector('dialog[open]'))return;if(e.isComposing||e.keyCode===229)return;if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();this.cancel();return;}
      if(e.ctrlKey||e.metaKey||e.altKey||e.key!==' '&&e.key!=='Enter')return;const input=e.target.closest?.('input,textarea,select,[contenteditable=true]');if(input&&input.id!=='edit-cli-input')return;if(input&&this.step().type==='text'&&e.key===' ')return;if(e.repeat){e.preventDefault();return;}e.preventDefault();e.stopImmediatePropagation();$('edit-cli-next')?.click();}
    pointer(e,phase){if(!this.active||!this.id||e.target!==this.scene.renderer.domElement||e.button===2||e.buttons&2)return;const s=this.step();if(!['point','scalar','objects'].includes(s.type))return;e.stopImmediatePropagation();if(phase!=='move')e.preventDefault();
      if(phase==='down'){if(e.button!==0)return;this.drag={x:e.clientX,y:e.clientY,remove:e.ctrlKey||e.metaKey,box:s.type==='objects'&&e.shiftKey};e.target.setPointerCapture(e.pointerId);return;}
      if(phase==='move'){if(s.type!=='objects'){if(this.drag){this.input='';$('edit-cli-input').value='';}this.hover=this.geometry.sample(this,e);this.readout();}else if(this.drag?.box){const r=this.scene.element.getBoundingClientRect(),b=$('marquee');b.hidden=false;b.style.left=Math.min(e.clientX,this.drag.x)-r.left+'px';b.style.top=Math.min(e.clientY,this.drag.y)-r.top+'px';b.style.width=Math.abs(e.clientX-this.drag.x)+'px';b.style.height=Math.abs(e.clientY-this.drag.y)+'px';}return;}
      if(phase==='up'&&this.drag){const d=this.drag;this.drag=null;$('marquee').hidden=true;if(s.type==='objects'){
          let ids;if(d.box){const rect={left:Math.min(d.x,e.clientX),right:Math.max(d.x,e.clientX),top:Math.min(d.y,e.clientY),bottom:Math.max(d.y,e.clientY)};ids=this.id==='show'?this.geometry.hiddenBox(rect):this.model.leaves(['work','refs','annotations']).filter(id=>this.model.active(id)).filter(id=>{const p=this.scene.screen(id);return p.x>=rect.left&&p.x<=rect.right&&p.y>=rect.top&&p.y<=rect.bottom;});}
          else{const id=this.id==='show'?this.geometry.hiddenPick(e):this.scene.pick(e,true);ids=id?[id]:[];}this.offer(ids,d.remove?'remove':'add');
        }else{const value=this.geometry.sample(this,e);if(value!==null){this.input=Array.isArray(value)?value.map(n=>Number(n.toFixed(6))).join(', '):String(Number(value.toFixed(6)));$('edit-cli-input').value=this.input;this.hover=null;this.readout();}else{this.error='当前视角无法稳定取点／拉该轴；可输入数值，或旋转视图／切换平面。';this.errorElement.textContent=this.error;}}}}
    editText(id){this.editId=id;$('text-edit-content').value=this.model.nodes.get(id).data.text;$('text-edit-error').textContent='';$('text-edit-dialog').showModal();$('text-edit-content').focus();}
  }
  window.UXEditCommands=Commands;
})();
