/* 具体命令表：每个条目是一条独立命令，工具栏与 CLI 共用；选项只属于当前命令。 */
(() => {
  'use strict';
  const point=(key,prompt,extra={})=>({key,prompt,type:'point',...extra});
  const length=(key,prompt,extra={})=>({key,prompt,type:'scalar',...extra});
  const objects=(key,prompt,extra={})=>({key,prompt,type:'objects',...extra});
  const option=(key,label,choices,extra={})=>({key,label,choices,...extra});
  const axes=['x','y','z'];
  const plane=option('plane','取点平面',[['xy','XY'],['xz','XZ'],['yz','YZ']],{
    get:c=>c.plane,
    set(c,value){if(c.plane!==value){c.plane=value;c.invalidateGeometryInput(true);}}
  });
  const boxMode=option('boxMode','构造方式',[['center','中心'],['three','三点']],{
    set(c,mode){if(c.values.boxMode===mode)return;c.values.boxMode=mode;
      for(const key of ['center','dims','size0','size1','size2','corner','opposite','height'])delete c.values[key];
      c.invalidateGeometryInput(false);
    }
  });
  const styles=[['labelFont','字体'],['labelSize','字号（mm）'],['labelDepth','厚度（mm）'],['labelGray','灰度']];
  const styleNode={key:'style',label:'文字样式',display:c=>styles.every(([key])=>c.values[key]===c.model.resolve('global',key).value)?'默认':'自定',
    children:styles.map(([key,label])=>({key,label,input:key==='labelFont'?'text':'number',validate:value=>UXModel.validParam(key,value)}))};
  function setLabelAxis(c,axis){
    const v=c.values;if(v.axis===axis)return;
    // 模式序号随轴变化；按固定轴匹配同一个截面，不沿用序号的巧合。
    const fixed=UXAnnotationMath.MODES[v.axis][v.mode].fixed;
    const mode=UXAnnotationMath.MODES[axis].findIndex(item=>item.fixed===fixed);
    v.axis=axis;v.mode=mode<0?2:mode;
    if(v.side[1]===axis)v.side='';
  }
  const labelOptions=[
    option('axis','排列轴',axes.map(a=>[a,a.toUpperCase()]),{set:setLabelAxis}),
    option('mode','聚合方式',c=>UXAnnotationMath.MODES[c.values.axis].map((m,i)=>[i,m.name])),
    option('side','放置侧',c=>[['','自动'],...axes.filter(a=>a!==c.values.axis).flatMap(a=>[['-'+a,'−'+a.toUpperCase()],['+'+a,'+'+a.toUpperCase()]])]),
    {key:'gap',label:'间距（mm）',input:'number',validate:value=>{if(value<0)throw Error('间距不能为负');}}
  ];
  const groupTypes=['group','labelGroup'],system=['project','global','work','text','vision','refs','annotations'];
  const contentSelectable=(model,id)=>model.nodes.has(id)&&model.nodes.get(id).type!=='ghost'&&id!=='refs'&&!model.ancestors(id).includes('refs');
  const groupSelectable=(c,id)=>contentSelectable(c.model,id);
  function groupOf(model,id){let n=model.nodes.get(id);while(n&&!groupTypes.includes(n.type))n=model.nodes.get(n.parent);return n?.id||id;}
  function directChild(model,id,parent){let n=model.nodes.get(id);while(n&&n.parent!==parent)n=model.nodes.get(n.parent);return n?.id||id;}
  function groupCheck(c,ids){const M=c.model,annotations=ids.every(id=>UXAnnotationState.is(M.nodes.get(id))),plain=ids.every(id=>!UXAnnotationState.is(M.nodes.get(id)));
    if(!ids.length||ids.some(id=>system.includes(id))||!annotations&&!plain)throw Error('选择同一分支的对象；标注不能与模型／毛坯混组');
    const ancestors=ids.map(id=>M.ancestors(id)),parent=ancestors[0].find(p=>ancestors.every(a=>a.includes(p)));
    if(!parent||parent==='project')throw Error('模型、毛坯和标注不能跨分支打组');return parent;}
  function moveCheck(c,ids,parent){const M=c.model,p=M.nodes.get(parent);if(!p)throw Error('目标组不存在');
    for(const id of ids){const n=M.nodes.get(id);if(!n||system.includes(id)||id===parent||M.descendants(id).includes(parent))throw Error('不能迁移系统节点或形成循环');
      const annotation=UXAnnotationState.is(n);if(annotation!==UXAnnotationState.is(p))throw Error('标注和模型不能跨分支迁组');
      if(annotation&&!['annotationRoot','labelGroup'].includes(p.type)||!annotation&&!['root','tower','layer','group','reference'].includes(p.type))throw Error('目标不能容纳这些对象');
      const ghost=n.type==='ghost'||M.leaves([id]).some(v=>M.nodes.get(v).type==='ghost'),ref=parent==='refs'||M.ancestors(parent).includes('refs');if(!annotation&&ghost!==ref)throw Error('毛坯不能与模型混组');}}
  const boxApply=c=>{const b=c.geometry.box(c);if(!b)throw Error('长方体几何尚未完成');return c.model.newGhost('box',{position:b.center,dims:[b.dims[0],b.dims[2],b.dims[1]]});};
  const centerSteps=[point('center','指定中心:',{params:[boxMode,plane]}),...[0,1,2].map(i=>length('size'+i,'指定 '+['X','Y','Z'][i]+' 向边长:',{axis:i,base:c=>c.values.center,factor:2,dimension:i}))];
  const threeSteps=[point('corner','指定底面角点:',{params:[boxMode,plane]}),point('opposite','指定底面对角点:',{base:c=>c.values.corner}),length('height','指定高度:',{signed:true,axis:c=>UXEditGeometry.PLANES[c.plane][2],base:c=>c.values.corner})];
  const commands={
    box:{name:'长方体',aliases:['box','毛坯','长方体毛坯','盒状','盒状毛坯'],defaults:{boxMode:'three'},steps:c=>(c.values.boxMode==='three'?threeSteps:centerSteps),
      accept(c,s,value){
        if(s.key==='opposite'){
          const [u,v,n]=UXEditGeometry.PLANES[c.plane],a=c.values.corner;
          if(Math.abs(a[n]-value[n])>1e-6||[u,v].some(i=>Math.abs(a[i]-value[i])<1e-6))throw Error('底面两点须同高且两边非零');
        }
        if(s.dimension!==undefined){c.values.dims||=[0,0,0];c.values.dims[s.dimension]=value;}
      },
      apply:boxApply},
    sphere:{name:'球',aliases:['sphere','球毛坯'],steps:[point('center','指定球心:',{params:[plane]}),length('radius','指定半径:')],
      apply:c=>c.model.newGhost('sphere',{position:c.values.center,radius:c.values.radius})},
    hide:{name:'隐藏',aliases:['hide'],selectable:groupSelectable,steps:[objects('objects','选择要隐藏的对象:')],eligible:(c,id)=>c.model.canHide(id)&&c.model.active(id),
      apply(c){c.model.setHidden(c.values.objects,true);return [];}},
    show:{name:'显示',aliases:['show'],steps:[objects('objects','选择要显示的对象:')],map(c,id){let target=id;for(const p of c.model.ancestors(id))if(c.model.canHide(p)&&!c.model.active(p))target=p;return target;},eligible:(c,id)=>c.model.canHide(id)&&!c.model.active(id),
      apply(c){c.model.setHidden(c.values.objects,false);return c.values.objects;}},
    'group-new':{name:'新建组',aliases:['group-new','打组'],selectable:groupSelectable,steps:[objects('objects','选择要编组的对象:'),{key:'name',type:'text',prompt:'组名:',value:'新建组'}],eligible:(c,id)=>!system.includes(id),
      apply(c){const ids=c.model.roots(c.values.objects);groupCheck(c,ids);return c.model.group(c.values.objects,c.values.name);}},
    'group-break':{name:'炸开组',aliases:['group-break','解组'],selectable:groupSelectable,defaults:{keep:'inherit'},steps:[objects('target','选择要炸开的组:',{single:true}),{type:'params',prompt:'处理组设置:',params:[option('keep','组设置',[['inherit','继承上级'],['keep','保留覆盖']])]}],map:(c,id)=>groupOf(c.model,id),eligible:(c,id)=>groupTypes.includes(c.model.nodes.get(id)?.type),
      apply(c){const id=c.values.target[0],ids=c.model.children(id).map(n=>n.id);c.model.ungroup(id,c.values.keep==='keep');return ids;}},
    'group-add':{name:'向组加入',aliases:['group-add'],selectable:groupSelectable,steps:[objects('target','选择目标组:',{single:true}),objects('objects','选择要加入的对象:')],
      map:(c,id)=>c.index===0?groupOf(c.model,id):id,eligible:(c,id)=>c.index===0?groupTypes.includes(c.model.nodes.get(id)?.type):!system.includes(id)&&id!==c.values.target[0],
      apply(c){const parent=c.values.target[0],ids=c.model.roots(c.values.objects);moveCheck(c,ids,parent);c.model.commit(()=>ids.forEach(id=>c.model.move(id,parent)),true);return ids;}},
    'group-remove':{name:'从组移出',aliases:['group-remove'],selectable:groupSelectable,steps:[objects('target','选择目标组:',{single:true}),objects('objects','选择要移出的对象:')],
      map:(c,id)=>c.index===0?groupOf(c.model,id):directChild(c.model,id,c.values.target[0]),eligible:(c,id)=>c.index===0?groupTypes.includes(c.model.nodes.get(id)?.type):c.model.nodes.get(id)?.parent===c.values.target[0],
      apply(c){const parent=c.model.nodes.get(c.values.target[0]).parent,ids=c.model.roots(c.values.objects);moveCheck(c,ids,parent);c.model.commit(()=>ids.forEach(id=>c.model.move(id,parent)),true);return ids;}},
    'text-free':{name:'自由文本',aliases:['text-free','文字'],steps:[{key:'text',type:'text',prompt:'输入文本:',params:[styleNode]},point('position','指定文本中心:',{params:[plane]})],
      init(c){for(const [key] of styles)c.values[key]=c.model.resolve('global',key).value;},
      apply:c=>c.model.createFreeText(c.values.text,UXEditGeometry.textFrame(c.values.position,c.plane),{labelFont:c.values.labelFont,labelSize:c.values.labelSize,labelDepth:c.values.labelDepth,labelGray:c.values.labelGray})},
    'text-labels':{name:'生成标签文本',aliases:['text-labels','标签'],defaults:{axis:'z',mode:2,side:'',gap:1},steps:[objects('source','选择源块:',{single:true}),{type:'params',prompt:'生成标签:',params:labelOptions}],eligible:(c,id)=>c.model.nodes.get(id)?.type==='block',
      accept(c,s,v){return v[0];},
      apply(c){const p=c.model.planLabels(c.values.source,{axis:c.values.axis,mode:c.values.mode,side:c.values.side,gap:c.values.gap});return c.model.createLabels(p,true);}},
    'text-detach':{name:'解绑文本',aliases:['text-detach'],steps:[objects('objects','选择要解绑的文本:')],eligible:(c,id)=>['label','labelGroup'].includes(c.model.nodes.get(id)?.type),
      apply(c){c.model.detachText(c.values.objects);return c.values.objects;}}
  };
  const toolbar=[{main:'box',label:'毛坯',items:['box','sphere']},{main:'hide',items:['hide','show']},{main:'group-new',items:['group-new','group-break','group-add','group-remove']},{main:'text-free',items:['text-free','text-labels','text-detach']}];
  window.UXEditActions={commands,toolbar,groupTypes,contentSelectable};
})();
