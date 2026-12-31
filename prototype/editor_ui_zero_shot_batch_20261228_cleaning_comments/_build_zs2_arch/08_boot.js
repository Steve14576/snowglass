/* ============================================================
   18. BOOT / WIRING — 补上缺失的渲染汇总、模型工作区、报告抽屉与事件绑定
   ============================================================ */

/* ---------- aggregate render ---------- */
function renderAllLight(){
  renderTopbar();
  syncToolbar();
  renderVpChrome();
  renderStatus();
  draw();
}
function renderAll(){
  renderTopbar();
  syncToolbar();
  renderTree();
  renderProps();
  renderVpChrome();
  renderStatus();
  renderDock();
  draw();
}

/* ---------- report sheet ---------- */
function reportStats(){
  let nCells = 0, nW = 0;
  Object.keys(CELLS).forEach(id => {
    if (isDeleted(id)) return;
    if (S.hidden[id]) return;
    nW++; nCells += CELLS[id].length;
  });
  return { cells: nCells, weights: nW };
}
function toggleReportSheet(open){
  const sheet = $('#report-sheet'); if (!sheet) return;
  if (open === undefined) open = !sheet.classList.contains('open');
  if (!open){ sheet.classList.remove('open'); sheet.setAttribute('aria-hidden', 'true'); sheet.innerHTML = ''; return; }
  renderReport();
  sheet.classList.add('open');
  sheet.setAttribute('aria-hidden', 'false');
}
function renderReport(){
  const sheet = $('#report-sheet'); if (!sheet) return;
  const st = reportStats();
  const selIds = selTargets();
  const stale = S.l1.stale || S.l2.stale;
  sheet.innerHTML =
    '<div class="rs-head"><div style="flex:1;min-width:0">'
    + '<div class="micro">POSTERIOR REPORT · 后验报告</div>'
    + '<div style="font:600 14px/1.3 var(--f-mono);margin-top:5px">' + esc(S.project.name) + '</div>'
    + '<div style="font:500 10.5px/1.4 var(--f-mono);color:var(--tx3);margin-top:4px;word-break:break-all">' + esc(S.project.source || '—') + '</div>'
    + '</div><button class="btn icon sm" id="rs-close" aria-label="关闭">' + ic('x', 'sm') + '</button></div>'
    + '<div class="rs-body">'
    + '<div class="rs-sec"><div class="rs-sec-h">结果状态<span class="micro">' + (stale ? '需更新' : '最新') + '</span></div>'
      + '<div class="rs-grid">'
        + '<div class="rs-cell"><span class="lab">候选格</span><span class="val">' + fmt(st.cells) + '</span></div>'
        + '<div class="rs-cell"><span class="lab">权重块</span><span class="val">' + st.weights + '</span></div>'
      + '</div>'
      + '<div class="rs-li ' + (S.l1.stale ? 'warn' : 'ok') + '">' + ic(S.l1.stale ? 'warn' : 'check', 'sm') + '<span>一级工作稿 · <b>' + esc(S.l1.cur) + '</b> · ' + (S.l1.stale ? '需更新' : '最新') + '</span></div>'
      + '<div class="rs-li ' + (S.l2.stale ? 'warn' : 'ok') + '">' + ic(S.l2.stale ? 'warn' : 'check', 'sm') + '<span>二级工作稿 · <b>' + esc(S.l2.cur) + '</b> · ' + (S.l2.stale ? '需更新' : '最新') + '</span></div>'
      + '<div class="rs-li ' + (S.project.sourceMissing ? 'warn' : 'ok') + '">' + ic(S.project.sourceMissing ? 'warn' : 'check', 'sm') + '<span>原始权重来源 · <b>' + (S.project.sourceMissing ? '缺失' : '可读') + '</b></span></div>'
      + '<div class="rs-li ' + (S.grayMapDirty ? 'warn' : 'ok') + '">' + ic(S.grayMapDirty ? 'warn' : 'check', 'sm') + '<span>灰度映射 · <b>' + (S.grayMapDirty ? '未保存到工作稿' : '已同步') + '</b></span></div>'
    + '</div>'
    + '<div class="rs-sec"><div class="rs-sec-h">当前选择<span class="micro">' + selIds.length + ' 项</span></div>'
      + (selIds.length ? selIds.map(id => '<div class="rs-li">' + ic('dot', 'sm') + '<span><b>' + esc(displayName(id)) + '</b> · ' + esc(kindLabel(id)) + '</span></div>').join('') : '<div class="rs-li"><span>未选择对象</span></div>')
    + '</div>'
    + '<div class="rs-sec"><div class="rs-sec-h">几何与风险<span class="micro">摘要</span></div>'
      + '<div class="rs-li ok">' + ic('check', 'sm') + '<span>包围盒 · 主毛坯 21 × 0.4 × 21 单位，未发现越界对象</span></div>'
      + '<div class="rs-li ok">' + ic('check', 'sm') + '<span>图元 · ' + fmt(st.cells) + ' 个权重格 · ' + Object.keys(S.blanks).length + ' 个毛坯参照 · ' + Object.keys(S.texts).length + ' 个文本</span></div>'
      + '<div class="rs-li ' + (S.l2.stale ? 'warn' : 'ok') + '">' + ic(S.l2.stale ? 'warn' : 'check', 'sm') + '<span>二级离散化 · ' + (S.l2.stale ? '结果过期，导出一致性需重新切片确认' : '与当前参数一致') + '</span></div>'
    + '</div>'
    + '</div>'
    + '<div class="rs-foot"><button class="btn" id="rs-export">' + ic('download', 'sm') + '导出报告文本</button><span style="flex:1"></span><button class="btn ice" id="rs-close2">关闭</button></div>';
  const close = () => toggleReportSheet(false);
  const c1 = sheet.querySelector('#rs-close'), c2 = sheet.querySelector('#rs-close2'), ex = sheet.querySelector('#rs-export');
  if (c1) c1.onclick = close;
  if (c2) c2.onclick = close;
  if (ex) ex.onclick = () => {
    const lines = [
      'SNOWGLASS POSTERIOR REPORT',
      'project: ' + S.project.name,
      'source: ' + (S.project.source || '—'),
      'level1: ' + S.l1.cur + ' stale=' + !!S.l1.stale,
      'level2: ' + S.l2.cur + ' stale=' + !!S.l2.stale,
      'cells: ' + st.cells,
      'weights: ' + st.weights
    ];
    download(S.project.name + '_report.txt', lines.join('\n'), 'text/plain');
    toast('已导出报告文本', 'ok');
  };
}

