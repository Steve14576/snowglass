/* ============================================================
   14. SLICING · DRAFTS
   ============================================================ */
function stageLabel(stage){ return stage === 'l1' ? '一级切片' : '二级切片'; }
function stageName(stage){ return stage === 'l1' ? '一级' : '二级'; }
function pruneEmptyGroups(){
  let changed = false;
  const dead = [];
  for (let pass = 0; pass < 12; pass++){
    const valid = new Set(S.groups.map(g => g.id));
    let passChanged = false;
    S.groups.forEach(g => {
      const before = g.members.length;
      g.members = g.members.filter(m => m.startsWith('grp.') ? valid.has(m) : (!isDeleted(m) && objExists(m)));
      if (g.members.length !== before) passChanged = true;
      if (OBJ_INFO[g.id]) OBJ_INFO[g.id].meta = g.members.length + ' 成员';
    });
    const gone = S.groups.filter(g => g.members.length === 0).map(g => g.id);
    if (gone.length){
      gone.forEach(id => { delete S.ov[id]; delete S.exp[id]; dead.push(id); });
      S.groups = S.groups.filter(g => !gone.includes(g.id));
      S.groups.forEach(g => { g.members = g.members.filter(m => !gone.includes(m)); });
      passChanged = true;
    }
    if (!passChanged) break;
    changed = true;
  }
  if (dead.length){
    S.sel = S.sel.filter(id => !dead.includes(id));
    if (S.primary && dead.includes(S.primary)) S.primary = S.sel[0] || null;
  }
  if (S.primary && !S.sel.includes(S.primary)) S.primary = S.sel[0] || null;
  return changed;
}
function doSlice(stage, asNew, newName, skipConfirm){
  if (S.vptask){ toast('已有切片任务正在进行 · 可在视口右上角取消', 'warn'); return; }
  const st0 = S[stage];
  const label = stageLabel(stage);
  const targetName = (asNew && newName) ? newName : st0.cur;
  const undoLabel = label + ' · ' + st0.cur + ((asNew && newName) ? ' → ' + newName : '');
  const run = () => {
    if (S.vptask){ toast('已有切片任务正在进行 · 可在视口右上角取消', 'warn'); return; }
    pushUndo(undoLabel);
    const steps = stage === 'l1'
      ? ['读取权重张量索引 · ' + (S.l1.range === '所选对象' ? '所选对象' : '作品范围'), '映射权重到 cell 网格 · 生成一级统计', '聚合到雪花分布 · 写入一级工作稿', '刷新一级预览…']
      : ['读取一级统计 · 二级输入窗口', '应用灰度映射 · 非单调曲线', '离散化 subcell · 填充雪花点阵', '写入二级工作稿 · 刷新预览…'];
    const total = stage === 'l1' ? 2200 : 2600;
    runVpTask({ title: label + ' · ' + targetName, steps, total, cancelMsg: '已取消' + label + ' · 未写入任何结果' }).then(ok => {
      if (!ok){
        const last = S.undo[S.undo.length - 1];
        if (last && last.label === undoLabel){ S.undo.pop(); syncToolbar(); }
        return;
      }
      const st = S[stage];
      if (asNew && newName){
        if (!st.names.includes(newName)) st.names.unshift(newName);
        st.cur = newName;
      }
      if (stage === 'l1'){ S.l1.stale = false; S.l2.stale = true; }
      else { S.l2.stale = false; S.grayMapDirty = false; S.view = 'L2'; }
      S.project.saved = false;
      renderAll();
      toast(label + '完成 · ' + esc(st.cur) + ((asNew && newName) ? ' · 已保存为命名备选' : ''), 'ok');
    });
  };
  if (!asNew && !skipConfirm){
    confirmDlg({
      code: 'SLICE · ' + stage.toUpperCase() + ' · 覆盖工作稿',
      title: '覆盖' + label + '工作稿',
      body: '将用当前参数重新计算' + label + '，并覆盖工作稿 <b style="color:var(--tx);font-family:var(--f-mono);font-weight:600">' + esc(st0.cur) + '</b>。其他已保存的命名备选不受影响；如需保留旧结果，请取消后使用「另切片为命名备选…」。',
      warn: '覆盖后可通过 Ctrl+Z 撤销回覆盖前的状态',
      ok: '覆盖并' + label,
      danger: false
    }).then(ok => { if (ok) run(); });
  } else run();
}
function resliceCurrent(){
  const stage = S.view === 'L2' ? 'l2' : (S.view === 'L1' ? 'l1' : (S.l1.stale ? 'l1' : (S.l2.stale ? 'l2' : 'l1')));
  doSlice(stage, false, null, true);
}
function openAltNameDlg(stage){
  if (S.vptask){ toast('已有切片任务正在进行 · 可在视口右上角取消', 'warn'); return; }
  const st = S[stage];
  const nm = stageName(stage);
  const base = st.cur.length > 11 ? st.cur.slice(0, 11) : st.cur;
  const def = (base + ' 备选').slice(0, 16);
  openModal({
    code: 'SLICE · SAVE AS',
    title: '另切片为命名' + nm + '备选',
    size: 'sm',
    body: '<div class="m-sec"><span class="micro">备选名称</span>'
      + '<input class="inp" id="alt-name" type="text" maxlength="16" value="' + esc(def) + '" autocomplete="off" style="width:100%;text-align:left">'
      + '<div class="m-err" id="alt-err"></div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('slice', 'sm') + '开始' + nm + '切片</button>',
    onMount(root){
      const inp = root.querySelector('#alt-name');
      const err = root.querySelector('#alt-err');
      const submit = () => {
        const v = inp.value.trim();
        if (!v){ err.textContent = '名称不能为空'; inp.focus(); return; }
        if (v.length > 16){ err.textContent = '名称不超过 16 个字符'; inp.focus(); return; }
        if (st.names.includes(v)){ err.textContent = '已存在同名' + nm + '方案 · 请换一个名称'; inp.focus(); return; }
        closeModal();
        doSlice(stage, true, v, true);
      };
      root.querySelector('[data-act=no]').onclick = () => closeModal();
      root.querySelector('[data-act=ok]').onclick = submit;
      inp.addEventListener('input', () => { err.textContent = ''; });
      inp.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter'){ e.preventDefault(); submit(); }
        else if (e.key === 'Escape'){ e.preventDefault(); closeModal(); }
      });
    }
  });
}
function openSliceMenu(anchor, stage){
  const st = S[stage];
  const nm = stageName(stage);
  const items = [];
  if (stage === 'l1'){
    items.push({ head: '一级范围' });
    items.push({ label: '作品范围 · 全部对象', radio: true, on: S.l1.range !== '所选对象', fn: () => setL1Range('作品范围') });
    items.push({ label: '所选对象 · 仅当前选择', radio: true, on: S.l1.range === '所选对象', fn: () => setL1Range('所选对象') });
    items.push({ sep: true });
  }
  items.push({ head: stageLabel(stage) });
  items.push({ label: '覆盖当前工作稿 · ' + st.cur, icon: 'slice', fn: () => doSlice(stage, false, null, true) });
  items.push({ label: '另切片为命名备选…', icon: 'plus', fn: () => openAltNameDlg(stage) });
  items.push({ sep: true });
  items.push({ head: '已保存的' + nm + '工作稿' });
  st.names.forEach((n, i) => {
    items.push({ label: (i === 0 ? '工作稿 · ' : '备选 · ') + n, radio: true, on: n === st.cur, fn: () => setDraft(stage, n) });
  });
  popAt(anchor, items, { alignRight: true });
}
function setDraft(stage, name){
  const st = S[stage];
  if (!st || !st.names.includes(name) || st.cur === name) return;
  st.cur = name;
  S.project.saved = false;
  renderAll();
  toast('已切换' + stageName(stage) + '工作稿 · ' + esc(name), 'info');
}
function setL1Range(r){
  if (S.l1.range === r) return;
  if (r === '所选对象' && !selTargets().length){ toast('所选对象范围需要先在文件树或视口中选择对象', 'warn'); return; }
  pushUndo('一级范围 · ' + r);
  S.l1.range = r;
  S.l1.stale = true;
  S.l2.stale = true;
  S.project.saved = false;
  renderAll();
  toast('一级切片范围已设为 · ' + esc(r) + ' · 需要重新执行一级切片', 'info');
}
function saveGrayMap(){
  if (!S.grayMapDirty){ toast('当前灰度映射已与二级工作稿同步 · 无需保存', 'info'); return; }
  pushUndo('保存灰度映射到二级工作稿');
  S.grayMapDirty = false;
  S.l2.stale = true;
  S.project.saved = false;
  renderAll();
  toast('已将当前灰度映射保存到二级工作稿 · 二级结果需要重新切片', 'ok');
}

