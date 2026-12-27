/* 所选对象属性：继承值可直接改，改这一项才覆盖；固有身份不继承。 */
(() => {
  'use strict';
  const typeNames={global:'全局配置',root:'权重主体',tower:'塔',layer:'层',group:'操作组',block:'权重功能块',ghost:'毛坯',reference:'毛坯参照',project:'工程',annotationRoot:'文本与标注',labelGroup:'文本组',label:'文本对象'};
  const VIEWS=[['all','通用'],['slice','一级切片 Critical'],['subcell','二级切片 Critical']];
  // 唯一子选项卡注册表：父视图只能选择这里的完整子栏，不能改名称或内容。
  const TAB_REGISTRY={
    space:['空间与排布',['transform','snowpose','layout']],statistics:['模型到数据',['slice']],
    gray:['数据到灰度',['gray']],filter:['位置筛选',['filter']],geometry:['cell 尺寸',['cell']],
    processing:['灰度到加工',['encoding','subcell','solid']],labels:['框壳与文字',['structure','labels']],
    output:['显示与参照',['compose','machine']],results:['结果与边界',['calculation','results']],ghost:['毛坯',['ghost']]
  };
  const GROUPS=Object.entries(TAB_REGISTRY).map(([id,[title]])=>[id,title]);
  const SECTION_GROUPS=Object.fromEntries(Object.entries(TAB_REGISTRY).flatMap(([id,[,sections]])=>sections.map(section=>[section,id])));
  const VIEW_GROUPS={all:Object.keys(TAB_REGISTRY),slice:['statistics','results'],subcell:['gray','filter','processing','labels','output','results']};
  const EFFECTS={immediate:'即时生效 · 不重切',slice:'缺匹配统计时需一级切片 · 下游随动',mapping:'灰度即时映射 · 影响二级来源',subcell:'需二级切片 · 不重算一级统计'};
  // 对象×属性单一声明：字段入口都经过这里；显示分类不等于签名或写入权限。
  const CAPABILITIES=Object.fromEntries([
    ['gridX','slice','slice','统计生成'],['gridY','slice','slice','统计生成'],['gridZ','slice','slice','统计生成'],
    ['sourceConvention','slice','slice','统计生成'],['extraDiagnostics','slice','slice','统计生成'],
    ['channel','slice','slice','统计来源'],['windowMode','mapping','mapping','灰度映射'],['black','mapping','mapping','灰度映射'],['white','mapping','mapping','灰度映射'],['curve','mapping','mapping','灰度映射'],
    ['filter','mapping','mapping','位置筛选'],['cutoff','mapping','mapping','位置筛选'],
    ['cellA','general','immediate','cell 实体'],['cellB','general','immediate','cell 实体'],['cellC','general','immediate','cell 实体'],
    ['secondaryEncoding','general','subcell','二级编码','encoding'],['solidShape','general','immediate','实心形状','encoding'],['solidSegments','general','immediate','椭球细分','encoding'],
    ['subI','subcell','subcell','subcell 数量'],['subJ','subcell','subcell','subcell 数量'],['subK','subcell','subcell','subcell 数量'],
    ['frameT','general','subcell','框与壳'],['frameGray','general','subcell','框与壳'],['shellT','general','subcell','框与壳'],['shellGray','general','subcell','框与壳'],
    ['snowScaleX','general','immediate','中心排布'],['snowScaleY','general','immediate','中心排布'],['snowScaleZ','general','immediate','中心排布'],
    ['snowRotX','general','immediate','中心排布'],['snowRotY','general','immediate','中心排布'],['snowRotZ','general','immediate','中心排布'],
    ['gap','general','immediate','排布配方'],['widthMode','general','immediate','排布配方'],
    ['labelFont','general','subcell','文字与输出','label'],['labelSize','general','subcell','文字与输出','label'],['labelDepth','general','subcell','文字与输出','label'],['labelGray','general','subcell','文字与输出','label'],
    ['squash','general','immediate','全局排布','global'],['depth','general','immediate','全局排布','global'],['pitch','general','immediate','机台参照','global'],['dotUm','general','immediate','机台参照','global'],['speed','general','immediate','机台参照','global']
  ].map(([key,tab,effect,capability,scope])=>[key,{tab,effect,capability,scope:scope||'snow'}]));
  const RANGES={
    gridX:[1,64,1],gridY:[1,64,1],gridZ:[1,64,1],subI:[1,16,1],subJ:[1,16,1],subK:[1,16,1],
    frameT:[0,.5,.001],shellT:[0,.5,.001],frameGray:[0,1,.005],shellGray:[0,1,.002],
    cellA:[.002,.20,.001],cellB:[.002,.20,.001],cellC:[.002,.20,.001],gap:[-.3,.3,.005],labelSize:[.1,4,.05],labelDepth:[0,5,.01],labelGray:[0,1,.005],solidSegments:[4,64,1],
    black:[-.5,1.5,.01],white:[-.5,2.5,.01],cutoff:[0,1,.005],
    squash:[.2,2,.01],depth:[1,30,.1],pitch:[.02,.3,.005],dotUm:[20,120,1],speed:[500,20000,100]
  };
  class Inspector {
    constructor(model,error,actions={}){this.model=model;this.error=error;this.actions=actions;this.ids=[];this.view='all';this.group='space';this.element=document.getElementById('properties');this.curveUI=null;
      this.tabbar=this.makeTabs(VIEWS,'参数视图');this.subtabs=this.makeTabs(GROUPS,'内容分类');this.subtabs.classList.add('property-subtabs');this.identity=document.createElement('div');this.identity.className='property-identity';
      for(const button of this.tabbar.children)button.onclick=()=>this.selectView(button.dataset.tab);
      for(const button of this.subtabs.children)button.onclick=()=>this.selectGroup(button.dataset.tab);
      this.content=document.createElement('div');this.content.className='property-content';this.element.append(this.tabbar,this.subtabs,this.identity,this.content);
      for(const [key,storage] of [['view','property-view'],['group','property-group']])try{const saved=sessionStorage.getItem('snowglass.editor-ux.'+storage);if((key==='view'?VIEWS:GROUPS).some(([id])=>id===saved))this[key]=saved;}catch(e){/* 会话偏好只作显示记忆，不进工程。 */}
    }
    makeTabs(entries,label){const bar=document.createElement('div');bar.className='property-tabs';bar.setAttribute('role','group');bar.setAttribute('aria-label',label);
      for(const [key,text] of entries){const button=document.createElement('button');button.type='button';button.textContent=text;button.dataset.tab=key;bar.append(button);}return bar;}
    applies(key){const spec=CAPABILITIES[key];if(!spec)return false;const types=this.ids.map(id=>this.model.nodes.get(id)?.type);
      if(!types.length)return false;if(spec.scope==='encoding')return true;if(types.includes('global'))return true;
      if(spec.scope==='global')return false;if(spec.scope==='label')return types.some(t=>['label','labelGroup'].includes(t));return true;}
    safe(fn){try{fn();}catch(e){this.error(e.message);this.render();}}
    section(key,title){const d=document.createElement('section');d.className='prop-section';d.dataset.section=key;d.dataset.group=SECTION_GROUPS[key];
      const s=document.createElement('div'),label=document.createElement('span');s.className='prop-section-heading';label.textContent=title;s.append(label);
      const help=window.UXPropertyHelp?.text(key,this);
      if(help){const details=document.createElement('details');details.className='prop-help';const summary=document.createElement('summary');summary.textContent='?';summary.title='查看说明';summary.setAttribute('aria-label',title+'说明');const helpBody=document.createElement('div');helpBody.className='prop-help-body';helpBody.textContent=help;details.append(summary,helpBody);s.append(details);}
      const body=document.createElement('div');body.className='prop-body';d.append(s,body);this.content.append(d);return body;}
    note(body,text,warning=false){const p=document.createElement('p');p.className='prop-note'+(warning?' warning':'');p.textContent=text;body.append(p);}
    field(body,key,label,options=null){
      if(!this.applies(key))return;
      const M=this.model,ids=CAPABILITIES[key].scope==='encoding'?['global']:this.ids,resolved=ids.map(id=>M.resolve(id,key)),mixed=resolved.some(r=>JSON.stringify(r.value)!==JSON.stringify(resolved[0].value)),r=resolved[0];
      const row=document.createElement('div');row.className='prop-row';row.dataset.effect=CAPABILITIES[key].effect;const lab=document.createElement('label');lab.textContent=label;lab.htmlFor='field-'+key;
      let input;
      if(options){input=document.createElement('select');if(mixed)input.add(new Option('混合',''));options.forEach(([value,text])=>input.add(new Option(text,value)));input.value=mixed?'':r.value;}
      else if(typeof r.value==='boolean'){input=document.createElement('input');input.type='checkbox';input.checked=!!r.value;input.indeterminate=mixed;}
      else{input=document.createElement('input');input.type='number';input.step='any';input.value=mixed?'':Number(r.value).toPrecision(6);input.placeholder=mixed?'混合':'';}
      input.id=lab.htmlFor;
      const applyTo=v=>ids.forEach(id=>{if(JSON.stringify(M.resolve(id,key).value)!==JSON.stringify(v))M.put(id,key,v);});
      input.onchange=()=>this.safe(()=>{const value=options?input.value:input.type==='checkbox'?input.checked:Number(input.value);
        if(!options&&input.type!=='checkbox'&&!input.value.trim())throw Error('请输入数值，混合不是零');
        M.commit(()=>applyTo(value));});
      let wrap=input,range=null;
      const spec=RANGES[key];
      if(spec&&input.type==='number'){
        const [min,max,step]=spec;const rng=document.createElement('input');rng.type='range';rng.min=min;rng.max=max;rng.step=step;rng.value=Math.min(max,Math.max(min,Number(r.value)||0));
        rng.setAttribute('aria-label',label+' 滑块');wrap=document.createElement('div');wrap.className='prop-inputs';wrap.append(rng,input);range=rng;
        let dragging=false;
        rng.onpointerdown=()=>{dragging=true;M.beginGesture();};
        rng.oninput=()=>{const v=+rng.value;input.value=v.toPrecision(6);
          try{if(dragging)M.updateGesture(()=>applyTo(v));else{M.commit(()=>applyTo(v));
            // 单步调整（键盘、点击滑轨）会重建面板，把焦点还回同一控件，否则连续按方向键会断。
            requestAnimationFrame(()=>document.getElementById('field-'+key)?.focus());}
          }catch(e){this.error(e.message);}};
        const done=()=>{if(!dragging)return;dragging=false;M.endGesture();};rng.onchange=done;rng.onpointerup=done;rng.onpointercancel=done;
      }
      const button=document.createElement('button');button.className='inherit-button';const global=ids.every(id=>id==='global'),allOwn=resolved.every(v=>v.own);
      button.textContent=global?'—':allOwn?'继':'锁';button.disabled=global;button.title=allOwn?'恢复继承，读取上级当前值':'固定当前有效值为本地覆盖';button.setAttribute('aria-label',label+' 继承状态');
      button.onclick=()=>this.safe(()=>M.commit(()=>ids.forEach(id=>{if(allOwn)M.drop(id,key);else M.put(id,key,CurveMath.copy(M.resolve(id,key).value));})));
      const source=document.createElement('div');source.className='prop-source'+(allOwn?' local':'');
      const full=CAPABILITIES[key].scope==='encoding'?'全局唯一 · 不做对象覆盖':mixed?'混合值 · 查看成员差异':global?'全局默认':allOwn?'本地覆盖':'继承自：'+M.nodes.get(r.source).name;
      source.textContent=CAPABILITIES[key].scope==='encoding'?'全局唯一':mixed?'混合':global?'默认':allOwn?'本地':'继承';
      source.title=full+'\n'+EFFECTS[CAPABILITIES[key].effect];lab.title=EFFECTS[CAPABILITIES[key].effect];
      row.append(lab,button);if(wrap===input)row.append(input);else row.append(wrap);row.append(source);body.append(row);
    }
    textField(body,key,label,placeholder=''){
      if(!this.applies(key))return;
      const M=this.model,ids=this.ids,resolved=ids.map(id=>M.resolve(id,key)),r=resolved[0];
      const row=document.createElement('div');row.className='prop-row';
      const lab=document.createElement('label');lab.textContent=label;lab.htmlFor='field-'+key;
      const input=document.createElement('input');input.type='text';input.id=lab.htmlFor;input.maxLength=80;input.placeholder=placeholder;input.value=r.value||'';
      input.onchange=()=>this.safe(()=>M.commit(()=>ids.forEach(id=>M.put(id,key,input.value))));
      const button=document.createElement('button');button.className='inherit-button';const allOwn=resolved.every(v=>v.own);
      button.textContent=allOwn?'继':'锁';button.title=allOwn?'恢复继承':'固定当前文字为本地值';
      button.onclick=()=>this.safe(()=>M.commit(()=>ids.forEach(id=>{if(allOwn)M.drop(id,key);else M.put(id,key,M.resolve(id,key).value);})));
      const source=document.createElement('div');source.className='prop-source'+(allOwn?' local':'');
      const full=ids.every(id=>id==='global')?'全局默认':allOwn?'本地覆盖':'继承自：'+M.nodes.get(r.source).name;
      source.textContent=ids.every(id=>id==='global')?'默认':allOwn?'本地':'继承';source.title=full+'\n'+EFFECTS[CAPABILITIES[key].effect];lab.title=EFFECTS[CAPABILITIES[key].effect];
      row.append(lab,button,input,source);body.append(row);
    }
    activeField(body){
      const M=this.model,ids=this.ids.filter(id=>M.canHide(id));if(!ids.length)return;const states=ids.map(id=>M.active(id)),mixed=states.some(v=>v!==states[0]),shown=states.every(Boolean);
      const row=document.createElement('div');row.className='prop-row';const label=document.createElement('label');label.textContent='显示并进入作品';label.htmlFor='field-active';
      const input=document.createElement('input');input.type='checkbox';input.id=label.htmlFor;input.checked=shown;input.indeterminate=mixed;
      input.onchange=()=>this.safe(()=>M.setHidden(ids,!input.checked));
      const source=document.createElement('div');source.className='prop-source';source.textContent=mixed?'混合状态':'隐藏保留对象与缓存';source.title='隐藏时不显示、不切片、不导出；对象与缓存保留。';
      row.append(label,input,source);body.append(row);
    }
    transform(body){
      const M=this.model,ids=this.ids,single=ids.length===1?M.nodes.get(ids[0]):null;
      const editable=single&&!['global','project','reference','annotationRoot'].includes(single.type);
      if(ids.length>1&&this.actions.transformCenter){
        const row=document.createElement('div');row.className='prop-row';const label=document.createElement('label');label.textContent='旋转／缩放中心';label.htmlFor='selection-transform-center';
        const input=document.createElement('select');input.id=label.htmlFor;input.add(new Option('总体（选区中心）','group'));input.add(new Option('各自（每个成员中心）','individual'));input.value=this.actions.selectionCenter();
        input.onchange=()=>this.actions.transformCenter(input.value);row.append(label,input);body.append(row);

      }
      if(!editable){
        const box=M.bounds(ids);if(box.isEmpty())return;
        this.note(body,'多选只读；整体参数化请先打组。');
        const read=document.createElement('p');read.className='readonly-readout';
        read.textContent=`世界中心 ${box.getCenter(new THREE.Vector3()).toArray().map(v=>v.toFixed(3)).join(', ')} mm · 包围盒 ${box.getSize(new THREE.Vector3()).toArray().map(v=>v.toFixed(3)).join(' × ')} mm`;
        body.append(read);return;
      }
      if(single.type==='labelGroup'){
        const row=document.createElement('div');row.className='prop-row';const label=document.createElement('label');label.textContent='旋转／缩放中心';label.htmlFor='label-transform-center';
        const input=document.createElement('select');input.id=label.htmlFor;input.add(new Option('整组中心','group'));input.add(new Option('各标签自身中心','individual'));input.value=UXAnnotationState.centerMode(M,single.id);
        input.onchange=()=>this.safe(()=>M.setLabelCenter(single.id,input.value));row.append(label,input);body.append(row);

      }
      if(single.type==='group'){
        // 与标签组同一个双中心实践，用在操作组／块组上。
        const row=document.createElement('div');row.className='prop-row';const label=document.createElement('label');label.textContent='旋转／缩放中心';label.htmlFor='group-transform-center';
        const input=document.createElement('select');input.id=label.htmlFor;input.add(new Option('总体（绕组中心）','group'));input.add(new Option('各自（绕每块自身中心）','individual'));input.value=M.groupCenter(single.id);
        input.onchange=()=>this.safe(()=>M.setGroupCenter(single.id,input.value));row.append(label,input);body.append(row);

      }

      const trs=M.localTRS(single.id);
      for(const [key,title,values,factor,hint] of [
        ['t','偏移 mm',trs.t,1,'可负值；0 即回到默认位置。'],
        ['r','旋转 °',trs.r.map(v=>v*180/Math.PI),1,'绕上级默认姿态，XYZ 顺序。'],
        ['s','缩放倍数',trs.s,1,'必须非零，1 为默认尺寸。']
      ]){
        const p=document.createElement('p');p.className='subheading';p.textContent=title;p.title=hint;
        const grid=document.createElement('div');grid.className='transform-grid';body.append(p,grid);
        values.forEach((v,axis)=>{
          const label=document.createElement('label');label.textContent=['X','Y','Z'][axis];
          const input=document.createElement('input');input.type='number';input.step='any';
          input.value=v.toFixed(key==='s'?4:3);
          input.dataset.trs=key;input.dataset.axis=axis;
          input.setAttribute('aria-label',title+' '+label.textContent);
          label.append(input);grid.append(label);
          input.onchange=()=>this.safe(()=>{
            if(!input.value.trim()||!Number.isFinite(+input.value))throw Error('请输入有效变换数值');
            const next=M.localTRS(single.id);
            if(key==='t')next.t[axis]=+input.value;
            else if(key==='r')next.r[axis]=+input.value*Math.PI/180;
            else{if(Math.abs(+input.value)<1e-6)throw Error('缩放不能为 0');next.s[axis]=+input.value;}
            M.setLocalTRS(single.id,next);
          });
        });

      }
      const box=M.bounds([single.id]);
      if(!box.isEmpty()){
        const read=document.createElement('p');read.className='readonly-readout';
        read.textContent=`世界包围盒 ${box.getSize(new THREE.Vector3()).toArray().map(v=>v.toFixed(3)).join(' × ')} mm`;
        body.append(read);
      }
    }
    render(){
      const M=this.model;this.ids=this.ids.filter(id=>M.nodes.has(id));const ids=this.ids;
      document.getElementById('property-kind').textContent=ids.length===1?typeNames[M.nodes.get(ids[0]).type]:'';this.content.textContent='';this.identity.textContent='';this.curveUI=null;this.tabbar.hidden=!ids.length;
      const summary=document.getElementById('property-summary');summary.textContent=ids.length?'当前作用域：'+(ids.length===1&&ids[0]==='global'?'全局默认':ids.map(id=>M.nodes.get(id).name).join('、')):'在树或视口选择对象';summary.title='修改值才建立本地覆盖，其余实时继承；内容分类只改变查看，不改变修改对象。';
      if(!ids.length){this.syncPresentation();return;}const first=M.nodes.get(ids[0]),global=ids.length===1&&first.type==='global';
      if(ids.length===1&&['group','ghost','labelGroup'].includes(first.type)){const input=document.createElement('input');input.type='text';input.value=first.name;input.setAttribute('aria-label','对象名称');input.onchange=()=>this.safe(()=>M.rename(first.id,input.value));this.identity.append(input);}
      if(ids.every(id=>!['global','project','reference','annotationRoot'].includes(M.nodes.get(id).type)))this.transform(this.section('transform','变换 · 相对默认位置'));
      if(UXAnnotationUI.render(this)){this.syncPresentation();return;}
      if(ids.length===1&&first.type==='ghost'){
        const body=this.section('ghost','毛坯基本特征与参照'),d=first.data;
        const fields=d.shape==='box'?[['宽 mm · 局部X',0,d.dims[0]],['高 mm · 局部Z',1,d.dims[1]],['深 mm · 局部Y',2,d.dims[2]]]:d.shape==='sphere'?[['半径 mm','radius',d.radius]]:[['半径 mm','radius',d.radius],['高度 mm','height',d.height]];
        fields.push(['向内预留 mm','margin',d.margin]);for(const [name,key,value] of fields){const label=document.createElement('div');label.className='prop-row';const span=document.createElement('span');span.textContent=name;const input=document.createElement('input');input.type='number';input.step='any';input.value=value;input.dataset.ghostKey=key;input.setAttribute('aria-label',name);input.onchange=()=>this.safe(()=>{if(!input.value.trim())throw Error('请输入尺寸');M.ghostField(first.id,key,+input.value);});label.append(span,input);body.append(label);}
        const button=document.createElement('button');button.textContent=M.primaryGhost===first.id?'当前主参照':'设为主参照';button.disabled=M.primaryGhost===first.id;button.onclick=()=>M.commit(()=>M.primaryGhost=first.id);body.append(button);this.note(body,'仅作参照，不缩放模型或触发重算。');this.syncPresentation();return;
      }
      if(ids.some(id=>['project','reference','ghost'].includes(M.nodes.get(id).type))){this.note(this.content,'此选择没有雪花算法属性。');this.syncPresentation();return;}
      const slice=this.section('slice','一级切片 · 统计生成');
      this.field(slice,'gridX','数据局部 X 格数上限');this.field(slice,'gridY','数据局部 Y 格数上限');this.field(slice,'gridZ','数据局部 Z 格数上限');
      this.note(slice,'修改网格后需执行一级切片。');
      const channelOptions=[['full','完整权重幅度'],['feature','谱／直接特征'],['rowcol','行列强度'],['residual','谱残差幅度']];
      this.field(slice,'channel','统计来源',channelOptions);
      this.field(slice,'sourceConvention','权重数值约定',[['gguf','GGUF文件原值'],['hf','HF约定对齐（可选）']]);
      this.field(slice,'extraDiagnostics','额外诊断统计（可选）');

      const encoding=this.section('encoding','二级编码 · 全局唯一');
      const mode=M.resolve('global','secondaryEncoding').value;
      this.field(encoding,'secondaryEncoding','二级编码',[['radial','径向 subcell · 点数表达灰度'],['binary','二进制 subcell · 一位一灰度 bit'],['solid','实心 cell 大小 · 实体表达数值']]);
      this.note(encoding,mode==='solid'?'零灰度不生成实体；此模式不包含框和壳。':mode==='binary'?'点数不代表视觉明暗。':'点数随灰度增加。',mode!=='radial');
      const envelopes=ids.map(id=>M.cellSize(id)),same=envelopes.every(v=>JSON.stringify(v)===JSON.stringify(envelopes[0]));
      this.note(encoding,'当前 cell 包络：'+(same?envelopes[0].map(v=>Number(v.toPrecision(6))).join(' × ')+' mm':'所选对象的 ABC 不同'));
      const gray=this.section('gray','数据到灰度 · 即时缓存映射');
      this.field(gray,'windowMode','输入窗口',[['range','每张量实际跨度'],['reference','原幅度参考标尺']]);this.field(gray,'black','黑端 · 相对输入');this.field(gray,'white','白端 · 相对输入');
      this.note(gray,'仅映射已有统计，不读取原权重。');
      if(ids.length===1&&this.view!=='slice'){const container=document.createElement('div');gray.append(container);this.curveUI=new UXCurveUI(container,M,ids[0],text=>this.error(text));}
      else this.note(gray,'统一编辑曲线请先打组。');
      const support=this.section('filter','独立位置筛选');this.field(support,'filter','启用筛选');this.field(support,'cutoff','曲线前输入门槛');
      const cell=this.section('cell','cell 三边尺寸 · a/b/c（mm）');
      for(const [key,label] of [['cellA','a · 对象 X 边长 mm'],['cellB','b · 对象 Y 边长 mm'],['cellC','c · 对象 Z 边长 mm']])this.field(cell,key,label);
      this.note(cell,'A/B/C 随对象轴；修改尺寸不重切。');
      const sub=this.section('subcell','二级离散化 · subcell 数量 i/j/k');
      if(mode==='solid')this.note(sub,'实心模式不使用 subcell。');
      else{
        for(const [key,label] of [['subI','i · cell 内 X 向 subcell 个数'],['subJ','j · cell 内 Y 向 subcell 个数'],['subK','k · cell 内 Z 向 subcell 个数']])this.field(sub,key,label);
        this.note(sub,'修改数量后需执行二级切片。');
        const capacities=ids.map(id=>M.subcellCounts(id).reduce((n,v)=>n*v,1));
        this.note(sub,capacities.every(n=>n===capacities[0])?(mode==='binary'?`${capacities[0]} bit · 2^${capacities[0]} 档`:`${capacities[0]} 个位置 · ${capacities[0]+1} 档`):'所选对象的容量不同');
        if(ids.length===1)this.note(sub,'subcell 三边 mm：'+M.cellSize(ids[0]).map((v,axis)=>Number((v/M.subcellCounts(ids[0])[axis]).toPrecision(6))).join(' × ')+'（a/i、b/j、c/k）。');
      }
      const solid=this.section('solid','实心实体形状');
      if(mode==='solid'){
        this.field(solid,'solidShape','实体形状',[['box','长方体'],['ellipsoid','椭球']]);
        if(M.resolve('global','solidShape').value==='ellipsoid')this.field(solid,'solidSegments','椭球经向细分');
      }else this.note(solid,'仅实心编码使用。');
      const structure=this.section('structure','框与包络壳');
      if(mode==='solid')this.note(structure,'当前方案不包含框与包络壳。',true);
      else for(const [key,label] of [['frameT','框截面 mm'],['frameGray','框输出灰度'],['shellT','包络壳厚 mm'],['shellGray','壳输出灰度']])this.field(structure,key,label);
      const pose=this.section('snowpose','cell 中心排布变换（每块可覆盖）');for(const [key,label] of [['snowScaleX','中心排布局部 X 缩放倍数'],['snowScaleY','中心排布局部 Y 缩放倍数'],['snowScaleZ','中心排布局部 Z 缩放倍数'],['snowRotX','中心排布局部 X 旋转 rad'],['snowRotY','中心排布局部 Y 旋转 rad'],['snowRotZ','中心排布局部 Z 旋转 rad']])this.field(pose,key,label);

      if(mode!=='solid')this.note(structure,'厚度 0 不生成；灰度 0 保留几何但不显影。');
      const layout=this.section('layout','排布配方');this.field(layout,'gap','块间隙增减 mm');this.field(layout,'widthMode','槽位组块宽',[['equal','同组等宽'],['params','按参数规模']]);
      if(global){this.field(layout,'squash','纵向压缩配方');this.field(layout,'depth','基础配方深度 mm');}
      const compose=this.section('compose','显示与作品组成');this.activeField(compose);
      const label=this.section('labels','文字与输出');
      if(ids.length===1&&first.type==='block')UXAnnotationUI.controls(this,label,first.id);
      this.textField(label,'labelFont','新标签默认字体','如 Microsoft YaHei');
      this.field(label,'labelSize','新标签默认字号标尺 mm');
      this.field(label,'labelDepth','新标签默认厚度 mm');this.field(label,'labelGray','新标签默认灰度');
      this.note(label,'仅设置新标签的默认样式。');
      if(global){const machine=this.section('machine','全局机台与后验参照');for(const [key,text] of [['pitch','机台点距 mm'],['dotUm','爆点点径 μm'],['speed','打点速度 / 秒']])this.field(machine,key,text);this.note(machine,'未核实参照，不代表可辨灰阶或加工安全。',true);}
      const calculation=this.section('calculation','后续计算边界');this.note(calculation,'缺匹配统计时需执行一级切片。',true);
      this.resultsBody=this.section('results','所选真实统计与来源');this.note(this.resultsBody,'正在载入所选对象的已有统计……');this.syncPresentation();
    }
    syncPresentation(){
      const sections=[...this.content.querySelectorAll('.prop-section')],populated=d=>d.querySelector('.prop-body')?.childElementCount>0;
      if(!sections.some(d=>VIEW_GROUPS[this.view].includes(d.dataset.group)&&populated(d)))this.view='all';
      this.tabbar.hidden=!this.ids.length;this.subtabs.hidden=!this.ids.length;
      const allowed=VIEW_GROUPS[this.view],groups=new Set(sections.filter(d=>allowed.includes(d.dataset.group)&&populated(d)).map(d=>d.dataset.group));
      if(!groups.has(this.group))this.group=groups.values().next().value||null;
      for(const d of sections)d.hidden=!allowed.includes(d.dataset.group)||d.dataset.group!==this.group;
      this.identity.hidden=this.view!=='all'||!this.identity.childElementCount;
      for(const [bar,current] of [[this.tabbar,this.view],[this.subtabs,this.group]])for(const button of bar.children){const key=button.dataset.tab;
        button.hidden=bar===this.tabbar?!sections.some(d=>VIEW_GROUPS[key].includes(d.dataset.group)&&populated(d)):!groups.has(key);
        button.setAttribute('aria-pressed',String(key===current));}
    }
    selectView(key){if(!VIEWS.some(([id])=>id===key))return;this.view=key;try{sessionStorage.setItem('snowglass.editor-ux.property-view',key);}catch(e){}this.render();}
    selectGroup(key){this.group=key;try{sessionStorage.setItem('snowglass.editor-ux.property-group',key);}catch(e){}this.syncPresentation();}
    selection(ids){const types=ids.map(id=>this.model.nodes.get(id)?.type);
      if(this.view==='slice'&&types.every(t=>['label','labelGroup','annotationRoot','ghost'].includes(t)))this.view='all';
      this.ids=ids;this.render();}
    updateTransform(){
      const single=this.ids.length===1?this.model.nodes.get(this.ids[0]):null;
      if(!single||['global','project','reference','annotationRoot'].includes(single.type))return;
      const trs=this.model.localTRS(single.id);
      this.element.querySelectorAll('[data-trs]').forEach(input=>{
        if(input===document.activeElement)return;
        const k=input.dataset.trs,a=+input.dataset.axis;
        const v=k==='t'?trs.t[a]:k==='r'?trs.r[a]*180/Math.PI:trs.s[a];
        input.value=v.toFixed(k==='s'?4:3);
      });
      const box=this.model.bounds([single.id]),read=this.element.querySelector('.readonly-readout');
      if(read&&!box.isEmpty())read.textContent=`世界包围盒 ${box.getSize(new THREE.Vector3()).toArray().map(v=>v.toFixed(3)).join(' × ')} mm（只读；随偏移／旋转／缩放变化）`;
    }
    results(results){
      if(!this.resultsBody?.isConnected)return;this.resultsBody.textContent='';let total=0;
      for(const r of results){total+=r.count;this.note(this.resultsBody,r.id+' · '+r.status+' · '+r.count+'候选格 / '+(r.positive||0)+'正灰度格');
        for(const p of r.pieces){const div=document.createElement('div');div.className='source-piece';div.textContent=`${p.tensor} / ${p.name} · ${p.used} · ${p.source_convention==='gguf'?'GGUF原值':'HF约定'} · ${p.grid.join('×')} · 每格${Math.min(...p.counts)}–${Math.max(...p.counts)}值 · 源窗[${p.window.low.toPrecision(5)}, ${p.window.high.toPrecision(5)}]`;this.resultsBody.append(div);}
        r.caveats?.forEach(v=>this.note(this.resultsBody,v,true));
      }this.note(this.resultsBody,'统计来源：'+this.model.provenance.source_run+'。总候选格 '+total+'；不等于爆点数。');
    }
  }
  window.UXInspector=Inspector;
})();
