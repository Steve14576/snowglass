/* 小命令表：工具栏与 CLI 共用步骤；最终调用现有对象动作。 */
(() => {
  'use strict';
  const point=(key,prompt,extra={})=>({key,prompt,type:'point',...extra});
  const length=(key,prompt,extra={})=>({key,prompt,type:'scalar',...extra});
  const choose=(key,prompt,options,value)=>({key,prompt,type:'choice',options,value});
  const objects=(key,prompt,extra={})=>({key,prompt,type:'objects',...extra});
  const nameStep={key:'name',type:'text',prompt:'组名〈新建组〉：空格使用默认；修改后Enter提交。',value:'新建组'};
  const groupTypes=['group','labelGroup'],system=['project','global','work','text','vision','refs','annotations'];
  function groupOf(model,id){let n=model.nodes.get(id);while(n&&!groupTypes.includes(n.type))n=model.nodes.get(n.parent);return n?.id||id;}
  function directChild(model,id,parent){let n=model.nodes.get(id);while(n&&n.parent!==parent)n=model.nodes.get(n.parent);return n?.id||id;}
  function changes(c,ids,parent){return ids.flatMap(id=>c.model.changes(id,parent).map(k=>c.model.nodes.get(id).name+'：'+k+'将继承新上级'));}
  function groupCheck(c,ids){const M=c.model,annotations=ids.every(id=>UXAnnotationState.is(M.nodes.get(id))),plain=ids.every(id=>!UXAnnotationState.is(M.nodes.get(id)));
    if(!ids.length||ids.some(id=>system.includes(id))||!annotations&&!plain)throw Error('选择同一分支的对象；标注不能与模型／毛坯混组');
    const ancestors=ids.map(id=>M.ancestors(id)),parent=ancestors[0].find(p=>ancestors.every(a=>a.includes(p)));
    if(!parent||parent==='project')throw Error('模型、毛坯和标注不能跨分支打组');return parent;}
  function moveCheck(c,ids,parent){const M=c.model,p=M.nodes.get(parent);if(!p)throw Error('目标组不存在');
    for(const id of ids){const n=M.nodes.get(id);if(!n||system.includes(id)||id===parent||M.descendants(id).includes(parent))throw Error('不能迁移系统节点或形成循环');
      const annotation=UXAnnotationState.is(n);if(annotation!==UXAnnotationState.is(p))throw Error('标注和模型不能跨分支迁组');
      if(annotation&&!['annotationRoot','labelGroup'].includes(p.type)||!annotation&&!['root','tower','layer','group','reference'].includes(p.type))throw Error('目标不能容纳这些对象');
      const ghost=n.type==='ghost'||M.leaves([id]).some(v=>M.nodes.get(v).type==='ghost'),ref=parent==='refs'||M.ancestors(parent).includes('refs');if(!annotation&&ghost!==ref)throw Error('毛坯不能与模型混组');}}
  const boxSummary=c=>{const b=c.geometry.box(c);return '中心 XYZ '+b.center.join(', ')+' mm\n三边 XYZ '+b.dims.join(' × ')+' mm\n仅作毛坯参照，不进入切片或导出。';};
  const boxApply=c=>{const b=c.geometry.box(c);return c.model.newGhost('box',{position:b.center,dims:[b.dims[0],b.dims[2],b.dims[1]]});};
  const commands={
    'box-center':{name:'插入盒状毛坯·中心',steps:[point('center','指定中心：输入世界 X,Y,Z，或在平面内取点。'),...[0,1,2].map(i=>length('size'+i,'指定 '+['X','Y','Z'][i]+' 向完整边长：输入长度或从中心拖拉。',{axis:i,base:c=>c.values.center,factor:2,dimension:i}))],
      accept(c,s,value){if(s.dimension!==undefined){c.values.dims||=[0,0,0];c.values.dims[s.dimension]=value;}},summary:boxSummary,apply:boxApply},
    'box-three':{name:'插入盒状毛坯·三点',steps:[point('corner','指定底面角点：输入世界 X,Y,Z，或取点。'),point('opposite','指定底面对角点：输入坐标或拖拉底面；两点须在同一平面。',{base:c=>c.values.corner}),length('height','指定高度：输入非零高度或沿法向拖拉；可向负方向。',{signed:true,axis:c=>UXEditGeometry.PLANES[c.plane][2],base:c=>c.values.corner})],
      accept(c,s,v){if(s.key==='opposite'){const a=UXEditGeometry.PLANES[c.plane];if(Math.abs(v[a[2]]-c.values.corner[a[2]])>1e-6||a.slice(0,2).some(i=>Math.abs(v[i]-c.values.corner[i])<1e-6))throw Error('底面两点须同高，两个边长都须非零');}},summary:boxSummary,apply:boxApply},
    sphere:{name:'插入球毛坯',steps:[point('center','指定球心：输入世界 X,Y,Z，或在平面内取点。'),length('radius','指定半径：输入正数或从球心拖拉。')],summary:c=>'球心 XYZ '+c.values.center.join(', ')+' mm\n半径 '+c.values.radius+' mm\n仅作毛坯参照，不进入切片或导出。',apply:c=>c.model.newGhost('sphere',{position:c.values.center,radius:c.values.radius})},
    hide:{name:'隐藏物件',steps:[objects('objects','选择要隐藏的物件；点击加选，Ctrl取消选取，Shift拖动框选。')],eligible:(c,id)=>c.model.canHide(id)&&c.model.active(id),summary:c=>'隐藏 '+c.values.objects.length+' 个对象：不显示、不切片、不导出；对象和缓存保留。',apply(c){c.model.setHidden(c.values.objects,true);return [];}},
    show:{name:'显示物件',steps:[objects('objects','选择临时显示的隐藏物件，也可从树中选择；空格确认，Esc保留原显隐。')],map(c,id){let target=id;for(const p of c.model.ancestors(id))if(c.model.canHide(p)&&!c.model.active(p))target=p;return target;},eligible:(c,id)=>c.model.canHide(id)&&!c.model.active(id),summary:c=>'恢复 '+c.values.objects.length+' 个对象；不清除其成员自己的隐藏状态。',apply(c){c.model.setHidden(c.values.objects,false);return c.values.objects;}},
    'group-new':{name:'新建组',steps:[objects('objects','选择要编组的成员；空格结束选取。'),nameStep],eligible:(c,id)=>!system.includes(id),
      summary(c){const ids=c.model.roots(c.values.objects),parent=groupCheck(c,ids);return '新建「'+c.values.name+'」，'+ids.length+' 个成员。\n世界变换保留。\n'+(changes(c,ids,parent).join('\n')||'没有继承值变化。');},apply:c=>c.model.group(c.values.objects,c.values.name)},
    'group-break':{name:'炸开组',steps:[objects('target','选择要炸开的一个组；可点成员定位其所在组，或从树选组。',{single:true}),choose('keep','组设置〈继续继承〉：空格使用当前处理方式。',[['inherit','继续继承上级'],['keep','保留组的实际覆盖']],'inherit')],map:(c,id)=>groupOf(c.model,id),eligible:(c,id)=>groupTypes.includes(c.model.nodes.get(id)?.type),
      summary(c){const id=c.values.target[0],g=c.model.nodes.get(id);return '炸开「'+g.name+'」，保留 '+c.model.children(id).length+' 个直接成员及世界变换。\n'+(c.values.keep==='keep'?'组实际覆盖下放，不覆盖成员自己的设置。':'移除组覆盖，成员未覆盖项继承新上级。')+'\n组覆盖：'+(Object.keys(g.overrides).join('、')||'无');},apply(c){const id=c.values.target[0],ids=c.model.children(id).map(n=>n.id);c.model.ungroup(id,c.values.keep==='keep');return ids;}},
    'group-add':{name:'向组加入',steps:[objects('target','选择目标组；可点成员定位其所在组，或从树选组。',{single:true}),objects('objects','选择要迁入目标组的对象；空格结束选取。')],
      map:(c,id)=>c.index===0?groupOf(c.model,id):id,eligible:(c,id)=>c.index===0?groupTypes.includes(c.model.nodes.get(id)?.type):!system.includes(id)&&id!==c.values.target[0],
      summary(c){const parent=c.values.target[0],ids=c.model.roots(c.values.objects);moveCheck(c,ids,parent);return '迁入「'+c.model.nodes.get(parent).name+'」：'+ids.length+' 个对象。\n世界变换保留。\n'+(changes(c,ids,parent).join('\n')||'没有继承值变化。');},apply(c){const ids=c.model.roots(c.values.objects);c.model.commit(()=>ids.forEach(id=>c.model.move(id,c.values.target[0])),true);return ids;}},
    'group-remove':{name:'从组移出',steps:[objects('target','选择目标组；可点成员定位其所在组，或从树选组。',{single:true}),objects('objects','选择该组中要移出的成员；移出不是删除。')],
      map:(c,id)=>c.index===0?groupOf(c.model,id):directChild(c.model,id,c.values.target[0]),eligible:(c,id)=>c.index===0?groupTypes.includes(c.model.nodes.get(id)?.type):c.model.nodes.get(id)?.parent===c.values.target[0],
      summary(c){const parent=c.model.nodes.get(c.values.target[0]).parent,ids=c.model.roots(c.values.objects);moveCheck(c,ids,parent);return '移出 '+ids.length+' 个成员到「'+c.model.nodes.get(parent).name+'」。\n世界变换保留。\n'+(changes(c,ids,parent).join('\n')||'没有继承值变化。');},apply(c){const parent=c.model.nodes.get(c.values.target[0]).parent,ids=c.model.roots(c.values.objects);c.model.commit(()=>ids.forEach(id=>c.model.move(id,parent)),true);return ids;}},
    'text-free':{name:'插入自由文本',steps:[{key:'text',type:'text',prompt:'输入文本，Enter继续；空格是文字，样式可用默认。',styles:true},point('position','指定文本中心：输入世界 X,Y,Z，或在平面内定位；字面沿所选平面。')],summary:c=>'自由文本「'+c.values.text+'」\n中心 XYZ '+c.values.position.join(', ')+' mm · 字面 '+c.plane.toUpperCase()+'\n字号 '+c.values.labelSize+' mm；厚度 '+c.values.labelDepth+' mm；灰度 '+c.values.labelGray+'。',apply:c=>c.model.createFreeText(c.values.text,UXEditGeometry.textFrame(c.values.position,c.plane),{labelFont:c.values.labelFont,labelSize:c.values.labelSize,labelDepth:c.values.labelDepth,labelGray:c.values.labelGray})},
    'text-labels':{name:'生成标签文本',steps:[objects('source','选择一个源块；空格继续设置标签生成方式。',{single:true}),{key:'recipe',type:'recipe',prompt:'标签生成〈Z轴／整塔／自动放置〉：空格继续，点击行内文本修改。'}],eligible:(c,id)=>c.model.nodes.get(id)?.type==='block',
      accept(c,s,v){if(s.key==='source')c.values.source=v[0];},summary(c){const p=c.model.planLabels(c.values.source,{axis:c.values.axis,mode:c.values.mode,side:c.values.side,gap:c.values.gap});c.values.plan=p;return '为 '+p.sourceId+' 生成 '+p.labels.length+' 个文本对象；跟随平移／旋转，不继承源缩放。\n已有同源标签保留；本次新建一组，不覆盖手动排版。';},apply:c=>c.model.createLabels(c.values.plan,true)},
    'text-detach':{name:'解绑文本',steps:[objects('objects','选择要解绑的文本或标签组；空格继续。')],eligible:(c,id)=>['label','labelGroup'].includes(c.model.nodes.get(id)?.type),summary:c=>'解除所选文本的源跟随，保留当前内容、样式和世界外观；不删除源对象。',apply(c){c.model.detachText(c.values.objects);return c.values.objects;}}
  };
  window.UXEditActions={commands,groupTypes};
})();
