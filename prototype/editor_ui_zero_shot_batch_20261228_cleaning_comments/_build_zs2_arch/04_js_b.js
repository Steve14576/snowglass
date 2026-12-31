/* ============================================================
   6. TOAST / DOWNLOAD / TOOLTIP / POPPER / MODAL / TASK
   ============================================================ */
function toast(msg, kind){
  const box = $('#toasts');
  const el = document.createElement('div');
  el.className = 'toast ' + (kind || 'ok');
  const icn = kind === 'warn' ? 'warn' : kind === 'danger' ? 'cancel' : kind === 'info' ? 'info' : 'check';
  el.innerHTML = '<span class="t-ic">' + ic(icn) + '</span><span>' + msg + '</span>';
  box.appendChild(el);
  while (box.children.length > 4) box.removeChild(box.firstChild);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 280); }, 3400);
}
function download(name, text, mime){
  try {
    const blob = new Blob([text], { type: mime || 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = name; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 300);
  } catch (e) { toast('浏览器阻止了下载', 'warn'); }
}

/* ---------- tooltip ---------- */
let tipTimer = null, tipAnchor = null;
function initTooltip(){
  const tt = $('#tooltip');
  document.addEventListener('mouseover', e => {
    const t = e.target.closest && e.target.closest('[data-tip]');
    if (!t || t === tipAnchor) return;
    tipAnchor = t;
    clearTimeout(tipTimer);
    tipTimer = setTimeout(() => showTip(t), 260);
  });
  document.addEventListener('mouseout', e => {
    const t = e.target.closest && e.target.closest('[data-tip]');
    if (t && t === tipAnchor){ tipAnchor = null; clearTimeout(tipTimer); tt.classList.remove('show'); }
  });
  document.addEventListener('pointerdown', () => { tipAnchor = null; tt.classList.remove('show'); }, true);
  window.addEventListener('scroll', () => { tt.classList.remove('show'); }, true);
}
function showTip(t){
  const tt = $('#tooltip');
  if (!document.body.contains(t)) return;
  tt.innerHTML = t.dataset.tip;
  tt.classList.add('show');
  const r = t.getBoundingClientRect(), tr = tt.getBoundingClientRect();
  let left = r.left + r.width / 2 - tr.width / 2;
  let top = r.bottom + 8;
  if (top + tr.height > innerHeight - 8) top = r.top - tr.height - 8;
  left = clamp(left, 8, innerWidth - tr.width - 8);
  top = clamp(top, 8, innerHeight - tr.height - 8);
  tt.style.left = left + 'px'; tt.style.top = top + 'px';
}

/* ---------- popup menus ---------- */
let poppers = [];
function closePoppers(){ poppers.forEach(p => p.remove()); poppers = []; }
function popMenu(items, x, y, opts){
  closePoppers();
  const html = items.map((it, i) => {
    if (it.sep) return '<div class="m-sep"></div>';
    if (it.head) return '<div class="m-label">' + esc(it.head) + '</div>';
    return '<button class="mi ' + (it.danger ? 'danger ' : '') + (it.radio ? 'radio ' : '') + (it.on ? 'on ' : '') + '" data-mi="' + i + '"' + (it.disabled ? ' disabled' : '') + '>'
      + (it.icon ? ic(it.icon, 'sm') : '') + (it.radio ? '<span class="rd"></span>' : '')
      + '<span>' + esc(it.label) + '</span>' + (it.kbd ? '<span class="kbd">' + it.kbd + '</span>' : '') + (it.extra || '') + '</button>';
  }).join('');
  const d = document.createElement('div');
  d.className = 'ctxmenu';
  d.innerHTML = html;
  d.style.visibility = 'hidden';
  document.body.appendChild(d);
  const r = d.getBoundingClientRect();
  let L = x, T = y;
  if (opts && opts.alignRight) L = x - r.width;
  if (opts && opts.above) T = y - r.height;
  L = clamp(L, 8, innerWidth - r.width - 8);
  T = clamp(T, 8, innerHeight - r.height - 8);
  d.style.left = L + 'px'; d.style.top = T + 'px'; d.style.visibility = '';
  d.addEventListener('click', ev => {
    const b = ev.target.closest('[data-mi]'); if (!b) return;
    const it = items[+b.dataset.mi];
    closePoppers();
    if (it && it.fn) it.fn();
  });
  poppers.push(d);
  return d;
}
function popAt(el, items, opts){
  const r = el.getBoundingClientRect();
  return popMenu(items, (opts && opts.alignRight) ? r.right : r.left, r.bottom + 5, opts);
}

/* ---------- modal ---------- */
let modalState = null;
function openModal(o){
  closeModal();
  const root = $('#modal-root');
  root.innerHTML = '<div class="m-backdrop"></div>'
    + '<div class="m-card ' + (o.size || '') + '" role="dialog" aria-modal="true">'
    + '<div class="m-head"><div class="mh-txt"><span class="m-code">' + esc(o.code || 'SNOWGLASS') + '</span><div class="m-title">' + o.title + '</div></div>'
    + (o.dismiss === false ? '' : '<button class="m-x" data-mclose aria-label="关闭">' + ic('x') + '</button>') + '</div>'
    + '<div class="m-body">' + (o.body || '') + '</div>'
    + (o.foot ? '<div class="m-foot">' + o.foot + '</div>' : '') + '</div>';
  root.classList.add('open');
  modalState = { dismiss: o.dismiss !== false, onClose: o.onClose };
  const dx = root.querySelector('[data-mclose]');
  if (dx) dx.onclick = () => modalState && closeModal();
  const bd = root.querySelector('.m-backdrop');
  if (bd) bd.onclick = () => { if (modalState && modalState.dismiss) closeModal(); };
  if (o.onMount) o.onMount(root);
  const f = root.querySelector('.m-body input:not([type=hidden]), .m-body select, .m-body textarea') || root.querySelector('.m-foot .btn.ice, .m-foot .btn.danger, .m-foot .btn');
  if (f) setTimeout(() => { try { f.focus(); if (f.select && f.tagName === 'INPUT') f.select(); } catch (e){} }, 40);
}
function closeModal(){
  if (!modalState) { const r = $('#modal-root'); r.classList.remove('open'); r.innerHTML = ''; return; }
  const st = modalState; modalState = null;
  const root = $('#modal-root');
  root.classList.remove('open'); root.innerHTML = '';
  if (st.onClose) st.onClose();
}
function confirmDlg(o){
  return new Promise(res => {
    let done = false;
    const finish = v => { if (done) return; done = true; closeModal(); res(v); };
    openModal({
      code: o.code || 'CONFIRM · 危险操作', title: o.title, size: 'sm',
      body: '<div style="font-size:12.5px;line-height:1.75;color:var(--tx2)">' + (o.body || '') + '</div>' + (o.warn ? '<div class="m-err">' + o.warn + '</div>' : ''),
      foot: '<button class="btn" data-act="no">取消</button><button class="btn ' + (o.danger === false ? 'ice' : 'danger') + '" data-act="yes">' + esc(o.ok || '确认') + '</button>',
      onClose: () => finish(false),
      onMount(root){
        root.querySelector('[data-act=no]').onclick = () => finish(false);
        root.querySelector('[data-act=yes]').onclick = () => finish(true);
      }
    });
  });
}

/* ---------- task runner (progress modal, cancelable) ---------- */
let taskHandle = null;
function runTask(o){
  return new Promise(res => {
    let done = false, raf = 0, start = performance.now();
    const total = o.total || 2000;
    const steps = o.steps || ['准备任务…'];
    const finish = (cancelled) => {
      if (done) return; done = true;
      cancelAnimationFrame(raf);
      if (taskHandle && taskHandle.cancelled === finish) taskHandle = null;
      S.task = null;
      closeModal();
      res(!cancelled);
      if (cancelled) toast(o.cancelMsg || '已取消任务', 'warn');
    };
    taskHandle = { cancel: () => finish(true), cancelled: finish };
    S.task = o.title;
    openModal({
      code: o.code || 'TASK · 本机服务', title: o.title, size: 'sm', dismiss: false,
      body: '<div class="task-wrap"><div class="task-step"><span id="tk-step">' + esc(steps[0]) + '</span><span class="pct" id="tk-pct">0%</span></div>'
        + '<div class="task-bar"><div class="task-fill" id="tk-fill"></div></div>'
        + (o.note ? '<div class="m-note">' + o.note + '</div>' : '') + '</div>',
      foot: '<button class="btn" id="tk-cancel">' + ic('cancel', 'sm') + '取消任务</button>',
      onClose: () => finish(true),
      onMount(root){
        root.querySelector('#tk-cancel').onclick = () => finish(true);
        const tick = () => {
          if (done) return;
          const el = performance.now() - start;
          const p = clamp(el / total, 0, 1);
          const fill = root.querySelector('#tk-fill');
          if (fill){ fill.style.width = (p * 100).toFixed(1) + '%'; root.querySelector('#tk-pct').textContent = Math.round(p * 100) + '%'; root.querySelector('#tk-step').textContent = steps[Math.min(steps.length - 1, Math.floor(p * steps.length))]; }
          if (p >= 1){ done = true; taskHandle = null; S.task = null; closeModal(); res(true); if (o.onDone) o.onDone(); return; }
          raf = requestAnimationFrame(tick);
        };
        raf = requestAnimationFrame(tick);
      }
    });
  });
}

/* ============================================================
   7. TOPBAR / TOOLBAR
   ============================================================ */
function renderTopbar(){
  $('#proj-name').textContent = S.project.name;
  $('#proj-dot').style.display = S.project.saved ? 'none' : 'block';
  $$('#ws-switch button').forEach(b => b.classList.toggle('on', b.dataset.ws === S.ws));
  $('#tb-open').classList.toggle('ice', S.ws === 'model');
}
function setWs(ws){
  S.ws = ws;
  $('#ws-model').classList.toggle('active', ws === 'model');
  $('#ws-editor').classList.toggle('active', ws === 'editor');
  renderTopbar();
  if (ws === 'model'){ renderModel(); }
  else { renderAll(); }
}

function buildToolbar(){
  const tb = $('#editor-toolbar');
  tb.innerHTML =
    '<div class="tb-group">'
    + '<div class="seg ice" id="tb-views" role="tablist" aria-label="显示视图">'
    + '<button data-view="prepare" data-tip="准备视图 · 结构与几何，不显示数据雪花<span class=\'tk\'>1</span>">准备</button>'
    + '<button data-view="L1" data-tip="一级预览 · 真实统计映射的灰度 cell<span class=\'tk\'>2</span>"><span>一级预览</span><i class="tb-dot ok" id="dot-l1"></i></button>'
    + '<button data-view="L2" data-tip="二级预览 · 二级离散化结果 / 占用 / 实体<span class=\'tk\'>3</span>"><span>二级预览</span><i class="tb-dot" id="dot-l2"></i></button>'
    + '</div>'
    + '<button class="tb-chip" id="tb-stale" data-tip="切到对应视图后点击可重新切片"></button>'
    + '</div>'
    + '<div class="tb-sep"></div>'
    + '<button class="btn" id="tb-env" data-tip="显示 / 隐藏块包络线框<span class=\'tk\'>B</span>">' + ic('cube', 'sm') + '块包络</button>'
    + '<button class="btn" id="tb-savemap" data-tip="保存当前灰度映射到二级工作稿">' + ic('save', 'sm') + '保存映射<i class="tb-dot" id="dot-map" style="margin-left:2px"></i></button>'
    + '<div class="tb-sep"></div>'
    + '<div class="tb-group">'
    + '<select class="inp tb-select" id="tb-l1sel" data-tip="一级方案：当前工作稿与命名备选"></select>'
    + '<div class="split">'
    + '<button class="btn sbtn" id="tb-l1-main" data-tip="一级切片 · 覆盖当前工作稿">' + ic('slice', 'sm') + '<span id="tb-l1-t">一级切片</span></button>'
    + '<button class="btn cbtn" id="tb-l1-more" data-tip="范围 / 覆盖 / 另切片为" aria-label="更多一级切片选项">' + ic('chevD', 'xs') + '</button>'
    + '</div>'
    + '<select class="inp tb-select" id="tb-l2sel" data-tip="二级方案：当前工作稿与命名备选"></select>'
    + '<div class="split">'
    + '<button class="btn sbtn" id="tb-l2-main" data-tip="二级切片 · 覆盖当前工作稿">' + ic('slice', 'sm') + '<span>二级切片</span></button>'
    + '<button class="btn cbtn" id="tb-l2-more" data-tip="覆盖 / 另切片为" aria-label="更多二级切片选项">' + ic('chevD', 'xs') + '</button>'
    + '</div>'
    + '</div>'
    + '<div class="tb-sep"></div>'
    + '<button class="btn icon" id="tb-undo" data-tip="撤销<span class=\'tk\'>Ctrl+Z</span>">' + ic('undo') + '</button>'
    + '<button class="btn icon" id="tb-redo" data-tip="重做<span class=\'tk\'>Ctrl+Shift+Z</span>">' + ic('redo') + '</button>'
    + '<div class="tb-sep"></div>'
    + '<button class="btn ice" id="tb-export" data-tip="导出 3MF / PLY / OBJ / STL / STEP">' + ic('export', 'sm') + '导出</button>'
    + '<button class="btn" id="tb-report" data-tip="后验报告 · 来源 / 状态 / 计数 / 风险">' + ic('report', 'sm') + '后验报告</button>'
    + '<button class="btn icon" id="tb-focus" data-tip="专注模式 · 只保留视口<span class=\'tk\'>\\</span>">' + ic('focus') + '</button>';
}
function fillDraftSelect(sel, stage){
  const st = S[stage];
  sel.innerHTML = st.names.map((n, i) =>
    '<option value="' + esc(n) + '"' + (n === st.cur ? ' selected' : '') + '>' + (i === 0 ? '工作稿 · ' : '备选 · ') + esc(n) + '</option>'
  ).join('');
}
function syncToolbar(){
  if (!$('#tb-views')) return;
  $$('#tb-views button').forEach(b => b.classList.toggle('on', b.dataset.view === S.view));
  const d1 = $('#dot-l1'), d2 = $('#dot-l2');
  d1.className = 'tb-dot ' + (S.l1.stale ? '' : 'ok');
  d2.className = 'tb-dot ' + (S.l2.stale ? '' : 'ok');
  const stale = $('#tb-stale');
  if (S.view === 'prepare'){
    stale.className = 'tb-chip'; stale.innerHTML = '<span>' + ic('cube', 'xs') + '</span>准备视图';
    stale.dataset.tip = '准备视图展示结构与几何；切到一级 / 二级预览查看数据雪花';
  } else {
    const st = S.l1.stale || S.l2.stale;
    stale.className = 'tb-chip ' + (st ? 'warn' : 'ok');
    const bits = [];
    bits.push('一级 ' + (S.l1.stale ? '需更新' : '最新'));
    bits.push('二级 ' + (S.l2.stale ? '需更新' : '最新'));
    stale.innerHTML = '<i class="dot-s ' + (st ? '' : 'ok') + '"></i><span>' + bits.join(' · ') + '</span>';
    stale.dataset.tip = st ? '参数已修改或工作稿未同步 · 点击执行对应切片' : '一级与二级结果均与当前参数同步';
  }
  $('#tb-env').classList.toggle('on', S.envelope);
  $('#dot-map').style.display = S.grayMapDirty ? 'block' : 'none';
  const l1s = $('#tb-l1sel'), l2s = $('#tb-l2sel');
  if (l1s && document.activeElement !== l1s) fillDraftSelect(l1s, 'l1');
  if (l2s && document.activeElement !== l2s) fillDraftSelect(l2s, 'l2');
  $('#tb-l1-t').textContent = S.l1.range === '所选对象' ? '一级切片·所选' : '一级切片';
  $('#tb-undo').disabled = !S.undo.length;
  $('#tb-redo').disabled = !S.redo.length;
  $('#tb-focus').classList.toggle('on', S.focusMode);
  const iso = $('#vpb-isolate');
  if (iso){ const t = selTargets(); const on = t.length && !!resolveVal(t[0], 'isolate'); iso.classList.toggle('on', !!on); }
  $$('#vp-cl-gizmo .vpb').forEach(b => b.classList.toggle('on', b.dataset.gizmo === S.gizmo));
}

/* ============================================================
   8. TREE
   ============================================================ */
let TREE_FLAT = [];
function displayName(id){
  if (S.texts[id]) { const t = S.texts[id].text || '文本'; return t.length > 14 ? t.slice(0, 14) + '…' : t; }
  if (id.startsWith('layer') && OBJ_INFO[id]) return OBJ_INFO[id].name;
  if (OBJ_INFO[id]) return OBJ_INFO[id].name;
  if (S.blanks[id]) return '毛坯 · ' + (S.blanks[id].shape === 'sphere' ? '球' : '长方体');
  const g = groupById(id); if (g) return g.name;
  return id;
}
function treeRowName(id){
  if (S.texts[id]) return '文本 · ' + displayName(id);
  return displayName(id);
}
function isHidden(id){
  if (S.hidden[id]) return true;
  if (groupById(id)) return membersDeep(id).every(m => S.hidden[m]) && membersDeep(id).length > 0;
  return false;
}
function treeQMatch(id){
  const q = S.treeQ.trim().toLowerCase();
  if (!q) return true;
  const nm = (displayName(id) + ' ' + id + ' ' + kindLabel(id)).toLowerCase();
  if (nm.includes(q)) return true;
  if (groupById(id)) return membersDeep(id).some(m => treeQMatch(m));
  if (id.startsWith('layer')) return ['attn.' + id.slice(5), 'mlp.' + id.slice(5)].some(m => treeQMatch(m));
  return false;
}
function nodeHTML(id, depth, opts){
  opts = opts || {};
  const ind = 10 + depth * 14;
  const sel = S.sel.includes(id);
  const primary = S.primary === id && sel;
  const g = groupById(id);
  const isLayer = OBJ_INFO[id] && OBJ_INFO[id].kind === 'layer';
  const expandable = (g && g.members.length) || (isLayer && ['attn.' + id.slice(5), 'mlp.' + id.slice(5)].filter(x => !isDeleted(x)).length);
  const open = !!S.exp[id];
  let glyph = 'weight', meta = '';
  if (S.texts[id]) { glyph = 'text'; meta = S.texts[id].follow ? '跟随' : ''; }
  else if (S.blanks[id]) { glyph = S.blanks[id].shape === 'sphere' ? 'sphere' : 'cube'; meta = id === 'blank.sphere' ? '主参照' : ''; }
  else if (isLayer) { glyph = 'layers'; meta = '2 块'; }
  else if (g) { glyph = 'group'; meta = g.members.length + ' 成员'; }
  else if (id === 'embed') { meta = '151936'; }
  else if (id === 'norm') { meta = '7 格'; }
  else if (id === 'lm_head') { meta = '3 格'; }
  else if (CELLS[id]) { meta = CELLS[id].length + ' 格'; }
  const hid = isHidden(id);
  const cls = 'tnode ' + (sel ? 'sel ' : '') + (primary ? 'primary ' : '') + (hid ? 'hid ' : '') + (opts.ref ? 'ref ' : '');
  let html = '<div class="' + cls + '" data-node="' + id + '" data-sel="' + id + '" style="--ind:' + ind + 'px" role="treeitem" aria-selected="' + (sel ? 'true' : 'false') + '">';
  if (expandable) html += '<span class="tchev ' + (open ? '' : 'closed') + '" data-tog="' + id + '">' + ic('chevD', 'xs') + '</span>';
  else html += '<span style="width:18px;flex:none"></span>';
  html += '<span class="tglyph ' + (g ? 'grp' : '') + '">' + ic(glyph, 'sm') + '</span>';
  html += '<span class="tlabel">' + esc(opts.ref ? ('→ ' + treeRowName(id)) : treeRowName(id)) + '</span>';
  if (hid) html += '<span class="tmeta" style="display:flex">' + ic('eyeOff', 'xs') + '</span>';
  if (opts.ref) html += '<button class="tloc" data-locate="' + id + '" data-tip="定位到原对象" aria-label="定位原对象">' + ic('locate', 'xs') + '</button>';
  else if (meta) html += '<span class="tmeta">' + esc(meta) + '</span>';
  if (g) html += '<button class="tloc" data-rename="' + id + '" data-tip="重命名组" aria-label="重命名组">' + ic('edit', 'xs') + '</button>';
  html += '</div>';
  if (expandable && open){
    if (g){
      g.members.forEach(m => {
        if (isDeleted(m)) return;
        if (groupById(m)) html += nodeHTML(m, depth + 1, { ref:true });
        else html += nodeHTML(m, depth + 1, { ref:true });
      });
    } else if (isLayer){
      ['attn.' + id.slice(5), 'mlp.' + id.slice(5)].forEach(m => { if (!isDeleted(m)) html += nodeHTML(m, depth + 1); });
    }
  }
  return html;
}
function sectionHead(idx, key, name, count){
  const open = S.exp[key] !== false && !!S.exp[key];
  return '<div class="tsec ' + (open ? '' : 'collapsed') + '" data-sec="' + key + '">'
    + '<div class="tsec-head" data-sectoggle="' + key + '"><span class="tsec-idx">' + idx + '</span><span class="tsec-name">' + name + '</span>'
    + '<span class="tsec-count">' + count + '</span><span class="tsec-chev">' + ic('chevD', 'xs') + '</span></div>'
    + '<div class="tsec-body">';
}
function renderTree(){
  const panel = $('#tree-panel');
  const q = S.treeQ.trim().toLowerCase();
  const searching = !!q;
  TREE_FLAT = [];
  let html = '<div class="phead"><span class="micro">FILES</span><span class="ph-title">文件树</span>'
    + '<div class="ph-actions">'
    + '<button class="btn icon sm ghost" data-treeact="group" data-tip="打组 · 将所选合成操作组<span class=\'tk\'>G</span>">' + ic('group', 'sm') + '</button>'
    + '<button class="btn icon sm ghost" data-treeact="ungroup" data-tip="解组 · 炸开组并恢复上级继承<span class=\'tk\'>Shift+G</span>">' + ic('ungroup', 'sm') + '</button>'
    + '<button class="btn icon sm ghost" data-treeact="ungroupKeep" data-tip="解组但保留当前参数（成员本地化覆盖）">' + ic('ungroupKeep', 'sm') + '</button>'
    + '<button class="btn icon sm ghost" data-treeact="delete" data-tip="删除所选<span class=\'tk\'>Delete</span>">' + ic('trash', 'sm') + '</button>'
    + '</div></div>'
    + '<div class="tsearch-wrap"><div class="searchbox">' + ic('search', 'sm')
    + '<input class="inp" id="tree-q" type="text" placeholder="搜索对象 / 类型 / 组…" value="' + esc(S.treeQ) + '" aria-label="搜索文件树" autocomplete="off"></div></div>'
    + '<div class="tree-scroll" id="tree-scroll" role="tree">';
  let anyShown = false;

  /* A · 权重主体 */
  const wItems = [ {id:'embed'} ];
  for (let l = 0; l < 4; l++) wItems.push({ id:'layer' + l });
  wItems.push({ id:'norm' }); wItems.push({ id:'lm_head' });
  let wHtml = '', wCount = 0;
  wItems.forEach(it => {
    const id = it.id;
    const isLayer = id.startsWith('layer');
    const kids = isLayer ? ['attn.' + id.slice(5), 'mlp.' + id.slice(5)].filter(x => !isDeleted(x)) : [id];
    if (isLayer && !kids.length) return;
    if (searching && !treeQMatch(id) && !kids.some(k => treeQMatch(k))) return;
    if (id === 'embed' && isDeleted('embed')) return;
    if (id === 'norm' && isDeleted('norm')) return;
    if (id === 'lm_head' && isDeleted('lm_head')) return;
    wCount++;
    const nodeId = isLayer ? 'layer' + id.slice(5) : id;
    wHtml += nodeHTML(nodeId, 0);
    if (!isLayer) TREE_FLAT.push(id);
    else if (S.exp[nodeId]) kids.forEach(k => TREE_FLAT.push(k));
  });
  if (wCount){
    anyShown = true;
    html += sectionHead('A', 'weight', '权重主体', wCount) + wHtml + '</div></div>';
  }

  /* B · 毛坯参照 */
  let bHtml = '', bCount = 0;
  Object.keys(S.blanks).forEach(id => {
    if (isDeleted(id) || !treeQMatch(id)) return;
    bCount++; bHtml += nodeHTML(id, 0); TREE_FLAT.push(id);
  });
  if (bCount){ anyShown = true; html += sectionHead('B', 'blank', '毛坯参照', bCount) + bHtml + '</div></div>'; }

  /* C · 文本与标注 */
  let tHtml = '', tCount = 0;
  Object.keys(S.texts).forEach(id => {
    if (isDeleted(id) || !treeQMatch(id)) return;
    tCount++; tHtml += nodeHTML(id, 0); TREE_FLAT.push(id);
  });
  if (tCount){ anyShown = true; html += sectionHead('C', 'text', '文本与标注', tCount) + tHtml + '</div></div>'; }

  /* D · 操作组树 */
  let gHtml = '', gCount = 0;
  S.groups.forEach(g => {
    if (!treeQMatch(g.id)) return;
    gCount++;
    gHtml += nodeHTML(g.id, 0);
    TREE_FLAT.push(g.id);
    if (S.exp[g.id]) g.members.forEach(m => { if (!isDeleted(m) && !groupById(m)) TREE_FLAT.push(m); });
  });
  if (gCount || !searching) html += sectionHead('D', 'groups', '操作组树', S.groups.length) + (gHtml || '<div class="tempty" style="padding:10px 12px;text-align:left">尚无操作组</div>') + '</div></div>';
  if (gCount) anyShown = true;

  if (!anyShown){
    html += '<div class="tempty">' + ic('search', 'sm') + '<br>没有匹配「' + esc(S.treeQ) + '」的对象</div>';
  }
  html += '</div>';
  panel.innerHTML = html;
  // auto-expand ancestors of selection
  // (selection lives in tree; handled at click time)
}
function locateNode(id){
  // ensure visible: expand root + layer (if layer child) + group
  let root = 'weight';
  if (S.texts[id]) root = 'text';
  else if (S.blanks[id]) root = 'blank';
  else if (groupById(id)) root = 'groups';
  S.exp[root] = true;
  if (id.startsWith('attn.') || id.startsWith('mlp.')) S.exp['layer' + id.split('.')[1]] = true;
  if (id.startsWith('blank') || id.startsWith('txt')) { /* root expanded above */ }
  const q = S.treeQ; if (q){ S.treeQ = ''; }
  renderTree();
  const n = $('#tree-panel .tnode[data-node="' + id + '"]');
  if (n){ n.scrollIntoView({ block:'center', behavior:'smooth' }); n.classList.add('flash'); setTimeout(() => n.classList.remove('flash'), 1000); }
  if (q) $('#tree-q').value = q;
}

/* ============================================================
   9. PROPERTIES PANEL
   ============================================================ */
function fieldApplies(f, targets){
  const kinds = targets.map(t => groupById(t) ? 'group' : S.texts[t] ? 'text' : S.blanks[t] ? 'blank' : 'weight');
  const has = k => kinds.includes(k);
  if (!kinds.length) return f.applies === 'all';
  switch (f.applies){
    case 'text':  return has('text');
    case 'blank': return has('blank');
    case 'group': return has('group');
    case 'obj':
      if (['m2d','d2g','filter','cell','g2m'].includes(f.cat)) return has('weight');
      return has('weight') || has('blank') || has('text');
    default: return true;
  }
}
function roValue(key){
  const st1 = S.l1.stale ? '一级 · 需更新' : '一级 · 最新';
  const st2 = S.l2.stale ? '二级 · 需更新' : '二级 · 最新';
  switch (key){
    case 'resSource': return '一级统计 v3 · 二级「' + S.l2.cur + '」';
    case 'resStatus': return st1 + '  /  ' + st2;
    case 'resCand': return '1,246';
    case 'resPos': return '1,102';
    case 'resMerge': return '均值 3.24 · 最大 9';
    case 'resGeo': return S.l2.stale ? '2 项提示 · 0 项阻断' : '1 项提示 · 0 项阻断';
  }
  return '';
}
function valsEqual(a, b){ return JSON.stringify(a) === JSON.stringify(b); }
function fieldValues(targets, f){
  if (f.type === 'ro') return targets.map(() => roValue(f.key));
  if (f.type === 'world') return targets.map(t => ({ id: t }));
  return targets.map(t => resolveVal(t, f.key));
}
function fieldStateInfo(targets, f, vals){
  const states = targets.map(t => fieldStateOf(t, f.key));
  const mixed = vals.some(v => !valsEqual(v, vals[0]));
  if (mixed) return { mixed:true, state:'mix' };
  if (states.every(s => s === states[0])) return { mixed:false, state:states[0] };
  if (states.includes('ov')) return { mixed:false, state:'ov' };
  if (states.includes('inh')) return { mixed:false, state:'inh' };
  return { mixed:false, state:'def' };
}
function labelText(f){
  let unit = f.unit ? ' (' + f.unit + ')' : '';
  if (f.type === 'xyz' && f.unit === '格') unit = '';
  return f.label + unit;
}
function effTag(f){
  if (f.type === 'ro') return '<span class="peff instant">只读</span>';
  if (f.eff === 'instant') return '<span class="peff instant" data-tip="即时生效 · 不需要重新切片">即时</span>';
  if (f.eff === 'L1') return '<span class="peff L1" data-tip="修改后需要重新执行一级切片">→L1</span>';
  return '<span class="peff L2" data-tip="修改后需要重新执行二级切片">→L2</span>';
}
const STATE_LABEL = { def:'全局默认', inh:'继承', ov:'本地覆盖', mix:'混合值' };
function statePill(st){
  return '<span class="pstate ' + st + '">' + STATE_LABEL[st] + '</span>';
}
function xyzInputs(f, val, mixed, axes){
  axes = axes || ['x','y','z'];
  let h = '<div class="xyz">';
  for (let i = 0; i < 3; i++){
    const v = mixed ? '' : (val && val[i] != null ? (Number.isInteger(f.step || 1) && f.int ? val[i] : val[i]) : '');
    let step = f.step || 1;
    h += '<div class="xinp"><span class="ax ' + axes[i] + '">' + axes[i].toUpperCase() + '</span>'
      + '<input type="number" data-field="' + f.key + '" data-axis="' + i + '" value="' + v + '" placeholder="' + (mixed ? '混合' : '') + '" step="' + step + '"'
      + (f.min != null ? ' min="' + f.min + '"' : '') + (f.max != null ? ' max="' + f.max + '"' : '') + (mixed ? ' class="mix"' : '') + ' aria-label="' + esc(labelText(f)) + ' ' + axes[i].toUpperCase() + '"></div>';
  }
  return h + '</div>';
}
function curveSVG(pts, w, h){
  w = w || 240; h = h || 88;
  const pad = 7;
  const X = v => pad + v * (w - pad * 2);
  const Y = v => h - pad - v * (h - pad * 2);
  let g = '';
  for (let i = 1; i < 4; i++){
    g += '<line x1="' + X(i/4) + '" y1="' + pad + '" x2="' + X(i/4) + '" y2="' + (h - pad) + '" stroke="rgba(173,214,235,.10)" stroke-width="1"/>';
    g += '<line x1="' + pad + '" y1="' + Y(i/4) + '" x2="' + (w - pad) + '" y2="' + Y(i/4) + '" stroke="rgba(173,214,235,.10)" stroke-width="1"/>';
  }
  g += '<line x1="' + pad + '" y1="' + (h - pad) + '" x2="' + (w - pad) + '" y2="' + (h - pad) + '" stroke="rgba(173,214,235,.22)" stroke-width="1"/>';
  g += '<line x1="' + pad + '" y1="' + pad + '" x2="' + pad + '" y2="' + (h - pad) + '" stroke="rgba(173,214,235,.22)" stroke-width="1"/>';
  let d = '';
  pts.forEach((p, i) => { d += (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1); });
  g += '<path d="' + d + '" fill="none" stroke="rgba(156,230,255,.25)" stroke-width="5" stroke-linecap="round"/>';
  g += '<path d="' + d + '" fill="none" stroke="#9ce6ff" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>';
  pts.forEach((p, i) => {
    g += '<circle cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]).toFixed(1) + '" r="5" fill="rgba(8,12,18,.9)" stroke="#9ce6ff" stroke-width="1.6"/>';
    g += '<circle cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]).toFixed(1) + '" r="1.6" fill="#e9faff"/>';
  });
  g += '<text x="' + (pad + 3) + '" y="' + (h - pad - 4) + '" font-size="7.5" fill="rgba(115,135,148,.9)" font-family="Consolas,monospace">0</text>';
  g += '<text x="' + (w - pad - 14) + '" y="' + (h - pad - 4) + '" font-size="7.5" fill="rgba(115,135,148,.9)" font-family="Consolas,monospace">1</text>';
  g += '<text x="' + (pad + 3) + '" y="' + (pad + 8) + '" font-size="7.5" fill="rgba(115,135,148,.9)" font-family="Consolas,monospace">Y</text>';
  return '<svg class="curve-svg" data-curve="' + w + 'x' + h + '" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" role="img" aria-label="非单调多点曲线编辑器">' + g + '</svg>';
}
function controlHTML(f, vals, mixed){
  const key = f.key, val = vals[0];
  switch (f.type){
    case 'num':
      return '<div class="inp-wrap"><input class="inp" type="number" data-field="' + key + '" value="' + (mixed ? '' : val) + '" placeholder="' + (mixed ? '混合' : '') + '" step="' + (f.step || 1) + '"'
        + (f.min != null ? ' min="' + f.min + '"' : '') + (f.max != null ? ' max="' + f.max + '"' : '') + (f.int ? ' data-int="1"' : '') + '>'
        + (f.unit ? '<span class="unit">' + esc(f.unit) + '</span>' : '') + '</div>';
    case 'xyz':
      return xyzInputs(f, val, mixed);
    case 'range': {
      const a = mixed ? '' : (val ? val[0] : ''), b = mixed ? '' : (val ? val[1] : '');
      return '<div class="xyz" style="grid-template-columns:1fr 1fr">'
        + '<div class="xinp"><span class="ax" style="color:var(--tx3);width:auto;left:6px;font-size:8px">下限</span><input type="number" data-field="' + key + '" data-axis="0" value="' + a + '" placeholder="' + (mixed ? '混合' : '') + '" step="' + (f.step || 0.01) + '" style="padding-left:28px" aria-label="输入窗口下限"></div>'
        + '<div class="xinp"><span class="ax" style="color:var(--tx3);width:auto;left:6px;font-size:8px">上限</span><input type="number" data-field="' + key + '" data-axis="1" value="' + b + '" placeholder="' + (mixed ? '混合' : '') + '" step="' + (f.step || 0.01) + '" style="padding-left:28px" aria-label="输入窗口上限"></div></div>';
    }
    case 'slider':
      return '<div class="range-wrap"><input type="range" data-field="' + key + '" min="' + f.min + '" max="' + f.max + '" step="' + (f.step || 0.01) + '" value="' + (mixed ? f.def : val) + '" aria-label="' + esc(f.label) + '"><output class="rng-val">' + (mixed ? '混合' : (f.unit === '%' ? Math.round(val) + '%' : fx(val, 2))) + '</output></div>';
    case 'toggle':
      return '<button class="sw ' + (mixed ? '' : (val ? 'on' : '')) + '" data-field="' + key + '" data-toggle="1" role="switch" aria-checked="' + (!!val && !mixed) + '" aria-label="' + esc(f.label) + '"></button>'
        + '<span style="font-size:11px;color:var(--tx2);margin-left:6px">' + (mixed ? '混合' : (val ? '开启' : '关闭')) + '</span>';
    case 'select':
      return '<select class="inp" data-field="' + key + '">' + (mixed ? '<option value="" selected>— 混合值 —</option>' : '') + f.opts.map(o => '<option' + (!mixed && String(val) === o ? ' selected' : '') + '>' + esc(o) + '</option>').join('') + '</select>';
    case 'curve': {
      const pts = mixed ? f.def : val;
      return '<div class="curve-wrap">' + curveSVG(pts)
        + '<div class="curve-meta" style="justify-content:flex-end"><button class="mini-btn" data-curvereset="' + key + '">重置</button></div></div>';
    }
    case 'world': {
      if (mixed || !val || !val.id) return '<div class="ro dim">多对象 · 各自读数</div>';
      if (!(OBJ_INFO[val.id] || S.blanks[val.id] || S.texts[val.id] || groupById(val.id))) return '<div class="ro dim">—</div>';
      return '<div class="ro">' + worldReadText(val.id) + '</div>';
    }
    case 'ro': {
      let cls = 'ro';
      if (key === 'resStatus' && (S.l1.stale || S.l2.stale)) cls += ' warn';
      if (key === 'resGeo' && S.l2.stale) cls += ' warn';
      if (key === 'resGeo' && !S.l2.stale) cls += ' ok';
      return '<div class="' + cls + '">' + esc(mixed ? '— 混合作用域 —' : val) + '</div>';
    }
    case 'action':
      return '<button class="btn sm" data-pact="report">' + ic('report', 'sm') + '打开后验报告</button>';
  }
  return '';
}
function worldReadText(targetId){
  const id = targetId || (S.primary || '');
  if (!id) return '—';
  const off = resolveVal(id, 'offset') || [0, 0, 0];
  let piv = PIVOT[id];
  if (!piv){
    if (S.texts[id] && S.texts[id].pos) piv = S.texts[id].pos;
    else if (S.blanks[id] && S.blanks[id].center) piv = S.blanks[id].center;
    else if (groupById(id) && typeof objBounds === 'function'){
      const b = objBounds(id);
      if (b) piv = [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2];
    }
  }
  if (!piv) piv = [0, 0, 0];
  return 'X ' + fx(piv[0] + off[0], 1) + ' · Y ' + fx(piv[1] + off[1], 1) + ' · Z ' + fx(piv[2] + off[2], 1);
}
function rowHTML(f, targets){
  const vals = fieldValues(targets, f);
  const si = fieldStateInfo(targets, f, vals);
  const mixed = si.mixed;
  const val = vals[0];
  const noState = (f.type === 'ro' || f.type === 'world' || f.type === 'action');
  let lockBtn = '';
  if (!noState && f.type !== 'curve'){
    if (si.state === 'ov') lockBtn = '<button class="plock ov" data-lock="' + f.key + '" data-lockact="clear" data-tip="恢复继承 · 移除本地覆盖" aria-label="恢复继承">' + ic('unlock', 'xs') + '</button>';
    else if (si.state === 'inh' || si.state === 'def') lockBtn = '<button class="plock" data-lock="' + f.key + '" data-lockact="fix" data-tip="固定当前值到本地（本地覆盖）" aria-label="固定当前值">' + ic('lock', 'xs') + '</button>';
    else if (si.state === 'mix') lockBtn = '<button class="plock" data-lock="' + f.key + '" data-lockact="fix" data-tip="将所有作用域固定为本地覆盖" aria-label="固定当前值">' + ic('lock', 'xs') + '</button>';
  }
  return '<div class="prow" data-prow="' + f.key + '">'
    + '<div class="prow-top"><span class="plabel" data-tip="' + esc(f.tip || '') + '">' + esc(labelText(f)) + '</span>'
    + effTag(f) + (noState ? '' : statePill(si.state)) + lockBtn + '</div>'
    + '<div class="pctl">' + controlHTML(f, vals, mixed) + '</div></div>';
}
function renderProps(){
  const panel = $('#props-panel');
  const targets = selTargets();
  /* empty state */
  if (!targets.length){
    panel.innerHTML = '<div class="phead"><span class="micro">PROPERTIES</span><span class="ph-title">属性</span></div>'
      + '<div class="pempty"><div class="pe-mark">' + ic('focus') + '</div><b>未选择对象</b></div>';
    return;
  }
  const allowed = VIEW_CATS[S.pview];
  if (S.pcat && !allowed.includes(S.pcat)) S.pcat = null;
  const applicable = FIELDS.filter(f => allowed.includes(f.cat) && fieldApplies(f, targets));
  const catFields = {};
  applicable.forEach(f => { (catFields[f.cat] = catFields[f.cat] || []).push(f); });
  const shownFields = FIELDS.filter(f => allowed.includes(f.cat) && fieldApplies(f, targets) && (!S.pcat || f.cat === S.pcat));

  /* scope header */
  let scopeName = '', scopeKind = '';
  if (targets.length === 1){
    const id = targets[0];
    scopeName = displayName(id);
    if (groupById(id)){ const mem = membersDeep(id); scopeKind = '操作组 · ' + membersDeep(id).length + ' 个成员对象'; }
    else if (S.texts[id]) scopeKind = '文本与标注' + (S.texts[id].follow ? ' · 跟随 ' + S.texts[id].follow : '');
    else if (S.blanks[id]) scopeKind = OBJ_INFO[id] ? OBJ_INFO[id].typeLabel : '毛坯参照';
    else if (OBJ_INFO[id]){ scopeKind = OBJ_INFO[id].typeLabel + (OBJ_INFO[id].layerName ? ' · ' + OBJ_INFO[id].layerName : '') + (CELLS[id] ? ' · ' + CELLS[id].length + ' 格' : ''); }
  } else {
    const kinds = targets.map(t => groupById(t) ? '组' : S.texts[t] ? '文本' : S.blanks[t] ? '毛坯' : '权重块');
    const uniq = Array.from(new Set(kinds));
    scopeName = targets.length + ' 个对象';
    scopeKind = uniq.map(k => k + ' ×' + kinds.filter(x => x === k).length).join(' · ');
  }
  /* state summary across view-applicable fields */
  let nOv = 0, nInh = 0, nDef = 0, nMix = 0;
  applicable.forEach(f => {
    if (f.type === 'ro' || f.type === 'world' || f.type === 'action') return;
    const vals = fieldValues(targets, f), si = fieldStateInfo(targets, f, vals);
    if (si.state === 'ov') nOv++; else if (si.state === 'inh') nInh++; else if (si.state === 'mix') nMix++; else nDef++;
  });

  let html = '<div class="pp-head">'
    + '<div class="pp-titlerow"><span class="micro">PROPERTIES</span><span class="micro" style="margin-left:auto;letter-spacing:.1em">属性</span></div>'
    + '<div class="pp-scope"><span class="sc-name">' + esc(scopeName) + '</span><span class="sc-kind">' + esc(scopeKind) + '</span></div>'
    + '<div class="pp-sum"><span>覆盖 <b class="s-ov">' + nOv + '</b></span><span>继承 <b class="s-inh">' + nInh + '</b></span><span>默认 <b>' + nDef + '</b></span>' + (nMix ? '<span>混合 <b style="color:var(--amber)">' + nMix + '</b></span>' : '') + '</div>'
    + '</div>'
    + '<div class="pp-layer"><span class="micro">LAYER 01 · 参数视图</span><div class="pp-view">'
    + ['all','l1','l2'].map(v => '<button class="pp-vbtn ' + (S.pview === v ? 'on' : '') + '" data-pview="' + v + '"><span class="vn">' + (v === 'all' ? '01' : v === 'l1' ? '02' : '03') + '</span>' + VIEW_NAME[v] + '</button>').join('')
    + '</div></div>'
    + '<div class="pp-layer"><span class="micro">LAYER 02 · 内容分类</span><div class="pchips">'
    + allowed.filter(c => catFields[c] && catFields[c].length).map(c => '<button class="pchip ' + (S.pcat === c ? 'on' : '') + '" data-pcat="' + c + '">' + CATS[c].name + '<span class="cnt">' + catFields[c].length + '</span></button>').join('')
    + '</div></div>'
    + '<div class="pp-body" id="pp-body">';

  if (!shownFields.length){
    html += '<div class="pempty" style="padding:30px 18px">该视图下没有适用于当前作用域的参数</div>';
  } else {
    allowed.forEach(cat => {
      const fs = shownFields.filter(f => f.cat === cat);
      if (!fs.length) return;
      const collapsed = !!S.pcoll[cat];
      const helpOpen = !!S.phelp[cat];
      html += '<div class="psec ' + (collapsed ? 'collapsed ' : '') + (helpOpen ? 'help-open ' : '') + '" data-cat="' + cat + '">'
        + '<div class="psec-head" data-ptoggle="' + cat + '">'
        + '<span class="psec-code">' + CATS[cat].code + '</span><span class="psec-name">' + CATS[cat].name + '</span>'
        + '<span class="psec-cnt">' + fs.length + '</span>'
        + '<span class="psec-chev">' + ic('chevD', 'xs') + '</span></div>'
        + '<div class="psec-body">' + fs.map(f => rowHTML(f, targets)).join('') + '</div></div>';
    });
  }
  html += '</div>';
  panel.innerHTML = html;
}
function rerenderPropsKeepFocus(){
  const ae = document.activeElement;
  const key = ae && ae.dataset ? ae.dataset.field : null;
  const axis = ae && ae.dataset ? ae.dataset.axis : null;
  renderProps();
  if (key){
    let sel = '[data-field="' + key + '"]';
    if (axis != null) sel += '[data-axis="' + axis + '"]';
    const n = $(sel, $('#props-panel'));
    if (n && n.focus){ try { n.focus(); if (n.select && n.tagName === 'INPUT' && n.type !== 'range') n.select(); } catch (e){} }
  }
}