/* ============================================================
   15. PROJECT / SOURCE / GROUP / TEXT DIALOGS
   ============================================================ */
function doSave(){
  if (S.project.saved){ toast('当前工程已保存 · 没有需要写入的更改', 'info'); return; }
  S.project.saved = true;
  renderTopbar();
  const sheet = $('#report-sheet');
  if (sheet && sheet.classList.contains('open')) renderReport();
  toast('已保存工程 · ' + esc(S.project.name), 'ok');
}
function saveAsDlg(){
  const cur = S.project.name;
  openModal({
    code: 'PROJECT · SAVE AS',
    title: '另存为新工程',
    size: 'sm',
    body: '<div class="m-sec"><span class="micro">工程名称</span>'
      + '<input class="inp" id="saveas-name" type="text" maxlength="48" value="' + esc((cur + '_v2').slice(0, 48)) + '" autocomplete="off" style="width:100%;text-align:left">'
      + '<div class="m-err" id="saveas-err"></div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('save', 'sm') + '另存为</button>',
    onMount(root){
      const inp = root.querySelector('#saveas-name');
      const err = root.querySelector('#saveas-err');
      const submit = () => {
        const v = inp.value.trim();
        if (!v){ err.textContent = '名称不能为空'; inp.focus(); return; }
        if (!/^[A-Za-z0-9_\-.]+$/.test(v)){ err.textContent = '名称只能包含字母、数字、下划线、连字符与点'; inp.focus(); return; }
        if (v === cur){ err.textContent = '新名称与当前工程相同 · 请换一个名称'; inp.focus(); return; }
        pushUndo('另存为 · ' + v);
        S.project.name = v;
        S.project.saved = true;
        closeModal();
        renderAll();
        toast('已另存为工程 · ' + esc(v), 'ok');
      };
      root.querySelector('[data-act=no]').onclick = () => closeModal();
      root.querySelector('[data-act=ok]').onclick = submit;
      inp.addEventListener('input', () => { err.textContent = ''; });
      inp.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter'){ e.preventDefault(); submit(); }
        else if (e.key === 'Escape'){ e.preventDefault(); closeModal(); }
      });
    }
  });
}
function relocateDlg(){
  const cur = S.project.source || '';
  const missing = !!S.project.sourceMissing || !cur || cur === '—';
  openModal({
    code: 'SOURCE · RELOCATE',
    title: '重新定位原始权重来源',
    size: 'sm',
    body: '<div class="m-sec"><span class="micro">当前来源</span>'
      + '<div class="pathline" style="display:flex;align-items:center;gap:6px">' + ic('folder', 'xs') + '<span style="flex:1;min-width:0">' + esc(cur || '—') + '</span></div>'
      + (missing ? '<div class="m-err">当前来源缺失 · 一级统计溯源不可用，重新定位后恢复</div>' : '') + '</div>'
      + '<div class="m-sec"><span class="micro">新的来源路径</span>'
      + '<input class="inp" id="reloc-path" type="text" value="' + (missing ? '' : esc(cur)) + '" placeholder="例如 E:\\models\\qwen3.5-4b-q3_k_xl" autocomplete="off" style="width:100%;text-align:left">'
      + '<div class="m-err" id="reloc-err"></div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('check', 'sm') + '保存来源</button>',
    onMount(root){
      const inp = root.querySelector('#reloc-path');
      const err = root.querySelector('#reloc-err');
      const submit = () => {
        const v = inp.value.trim();
        if (!v){ err.textContent = '请填写有效的来源路径'; inp.focus(); return; }
        pushUndo('重新定位来源');
        S.project.source = v;
        S.project.sourceMissing = false;
        S.project.saved = false;
        closeModal();
        renderAll();
        toast('已更新原始权重来源 · ' + esc(v), 'ok');
      };
      root.querySelector('[data-act=no]').onclick = () => closeModal();
      root.querySelector('[data-act=ok]').onclick = submit;
      inp.addEventListener('input', () => { err.textContent = ''; });
      inp.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter'){ e.preventDefault(); submit(); }
        else if (e.key === 'Escape'){ e.preventDefault(); closeModal(); }
      });
    }
  });
}
function renameGroupDlg(gid){
  const g = groupById(gid);
  if (!g) return;
  openModal({
    code: 'GROUP · RENAME',
    title: '重命名操作组',
    size: 'sm',
    body: '<div class="m-sec"><span class="micro">组名称</span>'
      + '<input class="inp" id="grp-name" type="text" maxlength="24" value="' + esc(g.name) + '" autocomplete="off" style="width:100%;text-align:left">'
      + '<div class="m-err" id="grp-err"></div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('check', 'sm') + '重命名</button>',
    onMount(root){
      const inp = root.querySelector('#grp-name');
      const err = root.querySelector('#grp-err');
      const submit = () => {
        const live = groupById(gid);
        if (!live){ closeModal(); return; }
        const v = inp.value.trim();
        if (!v){ err.textContent = '名称不能为空'; inp.focus(); return; }
        if (v === live.name){ closeModal(); return; }
        pushUndo('重命名操作组');
        live.name = v;
        if (OBJ_INFO[gid]) OBJ_INFO[gid].name = v;
        S.project.saved = false;
        closeModal();
        renderAll();
        toast('已重命名为「' + esc(v) + '」', 'ok');
      };
      root.querySelector('[data-act=no]').onclick = () => closeModal();
      root.querySelector('[data-act=ok]').onclick = submit;
      inp.addEventListener('input', () => { err.textContent = ''; });
      inp.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter'){ e.preventDefault(); submit(); }
        else if (e.key === 'Escape'){ e.preventDefault(); closeModal(); }
      });
    }
  });
}
function editTextDlg(id){
  const cur = S.texts[id];
  if (!cur) return;
  const fb = k => FIELD_BY_KEY[k].def;
  let curFont = resolveVal(id, 'font'); if (!FIELD_BY_KEY.font.opts.includes(curFont)) curFont = fb('font');
  let curAlign = resolveVal(id, 'align'); if (!FIELD_BY_KEY.align.opts.includes(curAlign)) curAlign = fb('align');
  let curSize = Number(resolveVal(id, 'fontSize')); if (!isFinite(curSize)) curSize = fb('fontSize');
  let curThk = Number(resolveVal(id, 'textThk')); if (!isFinite(curThk)) curThk = fb('textThk');
  let curGray = Number(resolveVal(id, 'textGray')); if (!isFinite(curGray)) curGray = fb('textGray');
  const selOpts = (opts, curV) => opts.map(o => '<option' + (String(curV) === o ? ' selected' : '') + '>' + esc(o) + '</option>').join('');
  openModal({
    code: 'TEXT · EDIT',
    title: '编辑文本 · ' + esc(displayName(id)),
    size: 'lg',
    body: '<div class="m-sec"><span class="micro">内容 · 预览</span>'
      + '<div id="et-prev" style="min-height:74px;display:flex;align-items:center;justify-content:center;padding:12px 14px;border-radius:9px;background:rgba(0,0,0,.34);border:1px solid var(--line);margin-bottom:8px;overflow:hidden"><span id="et-prev-t" style="display:inline-block;max-width:100%;word-break:break-word"></span></div>'
      + '<input class="inp" id="et-content" type="text" maxlength="60" value="' + esc(cur.text || '') + '" autocomplete="off" style="width:100%;text-align:left">'
      + '<div class="m-err" id="et-err"></div></div>'
      + '<div class="m-sec"><span class="micro">字体与排版</span><div class="kv-grid">'
      + '<label style="display:flex;flex-direction:column;gap:4px"><span class="micro" style="letter-spacing:.08em">字体</span><select class="inp" id="et-font">' + selOpts(FIELD_BY_KEY.font.opts, curFont) + '</select></label>'
      + '<label style="display:flex;flex-direction:column;gap:4px"><span class="micro" style="letter-spacing:.08em">对齐</span><select class="inp" id="et-align">' + selOpts(FIELD_BY_KEY.align.opts, curAlign) + '</select></label>'
      + '<label style="display:flex;flex-direction:column;gap:4px"><span class="micro" style="letter-spacing:.08em">字号 (mm)</span><input class="inp" id="et-size" type="number" min="0.5" max="20" step="0.1" value="' + fx(curSize, 2) + '"></label>'
      + '<label style="display:flex;flex-direction:column;gap:4px"><span class="micro" style="letter-spacing:.08em">厚度 (mm)</span><input class="inp" id="et-thk" type="number" min="0.1" max="8" step="0.1" value="' + fx(curThk, 2) + '"></label>'
      + '<label style="display:flex;flex-direction:column;gap:4px"><span class="micro" style="letter-spacing:.08em">灰度</span><input class="inp" id="et-gray" type="number" min="0" max="1" step="0.01" value="' + fx(curGray, 2) + '"></label>'
      + '</div></div>',
    foot: '<button class="btn" data-act="no">取消</button><button class="btn ice" data-act="ok">' + ic('check', 'sm') + '应用修改</button>',
    onMount(root){
      const q = s => root.querySelector(s);
      const inpC = q('#et-content'), selF = q('#et-font'), selA = q('#et-align'), inpS = q('#et-size'), inpT = q('#et-thk'), inpG = q('#et-gray'), err = q('#et-err'), prev = q('#et-prev'), prevT = q('#et-prev-t');
      const refresh = () => {
        const font = selF.value, align = selA.value;
        const sz = Number(inpS.value), tk = Number(inpT.value), gr = Number(inpG.value);
        const fam = font === '宋体' ? 'serif' : font === '思源黑体' ? '"Noto Sans SC","Microsoft YaHei",sans-serif' : 'Consolas,"Courier New",monospace';
        prevT.style.fontFamily = fam;
        prev.style.justifyContent = align === '左' ? 'flex-start' : align === '右' ? 'flex-end' : 'center';
        prev.style.textAlign = align === '左' ? 'left' : align === '右' ? 'right' : 'center';
        prevT.style.fontSize = clamp((isFinite(sz) ? sz : 3.2) * 6.2, 12, 48).toFixed(1) + 'px';
        prevT.style.fontWeight = String(Math.round(400 + (isFinite(tk) ? tk : 0.8) * 70));
        prevT.style.letterSpacing = '.04em';
        prevT.style.lineHeight = '1.3';
        prevT.style.color = 'rgba(233,250,255,' + clamp(0.35 + (isFinite(gr) ? gr : 0.92) * 0.65, 0.2, 1).toFixed(2) + ')';
        prevT.style.textShadow = (isFinite(gr) ? gr : 0.92) > 0.6 ? '0 0 14px rgba(156,230,255,.45)' : 'none';
        prevT.textContent = inpC.value.trim() || '（空文本）';
      };
      const submit = () => {
        const content = inpC.value.trim();
        if (!content){ err.textContent = '文本内容不能为空'; inpC.focus(); return; }
        const sz = Number(inpS.value), tk = Number(inpT.value), gr = Number(inpG.value);
        if (!isFinite(sz) || sz < 0.5 || sz > 20){ err.textContent = '字号需在 0.5 – 20 mm 之间'; inpS.focus(); return; }
        if (!isFinite(tk) || tk < 0.1 || tk > 8){ err.textContent = '厚度需在 0.1 – 8 mm 之间'; inpT.focus(); return; }
        if (!isFinite(gr) || gr < 0 || gr > 1){ err.textContent = '灰度需在 0 – 1 之间'; inpG.focus(); return; }
        const live = S.texts[id];
        if (!live){ closeModal(); return; }
        pushUndo('编辑文本 · ' + displayName(id));
        live.text = content;
        setOverride(id, 'font', selF.value);
        setOverride(id, 'align', selA.value);
        setOverride(id, 'fontSize', Math.round(sz * 100) / 100);
        setOverride(id, 'textThk', Math.round(tk * 100) / 100);
        setOverride(id, 'textGray', Math.round(gr * 100) / 100);
        S.l2.stale = true;
        S.project.saved = false;
        closeModal();
        renderAll();
        toast('文本已更新 · 需要重新执行二级切片', 'ok');
      };
      q('[data-act=no]').onclick = () => closeModal();
      q('[data-act=ok]').onclick = submit;
      [inpC, selF, selA, inpS, inpT, inpG].forEach(el => {
        el.addEventListener('input', () => { err.textContent = ''; refresh(); });
        el.addEventListener('change', () => { err.textContent = ''; refresh(); });
      });
      root.addEventListener('keydown', e => {
        e.stopPropagation();
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Escape'){ e.preventDefault(); closeModal(); }
        else if (e.key === 'Enter' && e.target.tagName !== 'SELECT'){ e.preventDefault(); submit(); }
      });
      refresh();
    }
  });
}