/* ---------- export dialog ---------- */
function openExportDlg(){
  openModal({
    code: 'EXPORT · 导出设置', title: '导出', size: 'sm',
    body: '<div class="m-sec"><span class="micro">导出格式</span>'
      + '<select id="ex-fmt" class="inp" style="width:100%">'
      + ['3MF · 一级连续灰度', 'PLY · 二级纯点', 'OBJ · 二级独立实体', 'STL · 二级独立实体', 'STEP · 二级封闭分面实体'].map(o => '<option>' + o + '</option>').join('')
      + '</select></div>'
      + '<div class="m-sec"><span class="micro">输入核验</span><div class="check-list">'
      + '<div class="frow"><span class="fname">一级工作稿 · ' + esc(S.l1.cur) + '</span><span class="fsize">' + (S.l1.stale ? '需更新' : '最新') + '</span></div>'
      + '<div class="frow"><span class="fname">二级工作稿 · ' + esc(S.l2.cur) + '</span><span class="fsize">' + (S.l2.stale ? '需更新' : '最新') + '</span></div>'
      + '</div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('download', 'sm') + '导出清单 JSON</button>',
    onMount(root){
      root.querySelector('[data-act=no]').onclick = () => closeModal();
      root.querySelector('[data-act=ok]').onclick = () => {
        const f = root.querySelector('#ex-fmt').value;
        const st = reportStats();
        const payload = {
          project: S.project.name, format: f,
          level1: S.l1.cur, level2: S.l2.cur,
          stale: { l1: !!S.l1.stale, l2: !!S.l2.stale },
          cells: st.cells, weights: st.weights,
          source: S.project.source || '', at: new Date().toISOString()
        };
        download(S.project.name + '_' + f.split(' ')[0].toLowerCase() + '_export.json', JSON.stringify(payload, null, 2), 'application/json');
        closeModal();
        toast('已写出导出清单', 'ok');
      };
    }
  });
}

/* ============================================================
   MODEL WORKSPACE
   ============================================================ */
function mwRepos(){ return REPOS; }
function mwSelectedRepo(){
  const mw = S.mw;
  const r = mwRepos().find(x => x.id === mw.selRepo) || mwRepos()[0] || null;
  if (r && r.bundles && r.bundles.length && !r.bundles.some(b => b.id === mw.bundle)) mw.bundle = r.bundles[0].id;
  return r;
}
function mwSelectedLocal(){ return LOCAL_MODELS.find(m => m.id === S.mw.lsel) || LOCAL_MODELS[0] || null; }
function mwSelectedExisting(){ return EXISTING.find(p => p.id === S.mw.exSel) || EXISTING[0] || null; }

function renderModel(){
  const mw = S.mw;
  const head = $('#model-head'), L = $('#model-left'), R = $('#model-right');
  if (!head || !L || !R) return;
  const steps = ['选择来源', '核对模型包', '创建并打开'];
  head.innerHTML = '<div class="mh-title"><div class="micro">WORKSPACE 01 · OPEN MODEL</div><h1>打开模型</h1></div>'
    + '<div class="mh-steps">' + steps.map((s, i) => '<span class="mh-step ' + (i === 0 ? 'on' : '') + '"><b>' + (i + 1) + '</b>' + s + '</span>').join('') + '</div>'
    + '<div class="mh-methods">'
    + '<button class="method ' + (mw.mode === 'import' ? 'on' : '') + '" data-mw="import"><span class="m-idx">01</span><span><span class="m-name">导入模型文件</span></span><span class="m-radio"></span></button>'
    + '<button class="method ' + (mw.mode === 'open' ? 'on' : '') + '" data-mw="open"><span class="m-idx">02</span><span><span class="m-name">打开已有 .snowglass</span></span><span class="m-radio"></span></button>'
    + '</div>';
  if (mw.mode === 'open') mwRenderOpen(L, R); else mwRenderImport(L, R);
  const sb = $('#statusbar');
  if (sb){
    sb.dataset.sig = '';
    sb.innerHTML = '<span class="sb-i"><i class="sb-dot"></i>本机服务 · 127.0.0.1:4780</span><span class="sb-sep"></span><span class="sb-i">模型工作区</span>';
  }
}

function mwSourceTabs(mw){
  return '<div class="m-row"><div class="seg">'
    + '<button class="' + (mw.src === 'online' ? 'on' : '') + '" data-msrc="online">在线模型库</button>'
    + '<button class="' + (mw.src === 'local' ? 'on' : '') + '" data-msrc="local">本地文件</button>'
    + '</div></div>';
}

function mwRenderImport(L, R){
  if (S.mw.src === 'local') mwRenderLocal(L, R); else mwRenderOnline(L, R);
}

