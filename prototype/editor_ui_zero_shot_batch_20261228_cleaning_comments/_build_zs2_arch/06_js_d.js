/* ============================================================
   11. VIEWPORT CHROME / STATUS BAR
   ============================================================ */
function kindLabel(id){
  if (groupById(id)){ const ms = membersDeep(id); return '操作组 · ' + ms.length + ' 个成员'; }
  if (S.texts[id]) return '文本与标注' + (S.texts[id].follow ? ' · 跟随 ' + S.texts[id].follow : ' · 自由文本');
  if (S.blanks[id]){
    const o = OBJ_INFO[id];
    return (o && o.typeLabel) || ('毛坯参照 · ' + (S.blanks[id].shape === 'sphere' ? '球' : '长方体'));
  }
  if (id.startsWith('layer')) return 'Transformer 层 · 2 个权重块';
  const o = OBJ_INFO[id];
  if (o){
    let s = o.typeLabel || '对象';
    if (o.layerName) s += ' · ' + o.layerName;
    if (CELLS[id]) s += ' · ' + CELLS[id].length + ' 格';
    return s;
  }
  if (CELLS[id]) return '权重块 · ' + CELLS[id].length + ' 格';
  return '对象';
}
function renderVpActions(){
  const act = $('#vp-actions');
  if (!act) return;
  act.innerHTML =
    '<div class="vp-cluster" id="vp-cl-cancel"><button class="vpb" id="vp-cancel-task" data-tip="取消当前切片任务" aria-label="取消任务">' + ic('cancel', 'xs') + '<span>取消任务</span></button></div>'
    + '<div class="vp-cluster" id="vp-cl-gizmo" role="group" aria-label="变换手柄">'
      + '<button class="vpb" data-gizmo="move" data-tip="移动手柄 · 拖动轴移动所选<span class=\'tk\'>W</span>">' + ic('move', 'sm') + '</button>'
      + '<button class="vpb" data-gizmo="rotate" data-tip="旋转手柄 · 默认 90° 吸附，Shift 15°，Alt 自由<span class=\'tk\'>E</span>">' + ic('rotate', 'sm') + '</button>'
      + '<button class="vpb" data-gizmo="scale" data-tip="缩放手柄 · 沿轴拖拽<span class=\'tk\'>R</span>">' + ic('scale', 'sm') + '</button>'
      + '<button class="vpb" data-gizmo="off" data-tip="隐藏手柄<span class=\'tk\'>Q</span>">' + ic('off', 'sm') + '</button>'
    + '</div>'
    + '<div class="vp-cluster" id="vp-cl-view" role="group" aria-label="视图操作">'
      + '<button class="vpb" data-vpact="home" data-tip="全景 · 适配全部对象<span class=\'tk\'>Home</span>">' + ic('home', 'sm') + '</button>'
      + '<button class="vpb" data-vpact="focus" data-tip="聚焦所选<span class=\'tk\'>F</span>">' + ic('focus', 'sm') + '</button>'
      + '<button class="vpb" data-vpact="front" data-tip="正面视图">' + ic('front', 'sm') + '</button>'
      + '<button class="vpb" id="vpb-isolate" data-vpact="isolate" data-tip="隔离选区 · 其余对象淡出<span class=\'tk\'>I</span>">' + ic('isolate', 'sm') + '</button>'
      + '<button class="vpb" data-vpact="observe" data-tip="显示与观察 · 曝光 / 精度 / 显示点上限">' + ic('sliders', 'sm') + '</button>'
      + '<button class="vpb" data-vpact="keys" data-tip="键位帮助<span class=\'tk\'>?</span>">' + ic('keyboard', 'sm') + '</button>'
    + '</div>';
  const wrap = $('#viewport-wrap');
  if (wrap && !$('#vp-cmd-pts')){
    const d = document.createElement('div');
    d.id = 'vp-cmd-pts';
    d.className = 'vp-ov';
    d.style.cssText = 'inset:0;z-index:4;pointer-events:none;overflow:hidden';
    wrap.appendChild(d);
  }
}
function viewDisplayName(v){
  return v === 'prepare' ? '准备视图' : v === 'L1' ? '一级预览' : '二级预览';
}
function renderVpChrome(){
  const nM = $('#vp-id-name'), sM = $('#vp-id-sub');
  if (nM && sM){
    const ids = selTargets();
    if (!ids.length){
      nM.textContent = S.project.name;
      sM.textContent = '未选择对象 · ' + viewDisplayName(S.view);
    } else if (ids.length === 1){
      nM.textContent = displayName(ids[0]);
      sM.textContent = kindLabel(ids[0]);
    } else {
      nM.textContent = displayName(S.primary || ids[0]) + '  +' + (ids.length - 1);
      const kinds = {};
      ids.forEach(id => { const k = groupById(id) ? '组' : S.texts[id] ? '文本' : S.blanks[id] ? '毛坯' : '权重块'; kinds[k] = (kinds[k] || 0) + 1; });
      sM.textContent = ids.length + ' 个对象 · ' + Object.keys(kinds).map(k => k + ' ×' + kinds[k]).join(' · ');
    }
  }
  const chips = $('#vp-chips');
  if (chips){
    const bits = [];
    bits.push('<span class="vp-chip ice"><i class="dot-s"></i>' + viewDisplayName(S.view) + '</span>');
    if (S.view === 'L1'){
      bits.push(S.l1.stale
        ? '<span class="vp-chip warn clickable" data-vpact="reslice" data-tip="一级结果落后于当前参数 · 点击重新执行一级切片">' + ic('warn', 'xs') + esc(S.l1.cur) + ' · 需更新</span>'
        : '<span class="vp-chip clickable" data-vpact="reslice" data-tip="一级工作稿最新 · 点击重新切片">' + ic('slice', 'xs') + esc(S.l1.cur) + ' · 最新</span>');
    } else if (S.view === 'L2'){
      bits.push(S.l2.stale
        ? '<span class="vp-chip warn clickable" data-vpact="reslice" data-tip="二级结果落后于当前参数 · 点击重新执行二级切片">' + ic('warn', 'xs') + esc(S.l2.cur) + ' · 需更新</span>'
        : '<span class="vp-chip clickable" data-vpact="reslice" data-tip="二级工作稿最新 · 点击重新切片">' + ic('slice', 'xs') + esc(S.l2.cur) + ' · 最新</span>');
      if (S.grayMapDirty) bits.push('<span class="vp-chip warn" data-tip="灰度映射参数已改动，尚未保存到二级工作稿">' + ic('warn', 'xs') + '映射未保存</span>');
    } else {
      bits.push('<span class="vp-chip" data-tip="准备视图只显示结构与几何，不计算雪花">几何</span>');
    }
    if (S.project.sourceMissing) bits.push('<span class="vp-chip warn clickable" data-vpact="relocate" data-tip="原始权重来源不可用 · 点击重新定位">' + ic('warn', 'xs') + '来源缺失</span>');
    const ids = selTargets();
    if (ids.length && isolateActive()) bits.push('<span class="vp-chip" data-tip="隔离选区已开启 · 其余对象淡出显示">' + ic('isolate', 'xs') + '隔离 ' + ids.length + '</span>');
    if (S.envelope) bits.push('<span class="vp-chip" data-tip="块包络线框已开启">' + ic('cube', 'xs') + '块包络</span>');
    if (S.view === 'L2' && ids.length){
      const cap = String(resolveVal(S.primary || ids[0], 'pointCap'));
      if (cap !== '不限制') bits.push('<span class="vp-chip" data-tip="二级预览的显示点上限 · 仅影响视口显示">显示上限 ' + esc(cap) + ' 点</span>');
    }
    if (S.vptask){
      bits.push('<span class="vp-chip warn" data-tip="视口内任务进行中 · 可用右上角取消任务按钮中止"><i class="spin"></i><span id="vp-task-step"></span><span id="vp-task-pct"></span><span style="display:inline-block;width:46px;height:3px;border-radius:2px;background:rgba(255,255,255,.16);overflow:hidden"><i id="vp-task-fill" style="display:block;height:100%;width:0%;background:var(--amber);transition:width .1s linear"></i></span></span>');
    }
    const sig = bits.join('');
    if (chips.dataset.sig !== sig){ chips.dataset.sig = sig; chips.innerHTML = sig; }
  }
  const cc = $('#vp-cl-cancel'), cb = $('#vp-cancel-task');
  if (cc && cb){
    const on = !!S.vptask;
    cc.style.display = on ? 'flex' : 'none';
    cb.classList.toggle('show', on);
  }
  syncVpProgressDom();
}
function syncVpProgressDom(){
  const t = S.vptask;
  if (t){
    const st = $('#vp-task-step'), pc = $('#vp-task-pct'), fl = $('#vp-task-fill');
    if (st) st.textContent = t.stepText;
    if (pc) pc.textContent = Math.round(t.pct * 100) + '%';
    if (fl) fl.style.width = (t.pct * 100).toFixed(1) + '%';
  }
  drawCmdPickMarkers();
}
function renderStatus(){
  const sb = $('#statusbar'); if (!sb) return;
  const ids = selTargets();
  const bits = [];
  bits.push('<span class="sb-i"><i class="sb-dot"></i>本机服务 · 127.0.0.1:4780</span>');
  bits.push('<span class="sb-sep"></span>');
  bits.push('<span class="sb-i">' + viewDisplayName(S.view) + '</span>');
  bits.push('<span class="sb-sep"></span>');
  bits.push('<span class="sb-i">' + (ids.length ? '已选 ' + ids.length + ' · ' + esc(displayName(S.primary || ids[0])) : '未选择') + '</span>');
  bits.push('<span class="sb-sep"></span>');
  bits.push('<span class="sb-i"><i class="sb-dot ' + (S.l1.stale ? 'warn' : '') + '"></i>一级 ' + (S.l1.stale ? '需更新' : '最新') + '</span>');
  bits.push('<span class="sb-sep"></span>');
  bits.push('<span class="sb-i"><i class="sb-dot ' + (S.l2.stale ? 'warn' : '') + '"></i>二级 ' + (S.l2.stale ? '需更新' : '最新') + '</span>');
  if (S.grayMapDirty) bits.push('<span class="sb-sep"></span><span class="sb-i" style="color:var(--amber)">映射未保存</span>');
  if (S.vptask) bits.push('<span class="sb-sep"></span><span class="sb-i" style="color:var(--amber)">' + esc(S.vptask.title) + ' · 进行中</span>');
  bits.push('<span class="sb-r"><span>1 单位 = 20 mm</span></span>');
  const sig = bits.join('');
  if (sb.dataset.sig !== sig){ sb.dataset.sig = sig; sb.innerHTML = sig; }
}