/* ============================================================
   16. SELECTION OPERATIONS
   ============================================================ */
function toggleHidden(ids){
  const src = (ids && ids.length) ? ids : S.sel;
  const targets = expandSelObjs(src);
  if (!targets.length){ toast('先在文件树或视口中选择对象', 'info'); return; }
  const anyVisible = targets.some(id => !S.hidden[id]);
  pushUndo(anyVisible ? '隐藏所选' : '显示所选');
  targets.forEach(id => { if (anyVisible) S.hidden[id] = true; else delete S.hidden[id]; });
  S.project.saved = false;
  renderAll();
  toast((anyVisible ? '已隐藏 ' : '已显示 ') + targets.length + ' 个对象', 'info');
}
function groupNew(){
  if (!S.sel.length){ toast('先选择要打组的对象', 'warn'); return; }
  const ids = S.sel.filter(id => !isDeleted(id) && !groupById(id));
  if (!ids.length){ toast('所选对象已是操作组 · 不能重复打组', 'warn'); return; }
  pushUndo('打组');
  S.groups.forEach(g => { g.members = g.members.filter(m => !ids.includes(m)); });
  pruneEmptyGroups();
  let seq = S.extraSeq;
  while (groupById('grp.' + seq) || OBJ_INFO['grp.' + seq]) seq++;
  const gid = 'grp.' + seq;
  const name = '操作组 ' + seq;
  S.extraSeq = seq + 1;
  S.groups.push({ id: gid, name, members: ids.slice() });
  OBJ_INFO[gid] = { name, kind: 'group', typeLabel: '操作组', meta: ids.length + ' 成员' };
  S.exp.groups = true;
  S.exp[gid] = true;
  S.sel = [gid];
  S.primary = gid;
  S.project.saved = false;
  renderAll();
  toast('已打组「' + esc(name) + '」· ' + ids.length + ' 个成员 · 组参数会向成员继承', 'ok');
}
function ungroupSel(keep){
  const gids = [];
  S.sel.forEach(id => {
    if (groupById(id)) gids.push(id);
    else { const p = groupParentOf(id); if (p) gids.push(p.id); }
  });
  const uniq = Array.from(new Set(gids)).filter(id => !!groupById(id));
  if (!uniq.length){ toast('所选对象不在任何操作组中', 'info'); return; }
  pushUndo(keep ? '解组（保留当前参数）' : '解组');
  const freed = [];
  uniq.forEach(gid => {
    const g = groupById(gid);
    if (!g) return;
    const gov = keep ? clone(S.ov[gid] || null) : null;
    if (gov){
      membersDeep(gid).forEach(m => {
        Object.keys(gov).forEach(k => {
          const own = S.ov[m];
          if (!(own && Object.prototype.hasOwnProperty.call(own, k))) setOverride(m, k, gov[k]);
        });
      });
    }
    g.members.forEach(m => { if (!isDeleted(m) && (groupById(m) || objExists(m))) freed.push(m); });
    S.groups.forEach(o => { if (o.id !== gid) o.members = o.members.filter(m => m !== gid); });
    delete S.ov[gid];
    delete S.exp[gid];
  });
  S.groups = S.groups.filter(g => !uniq.includes(g.id));
  pruneEmptyGroups();
  const out = Array.from(new Set(freed)).filter(id => !isDeleted(id) && (groupById(id) || objExists(id)));
  S.sel = out;
  S.primary = S.sel[0] || null;
  S.project.saved = false;
  renderAll();
  toast('已解组 ' + uniq.length + ' 个操作组' + (keep ? ' · 组参数已保留为成员本地覆盖' : ' · 成员恢复上级继承'), 'info');
}
function deleteSel(){
  const cur = selTargets().slice();
  if (!cur.length){ toast('先在文件树或视口中选择要删除的对象', 'info'); return; }
  const grpCount = cur.filter(id => !!groupById(id)).length;
  const rows = cur.slice(0, 7).map(id => {
    let icon = 'weight', note = '权重块';
    if (groupById(id)){ icon = 'group'; note = '操作组 · 仅移除组，成员保留'; }
    else if (S.texts[id]){ icon = 'text'; note = '文本'; }
    else if (S.blanks[id]){ icon = 'sphere'; note = '毛坯参照'; }
    return '<div class="frow">' + ic(icon, 'sm') + '<span class="fname">' + esc(displayName(id)) + '</span><span class="fsize">' + esc(note) + '</span></div>';
  }).join('');
  const extra = cur.length > 7 ? '<div class="m-note" style="margin-top:6px">… 以及另外 ' + (cur.length - 7) + ' 个对象</div>' : '';
  confirmDlg({
    code: 'DELETE · 删除对象',
    title: '删除所选 ' + cur.length + ' 个对象？',
    body: '<div class="check-list">' + rows + '</div>' + extra,
    warn: '删除后可通过 Ctrl+Z 撤销',
    ok: '删除 ' + cur.length + ' 个对象',
    danger: true
  }).then(ok => {
    if (!ok) return;
    const list = selTargets().slice();
    if (!list.length) return;
    pushUndo('删除所选');
    list.forEach(id => {
      if (groupById(id)){ S.groups = S.groups.filter(x => x.id !== id); delete S.ov[id]; delete S.exp[id]; return; }
      if (S.texts[id]) S.deletedTexts[id] = true; else S.deleted[id] = true;
    });
    pruneEmptyGroups();
    S.sel = [];
    S.primary = null;
    S.project.saved = false;
    renderAll();
    toast('已删除 ' + list.length + ' 个对象 · Ctrl+Z 可撤销', 'info');
  });
}
function openObjMenu(id, x, y){
  if (!objExists(id) && !groupById(id)) return;
  if (!S.sel.includes(id)) selectOnly(id);
  const isGrp = !!groupById(id);
  const inGrp = isGrp || !!groupParentOf(id);
  const items = [
    { head: displayName(id) + ' · ' + kindLabel(id) },
    { label: '隐藏 / 显示所选', icon: 'eye', fn: () => toggleHidden(S.sel) },
    { label: '聚焦所选', icon: 'focus', kbd: 'F', fn: () => focusSelected() }
  ];
  if (S.texts[id]) items.push({ sep: true }, { label: '编辑文本…', icon: 'edit', fn: () => editTextDlg(id) });
  if (isGrp) items.push({ sep: true }, { label: '重命名操作组…', icon: 'edit', fn: () => renameGroupDlg(id) });
  items.push(
    { sep: true },
    { label: '打组', icon: 'group', kbd: 'G', disabled: isGrp, fn: groupNew },
    { label: '解组', icon: 'ungroup', kbd: 'Shift+G', disabled: !inGrp, fn: () => ungroupSel(false) },
    { label: '解组但保留当前参数', icon: 'ungroupKeep', disabled: !inGrp, fn: () => ungroupSel(true) },
    { sep: true },
    { label: '删除所选', icon: 'trash', kbd: 'Delete', danger: true, fn: deleteSel }
  );
  popMenu(items, x, y);
}
function treeAction(act){
  if (act === 'group') groupNew();
  else if (act === 'ungroup') ungroupSel(false);
  else if (act === 'ungroupKeep') ungroupSel(true);
  else if (act === 'delete') deleteSel();
}