function mwRenderOnline(L, R){
  const mw = S.mw;
  const q = (mw.q || '').trim().toLowerCase();
  let list = mwRepos().filter(r => !q || (r.id + ' ' + (r.model || '') + ' ' + (r.desc || '')).toLowerCase().includes(q));
  if (mw.fmt && mw.fmt !== '全部') list = list.filter(r => String(r.fmt || '').toLowerCase() === mw.fmt.toLowerCase());
  if (mw.sort === '最近更新') list = list.slice().sort((a, b) => (b.ts || 0) - (a.ts || 0));
  else if (mw.sort === '下载量') list = list.slice().sort((a, b) => (b.dl || 0) - (a.dl || 0));
  else if (mw.sort === '喜欢') list = list.slice().sort((a, b) => (b.likes || 0) - (a.likes || 0));
  const per = 6, pages = Math.max(1, Math.ceil(list.length / per));
  if (mw.page > pages) mw.page = pages;
  if (mw.page < 1) mw.page = 1;
  const view = list.slice((mw.page - 1) * per, mw.page * per);
  const sel = mwSelectedRepo();
  if (sel && !list.some(r => r.id === sel.id) && list.length) mw.selRepo = list[0].id;

  L.innerHTML = '<div class="phead"><span class="micro">SOURCE</span><span class="ph-title">模型来源</span></div>'
    + '<div class="m-controls">'
    + mwSourceTabs(mw)
    + '<div class="m-row"><input class="inp" id="mw-q" type="search" placeholder="搜索仓库、模型或量化…" value="' + esc(mw.q || '') + '" style="flex:1;min-width:120px">'
    + '<select class="inp" id="mw-fmt" style="width:110px">' + ['全部', 'GGUF', 'safetensors'].map(o => '<option' + (mw.fmt === o ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>'
    + '<select class="inp" id="mw-sort" style="width:104px">' + ['相关度', '最近更新', '下载量', '喜欢'].map(o => '<option' + (mw.sort === o ? ' selected' : '') + '>' + o + '</option>').join('') + '</select>'
    + '</div></div>'
    + '<div class="mlist">' + (view.length ? view.map(r =>
        '<button class="mrow' + (sel && r.id === sel.id ? ' on' : '') + '" data-repo="' + esc(r.id) + '" style="width:100%;text-align:left">'
        + '<div class="mrow-top"><span class="mrow-name">' + esc(r.id) + '</span></div>'
        + '<div class="mrow-sub"><span>' + esc(r.model || '') + '</span><span>' + esc(r.fmt || '') + '</span><span>' + esc(r.size || '') + '</span></div>'
        + '<div class="mrow-meta"><span>↓ <b>' + fmt(r.dl || 0) + '</b></span><span>♥ <b>' + fmt(r.likes || 0) + '</b></span><span>' + esc(r.upd || '') + '</span></div>'
        + '</button>').join('') : '<div class="mlist-empty">没有匹配的仓库</div>') + '</div>'
    + '<div class="mpager"><span>' + list.length + ' 个仓库 · 第 ' + mw.page + ' / ' + pages + ' 页</span><span style="flex:1"></span>'
    + '<button class="pnum" data-mpage="' + Math.max(1, mw.page - 1) + '"' + (mw.page <= 1 ? ' disabled' : '') + '>‹</button>'
    + '<button class="pnum on">' + mw.page + '</button>'
    + '<button class="pnum" data-mpage="' + Math.min(pages, mw.page + 1) + '"' + (mw.page >= pages ? ' disabled' : '') + '>›</button></div>';

  R.innerHTML = mwRepoDetail(sel);
}

function mwRepoDetail(r){
  const mw = S.mw;
  if (!r) return '<div class="md-body"><div class="mlist-empty">选择一个仓库查看详情</div></div>';
  const bundles = r.bundles || [];
  const curB = bundles.find(b => b.id === mw.bundle) || bundles[0] || null;
  let h = '<div class="md-head"><div class="md-title">' + esc(r.id) + '<span class="chip">' + esc(r.fmt || '') + '</span></div>'
    + '<div class="md-sub">' + esc(r.desc || '') + '</div>'
    + '<div class="md-stats"><span>大小 <b>' + esc(r.size || '—') + '</b></span><span>下载 <b>' + fmt(r.dl || 0) + '</b></span><span>喜欢 <b>' + fmt(r.likes || 0) + '</b></span><span>更新 <b>' + esc(r.upd || '') + '</b></span></div></div>';
  h += '<div class="md-body">';
  h += '<div class="mcard"><div class="mcard-h">候选模型包<span class="micro">' + bundles.length + ' 项</span></div><div class="mcard-b">'
    + (bundles.length ? bundles.map(b => '<button class="bundle' + (curB && b.id === curB.id ? ' on' : '') + '" data-bundle="' + esc(b.id) + '" style="width:100%;text-align:left"><span class="rd"></span><span class="bn">' + esc(b.id) + '</span><span class="bs">' + esc(b.size || '') + '</span></button>').join('') : '<div class="mlist-empty" style="padding:10px">该仓库没有候选模型包</div>')
    + '</div></div>';
  if (r.vision){
    h += '<div class="mcard"><div class="mcard-h">视觉投影附件<span class="micro">可选</span></div><div class="mcard-b">'
      + '<label class="ck" style="cursor:pointer"><input id="mw-vision" type="checkbox" ' + (mw.useVision ? 'checked' : '') + '><span><b>' + esc(r.vision.n) + '</b> · ' + esc(r.vision.s) + '</span></label></div></div>';
  }
  const warns = r.warns || [], blocks = r.blocks || [];
  if (r.struct || warns.length || blocks.length){
    h += '<div class="mcard"><div class="mcard-h">结构与检查<span class="micro">' + (blocks.length ? '含阻断' : '可读取') + '</span></div><div class="mcard-b">'
      + (r.struct ? '<div class="ck ok">' + ic('check', 'sm') + '<span>结构 · <b>' + esc(r.struct) + '</b></span></div>' : '')
      + warns.map(w => '<div class="ck warn">' + ic('warn', 'sm') + '<span>' + esc(w) + '</span></div>').join('')
      + blocks.map(b => '<div class="ck bad">' + ic('cancel', 'sm') + '<span>' + esc(b) + '</span></div>').join('')
      + '</div></div>';
  }
  h += '</div>';
  h += '<div class="md-foot"><span style="flex:1"></span>'
    + '<button class="btn" data-mact="check"' + (curB ? '' : ' disabled') + '>' + ic('check', 'sm') + '检查</button>'
    + '<button class="btn ice" data-mact="create"' + (curB ? '' : ' disabled') + '>' + ic('arrowR', 'sm') + '创建并打开</button></div>';
  return h;
}

function mwRenderLocal(L, R){
  const mw = S.mw;
  const q = (mw.lq || '').trim().toLowerCase();
  let list = LOCAL_MODELS.filter(m => !q || (m.name + ' ' + (m.dir || '') + ' ' + (m.fmt || '')).toLowerCase().includes(q));
  if (mw.lfmt && mw.lfmt !== '全部') list = list.filter(m => String(m.fmt || '').toLowerCase() === mw.lfmt.toLowerCase());
  const sel = mwSelectedLocal();
  L.innerHTML = '<div class="phead"><span class="micro">SOURCE</span><span class="ph-title">本机文件</span></div>'
    + '<div class="m-controls">'
    + mwSourceTabs(mw)
    + '<div class="m-row"><input class="inp" id="mw-lpath" type="text" placeholder="模型目录路径…" value="' + esc(mw.lpath || '') + '" style="flex:1;min-width:120px">'
    + '<button class="btn sm" data-mact="scan">扫描</button><button class="btn sm" data-mact="refresh">刷新</button></div>'
    + '<div class="m-row"><input class="inp" id="mw-lq" type="search" placeholder="搜索本机模型清单…" value="' + esc(mw.lq || '') + '" style="flex:1;min-width:120px">'
    + '<select class="inp" id="mw-lfmt" style="width:110px">' + ['全部', 'GGUF', 'safetensors'].map(o => '<option' + (mw.lfmt === o ? ' selected' : '') + '>' + o + '</option>').join('') + '</select></div></div>'
    + '<div class="mlist">' + (list.length ? list.map(m =>
        '<button class="mrow' + (sel && m.id === sel.id ? ' on' : '') + '" data-local="' + esc(m.id) + '" style="width:100%;text-align:left">'
        + '<div class="mrow-top"><span class="mrow-name">' + esc(m.name) + '</span></div>'
        + '<div class="mrow-sub"><span>' + esc(m.fmt || '') + '</span><span>' + esc(m.size || '') + '</span><span>' + esc(m.mtime || '') + '</span></div>'
        + '<div class="mrow-meta"><span>' + esc(m.dir || '') + '</span></div></button>').join('') : '<div class="mlist-empty">没有匹配的本机模型</div>') + '</div>'
    + '<div class="mpager"><span>' + list.length + ' 个本机模型</span></div>';

  R.innerHTML = mwLocalDetail(sel);
}

function mwLocalDetail(m){
  if (!m) return '<div class="md-body"><div class="mlist-empty">选择一个本机模型查看详情</div></div>';
  const warns = m.warns || [], blocks = m.blocks || [];
  let h = '<div class="md-head"><div class="md-title">' + esc(m.name) + '<span class="chip">' + esc(m.fmt || '') + '</span></div>'
    + '<div class="md-sub">' + esc(m.dir || '') + '</div>'
    + '<div class="md-stats"><span>大小 <b>' + esc(m.size || '—') + '</b></span><span>修改 <b>' + esc(m.mtime || '') + '</b></span><span>文件 <b>' + (m.files || []).length + '</b></span></div></div>';
  h += '<div class="md-body">';
  h += '<div class="mcard"><div class="mcard-h">文件组成<span class="micro">' + (m.files || []).length + ' 项</span></div><div class="mcard-b">'
    + (m.files || []).map(f => '<div class="frow"><span class="fname">' + esc(f.n) + '</span><span class="fsize">' + esc(f.s || '') + ' · ' + esc(f.t || '') + '</span></div>').join('')
    + '</div></div>';
  if (m.struct || warns.length || blocks.length){
    h += '<div class="mcard"><div class="mcard-h">结构与检查<span class="micro">' + (blocks.length ? '含阻断' : '可读取') + '</span></div><div class="mcard-b">'
      + (m.struct ? '<div class="ck ok">' + ic('check', 'sm') + '<span>结构 · <b>' + esc(m.struct) + '</b></span></div>' : '')
      + warns.map(w => '<div class="ck warn">' + ic('warn', 'sm') + '<span>' + esc(w) + '</span></div>').join('')
      + blocks.map(b => '<div class="ck bad">' + ic('cancel', 'sm') + '<span>' + esc(b) + '</span></div>').join('')
      + '</div></div>';
  }
  h += '</div>';
  h += '<div class="md-foot"><span style="flex:1"></span>'
    + '<button class="btn" data-mact="check">' + ic('check', 'sm') + '检查</button>'
    + '<button class="btn ice" data-mact="create">' + ic('arrowR', 'sm') + '创建并打开</button></div>';
  return h;
}

function mwRenderOpen(L, R){
  const mw = S.mw;
  const q = (mw.exQ || '').trim().toLowerCase();
  let list = EXISTING.filter(p => !q || (p.name + ' ' + (p.model || '') + ' ' + (p.dir || '')).toLowerCase().includes(q));
  const sel = mwSelectedExisting();
  L.innerHTML = '<div class="phead"><span class="micro">PROJECTS</span><span class="ph-title">已有工程</span></div>'
    + '<div class="m-controls"><div class="m-row"><input class="inp" id="mw-eq" type="search" placeholder="按名称、模型或目录搜索…" value="' + esc(mw.exQ || '') + '" style="flex:1;min-width:160px"></div></div>'
    + '<div class="mlist">' + (list.length ? list.map(p =>
        '<button class="mrow' + (sel && p.id === sel.id ? ' on' : '') + '" data-existing="' + esc(p.id) + '" style="width:100%;text-align:left">'
        + '<div class="mrow-top"><span class="mrow-name">' + esc(p.name) + '</span><span class="chip' + (p.ok ? ' on' : '') + '">' + (p.ok ? '可用' : '不可用') + '</span></div>'
        + '<div class="mrow-sub"><span>' + esc(p.model || '') + '</span><span>' + esc(p.mtime || '') + '</span></div>'
        + '<div class="mrow-meta"><span>' + esc(p.dir || '') + '</span></div></button>').join('') : '<div class="mlist-empty">没有匹配的工程</div>') + '</div>'
    + '<div class="mpager"><span>' + list.length + ' 个工程</span><span style="flex:1"></span><button class="btn sm" data-mact="addDir">添加 .snowglass 目录</button></div>';

  R.innerHTML = mwExistingDetail(sel);
}

function mwExistingDetail(p){
  if (!p) return '<div class="md-body"><div class="mlist-empty">选择一个工程查看详情</div></div>';
  const has = p.has || {};
  const src = p.src || {};
  const row = (ok, label) => '<div class="ck ' + (ok ? 'ok' : 'warn') + '">' + ic(ok ? 'check' : 'warn', 'sm') + '<span>' + label + ' · <b>' + (ok ? '存在' : '缺失') + '</b></span></div>';
  let h = '<div class="md-head"><div class="md-title">' + esc(p.name) + '<span class="chip' + (p.ok ? ' on' : '') + '">' + (p.ok ? '工程可用' : '工程不可用') + '</span></div>'
    + '<div class="md-sub">' + esc(p.model || '') + ' · ' + esc(p.mtime || '') + '</div>'
    + '<div class="md-stats"><span>目录 <b style="word-break:break-all">' + esc(p.dir || '') + '</b></span></div></div>';
  h += '<div class="md-body">';
  h += '<div class="mcard"><div class="mcard-h">工程内容存在性<span class="micro">4 项检查</span></div><div class="mcard-b">'
    + row(!!has.topo, '拓扑') + row(!!has.l1, '一级数据') + row(!!has.manifest, '清单') + row(!!has.prov, '溯源')
    + '</div></div>';
  h += '<div class="mcard"><div class="mcard-h">原始权重来源<span class="micro">' + (src.missing ? '缺失' : '可达') + '</span></div><div class="mcard-b">'
    + '<div class="pathline">' + esc(src.path || '—') + '</div>'
    + (src.missing
        ? '<div class="ck warn">' + ic('warn', 'sm') + '<span>来源缺失</span></div>'
        : '<div class="ck ok">' + ic('check', 'sm') + '<span>来源可读</span></div>')
    + (p.legacy ? '<div class="ck warn">' + ic('warn', 'sm') + '<span>检测到旧 JSON 编辑状态 · ' + esc(p.legacy.file || '') + '（' + esc(p.legacy.date || '') + '）</span></div>' : '')
    + (p.note ? '<div class="ck warn">' + ic('info', 'sm') + '<span>' + esc(p.note) + '</span></div>' : '')
    + '</div></div>';
  h += '</div>';
  h += '<div class="md-foot"><span style="flex:1"></span>'
    + '<button class="btn ice" data-mact="openSel"' + (p.ok ? '' : ' disabled') + '>' + ic('arrowR', 'sm') + '打开所选模型</button></div>';
  return h;
}

function mwCreateProject(){
  const mw = S.mw;
  if (mw.mode === 'open'){
    const p = mwSelectedExisting();
    if (!p || !p.ok){ toast('该工程不可用，无法打开', 'warn'); return; }
    S.project.name = p.name;
    S.project.source = (p.src && p.src.path) || '—';
    S.project.sourceMissing = !!(p.src && p.src.missing);
    S.project.saved = true;
    setWs('editor');
    resizeVp(); renderAll(); draw();
    toast('已打开已有工程 · ' + esc(p.name), 'ok');
    return;
  }
  let name = '', source = '';
  if (mw.src === 'online'){
    const r = mwSelectedRepo();
    if (!r){ toast('先选择一个仓库', 'warn'); return; }
    if (!mw.bundle){ toast('先选择一个候选模型包', 'warn'); return; }
    name = 'A2_' + r.id.split('/').pop().toLowerCase().replace(/[^a-z0-9]+/g, '_') + '_' + String(mw.bundle).toLowerCase();
    source = 'E:\\models\\' + r.id.split('/').pop();
  } else {
    const m = mwSelectedLocal();
    if (!m){ toast('先选择一个本机模型', 'warn'); return; }
    name = 'A2_' + m.id.replace(/[^a-z0-9]+/gi, '_').replace(/^A2_/, '');
    source = m.dir || '';
  }
  S.project.name = name;
  S.project.source = source;
  S.project.sourceMissing = false;
  S.project.saved = false;
  setWs('editor');
  resizeVp(); renderAll(); draw();
  toast('已创建并打开工程 · ' + esc(name), 'ok');
}

function bindModelEvents(){
  const host = $('#ws-model'); if (!host) return;
  host.addEventListener('click', e => {
    const mw = S.mw;
    const m = e.target.closest('[data-mw]');
    if (m){ mw.mode = m.dataset.mw; renderModel(); return; }
    const s = e.target.closest('[data-msrc]');
    if (s){ mw.src = s.dataset.msrc; renderModel(); return; }
    const repo = e.target.closest('[data-repo]');
    if (repo){ mw.selRepo = repo.dataset.repo; const r = mwSelectedRepo(); if (r && r.bundles && r.bundles.length) mw.bundle = r.bundles[0].id; renderModel(); return; }
    const loc = e.target.closest('[data-local]');
    if (loc){ mw.lsel = loc.dataset.local; renderModel(); return; }
    const ex = e.target.closest('[data-existing]');
    if (ex){ mw.exSel = ex.dataset.existing; renderModel(); return; }
    const b = e.target.closest('[data-bundle]');
    if (b){ mw.bundle = b.dataset.bundle; renderModel(); return; }
    const pg = e.target.closest('[data-mpage]');
    if (pg && !pg.disabled){ mw.page = Number(pg.dataset.mpage) || 1; renderModel(); return; }
    const act = e.target.closest('[data-mact]');
    if (!act || act.disabled) return;
    const a = act.dataset.mact;
    if (a === 'create' || a === 'openSel'){ mwCreateProject(); return; }
    if (a === 'check'){ toast('检查完成 · 未发现阻断项', 'ok'); return; }
    if (a === 'refresh'){ renderModel(); toast('已刷新清单', 'info'); return; }
    if (a === 'scan'){
      const inp = $('#mw-lpath');
      const p = inp ? inp.value.trim() : '';
      if (!p){ toast('请输入模型目录路径', 'warn'); return; }
      toast('已扫描 ' + p + ' · ' + LOCAL_MODELS.length + ' 个本机模型', 'ok');
      return;
    }
    if (a === 'addDir'){ toast('只检查并加入候选 · 未切换工程', 'info'); return; }
  });
  host.addEventListener('input', e => {
    const t = e.target;
    if (!t || !t.id) return;
    if (t.id === 'mw-q'){ S.mw.q = t.value; S.mw.page = 1; renderModel(); const inp = $('#mw-q'); if (inp){ inp.focus(); try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (err){} } return; }
    if (t.id === 'mw-lq'){ S.mw.lq = t.value; renderModel(); const inp = $('#mw-lq'); if (inp){ inp.focus(); try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (err){} } return; }
    if (t.id === 'mw-lpath'){ S.mw.lpath = t.value; return; }
    if (t.id === 'mw-eq'){ S.mw.exQ = t.value; renderModel(); const inp = $('#mw-eq'); if (inp){ inp.focus(); try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (err){} } return; }
  });
  host.addEventListener('change', e => {
    const t = e.target; if (!t) return;
    if (t.id === 'mw-fmt'){ S.mw.fmt = t.value; S.mw.page = 1; renderModel(); return; }
    if (t.id === 'mw-sort'){ S.mw.sort = t.value; renderModel(); return; }
    if (t.id === 'mw-lfmt'){ S.mw.lfmt = t.value; renderModel(); return; }
    if (t.id === 'mw-vision'){ S.mw.useVision = t.checked; return; }
  });
}

/* ============================================================
   EDITOR WIRING
   ============================================================ */
function bindEditorEvents(){
  const wsSwitch = $('#ws-switch');
  if (wsSwitch) wsSwitch.addEventListener('click', e => {
    const b = e.target.closest('button[data-ws]'); if (b) setWs(b.dataset.ws);
  });
  const tbOpen = $('#tb-open'), tbSave = $('#tb-save'), tbSaveAs = $('#tb-saveas');
  if (tbOpen) tbOpen.addEventListener('click', () => setWs('model'));
  if (tbSave) tbSave.addEventListener('click', doSave);
  if (tbSaveAs) tbSaveAs.addEventListener('click', saveAsDlg);

  /* toolbar */
  const tb = $('#editor-toolbar');
  if (tb){
    tb.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.view){ setView(b.dataset.view); return; }
      switch (b.id){
        case 'tb-stale': resliceCurrent(); return;
        case 'tb-env': toggleEnvelope(); return;
        case 'tb-savemap': saveGrayMap(); return;
        case 'tb-l1-main': doSlice('l1', false); return;
        case 'tb-l1-more': openSliceMenu(b, 'l1'); return;
        case 'tb-l2-main': doSlice('l2', false); return;
        case 'tb-l2-more': openSliceMenu(b, 'l2'); return;
        case 'tb-undo': undo(); return;
        case 'tb-redo': redo(); return;
        case 'tb-export': openExportDlg(); return;
        case 'tb-report': toggleReportSheet(); return;
        case 'tb-focus': toggleFocus(!S.focusMode); return;
      }
    });
    tb.addEventListener('change', e => {
      if (e.target.id === 'tb-l1sel') setDraft('l1', e.target.value);
      else if (e.target.id === 'tb-l2sel') setDraft('l2', e.target.value);
    });
  }

  /* tree */
  const tree = $('#tree-panel');
  if (tree){
    tree.addEventListener('click', e => {
      const t = e.target;
      const ta = t.closest('[data-treeact]'); if (ta){ treeAction(ta.dataset.treeact); return; }
      const st = t.closest('[data-sectoggle]');
      if (st){ const k = st.dataset.sectoggle; if (S.exp[k]) delete S.exp[k]; else S.exp[k] = true; renderTree(); return; }
      const tog = t.closest('[data-tog]');
      if (tog){ const id = tog.dataset.tog; if (S.exp[id]) delete S.exp[id]; else S.exp[id] = true; renderTree(); return; }
      const loc = t.closest('[data-locate]'); if (loc){ const id = loc.dataset.locate; selectOnly(id); locateNode(id); return; }
      const rn = t.closest('[data-rename]'); if (rn){ renameGroupDlg(rn.dataset.rename); return; }
      const node = t.closest('[data-sel]');
      if (node){
        const id = node.dataset.sel;
        if (e.ctrlKey || e.metaKey) toggleSel(id);
        else if (e.shiftKey && TREE_FLAT.length){
          const a = TREE_FLAT.indexOf(S.primary), b = TREE_FLAT.indexOf(id);
          if (a >= 0 && b >= 0){ const lo = Math.min(a, b), hi = Math.max(a, b); setSelection(TREE_FLAT.slice(lo, hi + 1), id); }
          else selectOnly(id);
        } else selectOnly(id);
        return;
      }
    });
    tree.addEventListener('contextmenu', e => {
      const node = e.target.closest('[data-node]'); if (!node) return;
      e.preventDefault();
      openObjMenu(node.dataset.node, e.clientX, e.clientY);
    });
    tree.addEventListener('input', e => {
      if (e.target.id !== 'tree-q') return;
      S.treeQ = e.target.value;
      renderTree();
      const q = $('#tree-q');
      if (q){ q.focus(); try { q.setSelectionRange(q.value.length, q.value.length); } catch (err){} }
    });
  }

  /* props */
  const props = $('#props-panel');
  let cvDrag = null;
  if (props){
    props.addEventListener('click', e => {
      const t = e.target;
      const pv = t.closest('[data-pview]'); if (pv){ S.pview = pv.dataset.pview; renderProps(); return; }
      const pc = t.closest('[data-pcat]'); if (pc){ S.pcat = S.pcat === pc.dataset.pcat ? null : pc.dataset.pcat; renderProps(); return; }
      const ph = t.closest('[data-phelp]'); if (ph){ const c = ph.dataset.phelp; S.phelp[c] = !S.phelp[c]; renderProps(); return; }
      const pt = t.closest('[data-ptoggle]'); if (pt){ const c = pt.dataset.ptoggle; S.pcoll[c] = !S.pcoll[c]; renderProps(); return; }
      const pa = t.closest('[data-pact]'); if (pa){ if (pa.dataset.pact === 'report') toggleReportSheet(true); return; }
      const lk = t.closest('[data-lock]');
      if (lk){
        const f = FIELD_BY_KEY[lk.dataset.lock]; const ids = selTargets();
        if (!f || !ids.length) return;
        if (lk.dataset.lockact === 'clear') clearOverrideField(ids, f);
        else {
          pushUndo('固定当前值 · ' + f.label);
          ids.forEach(id => setOverride(id, f.key, resolveVal(id, f.key)));
          rerenderPropsKeepFocus(); renderAllLight();
          toast('已固定为本地覆盖 · ' + f.label, 'info');
        }
        return;
      }
      const cr = t.closest('[data-curvereset]');
      if (cr){ const f = FIELD_BY_KEY[cr.dataset.curvereset]; if (f) applyFieldChange(selTargets(), f, clone(f.def), '重置 · ' + f.label); return; }
      const tg = t.closest('[data-toggle]');
      if (tg && tg.dataset.field){
        const f = FIELD_BY_KEY[tg.dataset.field]; if (!f) return;
        const vals = fieldValues(selTargets(), f); const cur = vals[0];
        applyFieldChange(selTargets(), f, !cur, (cur ? '关闭 · ' : '开启 · ') + f.label);
        return;
      }
    });
    const commitField = e => {
      const el = e.target.closest('[data-field]');
      if (!el || el.dataset.toggle) return;
      const key = el.dataset.field, f = FIELD_BY_KEY[key];
      const ids = selTargets();
      if (!f || !ids.length) return;
      let val;
      if (f.type === 'xyz' || f.type === 'range'){
        const base = (resolveVal(S.primary || ids[0], key) || (f.type === 'range' ? [0, 1] : [0, 0, 0])).slice();
        const axis = Number(el.dataset.axis) || 0;
        base[axis] = el.value === '' ? 0 : Number(el.value);
        if (base.some(v => !isFinite(v))) return;
        val = base;
      } else if (f.type === 'num' || f.type === 'slider'){
        if (el.value === '') return;
        val = Number(el.value);
        if (!isFinite(val)) return;
        if (f.int) val = Math.round(val);
      } else {
        val = el.value;
      }
      applyFieldChange(ids, f, val, '修改 · ' + f.label);
    };
    props.addEventListener('change', commitField);
    props.addEventListener('input', e => {
      const el = e.target.closest('[data-field]');
      if (!el) return;
      if (el.type === 'range'){
        const out = el.closest('.range-wrap') && el.closest('.range-wrap').querySelector('.rng-val');
        const f = FIELD_BY_KEY[el.dataset.field];
        if (out && f) out.textContent = f.unit === '%' ? Math.round(Number(el.value)) + '%' : fx(Number(el.value), 2);
      }
    });
    /* curve dragging */
    props.addEventListener('pointerdown', e => {
      const svg = e.target.closest('.curve-svg'); if (!svg) return;
      const f = FIELD_BY_KEY.curve; const ids = selTargets();
      if (!f || ids.length !== 1) return;
      const r = svg.getBoundingClientRect();
      const gw = 240, gh = 88, pad = 7;
      const pts = clone(resolveVal(ids[0], 'curve') || f.def);
      const X = v => pad + v * (gw - pad * 2), Y = v => gh - pad - v * (gh - pad * 2);
      const sx = (e.clientX - r.left) * gw / r.width, sy = (e.clientY - r.top) * gh / r.height;
      let idx = -1, best = 1e9;
      pts.forEach((p, i) => { const d = Math.hypot(X(p[0]) - sx, Y(p[1]) - sy); if (d < best){ best = d; idx = i; } });
      if (idx < 0 || best > 26) return;
      pushUndo('调整灰度曲线');
      cvDrag = { id: ids[0], idx, pts, r, gw, gh, pad, f };
      try { props.setPointerCapture(e.pointerId); } catch (err){}
      e.preventDefault();
    });
    props.addEventListener('pointermove', e => {
      if (!cvDrag) return;
      const st = cvDrag;
      const x = (e.clientX - st.r.left) * st.gw / st.r.width;
      const y = (e.clientY - st.r.top) * st.gh / st.r.height;
      const t = clamp((x - st.pad) / (st.gw - st.pad * 2), 0, 1);
      const v = clamp((st.gh - st.pad - y) / (st.gh - st.pad * 2), 0, 1);
      const lo = st.idx === 0 ? 0 : st.pts[st.idx - 1][0] + 0.01;
      const hi = st.idx === st.pts.length - 1 ? 1 : st.pts[st.idx + 1][0] - 0.01;
      const nx = clamp(t, Math.min(lo, hi), Math.max(lo, hi));
      st.pts[st.idx] = [Math.round(nx * 100) / 100, Math.round(v * 100) / 100];
      setOverride(st.id, 'curve', clone(st.pts));
      S.project.saved = false;
      renderProps();
      renderAllLight();
    });
    const endCurveDrag = () => {
      if (!cvDrag) return;
      const st = cvDrag; cvDrag = null;
      afterEffect(st.f);
      renderAll();
    };
    props.addEventListener('pointerup', endCurveDrag);
    props.addEventListener('pointercancel', endCurveDrag);
  }

  /* viewport overlays */
  const wrap = $('#viewport-wrap');
  if (wrap){
    wrap.addEventListener('click', e => {
      if (e.target.closest('#focus-exit')){ toggleFocus(false); return; }
      if (e.target.closest('#vp-cancel-task')){ if (S.vptask && S.vptask.cancel) S.vptask.cancel(); return; }
      const gz = e.target.closest('[data-gizmo]');
      if (gz){ S.gizmo = gz.dataset.gizmo; syncToolbar(); draw(); return; }
      const va = e.target.closest('[data-vpact]');
      if (va){ handleVpAct(va.dataset.vpact, va); return; }
    });
  }

  /* resizers */
  const root = document.documentElement;
  [['#rz-l', '--left-w', -1], ['#rz-r', '--right-w', 1]].forEach(([sel, prop, dir]) => {
    const el = $(sel); if (!el) return;
    let drag = null;
    el.addEventListener('pointerdown', e => {
      const cur = parseFloat(getComputedStyle(root).getPropertyValue(prop)) || 280;
      drag = { x0: e.clientX, w0: cur };
      el.classList.add('drag');
      try { el.setPointerCapture(e.pointerId); } catch (err){}
      e.preventDefault();
    });
    el.addEventListener('pointermove', e => {
      if (!drag) return;
      const w = clamp(drag.w0 + (e.clientX - drag.x0) * dir, 190, 470);
      root.style.setProperty(prop, w + 'px');
      resizeVp(); draw();
    });
    const end = () => {
      if (!drag) return;
      drag = null; el.classList.remove('drag');
      resizeVp(); draw();
    };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    el.addEventListener('dblclick', () => { root.style.removeProperty(prop); resizeVp(); draw(); });
  });
}

