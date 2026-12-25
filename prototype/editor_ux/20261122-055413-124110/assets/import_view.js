/* 导入预览只显示真实接口数据；层级按需展开，不提前建满张量 DOM。 */
(() => {
  'use strict';
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const size=n=>n==null?'未知大小':n>=1e9?(n/1e9).toFixed(2)+' GB':(n/1e6).toFixed(2)+' MB';
  const roles={text:'主权重组件',vision:'视觉组件',shared:'无层号／共享参数',encoder:'编码器',decoder:'解码器',weight:'权重',index:'分片索引',config:'配置',other:'其他文件'};
  function lazy(title,fn){const d=el('details'),s=el('summary',title);d.append(s);d.addEventListener('toggle',()=>{if(d.open&&!d.dataset.loaded){d.dataset.loaded='1';fn(d);} });return d;}
  function pages(host,items,render){let done=0;const more=el('button','展开更多','import-more');more.type='button';
    const add=()=>{const end=Math.min(done+100,items.length);for(;done<end;done++)host.insertBefore(render(items[done]),more);more.hidden=done>=items.length;more.textContent=`展开更多（${done}/${items.length}）`;};host.append(more);more.onclick=add;add();}
  function files(host,items){
    const table=el('table',null,'import-files'),head=el('thead'),row=el('tr');for(const t of ['文件／来源','角色','大小','状态'])row.append(el('th',t));head.append(row);table.append(head);
    const body=el('tbody');for(const f of items){const tr=el('tr');tr.append(el('td',(f.source_role?roles[f.source_role]+' · ':'')+(f.name||f.path)));
      tr.append(el('td',roles[f.role]||f.role||'未分类'),el('td',size(f.size)),el('td',f.present===false?'缺失':f.present===true?'已列出':'待检查'));if(f.present===false)tr.className='danger';body.append(tr);}table.append(body);host.append(table);
  }
  function tensor(item){const p=el('div',null,'import-tensor');p.append(el('strong',item.name),el('p',`[${(item.shape||[]).join(' × ')}] · ${item.dtype} · ${item.arranged?'已有展示块':'未排布'} · ${item.readable?'支持解码（未验数值）':'仅元信息'}`));
    if(item.file_path)p.append(el('p','文件：'+item.file_path));if(item.blocks?.length)p.append(el('p','展示块：'+item.blocks.join('、')));return p;}
  function structure(host,r){
    if(!r.structure?.towers)return;
    host.append(el('h4','模型展示层级'),el('p',r.structure.semantics,'import-hint'));
    for(const t of r.structure.towers){const expected=t.expected_layers?`${t.expected_layers.count} 层（${t.expected_layers.field}）`:'未声明';
      host.append(lazy(`${roles[t.component]||t.component} / ${roles[t.tower]||t.tower} · 实识别 ${t.detected_layers} 层 · ${t.tensors} 张量`,box=>{
        box.append(el('p',`架构 ${t.architecture||'未确认'}；配置声明 ${expected}。只列实际层号，不补空层。`,'import-hint'));
        for(const layer of t.layers)box.append(lazy(`${layer.index==null?'无层号参数':'层 '+layer.index} · ${layer.blocks.length} 展示分组 · ${layer.tensor_count} 张量`,group=>{
          for(const b of layer.blocks)group.append(lazy(`${b.id||'未排布'} · ${b.label||''} · ${b.tensor_indexes.length} 张量引用`,part=>pages(part,b.tensor_indexes,i=>tensor(r.tensors[i]))));
        }));
      }));
    }
    const search=el('input');search.type='search';search.placeholder='查找原始张量名／文件';search.setAttribute('aria-label','查找已检查张量');const matches=el('div',null,'import-tensor-search');let timer;
    search.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{matches.replaceChildren();const q=search.value.trim().toLowerCase();if(!q)return;const found=(r.tensors||[]).filter(t=>(t.name+' '+(t.file_path||'')).toLowerCase().includes(q));matches.append(el('p',`${found.length} 个匹配张量`));pages(matches,found,tensor);},150);};host.append(search,matches);
  }
  function report(host,r){
    host.replaceChildren();if(!r)return;
    host.append(el('h3',`检查结果 · ${{blocked:'阻断',choose:'需要选择',warning:'含警告',ready:'就绪'}[r.status]||r.status}`));
    const assessment=el('div',null,'import-assessment');
    const labels={integrity:'文件完整性',architecture:'架构解释',readability:'数值读取能力'},statuses={pending:'未完成',checked:'已检查',degraded:'明确降级',matched:'规则匹配',partial:'部分可读',available:'支持解码'};
    for(const [key,title] of Object.entries(labels)){const a=r.assessment?.[key];const section=el('section');section.append(el('h4',title+' · '+(statuses[a?.status]||'未报告')),el('p',a?.note||'此版本未提供分项检查，不能认为已验证'));assessment.append(section);}host.append(assessment);
    for(const c of r.components||[]){const section=el('section');section.append(el('h4',`${roles[c.role]||c.role} · ${c.format} · ${c.raw_architecture||'未声明架构'}`),el('p',`规则 ${c.rule}；${c.tensors} 张量，${c.arranged} 已排布；${Object.entries(c.dtypes||{}).map(([k,v])=>k+' × '+v).join('、')}`),el('p',`${c.unarranged?.length||0} 未排布，${c.unreadable?.length||0} 不可读；真实数值未验证。`));host.append(section);}
    for(const [title,items] of [['阻断',r.errors],['警告',r.warnings],['检查范围',r.checks]]){if(!items?.length)continue;host.append(el('h4',title));const ul=el('ul');for(const text of items)ul.append(el('li',text));host.append(ul);}
    if(r.package_files?.length)host.append(lazy(`已检查文件（${r.package_files.length} 个组件文件引用）`,box=>files(box,r.package_files)));
    structure(host,r);
    if(r.tensors?.length&&!r.structure)host.append(lazy(`${r.tensors.length} 个张量明细`,box=>pages(box,r.tensors,tensor)));
  }
  function repository(host,result){host.replaceChildren();if(!result)return;const r=result.repository||{};
    host.append(el('h2',r.repo||result.repo),el('p',r.description||'源站未返回简介。','import-hint'),el('p',`作者 ${r.author||'未知'} · 下载 ${r.downloads??'未提供'} · 喜欢 ${r.likes??'未提供'} · 更新 ${r.updated||'未提供'}`,'import-hint'),el('p',`固定版本 ${result.commit} · ${r.private?'私有仓库':r.gated?'受限仓库':'公开仓库'}`,'import-hint'));
    if(r.tags?.length)host.append(el('p',r.tags.join(' · '),'import-hint'));
    host.append(el('p',result.note,'import-hint'));
    if(result.files?.length)host.append(lazy(`仓库完整文件清单（${result.files.length}，仅下载所选包）`,box=>files(box,result.files)));
  }
  function packages(host,choices,main,vision,select,locked=false,format='all',selectionLabel='主文件集'){
    host.replaceChildren();if(!choices?.length)return;
    host.append(el('h3','候选文件集'),el('p','一个主文件集＋可选附件构成所选模型包。附件提示仅依据文件名，不自动配对或声称已识别塔。','import-hint'));
    for(const c of choices){if(format!=='all'&&c.format!==format)continue;const box=el('section',null,'import-package');box.dataset.selected=String(c.id===main||c.id===vision);
      box.append(el('h4',`${c.id} · ${c.format} · ${c.files.length} 文件`),el('p',`${c.size_complete===false?'部分大小已知 · 合计 ':''}${size(c.bytes)}${c.attachment_hint?' · 文件名提示：可能为附件':''}`,'import-hint'));
      const choose=el('button',c.id===main?'已选'+selectionLabel:'选择为'+selectionLabel);choose.type='button';choose.className='import-package-choice';choose.setAttribute('aria-pressed',String(c.id===main));choose.dataset.unavailable=String(!!c.error);choose.disabled=locked||!!c.error;choose.onclick=()=>select(c.id,'main');box.append(choose);
      if(vision!==undefined){const attach=el('button',c.id===vision?'移除视觉附件':'选择为视觉附件');attach.type='button';attach.setAttribute('aria-pressed',String(c.id===vision));attach.dataset.unavailable=String(!!c.error||c.id===main);attach.disabled=locked||!!c.error||c.id===main;attach.onclick=()=>select(c.id===vision?'':c.id,'vision');box.append(attach);}
      if(c.error)box.append(el('p',c.error,'danger'));for(const warning of c.warnings||[])box.append(el('p',warning,'warning'));
      box.append(lazy('展开文件组成',part=>files(part,c.file_details||c.files.map(name=>({name})))));host.append(box);
    }
    const selected=choices.filter(c=>c.id===main||c.id===vision),all=new Map();for(const c of selected)for(const f of c.file_details||c.files.map(name=>({name})))all.set(f.name,f);
    if(selected.length){const total=[...all.values()].reduce((sum,f)=>sum+(f.size||0),0);host.append(el('p',`${vision===undefined?'当前文件集选择':'所选模型包'}：${selected.map(c=>c.id).join(' ＋ ')} · ${all.size} 个去重文件 · 已知大小 ${size(total)}。完整组成和读取能力以检查报告为准。`,'import-selection'));}
  }
  window.UXImportView={el,size,files,report,repository,packages};
})();