/* ============================================================
   12. IN-VIEWPORT TASK (rAF progress chip, cancelable)
   ============================================================ */
function runVpTask(o){
  return new Promise(res => {
    if (S.vptask){ toast('已有切片任务正在进行 · 可在视口右上角取消', 'warn'); res(false); return; }
    const steps = o.steps || ['准备任务…'];
    const total = o.total || 2400;
    let done = false, raf = 0, start = performance.now();
    const tk = {
      title: o.title || '视口任务',
      stepText: steps[0], pct: 0,
      cancel: () => {
        finish(false);
        toast(o.cancelMsg || '已取消任务', 'warn');
      }
    };
    const finish = ok => {
      if (done) return; done = true;
      cancelAnimationFrame(raf);
      if (S.vptask === tk) S.vptask = null;
      if (S.task === tk.title) S.task = null;
      renderVpChrome(); renderStatus(); renderDock();
      res(ok);
    };
    S.vptask = tk;
    S.task = tk.title;
    renderVpChrome(); renderStatus();
    const tick = now => {
      if (done) return;
      const p = clamp((now - start) / total, 0, 1);
      tk.pct = p;
      tk.stepText = steps[Math.min(steps.length - 1, Math.floor(p * steps.length))];
      const st = $('#vp-task-step'), pc = $('#vp-task-pct'), fl = $('#vp-task-fill');
      if (st) st.textContent = tk.stepText;
      if (pc) pc.textContent = Math.round(p * 100) + '%';
      if (fl) fl.style.width = (p * 100).toFixed(1) + '%';
      if (p >= 1){ finish(true); return; }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
  });
}

/* ============================================================
   13. COMMAND DOCK — four families, step engine, viewport picking
   ============================================================ */
function cmdPlaneAxes(plane){
  if (plane === 'XY') return ['x', 'y'];
  if (plane === 'YZ') return ['y', 'z'];
  return ['x', 'z'];
}
function mmToSceneOnPlane(plane, mm){
  const x = Number(mm[0]) || 0, y = Number(mm[1]) || 0, z = Number(mm[2]) || 0;
  if (plane === 'XY') return [x / 20, y / 20, 0];
  if (plane === 'YZ') return [0, y / 20, z / 20];
  return [x / 20, PLANE_Y, z / 20];
}
function drawCmdPickMarkers(){
  const host = $('#vp-cmd-pts'); if (!host) return;
  const step = activeCmdStep();
  if (!step || !S.cmd || (step.kind !== 'points' && !(step.kind === 'form' && step.pick))){
    if (host.innerHTML) host.innerHTML = '';
    return;
  }
  const c = cam();
  const cur = S.cmd.vals[step.key];
  if (!cur){ if (host.innerHTML) host.innerHTML = ''; return; }
  const plane = cur.plane || 'XZ';
  const ax = cmdPlaneAxes(plane);
  let html = '';
  const dot = (p, label, sub) => {
    const q = proj(c, p); if (!q) return;
    html += '<div style="position:absolute;left:' + q.x.toFixed(1) + 'px;top:' + q.y.toFixed(1) + 'px;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;border:1.5px solid #9ce6ff;background:rgba(8,14,20,.88);box-shadow:0 0 12px rgba(156,230,255,.55)"></div>'
      + '<div style="position:absolute;left:' + (q.x + 10).toFixed(1) + 'px;top:' + (q.y - 15).toFixed(1) + 'px;font:600 9.5px/1 Consolas,monospace;color:#9ce6ff;text-shadow:0 1px 6px rgba(0,0,0,.95);white-space:nowrap">' + label + '</div>';
    if (sub) html += '<div style="position:absolute;left:' + (q.x + 10).toFixed(1) + 'px;top:' + (q.y - 3).toFixed(1) + 'px;font:500 8.5px/1 Consolas,monospace;color:rgba(178,216,235,.82);text-shadow:0 1px 6px rgba(0,0,0,.95);white-space:nowrap">' + sub + '</div>';
  };
  if (step.kind === 'points'){
    const pts = cur.pts || [];
    if (pts.length){
      let d = '';
      pts.forEach((p, i) => { const q = proj(c, p); if (q) d += (i ? 'L' : 'M') + q.x.toFixed(1) + ' ' + q.y.toFixed(1); });
      if (pts.length >= 3){ const q0 = proj(c, pts[0]); if (q0) d += 'L' + q0.x.toFixed(1) + ' ' + q0.y.toFixed(1); }
      if (d) html += '<svg style="position:absolute;inset:0;width:100%;height:100%;overflow:visible;pointer-events:none"><path d="' + d + '" fill="' + (pts.length >= 3 ? 'rgba(156,230,255,.09)' : 'none') + '" stroke="rgba(156,230,255,.8)" stroke-width="1.2" stroke-dasharray="4 4" stroke-linejoin="round"/></svg>';
    }
    pts.forEach((p, i) => {
      const mmA = Math.round(p[AXI[ax[0]]] * 20), mmB = Math.round(p[AXI[ax[1]]] * 20);
      dot(p, 'P' + (i + 1), ax[0].toUpperCase() + ' ' + mmA + ' · ' + ax[1].toUpperCase() + ' ' + mmB + ' mm');
    });
  } else {
    const cen = Array.isArray(cur.center) ? cur.center : [0, 0, 0];
    const sp = mmToSceneOnPlane(plane, cen);
    const q = proj(c, sp);
    if (q){
      html += '<div style="position:absolute;left:' + q.x.toFixed(1) + 'px;top:' + q.y.toFixed(1) + 'px;width:26px;height:26px;margin:-13px 0 0 -13px;border:1px solid rgba(156,230,255,.75);border-radius:50%;box-shadow:0 0 14px rgba(156,230,255,.35)"></div>'
        + '<div style="position:absolute;left:' + q.x.toFixed(1) + 'px;top:' + q.y.toFixed(1) + 'px;width:26px;height:1px;margin:-0.5px 0 0 -13px;background:rgba(156,230,255,.6)"></div>'
        + '<div style="position:absolute;left:' + q.x.toFixed(1) + 'px;top:' + q.y.toFixed(1) + 'px;width:1px;height:26px;margin:-13px 0 0 -0.5px;background:rgba(156,230,255,.6)"></div>'
        + '<div style="position:absolute;left:' + (q.x + 17).toFixed(1) + 'px;top:' + (q.y - 16).toFixed(1) + 'px;font:600 9.5px/1 Consolas,monospace;color:#9ce6ff;text-shadow:0 1px 6px rgba(0,0,0,.95);white-space:nowrap">' + plane + ' 平面取点</div>'
        + '<div style="position:absolute;left:' + (q.x + 17).toFixed(1) + 'px;top:' + (q.y - 4).toFixed(1) + 'px;font:500 8.5px/1 Consolas,monospace;color:rgba(178,216,235,.82);text-shadow:0 1px 6px rgba(0,0,0,.95);white-space:nowrap">' + ax[0].toUpperCase() + ' ' + fx(Number(cen[AXI[ax[0]]]) || 0, 1) + ' · ' + ax[1].toUpperCase() + ' ' + fx(Number(cen[AXI[ax[1]]]) || 0, 1) + ' mm</div>';
    }
  }
  host.innerHTML = html;
}

/* ---------- command families / definitions ---------- */
const CMD_FAMILIES = [
  { key:'blank', name:'毛坯', icon:'cube',  main:'blank.cuboid', items:['blank.cuboid', 'blank.sphere'] },
  { key:'vis',   name:'可见', icon:'eye',   main:'vis.hide',      items:['vis.hide', 'vis.show', 'vis.invert', 'vis.showAll'] },
  { key:'group', name:'操作组', icon:'group', main:'group.new',   items:['group.new', 'group.explode', 'group.add', 'group.remove'] },
  { key:'text',  name:'文本', icon:'text',  main:'text.free',     items:['text.free', 'text.label', 'text.unbind'] }
];
function explodeTargetGroups(){
  const out = [];
  selTargets().forEach(id => {
    const g = groupById(id);
    if (g){ if (!out.includes(g.id)) out.push(g.id); return; }
    const p = groupParentOf(id);
    if (p && !out.includes(p.id)) out.push(p.id);
  });
  return out;
}
const CMD_DEFS = {
  'blank.cuboid': {
    label:'长方体毛坯', code:'BLANK · CUBOID', hint:'在场景中构造长方体毛坯参照',
    steps:[
      { kind:'choice', key:'construct', tl:'构造', q:'选择长方体的构造方式', opts:[
        { v:'center', label:'中心 + 尺寸' },
        { v:'three',  label:'三点构造' }
      ] },
      { kind:'form', key:'p', tl:'尺寸与中心', when:c => c.construct !== 'three', pick:true,
        q:'输入尺寸与中心 · 也可在视口平面单击取中心',
        fields:[
          { k:'size',   label:'尺寸 XYZ (mm)', type:'xyz', def:[60, 24, 60], step:1, min:1, max:420 },
          { k:'center', label:'中心 XYZ (mm)', type:'xyz', def:[0, 20, 0], step:1 },
          { k:'plane',  label:'放置平面', type:'select', opts:['XZ', 'XY', 'YZ'], def:'XZ' }
        ] },
      { kind:'points', key:'pt', tl:'取点', when:c => c.construct === 'three',
        q:'在视口中依次取 3 个点，自动围成底面并挤出厚度',
        fields:[
          { k:'plane', label:'取点平面', type:'select', opts:['XZ', 'XY', 'YZ'], def:'XZ' },
          { k:'thick', label:'厚度 (mm)', type:'num', def:8, min:0.5, max:200, step:0.5, unit:'mm' }
        ] },
      { kind:'confirm', key:'c', q:'确认生成长方体毛坯' }
    ]
  },
  'blank.sphere': {
    label:'球形毛坯', code:'BLANK · SPHERE', hint:'在场景中构造球形毛坯参照',
    steps:[
      { kind:'form', key:'p', tl:'球径与球心', pick:true, q:'输入球径与球心 · 也可在视口平面单击取球心',
        fields:[
          { k:'r',      label:'半径 (mm)', type:'num', def:40, min:1, max:210, step:1, unit:'mm' },
          { k:'center', label:'球心 XYZ (mm)', type:'xyz', def:[0, 44, 0], step:1 },
          { k:'plane',  label:'放置平面', type:'select', opts:['XZ', 'XY', 'YZ'], def:'XZ' }
        ] },
      { kind:'confirm', key:'c', q:'确认生成球形毛坯' }
    ]
  },
  'vis.hide': {
    label:'隐藏所选', code:'VIS · HIDE', hint:'隐藏所选对象（不删除，可随时恢复）',
    steps:[
      { kind:'select', key:'objs', tl:'对象', q:'选择要隐藏的对象', prefill:() => selTargets() },
      { kind:'confirm', key:'c', q:'确认隐藏所选对象' }
    ]
  },
  'vis.show': {
    label:'显示所选', code:'VIS · SHOW', hint:'重新显示所选对象',
    steps:[
      { kind:'select', key:'objs', tl:'对象', q:'选择要显示的对象', prefill:() => selTargets() },
      { kind:'confirm', key:'c', q:'确认显示所选对象' }
    ]
  },
  'vis.invert': {
    label:'反选可见性', code:'VIS · INVERT', hint:'翻转所选对象的显示 / 隐藏状态',
    steps:[
      { kind:'select', key:'objs', tl:'对象', q:'选择要翻转可见性的对象', prefill:() => selTargets() },
      { kind:'confirm', key:'c', q:'确认翻转所选对象的可见性' }
    ]
  },
  'vis.showAll': {
    label:'全部显示', code:'VIS · SHOW ALL', hint:'清除所有隐藏标记，显示场景内全部对象',
    steps:[
      { kind:'confirm', key:'c', q:'确认显示全部对象' }
    ]
  },
  'group.new': {
    label:'新建操作组', code:'GROUP · NEW', hint:'把所选对象合成一个操作组',
    steps:[
      { kind:'select', key:'members', tl:'成员', q:'选择要打组的成员对象（保持当前选择或继续点选）',
        filter:'obj', prefill:() => selTargets().filter(id => !groupById(id)) },
      { kind:'form', key:'p', tl:'名称', q:'给操作组起一个名字',
        fields:[ { k:'name', label:'组名称', type:'text', def:'操作组', wide:true, maxLen:24, ph:'例如：外壳结构组' } ] },
      { kind:'confirm', key:'c', q:'确认新建操作组' }
    ]
  },
  'group.explode': {
    label:'解组所选', code:'GROUP · UNGROUP', hint:'炸开操作组并恢复成员独立',
    steps:[
      { kind:'select', key:'groups', tl:'目标组', q:'选择要解开的操作组', filter:'group', prefill:explodeTargetGroups },
      { kind:'choice', key:'mode', tl:'处理方式', q:'解组后成员的参数如何处理', opts:[
        { v:'inherit', label:'继承上级 · 恢复原继承' },
        { v:'keep',    label:'保留当前参数' }
      ] },
      { kind:'confirm', key:'c', q:'确认解组' }
    ]
  },
  'group.add': {
    label:'加入组', code:'GROUP · ADD', hint:'把对象加入已有操作组',
    steps:[
      { kind:'select', key:'group', tl:'目标组', q:'选择目标操作组', filter:'group', single:true,
        prefill:() => { const g = selTargets().find(id => groupById(id)); return g ? [g] : []; } },
      { kind:'select', key:'objs', tl:'加入对象', q:'选择要加入该组的对象', filter:'obj', single:false,
        prefill:() => selTargets().filter(id => !groupById(id)) },
      { kind:'confirm', key:'c', q:'确认加入操作组' }
    ]
  },
  'group.remove': {
    label:'从组中移出', code:'GROUP · REMOVE', hint:'把对象从所属操作组中移出（组本身保留）',
    steps:[
      { kind:'select', key:'objs', tl:'对象', q:'选择要从操作组中移出的对象', filter:'obj',
        prefill:() => selTargets().filter(id => !!groupParentOf(id)) },
      { kind:'confirm', key:'c', q:'确认移出' }
    ]
  },
  'text.free': {
    label:'自由文本', code:'TEXT · FREE', hint:'在场景中放置自由文本与标注',
    steps:[
      { kind:'form', key:'p', tl:'文本', q:'填写文本内容与排印参数',
        fields:[
          { k:'content', label:'文本内容', type:'text', def:'SNOWGLASS', wide:true, maxLen:40, ph:'例如：SNOWGLASS · A1' },
          { k:'font',    label:'字体', type:'select', opts:['等宽工程体', '思源黑体', '宋体'], def:'等宽工程体' },
          { k:'size',    label:'字号 (mm)', type:'num', def:3.2, min:0.5, max:20, step:0.1, unit:'mm' },
          { k:'thk',     label:'厚度 (mm)', type:'num', def:0.8, min:0.1, max:8, step:0.1, unit:'mm' },
          { k:'gray',    label:'灰度', type:'num', def:0.92, min:0, max:1, step:0.01 },
          { k:'pos',     label:'位置 XYZ', type:'xyz', def:[0, 4.4, 0], step:0.5 },
          { k:'align',   label:'对齐', type:'select', opts:['左', '居中', '右'], def:'居中' }
        ] },
      { kind:'confirm', key:'c', q:'确认创建文本' }
    ]
  },
  'text.label': {
    label:'生成标签', code:'TEXT · LABEL', hint:'为所选对象批量生成跟随标签',
    steps:[
      { kind:'select', key:'targets', tl:'对象', q:'选择要生成标签的对象（一次最多 8 个）', filter:'obj',
        prefill:() => selTargets().filter(id => !groupById(id)) },
      { kind:'form', key:'p', tl:'标签设置', q:'设置标签的排列轴、聚合方式与放置侧',
        fields:[
          { k:'axis', label:'排列轴', type:'select', opts:['X', 'Y', 'Z'], def:'X' },
          { k:'agg',  label:'聚合方式', type:'select', opts:['均值', '最大', '求和'], def:'均值' },
          { k:'side', label:'放置侧', type:'select', opts:['上', '下', '左', '右'], def:'上' },
          { k:'gap',  label:'间距 (mm)', type:'num', def:1.4, min:0, max:40, step:0.1, unit:'mm' }
        ] },
      { kind:'confirm', key:'c', q:'确认生成跟随标签' }
    ]
  },
  'text.unbind': {
    label:'解绑跟随', code:'TEXT · UNBIND', hint:'解绑跟随文本，保留当前位置与内容',
    steps:[
      { kind:'select', key:'targets', tl:'文本', q:'选择要解绑的跟随文本', filter:'textFollow',
        prefill:() => selTargets().filter(id => S.texts[id] && S.texts[id].follow) },
      { kind:'confirm', key:'c', q:'确认解绑跟随' }
    ]
  }
};

function cmdDef(id){ return CMD_DEFS[id] || null; }
function cmdSteps(){
  if (!S.cmd) return [];
  const def = cmdDef(S.cmd.id); if (!def) return [];
  return def.steps.filter(st => !st.when || st.when(S.cmd.vals));
}
function activeCmdStep(){
  if (!S.cmd) return null;
  const steps = cmdSteps();
  return steps[S.cmd.si] || null;
}
function cmdFieldsDefaults(fields){
  const o = {};
  (fields || []).forEach(f => { o[f.k] = (f.type === 'xyz') ? f.def.slice() : f.def; });
  return o;
}
function cmdInitStep(step){
  const c = S.cmd;
  if (!c || !step) return;
  if (Object.prototype.hasOwnProperty.call(c.vals, step.key) && c.vals[step.key] !== undefined) return;
  if (step.kind === 'choice') c.vals[step.key] = null;
  else if (step.kind === 'select') c.vals[step.key] = step.prefill ? step.prefill() : selTargets().slice();
  else if (step.kind === 'form' || step.kind === 'points'){
    c.vals[step.key] = cmdFieldsDefaults(step.fields);
    if (step.kind === 'points') c.vals[step.key].pts = [];
  } else c.vals[step.key] = true;
}
function cmdFieldDisplay(f, v){
  if (v == null || v === '') return '—';
  if (f.type === 'xyz') return (Array.isArray(v) ? v : [0, 0, 0]).map(n => fx(Number(n) || 0, 1)).join(' / ');
  if (f.type === 'num') return fx(Number(v), 2);
  if (f.type === 'text'){ const s = String(v); return s.length > 14 ? s.slice(0, 14) + '…' : s; }
  return String(v);
}
function cmdStepTrail(step, c){
  const v = c.vals[step.key];
  if (step.kind === 'choice'){
    const o = (step.opts || []).find(o => o.v === v);
    return o ? o.label : '—';
  }
  if (step.kind === 'select'){
    const ids = (v || []).filter(id => !isDeleted(id));
    if (!ids.length) return '0 个对象';
    const names = ids.slice(0, 2).map(id => displayName(id)).join('、');
    return ids.length <= 2 ? names : names + ' 等 ' + ids.length + ' 个';
  }
  if (step.kind === 'form'){
    const o = v || {};
    const parts = (step.fields || []).filter(f => f.type !== 'select').map(f => {
      const short = f.label.replace(/\s*\(.*\)$/, '');
      return short + ' ' + cmdFieldDisplay(f, o[f.k]) + (f.unit ? ' ' + f.unit : '');
    });
    return parts.join(' · ');
  }
  if (step.kind === 'points'){
    const o = v || {};
    return (o.pts ? o.pts.length : 0) + ' 点 · 厚 ' + fx(Number(o.thick) || 0, 1) + ' mm';
  }
  return '';
}
function cmdSummaryRows(id, c){
  const v = c.vals, rows = [];
  const idsOf = key => (v[key] || []).filter(x => !isDeleted(x));
  const namesOf = ids => { const n = ids.slice(0, 3).map(x => displayName(x)).join('、'); return ids.length > 3 ? n + ' 等 ' + ids.length + ' 个' : n; };
  const xyz = a => '(' + (a || [0, 0, 0]).map(n => fx(Number(n) || 0, 1)).join(', ') + ')';
  switch (id){
    case 'blank.cuboid': {
      if (v.construct === 'three'){
        const pt = v.pt || {}, pts = pt.pts || [];
        rows.push(['构造方式', '三点构造'], ['取点平面', pt.plane || 'XZ'], ['厚度', fx(Number(pt.thick) || 0, 1) + ' mm']);
        if (pts.length >= 3){
          const ax = cmdPlaneAxes(pt.plane || 'XZ');
          const a0 = Math.min.apply(null, pts.map(q => q[AXI[ax[0]]])), a1 = Math.max.apply(null, pts.map(q => q[AXI[ax[0]]]));
          const b0 = Math.min.apply(null, pts.map(q => q[AXI[ax[1]]])), b1 = Math.max.apply(null, pts.map(q => q[AXI[ax[1]]]));
          rows.push(['底面范围', Math.round((a1 - a0) * 20) + ' × ' + Math.round((b1 - b0) * 20) + ' mm']);
        }
      } else {
        const p = v.p || {};
        const sz = p.size || [0, 0, 0];
        rows.push(['构造方式', '中心 + 尺寸'], ['尺寸', sz.map(n => fx(Number(n) || 0, 0)).join(' × ') + ' mm'], ['中心', xyz(p.center) + ' mm'], ['放置平面', p.plane || 'XZ']);
      }
      rows.push(['将创建', '毛坯参照 · 长方体（独立对象）']);
      break;
    }
    case 'blank.sphere': {
      const p = v.p || {};
      const r = Number(p.r) || 0;
      rows.push(['半径', fx(r, 1) + ' mm'], ['球径', 'Ø ' + fx(r * 2, 1) + ' mm'], ['球心', xyz(p.center) + ' mm'], ['放置平面', p.plane || 'XZ'], ['将创建', '毛坯参照 · 球（独立对象）']);
      break;
    }
    case 'vis.hide': { const ids = idsOf('objs'); rows.push(['对象', namesOf(ids) || '—'], ['影响', '隐藏后不参与绘制与拾取，可在「可见」族恢复']); break; }
    case 'vis.show': { const ids = idsOf('objs'); rows.push(['对象', namesOf(ids) || '—'], ['影响', '清除所选对象的隐藏标记']); break; }
    case 'vis.invert': { const ids = idsOf('objs'); rows.push(['对象', namesOf(ids) || '—'], ['影响', '逐个翻转显示 / 隐藏状态']); break; }
    case 'vis.showAll': { rows.push(['范围', '场景内全部对象'], ['影响', '清除所有隐藏标记']); break; }
    case 'group.new': { const p = v.p || {}; const ids = idsOf('members'); rows.push(['组名称', String(p.name || '').trim() || '—'], ['成员', namesOf(ids) || '—'], ['成员数', ids.length + ' 个']); break; }
    case 'group.explode': { const ids = idsOf('groups'); rows.push(['目标组', namesOf(ids) || '—'], ['方式', v.mode === 'keep' ? '保留当前参数为成员覆盖' : '继承上级 · 恢复原继承'], ['影响', '组作用域被移除，成员恢复独立']); break; }
    case 'group.add': {
      const g = groupById((v.group || [])[0]); const ids = idsOf('objs');
      const addN = g ? ids.filter(x => !g.members.includes(x)).length : 0;
      rows.push(['目标组', g ? g.name : '—'], ['加入对象', namesOf(ids) || '—'], ['加入后成员', g ? (g.members.length + addN) + ' 个' : '—']);
      break;
    }
    case 'group.remove': { const ids = idsOf('objs'); rows.push(['对象', namesOf(ids) || '—'], ['影响', '从所属操作组移出，组本身保留']); break; }
    case 'text.free': {
      const p = v.p || {};
      rows.push(['内容', String(p.content || '').trim() || '—'], ['字体', p.font || '—'], ['字号 / 厚度 / 灰度', fx(Number(p.size) || 0, 1) + ' mm / ' + fx(Number(p.thk) || 0, 1) + ' mm / ' + fx(Number(p.gray) || 0, 2)], ['位置', xyz(p.pos)], ['对齐', p.align || '—']);
      break;
    }
    case 'text.label': {
      const ids = idsOf('targets'); const p = v.p || {};
      rows.push(['对象', namesOf(ids) || '—'], ['排列轴 / 聚合', (p.axis || '—') + ' / ' + (p.agg || '—')], ['放置侧 / 间距', (p.side || '—') + ' / ' + fx(Number(p.gap) || 0, 1) + ' mm'], ['将创建', ids.length + ' 个跟随标签']);
      break;
    }
    case 'text.unbind': { const ids = idsOf('targets'); rows.push(['文本', namesOf(ids) || '—'], ['影响', '保留当前锚点位置与内容，不再跟随源对象']); break; }
  }
  return rows;
}
function cmdValidate(step, c){
  const v = c.vals[step.key];
  if (step.kind === 'choice') return v ? '' : '请先选择一个选项';
  if (step.kind === 'select'){
    const ids = (v || []).filter(id => !isDeleted(id));
    if (!ids.length) return step.q === '' ? '请选择对象' : '尚未选择对象 · 请在文件树或视口中单击选取';
    if (step.single && ids.length > 1) return '这里只能选择 1 个对象（当前 ' + ids.length + ' 个） · 可点「清空选择」后重选';
    if (step.filter === 'group' && !ids.every(id => !!groupById(id))) return '所选对象中包含非操作组 · 请只选择操作组';
    if (step.filter === 'obj' && ids.some(id => !!groupById(id))) return '请选择具体的权重块 / 毛坯 / 文本，而不是操作组';
    if (step.filter === 'text' && !ids.every(id => !!S.texts[id])) return '请选择文本对象';
    if (step.filter === 'textFollow' && !ids.every(id => S.texts[id] && S.texts[id].follow)) return '所选文本并非跟随状态 · 请选择仍跟随源对象的标签';
    if (step.maxCount && ids.length > step.maxCount) return '一次最多处理 ' + step.maxCount + ' 个对象（当前 ' + ids.length + ' 个）';
    return '';
  }
  if (step.kind === 'form' || step.kind === 'points'){
    const o = v || {};
    for (const f of (step.fields || [])){
      const val = o[f.k];
      if (f.type === 'num'){
        if (val === '' || val == null || isNaN(Number(val))) return f.label + ' 需要填写数字';
        const n = Number(val);
        if (f.min != null && n < f.min) return f.label + ' 不能小于 ' + f.min;
        if (f.max != null && n > f.max) return f.label + ' 不能大于 ' + f.max;
      } else if (f.type === 'xyz'){
        if (!Array.isArray(val) || val.length !== 3 || val.some(x => x === '' || x == null || isNaN(Number(x)))) return f.label + ' 需要填写 3 个数字';
        for (let i = 0; i < 3; i++){
          const n = Number(val[i]);
          if (f.min != null && n < f.min) return f.label + ' 的 ' + 'XYZ'[i] + ' 不能小于 ' + f.min;
          if (f.max != null && n > f.max) return f.label + ' 的 ' + 'XYZ'[i] + ' 不能大于 ' + f.max;
        }
      } else if (f.type === 'text'){
        const s = String(val == null ? '' : val).trim();
        if (!s) return f.label + ' 不能为空';
        if (f.maxLen && s.length > f.maxLen) return f.label + ' 不能超过 ' + f.maxLen + ' 个字符';
      } else if (f.type === 'select'){
        if (!f.opts.includes(val)) return f.label + ' 需要选择一个选项';
      }
    }
    if (step.kind === 'points'){
      const pts = o.pts || [];
      if (pts.length < 3) return '至少需要在视口中取 3 个点（当前 ' + pts.length + '）';
      const ax = cmdPlaneAxes(o.plane || 'XZ');
      const a0 = Math.min.apply(null, pts.map(q => q[AXI[ax[0]]])), a1 = Math.max.apply(null, pts.map(q => q[AXI[ax[0]]]));
      const b0 = Math.min.apply(null, pts.map(q => q[AXI[ax[1]]])), b1 = Math.max.apply(null, pts.map(q => q[AXI[ax[1]]]));
      if (a1 - a0 < 0.05 || b1 - b0 < 0.05) return '三点共线或围合范围过小 · 请「重新取点」';
    }
    return '';
  }
  return '';
}

/* ---------- command lifecycle ---------- */
function startCmd(id){
  const def = cmdDef(id);
  if (!def){ toast('未知命令 · ' + esc(id), 'warn'); return; }
  closePoppers();
  S.cmd = { id:id, si:0, vals:{}, pickMsg:'', err:'' };
  S.dockMini = false;
  const step = activeCmdStep();
  cmdInitStep(step);
  hideHover();
  renderDock(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
  focusDockField();
}
function cmdCancel(){
  if (!S.cmd) return;
  S.cmd = null;
  S.dockMini = false;
  renderDock(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
}
function syncCmdSelection(){
  if (!S.cmd) return;
  const step = activeCmdStep();
  if (!step || step.kind !== 'select') return;
  S.cmd.vals[step.key] = selTargets().slice();
  S.cmd.err = '';
  if ($('#cmd-dock')) renderDock();
  renderVpChrome();
}
function cmdPickPoint(sx, sy){
  const step = activeCmdStep();
  if (!S.cmd || !step) return;
  if (step.kind === 'points'){
    const o = S.cmd.vals[step.key];
    const plane = o.plane || 'XZ';
    const p = planePickRay(sx, sy, plane);
    if (!p){ S.cmd.pickMsg = '视线与所选平面近乎平行 · 换个角度再取点'; renderDock(); renderStatus(); draw(); return; }
    const ax = cmdPlaneAxes(plane);
    const pt = [0, 0, 0];
    pt[AXI[ax[0]]] = Math.round(p[AXI[ax[0]]] * 100) / 100;
    pt[AXI[ax[1]]] = Math.round(p[AXI[ax[1]]] * 100) / 100;
    if (plane === 'XZ') pt[1] = PLANE_Y;
    o.pts = o.pts || [];
    if (o.pts.length >= 3) o.pts = [];
    const last = o.pts[o.pts.length - 1];
    if (last && Math.abs(last[0] - pt[0]) < 0.06 && Math.abs(last[1] - pt[1]) < 0.06 && Math.abs(last[2] - pt[2]) < 0.06){
      S.cmd.pickMsg = '与上一点几乎重合 · 请换个位置';
      renderDock(); draw();
      return;
    }
    o.pts.push(pt);
    S.cmd.err = '';
    S.cmd.pickMsg = o.pts.length >= 3
      ? '已取满 3 点 · 底面 ' + Math.round((Math.max.apply(null, o.pts.map(q => q[AXI[ax[0]]])) - Math.min.apply(null, o.pts.map(q => q[AXI[ax[0]]]))) * 20) + ' × ' + Math.round((Math.max.apply(null, o.pts.map(q => q[AXI[ax[1]]])) - Math.min.apply(null, o.pts.map(q => q[AXI[ax[1]]]))) * 20) + ' mm · 可下一步'
      : '已取 ' + o.pts.length + ' / 3 点 · 继续在视口单击';
    renderDock(); renderStatus(); draw();
    return;
  }
  if (step.kind === 'form' && step.pick){
    const o = S.cmd.vals[step.key];
    const plane = o.plane || 'XZ';
    const p = planePickRay(sx, sy, plane);
    if (!p){ S.cmd.pickMsg = '视线与所选平面近乎平行 · 换个角度再取点'; renderDock(); renderStatus(); draw(); return; }
    const ax = cmdPlaneAxes(plane);
    const cen = Array.isArray(o.center) ? o.center.slice() : [0, 0, 0];
    cen[AXI[ax[0]]] = Math.round(p[AXI[ax[0]]] * 20);
    cen[AXI[ax[1]]] = Math.round(p[AXI[ax[1]]] * 20);
    o.center = cen;
    S.cmd.err = '';
    S.cmd.pickMsg = '已在 ' + plane + ' 平面取点 · ' + ax[0].toUpperCase() + ' ' + cen[AXI[ax[0]]] + ' · ' + ax[1].toUpperCase() + ' ' + cen[AXI[ax[1]]] + ' mm';
    renderDock(); renderStatus(); draw();
    focusDockField(false);
  }
}
function cmdNext(){
  const c = S.cmd; if (!c) return;
  const steps = cmdSteps();
  const step = steps[c.si]; if (!step) return;
  const err = cmdValidate(step, c);
  if (err){ c.err = err; renderDock(); return; }
  c.err = '';
  if (step.kind === 'form' || step.kind === 'points'){
    const o = c.vals[step.key];
    (step.fields || []).forEach(f => {
      if (f.type === 'num') o[f.k] = Number(o[f.k]);
      else if (f.type === 'xyz') o[f.k] = o[f.k].map(n => Number(n));
      else if (f.type === 'text') o[f.k] = String(o[f.k]).trim();
    });
  }
  if (step.kind === 'select') c.vals[step.key] = (c.vals[step.key] || []).filter(id => !isDeleted(id));
  if (c.si >= steps.length - 1){ execCmd(); return; }
  c.si++;
  c.pickMsg = '';
  cmdInitStep(steps[c.si]);
  renderDock(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
  focusDockField();
}
function cmdBack(){
  const c = S.cmd; if (!c) return;
  if (c.si <= 0){ cmdCancel(); return; }
  c.si--;
  c.err = ''; c.pickMsg = '';
  renderDock(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
  focusDockField();
}
function focusDockField(allowSelect){
  if (!S.cmd) return;
  const step = activeCmdStep(); if (!step) return;
  if (step.kind === 'form' || step.kind === 'points'){
    setTimeout(() => {
      if (!S.cmd) return;
      const n = $('#cmd-dock [data-cmdk]');
      if (n && document.activeElement !== n){
        try { n.focus(); if ((allowSelect !== false) && n.select && n.tagName === 'INPUT' && n.type !== 'number') n.select(); } catch (e){}
      }
    }, 0);
  }
}
function cmdRun(id, c){
  const v = k => c.vals[k];
  const seq = () => S.extraSeq++;
  switch (id){
    case 'blank.cuboid': {
      if (c.vals.construct === 'three'){
        const pt = v('pt');
        const plane = pt.plane || 'XZ';
        const thick = Number(pt.thick);
        const pts = pt.pts || [];
        const ax = cmdPlaneAxes(plane);
        const s0 = pts.map(q => q[AXI[ax[0]]]), s1 = pts.map(q => q[AXI[ax[1]]]);
        const a0 = Math.min.apply(null, s0), a1 = Math.max.apply(null, s0);
        const b0 = Math.min.apply(null, s1), b1 = Math.max.apply(null, s1);
        const w = a1 - a0, d = b1 - b0;
        if (w < 0.05 || d < 0.05) return { ok:false, msg:'三点共线或围合范围过小 · 请重新取点' };
        const ty = thick / 20;
        let cen, szMm;
        if (plane === 'XZ'){
          cen = [(a0 + a1) / 2, PLANE_Y + ty / 2, (b0 + b1) / 2];
          szMm = [Math.round(w * 20), thick, Math.round(d * 20)];
        } else if (plane === 'XY'){
          cen = [(a0 + a1) / 2, (b0 + b1) / 2, ty / 2];
          szMm = [Math.round(w * 20), Math.round(d * 20), thick];
        } else {
          cen = [ty / 2, (a0 + a1) / 2, (b0 + b1) / 2];
          szMm = [thick, Math.round(w * 20), Math.round(d * 20)];
        }
        pushUndo('命令 · 长方体毛坯');
        const nid = 'blank.cmd.' + seq();
        S.blanks[nid] = { shape:'cuboid', center: cen.map(x => Math.round(x * 1000) / 1000) };
        S.ov[nid] = { blankShape:'长方体', blankSize: szMm, blankRef:'底边' };
        OBJ_INFO[nid] = { name:'毛坯 · 长方体 ' + szMm.join('×'), kind:'blank', typeLabel:'毛坯参照 · 长方体', meta:'命令生成' };
        S.exp.blank = true;
        return { ok:true, toast:'已生成长方体毛坯 · ' + szMm.join(' × ') + ' mm', select:[nid] };
      }
      const p = v('p');
      if (!p) return { ok:false, msg:'请先填写尺寸与中心' };
      const sz = p.size.map(Number), cen = p.center.map(Number);
      pushUndo('命令 · 长方体毛坯');
      const nid = 'blank.cmd.' + seq();
      const szR = sz.map(n => Math.round(n * 100) / 100);
      S.blanks[nid] = { shape:'cuboid', center: [cen[0] / 20, cen[1] / 20, cen[2] / 20].map(x => Math.round(x * 1000) / 1000) };
      S.ov[nid] = { blankShape:'长方体', blankSize: szR, blankRef:'底边' };
      OBJ_INFO[nid] = { name:'毛坯 · 长方体 ' + szR.map(n => fx(n, 0)).join('×'), kind:'blank', typeLabel:'毛坯参照 · 长方体', meta:'命令生成' };
      S.exp.blank = true;
      return { ok:true, toast:'已生成长方体毛坯 · ' + szR.map(n => fx(n, 0)).join(' × ') + ' mm', select:[nid] };
    }
    case 'blank.sphere': {
      const p = v('p');
      const r = Number(p.r), cen = p.center.map(Number);
      const d = Math.round(r * 2 * 100) / 100;
      pushUndo('命令 · 球形毛坯');
      const nid = 'blank.cmd.' + seq();
      S.blanks[nid] = { shape:'sphere', center: [cen[0] / 20, cen[1] / 20, cen[2] / 20].map(x => Math.round(x * 1000) / 1000) };
      S.ov[nid] = { blankShape:'球', blankSize: [d, d, d], blankRef:'中心' };
      OBJ_INFO[nid] = { name:'毛坯 · 球 Ø' + fx(d, 0), kind:'blank', typeLabel:'毛坯参照 · 球', meta:'命令生成' };
      S.exp.blank = true;
      return { ok:true, toast:'已生成球形毛坯 · Ø ' + fx(d, 0) + ' mm', select:[nid] };
    }
    case 'vis.hide': {
      const ids = (v('objs') || []).filter(id => !isDeleted(id));
      const targets = expandSelObjs(ids);
      if (!targets.length) return { ok:false, msg:'请选择要隐藏的对象' };
      pushUndo('命令 · 隐藏所选');
      targets.forEach(id => { S.hidden[id] = true; });
      return { ok:true, toast:'已隐藏 ' + targets.length + ' 个对象 · 可在「可见」族恢复', select: ids, kind:'info' };
    }
    case 'vis.show': {
      const ids = (v('objs') || []).filter(id => !isDeleted(id));
      const targets = expandSelObjs(ids);
      if (!targets.length) return { ok:false, msg:'请选择要显示的对象' };
      pushUndo('命令 · 显示所选');
      targets.forEach(id => { delete S.hidden[id]; });
      return { ok:true, toast:'已显示 ' + targets.length + ' 个对象', select: ids };
    }
    case 'vis.invert': {
      const ids = (v('objs') || []).filter(id => !isDeleted(id));
      const targets = expandSelObjs(ids);
      if (!targets.length) return { ok:false, msg:'请选择要翻转可见性的对象' };
      pushUndo('命令 · 反选可见性');
      let on = 0, off = 0;
      targets.forEach(id => { if (S.hidden[id]){ delete S.hidden[id]; on++; } else { S.hidden[id] = true; off++; } });
      return { ok:true, toast:'已翻转 ' + targets.length + ' 个对象的可见性 · 显示 ' + on + ' / 隐藏 ' + off, select: ids, kind:'info' };
    }
    case 'vis.showAll': {
      const n = Object.keys(S.hidden).filter(k => S.hidden[k]).length;
      pushUndo('命令 · 全部显示');
      S.hidden = {};
      return { ok:true, toast: n ? '已显示全部对象 · 共恢复 ' + n + ' 个隐藏项' : '当前没有隐藏对象', select: S.sel.slice() };
    }
    case 'group.new': {
      const sel = (v('members') || []).filter(id => !isDeleted(id) && !groupById(id));
      if (!sel.length) return { ok:false, msg:'请选择至少 1 个成员对象' };
      const p = v('p') || {};
      const name = String(p.name || '').trim();
      if (!name) return { ok:false, msg:'请填写组名称' };
      pushUndo('命令 · 新建操作组');
      const gid = 'grp.cmd.' + seq();
      S.groups.push({ id: gid, name: name, members: sel.slice() });
      OBJ_INFO[gid] = { name: name, kind:'group', typeLabel:'操作组', meta: sel.length + ' 成员' };
      S.exp.groups = true; S.exp[gid] = true;
      return { ok:true, toast:'已新建操作组「' + esc(name) + '」· ' + sel.length + ' 个成员', select:[gid] };
    }
    case 'group.explode': {
      const gids = (v('groups') || []).filter(id => !!groupById(id));
      if (!gids.length) return { ok:false, msg:'所选对象不在任何操作组中' };
      const mode = c.vals.mode || 'inherit';
      pushUndo('命令 · 解组');
      let freed = [];
      gids.forEach(gid => {
        const g = groupById(gid); if (!g) return;
        const gov = S.ov[gid] || {};
        const leaves = membersDeep(gid);
        if (mode === 'keep'){
          g.members.forEach(m => { Object.keys(gov).forEach(k => setOverride(m, k, gov[k])); });
        }
        S.groups.forEach(par => { if (par.id !== gid) par.members = par.members.filter(m => m !== gid); });
        S.groups = S.groups.filter(x => x.id !== gid);
        delete S.ov[gid];
        freed = freed.concat(g.members.filter(m => !isDeleted(m) && (groupById(m) || objExists(m))));
        freed = freed.concat(leaves);
      });
      freed = Array.from(new Set(freed));
      return {
        ok:true,
        toast:'已解组 ' + gids.length + ' 个操作组' + (mode === 'keep' ? ' · 参数保留为成员本地覆盖' : ' · 成员恢复上级继承'),
        select: freed, kind:'info'
      };
    }
    case 'group.add': {
      const gid = (v('group') || [])[0];
      const g = groupById(gid);
      if (!g) return { ok:false, msg:'请先选择一个目标操作组' };
      const objs = (v('objs') || []).filter(id => !isDeleted(id) && !groupById(id) && id !== gid);
      const fresh = objs.filter(id => !g.members.includes(id));
      if (!objs.length) return { ok:false, msg:'请选择至少 1 个要加入的对象' };
      if (!fresh.length) return { ok:false, msg:'所选对象已全部在该操作组中' };
      pushUndo('命令 · 加入操作组');
      fresh.forEach(id => g.members.push(id));
      if (OBJ_INFO[gid]) OBJ_INFO[gid].meta = g.members.length + ' 成员';
      S.exp.groups = true; S.exp[gid] = true;
      return { ok:true, toast:'已把 ' + fresh.length + ' 个对象加入「' + esc(g.name) + '」', select: fresh };
    }
    case 'group.remove': {
      const ids = (v('objs') || []).filter(id => !isDeleted(id));
      const affected = ids.filter(id => S.groups.some(g => g.members.includes(id)));
      if (!affected.length) return { ok:false, msg:'所选对象均不在任何操作组中' };
      pushUndo('命令 · 从组中移出');
      S.groups.forEach(g => {
        const before = g.members.length;
        g.members = g.members.filter(m => !affected.includes(m));
        if (g.members.length !== before && OBJ_INFO[g.id]) OBJ_INFO[g.id].meta = g.members.length + ' 成员';
      });
      return { ok:true, toast:'已从所属操作组移出 ' + affected.length + ' 个对象 · 组本身保留', select: affected, kind:'info' };
    }
    case 'text.free': {
      const p = v('p');
      const content = String(p.content || '').trim();
      if (!content) return { ok:false, msg:'请填写文本内容' };
      pushUndo('命令 · 自由文本');
      const nid = 'txt.cmd.' + seq();
      S.texts[nid] = { text: content, pos: p.pos.map(Number), follow: null };
      S.ov[nid] = { font: p.font, fontSize: Number(p.size), textThk: Number(p.thk), textGray: Number(p.gray), align: p.align, sourceFollow: false };
      const short = content.length > 12 ? content.slice(0, 12) + '…' : content;
      OBJ_INFO[nid] = { name:'文本 · ' + short, kind:'text', typeLabel:'文本与标注', meta:'自由文本 · 命令生成' };
      S.exp.text = true;
      return { ok:true, toast:'已创建文本「' + esc(short) + '」', select:[nid] };
    }
    case 'text.label': {
      const ids = (v('targets') || []).filter(id => !isDeleted(id) && !groupById(id));
      if (!ids.length) return { ok:false, msg:'请选择要生成标签的对象' };
      if (ids.length > 8) return { ok:false, msg:'一次最多为 8 个对象生成标签（当前 ' + ids.length + '）' };
      const p = v('p');
      pushUndo('命令 · 生成标签');
      const made = [];
      ids.forEach(t => {
        const cs = CELLS[t];
        let valStr = p.agg + ' —';
        if (cs && cs.length){
          const gs = cs.map(x => x.g);
          const sum = gs.reduce((a, b) => a + b, 0);
          const val = p.agg === '最大' ? Math.max.apply(null, gs) : p.agg === '求和' ? sum : sum / gs.length;
          valStr = p.agg + ' ' + fx(val, 2);
        }
        const nid = 'txt.lbl.' + seq();
        S.texts[nid] = { text: displayName(t) + ' · ' + valStr, pos: [0, 4.4, 0], follow: t };
        S.ov[nid] = { labelAxis: p.axis, labelAgg: p.agg, labelSide: p.side, labelGap: Number(p.gap), fontSize: 2.4, sourceFollow: true };
        OBJ_INFO[nid] = { name:'标签 · ' + displayName(t), kind:'text', typeLabel:'文本与标注', meta:'跟随 ' + t };
        made.push(nid);
      });
      S.exp.text = true;
      return { ok:true, toast:'已生成 ' + made.length + ' 个跟随标签 · 可拖动移动目标验证跟随', select: made };
    }
    case 'text.unbind': {
      const ids = (v('targets') || []).filter(id => S.texts[id] && S.texts[id].follow);
      if (!ids.length) return { ok:false, msg:'所选文本均未处于跟随状态' };
      pushUndo('命令 · 解绑跟随');
      ids.forEach(id => {
        const tx = S.texts[id];
        const anchor = textAnchor(id);
        const off = resolveVal(id, 'offset') || [0, 0, 0];
        tx.pos = [anchor[0] - off[0], anchor[1] - off[1], anchor[2] - off[2]].map(n => Math.round(n * 1000) / 1000);
        tx.follow = null;
        setOverride(id, 'sourceFollow', false);
        if (OBJ_INFO[id]) OBJ_INFO[id].meta = '自由文本';
      });
      return { ok:true, toast:'已解绑 ' + ids.length + ' 个跟随文本 · 锚点位置与内容保持不变', select: ids, kind:'info' };
    }
  }
  return { ok:false, msg:'未实现的命令' };
}
function execCmd(){
  const c = S.cmd; if (!c) return;
  const def = cmdDef(c.id); if (!def) return;
  const res = cmdRun(c.id, c);
  if (!res || !res.ok){
    if (res && res.msg){ c.err = res.msg; renderDock(); }
    return;
  }
  S.cmd = null;
  S.project.saved = false;
  if (res.select){
    const sel = res.select.filter(id => !isDeleted(id));
    S.sel = sel;
    S.primary = sel[sel.length - 1] || null;
    if (sel.some(id => String(id).startsWith('txt'))) S.exp.text = true;
    if (sel.some(id => String(id).startsWith('blank'))) S.exp.blank = true;
    if (sel.some(id => String(id).startsWith('grp'))) S.exp.groups = true;
  }
  renderAll();
  toast(res.toast || (def.label + ' · 完成'), res.kind || 'ok');
}

/* ---------- dock rendering ---------- */
function cmdFieldHTML(f, val){
  if (f.type === 'num'){
    return '<div class="cmd-f"><label>' + esc(f.label) + '</label><input class="inp" type="number" data-cmdk="' + f.k + '" value="' + esc(val == null ? '' : val) + '" step="' + (f.step || 1) + '"'
      + (f.min != null ? ' min="' + f.min + '"' : '') + (f.max != null ? ' max="' + f.max + '"' : '') + ' style="width:88px" aria-label="' + esc(f.label) + '"></div>';
  }
  if (f.type === 'xyz'){
    const v = Array.isArray(val) ? val : ['', '', ''];
    return '<div class="cmd-f"><label>' + esc(f.label) + '</label><div class="xyz" style="grid-template-columns:repeat(3,70px)">'
      + [0, 1, 2].map(i => '<div class="xinp"><span class="ax ' + 'xyz'[i] + '">' + 'XYZ'[i] + '</span><input type="number" data-cmdk="' + f.k + '" data-cmdaxis="' + i + '" value="' + esc(v[i] == null ? '' : v[i]) + '" step="' + (f.step || 1) + '"'
        + (f.min != null ? ' min="' + f.min + '"' : '') + (f.max != null ? ' max="' + f.max + '"' : '') + ' aria-label="' + esc(f.label) + ' ' + 'XYZ'[i] + '"></div>').join('')
      + '</div></div>';
  }
  if (f.type === 'select'){
    return '<div class="cmd-f"><label>' + esc(f.label) + '</label><select class="inp" data-cmdk="' + f.k + '" data-cmdsel="1" style="width:96px">'
      + f.opts.map(o => '<option' + (String(val) === o ? ' selected' : '') + '>' + esc(o) + '</option>').join('') + '</select></div>';
  }
  if (f.type === 'text'){
    return '<div class="cmd-f wide"><label>' + esc(f.label) + '</label><input class="inp" type="text" data-cmdk="' + f.k + '" value="' + esc(val == null ? '' : val) + '" placeholder="' + esc(f.ph || '') + '" maxlength="' + (f.maxLen || 60) + '" autocomplete="off" style="text-align:left"></div>';
  }
  return '';
}
function renderDock(){
  const dock = $('#cmd-dock'); if (!dock) return;
  if (!S.cmd){
    dock.classList.toggle('mini', !!S.dockMini);
    if (S.dockMini){
      dock.innerHTML = '<div class="cmd-head" data-docktoggle="1" data-tip="展开命令面板" style="cursor:pointer;min-height:30px;padding:6px 12px 6px 12px"><span class="cmd-caret">▸_</span><span class="cmd-hint">命令</span><span class="cmd-keys">展开</span></div>';
    } else {
      dock.innerHTML = '<div class="cmd-head"><span class="cmd-caret">▸_</span><span class="cmd-hint">命令</span><span class="cmd-keys" data-docktoggle="1" data-tip="收起为迷你条" style="cursor:pointer">Esc / ▾ 收起</span></div>'
        + '<div class="cmd-body"><div class="cmd-fams">'
        + CMD_FAMILIES.map(fam => {
            const d = CMD_DEFS[fam.main];
            return '<div class="cmd-fam"><button class="btn cmd-main" data-cmd="' + fam.main + '" data-tip="' + esc(d.hint) + '">' + ic(fam.icon, 'sm') + '<span class="fl">' + esc(fam.name) + '</span></button>'
              + '<button class="btn cmd-more" data-cmdmore="' + fam.key + '" data-tip="更多「' + esc(fam.name) + '」命令" aria-label="更多' + esc(fam.name) + '命令">' + ic('chevD', 'xs') + '</button></div>';
          }).join('')
        + '</div></div>';
    }
    return;
  }
  dock.classList.remove('mini');
  const def = cmdDef(S.cmd.id);
  const c = S.cmd;
  const steps = cmdSteps();
  const si = clamp(c.si, 0, Math.max(0, steps.length - 1));
  c.si = si;
  const step = steps[si];
  if (!def || !step){ dock.innerHTML = ''; return; }

  const trail = [];
  for (let i = 0; i < si; i++){
    const st = steps[i];
    const val = cmdStepTrail(st, c);
    if (val) trail.push('<span><span class="ct-ok">✓</span><b>' + esc(st.tl || '已选') + '</b> ' + esc(val) + '</span>');
  }
  let html = '<div class="cmd-head"><span class="cmd-caret">▸_</span><span class="cmd-hint"><b style="color:var(--tx);font-weight:600">' + esc(def.label) + '</b><span style="margin-left:8px;font:500 9.5px/1 var(--f-mono);color:var(--tx3);letter-spacing:.08em">' + esc(def.code) + '</span></span><span class="cmd-keys">Esc 取消</span></div>'
    + '<div class="cmd-active">';
  if (trail.length) html += '<div class="cmd-trail">' + trail.join('') + '</div>';
  html += '<div class="cmd-prompt"><span class="cmd-idx">' + String(si + 1).padStart(2, '0') + '/' + String(steps.length).padStart(2, '0') + '</span><span class="cmd-q">' + esc(step.q || '') + '</span></div>';

  if (step.kind === 'choice'){
    const cur = c.vals[step.key];
    html += '<div class="cmd-opts">' + (step.opts || []).map(o =>
      '<button class="cmd-opt ' + (cur === o.v ? 'on' : '') + '" data-cmdopt="' + esc(o.v) + '">' + (cur === o.v ? ic('check', 'xs') : '') + esc(o.label) + (o.sub ? '<span class="oh">' + esc(o.sub) + '</span>' : '') + '</button>'
    ).join('') + '</div>';
  } else if (step.kind === 'form'){
    const o = c.vals[step.key] || {};
    html += '<div class="cmd-form">' + (step.fields || []).map(f => cmdFieldHTML(f, o[f.k])).join('') + '</div>';
    if (step.pick){
      html += '<div class="cmd-ext"><span class="cmd-pickmsg">' + (c.pickMsg ? esc(c.pickMsg) : '在视口中所选平面上单击 · 直接取中心点') + '</span></div>';
    }
  } else if (step.kind === 'points'){
    const o = c.vals[step.key] || { pts: [] };
    const plane = o.plane || 'XZ';
    const ax = cmdPlaneAxes(plane);
    html += '<div class="cmd-form">' + (step.fields || []).map(f => cmdFieldHTML(f, o[f.k])).join('') + '</div>';
    const pts = o.pts || [];
    html += '<div class="cmd-ext" style="flex-wrap:wrap">';
    for (let i = 0; i < 3; i++){
      const p = pts[i];
      if (p) html += '<span class="vp-chip ice">P' + (i + 1) + ' · ' + ax[0].toUpperCase() + ' ' + Math.round(p[AXI[ax[0]]] * 20) + ' · ' + ax[1].toUpperCase() + ' ' + Math.round(p[AXI[ax[1]]] * 20) + ' mm</span>';
      else html += '<span class="vp-chip" style="opacity:.55">P' + (i + 1) + ' · 待取点</span>';
    }
    if (pts.length) html += '<button class="btn sm ghost" data-cmdact="clearpts">重新取点</button>';
    html += '</div>';
    html += '<div class="cmd-ext"><span class="cmd-pickmsg">' + (c.pickMsg ? esc(c.pickMsg) : '在视口中左键单击依次取点 · 取满 3 点自动围成底面') + '</span></div>';
  } else if (step.kind === 'select'){
    const ids = (c.vals[step.key] || []).filter(id => !isDeleted(id));
    const names = ids.slice(0, 4).map(id => displayName(id)).join('、') + (ids.length > 4 ? ' 等' : '');
    html += '<div class="cmd-ext" style="flex-wrap:wrap"><span class="cmd-pickmsg">' + (ids.length ? '已选 ' + ids.length + ' 个：' + esc(names) : '尚未选择 · 在文件树或视口中单击对象') + '</span>'
      + (ids.length ? '<button class="btn sm ghost" data-cmdact="clearsel">清空选择</button>' : '') + '</div>';
  } else if (step.kind === 'confirm'){
    const rows = cmdSummaryRows(c.id, c);
    html += '<div class="cmd-sum">' + rows.map(r => '<span>' + esc(r[0]) + '<b>' + esc(r[1]) + '</b></span>').join('') + '</div>';
  }

  html += '<div class="cmd-ext" style="min-height:15px">'
    + (c.err
      ? '<span style="font-size:11px;color:var(--danger);display:inline-flex;align-items:center;gap:5px">' + ic('warn', 'xs') + esc(c.err) + '</span>'
      : (step.note ? '<span style="font-size:10.5px;color:var(--tx3);line-height:1.5">' + esc(step.note) + '</span>' : ''))
    + '</div>';
  html += '<div class="cmd-foot">'
    + '<button class="btn sm" data-cmdact="back">' + (si === 0 ? ic('cancel', 'xs') + '取消' : ic('chevR', 'xs') + '上一步') + '</button>'
    + '<span style="flex:1"></span>'
    + '<button class="btn sm ice" data-cmdact="next">' + (si === steps.length - 1 ? ic('check', 'xs') + '确认执行' : '下一步' + ic('chevR', 'xs')) + '</button>'
    + '</div>';
  html += '</div>';
  dock.innerHTML = html;
}
function bindDockEvents(){
  const dock = $('#cmd-dock');
  if (!dock) return;
  dock.addEventListener('click', e => {
    const t = e.target.closest('button, [data-docktoggle]');
    if (!t || !dock.contains(t)) return;
    if (t.dataset.docktoggle && !S.cmd){ S.dockMini = !S.dockMini; renderDock(); return; }
    if (t.dataset.cmd){ startCmd(t.dataset.cmd); return; }
    if (t.dataset.cmdmore){
      const fam = CMD_FAMILIES.find(f => f.key === t.dataset.cmdmore);
      if (!fam) return;
      const items = fam.items.map(id => ({ label: CMD_DEFS[id].label, icon: fam.icon, fn: () => startCmd(id) }));
      popAt(t, items, { above:true });
      return;
    }
    if (!S.cmd) return;
    if (t.dataset.cmdopt !== undefined){
      const step = activeCmdStep();
      if (!step || step.kind !== 'choice') return;
      S.cmd.vals[step.key] = t.dataset.cmdopt;
      S.cmd.err = '';
      renderDock(); renderVpChrome(); renderStatus(); draw();
      return;
    }
    const act = t.dataset.cmdact;
    if (act === 'next') cmdNext();
    else if (act === 'back') cmdBack();
    else if (act === 'clearsel'){
      const st = activeCmdStep();
      if (st && st.kind === 'select') S.cmd.vals[st.key] = [];
      if (S.sel.length) setSelection([], null);
      S.cmd.err = '';
      renderDock(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
    } else if (act === 'clearpts'){
      const st = activeCmdStep();
      if (st && st.kind === 'points'){
        S.cmd.vals[st.key].pts = [];
        S.cmd.pickMsg = ''; S.cmd.err = '';
        renderDock(); renderVpChrome(); renderStatus(); draw();
      }
    }
  });
  dock.addEventListener('input', e => {
    const inp = e.target.closest('[data-cmdk]');
    if (!inp || !S.cmd || inp.dataset.cmdsel) return;
    const step = activeCmdStep(); if (!step) return;
    const o = S.cmd.vals[step.key]; if (!o) return;
    const k = inp.dataset.cmdk;
    if (inp.dataset.cmdaxis !== undefined){
      const i = +inp.dataset.cmdaxis;
      if (!Array.isArray(o[k])) o[k] = [0, 0, 0];
      o[k][i] = inp.value === '' ? '' : Number(inp.value);
    } else {
      const f = (step.fields || []).find(x => x.k === k);
      if (!f) return;
      if (f.type === 'num') o[k] = inp.value === '' ? '' : Number(inp.value);
      else o[k] = inp.value;
    }
    S.cmd.err = '';
    const errEl = dock.querySelector('.cmd-ext [style*="danger"]');
    if (errEl) errEl.parentNode.innerHTML = '';
    if (step.kind === 'form' && step.pick && k === 'center') drawCmdPickMarkers();
  });
  dock.addEventListener('change', e => {
    const selEl = e.target.closest('select[data-cmdk]');
    if (selEl && S.cmd){
      const step = activeCmdStep(); if (!step) return;
      const o = S.cmd.vals[step.key]; if (!o) return;
      const k = selEl.dataset.cmdk;
      o[k] = selEl.value;
      if (step.kind === 'points' && k === 'plane'){ o.pts = []; S.cmd.pickMsg = ''; }
      S.cmd.err = '';
      renderDock(); renderVpChrome(); renderStatus(); draw();
      return;
    }
    const inp = e.target.closest('input[data-cmdk]');
    if (inp && S.cmd){
      const step = activeCmdStep(); if (!step) return;
      const o = S.cmd.vals[step.key]; if (!o) return;
      const k = inp.dataset.cmdk;
      const f = (step.fields || []).find(x => x.k === k);
      if (!f) return;
      if (f.type === 'num' && inp.value !== '') o[k] = Number(inp.value);
      if (f.type === 'xyz' && Array.isArray(o[k])) o[k] = o[k].map(x => x === '' ? '' : Number(x));
      if (step.kind === 'form' && step.pick && k === 'center'){ S.cmd.pickMsg = ''; renderDock(); renderStatus(); draw(); }
    }
  });
  dock.addEventListener('keydown', e => {
    if (e.key === 'Enter'){
      e.preventDefault(); e.stopPropagation();
      cmdNext();
    } else if (e.key === 'Escape'){
      e.preventDefault(); e.stopPropagation();
      cmdCancel();
    }
  });
}