function bindGlobalKeys(){
  document.addEventListener('keydown', e => {
    const tag = (e.target && e.target.tagName) || '';
    const typing = /INPUT|TEXTAREA|SELECT/.test(tag) || !!(e.target && e.target.isContentEditable);
    const modalRoot = $('#modal-root');
    const modalOpen = !!(modalRoot && modalRoot.classList.contains('open'));
    const k = e.key;

    if (k === 'Escape'){
      if (modalOpen){ closeModal(); return; }
      if (S.cmd){ cmdCancel(); return; }
      if (S.focusMode){ toggleFocus(false); return; }
      closePoppers();
      if (typing){ if (e.target && e.target.blur) e.target.blur(); return; }
      if (S.treeQ){ S.treeQ = ''; renderTree(); }
      return;
    }
    if (typing || modalOpen) return;

    if ((e.ctrlKey || e.metaKey) && !e.altKey){
      const lk = k.toLowerCase();
      if (lk === 'z'){ e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }
      if (lk === 'y'){ e.preventDefault(); redo(); return; }
      if (lk === 's'){ e.preventDefault(); if (e.shiftKey) saveAsDlg(); else doSave(); return; }
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    if (S.cmd && k === 'Enter'){ e.preventDefault(); cmdNext(); return; }

    if (k === '1'){ setView('prepare'); return; }
    if (k === '2'){ setView('L1'); return; }
    if (k === '3'){ setView('L2'); return; }
    if (k === 'b' || k === 'B'){ toggleEnvelope(); return; }
    if (k === 'i' || k === 'I'){ toggleIsolate(); return; }
    if (k === 'f' || k === 'F'){ e.preventDefault(); focusSelected(); return; }
    if (k === 'w' || k === 'W'){ S.gizmo = 'move'; syncToolbar(); draw(); return; }
    if (k === 'e' || k === 'E'){ S.gizmo = 'rotate'; syncToolbar(); draw(); return; }
    if (k === 'r' || k === 'R'){ S.gizmo = 'scale'; syncToolbar(); draw(); return; }
    if (k === 'q' || k === 'Q'){ S.gizmo = 'off'; syncToolbar(); draw(); return; }
    if (k === 'g'){ groupNew(); return; }
    if (k === 'G'){ ungroupSel(false); return; }
    if (k === 'Delete' || k === 'Backspace'){ if (S.sel.length){ e.preventDefault(); deleteSel(); } return; }
    if (k === '?'){ openKeyHelp(); return; }
    if (k === '\\'){ toggleFocus(!S.focusMode); return; }
    if (k === 'Home'){ handleVpAct('home'); return; }
  });
}

/* ============================================================
   INIT
   ============================================================ */
function initApp(){
  buildToolbar();
  renderVpActions();
  initTooltip();
  bindViewportEvents();
  bindDockEvents();
  bindModelEvents();
  bindEditorEvents();
  bindGlobalKeys();
  window.addEventListener('resize', () => {
    resizeVp();
    draw();
  });
  resizeVp();
  if (location.hash === '#model') S.ws = 'model';
  setWs(S.ws || 'editor');
  requestAnimationFrame(() => { resizeVp(); draw(); });
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initApp);
else initApp();