/* ============================================================
   17. KEY HELP
   ============================================================ */
function openKeyHelp(){
  const row = (k, v) => '<div class="kh-row"><span>' + k + '</span><span class="kbd">' + v + '</span></div>';
  const col = (title, rows) => '<div class="kh-col"><h4>' + title + '</h4>' + rows.join('') + '</div>';
  openModal({
    code: 'KEYS · 键位帮助',
    title: '键位与操作',
    size: 'xl',
    body: '<div class="kh-grid">'
      + col('视口', [
        row('旋转视角', '左键拖拽'),
        row('平移视角', '右键拖拽'),
        row('缩放视角', '滚轮'),
        row('框选 · 完整包含', 'Shift + 左 → 右拖拽'),
        row('框选 · 相交', 'Shift + 右 → 左拖拽'),
        row('聚焦所选 / 双击聚焦', 'F'),
        row('手柄 移动 / 旋转 / 缩放 / 隐藏', 'W · E · R · Q'),
        row('块包络', 'B'),
        row('隔离选区', 'I'),
        row('全景', 'Home'),
        row('对象菜单', '右键对象')
      ])
      + col('编辑器', [
        row('准备视图 / 一级预览 / 二级预览', '1 · 2 · 3'),
        row('打组', 'G'),
        row('解组', 'Shift + G'),
        row('删除所选', 'Delete'),
        row('连选 / 跳选', 'Shift+点击 · Ctrl+点击'),
        row('专注模式', '\\'),
        row('退出当前层 / 清空搜索', 'Esc'),
        row('键位帮助', '?')
      ])
      + col('命令与全局', [
        row('下一步 / 执行', 'Enter'),
        row('取消命令', 'Esc'),
        row('视口取点', '左键单击'),
        row('选择对象', '树 / 视口点击'),
        row('撤销 / 重做', 'Ctrl+Z · Ctrl+Shift+Z'),
        row('保存工程', 'Ctrl+S'),
        row('另存为', 'Ctrl+Shift+S'),
        row('关闭浮层 / 退出专注', 'Esc')
      ])
      + '</div>',
    foot: '<button class="btn ice" data-act="ok">' + ic('check', 'sm') + '知道了</button>',
    onMount(root){
      root.querySelector('[data-act=ok]').onclick = () => closeModal();
    }
  });
}
