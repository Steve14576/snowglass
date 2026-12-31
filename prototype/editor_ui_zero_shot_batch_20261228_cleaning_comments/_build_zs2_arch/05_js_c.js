/* ============================================================
   10. VIEWPORT ENGINE — Canvas 2D software 3D
   ============================================================ */
const CUBE_V = [[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]];
const CUBE_F = [[3,7,6,2],[0,1,5,4],[0,4,7,3],[1,2,6,5],[0,3,2,1],[4,5,6,7]];
const CUBE_N = [[0,1,0],[0,-1,0],[-1,0,0],[1,0,0],[0,0,-1],[0,0,1]];
const LIGHT = (function(){ const v = [-0.35, 0.82, 0.45], l = Math.hypot(v[0], v[1], v[2]); return [v[0]/l, v[1]/l, v[2]/l]; })();
const AXIS_COL = { x:'#7fdcf7', y:'#ffcf8a', z:'#c9b2ff' };
const AXI = { x:0, y:1, z:2 };
const FOVT = Math.tan(17 * DEG);
const WOBJS = ['norm','lm_head','attn.0','mlp.0','attn.1','mlp.1','attn.2','mlp.2','attn.3','mlp.3'];
const PLANE_Y = 0.42;

const VP = {
  yaw: 0.62, pitch: 0.52, dist: 31, target: [0, 1.7, 0],
  w: 0, h: 0, dpr: 1,
  hits: [], handles: [], objRects: {}, box: null, drag: null,
  hoverId: null, suppressCtx: false, anim: null
};

function vnorm(a){ const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0]/l, a[1]/l, a[2]/l]; }
function vcross(a, b){ return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]; }

function cam(){
  const cp = Math.cos(VP.pitch), sp = Math.sin(VP.pitch), sy = Math.sin(VP.yaw), cy = Math.cos(VP.yaw);
  const eye = [VP.target[0] + cp * sy * VP.dist, VP.target[1] + sp * VP.dist, VP.target[2] + cp * cy * VP.dist];
  const fw = [-cp * sy, -sp, -cp * cy];
  const rt = [cy, 0, -sy];
  const up = [-sy * sp, cp, -cy * sp];
  const focal = (VP.h / 2) / FOVT;
  return { eye: eye, fw: fw, rt: rt, up: up, focal: focal, w: VP.w, h: VP.h };
}
function proj(c, p){
  const dx = p[0] - c.eye[0], dy = p[1] - c.eye[1], dz = p[2] - c.eye[2];
  const xc = dx * c.rt[0] + dy * c.rt[1] + dz * c.rt[2];
  const yc = dx * c.up[0] + dy * c.up[1] + dz * c.up[2];
  const zc = dx * c.fw[0] + dy * c.fw[1] + dz * c.fw[2];
  if (zc < 0.35) return null;
  const s = c.focal / zc;
  return { x: c.w / 2 + xc * s, y: c.h / 2 - yc * s, z: zc, s: s };
}
function zoomScaleAt(c, zc){ return clamp(VP.dist / Math.max(1, zc), 0.45, 1.8); }

/* ---------- object transforms ---------- */
function objPivot(id){
  if (PIVOT[id]) return PIVOT[id];
  if (S.texts[id]) return S.texts[id].pos;
  if (S.blanks[id]) return S.blanks[id].center;
  return [0, 0, 0];
}
function objTransform(id){
  const off = resolveVal(id, 'offset') || [0, 0, 0];
  const rot = resolveVal(id, 'rot') || [0, 0, 0];
  const sc = resolveVal(id, 'scale') || [1, 1, 1];
  const piv = objPivot(id);
  const identity = (off[0] === 0 && off[1] === 0 && off[2] === 0 && rot[0] === 0 && rot[1] === 0 && rot[2] === 0 && sc[0] === 1 && sc[1] === 1 && sc[2] === 1);
  return { off: off, rot: rot, sc: sc, piv: piv, identity: identity };
}
function xfPoint(t, p){
  if (t.identity) return p;
  let x = (p[0] - t.piv[0]) * t.sc[0], y = (p[1] - t.piv[1]) * t.sc[1], z = (p[2] - t.piv[2]) * t.sc[2];
  if (t.rot[0] || t.rot[1] || t.rot[2]){
    const rx = t.rot[0] * DEG, ry = t.rot[1] * DEG, rz = t.rot[2] * DEG;
    let y1 = y * Math.cos(rx) - z * Math.sin(rx), z1 = y * Math.sin(rx) + z * Math.cos(rx); y = y1; z = z1;
    let x1 = x * Math.cos(ry) + z * Math.sin(ry); z1 = -x * Math.sin(ry) + z * Math.cos(ry); x = x1; z = z1;
    x1 = x * Math.cos(rz) - y * Math.sin(rz); y1 = x * Math.sin(rz) + y * Math.cos(rz); x = x1; y = y1;
  }
  return [t.piv[0] + x + t.off[0], t.piv[1] + y + t.off[1], t.piv[2] + z + t.off[2]];
}
function xfDir(t, n){
  if (t.identity) return n;
  let x = n[0], y = n[1], z = n[2];
  const rx = t.rot[0] * DEG, ry = t.rot[1] * DEG, rz = t.rot[2] * DEG;
  let y1 = y * Math.cos(rx) - z * Math.sin(rx), z1 = y * Math.sin(rx) + z * Math.cos(rx); y = y1; z = z1;
  let x1 = x * Math.cos(ry) + z * Math.sin(ry); z1 = -x * Math.sin(ry) + z * Math.cos(ry); x = x1; z = z1;
  x1 = x * Math.cos(rz) - y * Math.sin(rz); y1 = x * Math.sin(rz) + y * Math.cos(rz); x = x1; y = y1;
  return [x, y, z];
}

/* ---------- gray mapping ---------- */
function curveEval(pts, t){
  if (!pts || !pts.length) return t;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++){
    if (t <= pts[i][0]){
      const a = pts[i - 1], b = pts[i];
      const u = (t - a[0]) / Math.max(1e-6, b[0] - a[0]);
      return a[1] + (b[1] - a[1]) * u;
    }
  }
  return pts[pts.length - 1][1];
}
function mapGray(g, p){
  const lo = Number(p.window[0]), hi = Number(p.window[1]);
  let t = clamp((g - lo) / Math.max(1e-6, hi - lo), 0, 1);
  t = clamp(curveEval(p.curve, t), 0, 1);
  return clamp(Number(p.blackEnd) + (Number(p.whiteEnd) - Number(p.blackEnd)) * t, 0, 1);
}

/* ---------- text anchors ---------- */
function textAnchor(id){
  const tx = S.texts[id];
  if (!tx) return [0, 0, 0];
  const t = objTransform(id);
  const followOn = tx.follow && resolveVal(id, 'sourceFollow') !== false;
  let base;
  if (followOn && (OBJ_INFO[tx.follow] || CELLS[tx.follow] || BOXES[tx.follow] || S.blanks[tx.follow])){
    const fb = objBounds(tx.follow);
    if (fb){
      const side = resolveVal(id, 'labelSide') || '上';
      const gap = (Number(resolveVal(id, 'labelGap')) || 1.4) / 20;
      const cx = (fb.min[0] + fb.max[0]) / 2, cy = (fb.min[1] + fb.max[1]) / 2, cz = (fb.min[2] + fb.max[2]) / 2;
      if (side === '下') base = [cx, fb.min[1] - gap - 0.5, cz];
      else if (side === '左') base = [fb.min[0] - gap, cy, cz];
      else if (side === '右') base = [fb.max[0] + gap, cy, cz];
      else base = [cx, fb.max[1] + gap + 0.5, cz];
    }
  }
  if (!base) base = tx.pos;
  return xfPoint(t, base);
}

/* ---------- bounds ---------- */
function mergeBounds(a, b){
  if (!b) return a;
  if (!a) return { min: b.min.slice(), max: b.max.slice() };
  return { min: [Math.min(a.min[0], b.min[0]), Math.min(a.min[1], b.min[1]), Math.min(a.min[2], b.min[2])],
           max: [Math.max(a.max[0], b.max[0]), Math.max(a.max[1], b.max[1]), Math.max(a.max[2], b.max[2])] };
}
function objBounds(id){
  if (groupById(id)){
    let b = null; membersDeep(id).forEach(m => { b = mergeBounds(b, objBounds(m)); });
    return b;
  }
  const t = objTransform(id);
  let mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9];
  const acc = p => { for (let i = 0; i < 3; i++){ if (p[i] < mn[i]) mn[i] = p[i]; if (p[i] > mx[i]) mx[i] = p[i]; } };
  const addBox = (cen, size) => { for (let i = 0; i < 8; i++){ const v = CUBE_V[i]; acc(xfPoint(t, [cen[0] + v[0]*size[0]/2, cen[1] + v[1]*size[1]/2, cen[2] + v[2]*size[2]/2])); } };
  if (S.texts[id]){
    const p = textAnchor(id); const s = 0.7;
    return { min: [p[0] - s*2.4, p[1] - s, p[2] - s], max: [p[0] + s*2.4, p[1] + s*0.6, p[2] + s] };
  }
  if (S.blanks[id]){
    const c0 = S.blanks[id].center;
    const sz = (resolveVal(id, 'blankSize') || [184,184,184]).map(v => Math.abs(v) / 20);
    if (S.blanks[id].shape === 'sphere'){ const r = Math.max(0.2, sz[0] / 2); return { min: [c0[0]-r, c0[1]-r, c0[2]-r], max: [c0[0]+r, c0[1]+r, c0[2]+r] }; }
    addBox(c0, sz); return { min: mn, max: mx };
  }
  if (BOXES[id]){ addBox(BOXES[id].center, BOXES[id].size); return { min: mn, max: mx }; }
  if (CELLS[id]){
    CELLS[id].forEach(cell => addBox([cell.x, cell.y, cell.z], [cell.s, cell.s, cell.s]));
    return { min: mn, max: mx };
  }
  return null;
}
function gizmoPivot(id){
  if (groupById(id)){ const b = objBounds(id); return b ? [(b.min[0]+b.max[0])/2, (b.min[1]+b.max[1])/2, (b.min[2]+b.max[2])/2] : null; }
  if (S.texts[id]) return textAnchor(id);
  if (S.blanks[id]) return xfPoint(objTransform(id), S.blanks[id].center);
  if (BOXES[id] && !CELLS[id]) return xfPoint(objTransform(id), BOXES[id].center);
  if (PIVOT[id]) return xfPoint(objTransform(id), PIVOT[id]);
  return null;
}
function isolateActive(){
  const t = selTargets();
  if (!t.length) return false;
  return !!resolveVal(S.primary || t[0], 'isolate');
}

/* ---------- canvas sizing / camera helpers ---------- */
function resizeVp(){
  const wrap = $('#viewport-wrap'), cv = $('#vp');
  if (!wrap || !cv) return false;
  const w = wrap.clientWidth, h = wrap.clientHeight;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  if (!w || !h) return false;
  if (w !== VP.w || h !== VP.h || dpr !== VP.dpr){
    VP.w = w; VP.h = h; VP.dpr = dpr;
    cv.width = Math.max(1, Math.round(w * dpr));
    cv.height = Math.max(1, Math.round(h * dpr));
    return true;
  }
  return false;
}
function animateCam(to, ms){
  const from = { yaw: VP.yaw, pitch: VP.pitch, dist: VP.dist, target: VP.target.slice() };
  const t0 = performance.now(), dur = ms || 340;
  if (VP.anim) cancelAnimationFrame(VP.anim);
  const ease = t => 1 - Math.pow(1 - t, 3);
  const step = now => {
    const t = clamp((now - t0) / dur, 0, 1), e = ease(t);
    VP.yaw = from.yaw + (to.yaw - from.yaw) * e;
    VP.pitch = from.pitch + (to.pitch - from.pitch) * e;
    VP.dist = from.dist + (to.dist - from.dist) * e;
    VP.target = [from.target[0] + (to.target[0] - from.target[0]) * e, from.target[1] + (to.target[1] - from.target[1]) * e, from.target[2] + (to.target[2] - from.target[2]) * e];
    draw();
    if (t < 1) VP.anim = requestAnimationFrame(step); else VP.anim = null;
  };
  VP.anim = requestAnimationFrame(step);
}
function focusSelected(silent){
  const exp = expandSelObjs(S.sel);
  if (!exp.length){ if (!silent) toast('先在文件树或视口中选择对象', 'info'); return; }
  let b = null; exp.forEach(id => { b = mergeBounds(b, objBounds(id)); });
  if (!b) return;
  const cx = (b.min[0] + b.max[0]) / 2, cy = (b.min[1] + b.max[1]) / 2, cz = (b.min[2] + b.max[2]) / 2;
  const w = b.max[0] - b.min[0], h = b.max[1] - b.min[1], d = b.max[2] - b.min[2];
  const rad = Math.max(w, h, d, 2.5) * 0.62;
  const dist = clamp(rad / FOVT * 1.25 + 4, 8, 56);
  animateCam({ yaw: VP.yaw, pitch: clamp(VP.pitch, 0.18, 1.1), dist: dist, target: [cx, cy, cz] });
}

/* ---------- drawing primitives ---------- */
function pushBox(prims, c, t, center, half, rgb, alpha, stroke){
  const ps = new Array(8);
  let zs = 0;
  for (let i = 0; i < 8; i++){
    const v = CUBE_V[i];
    const p = proj(c, xfPoint(t, [center[0] + v[0]*half[0], center[1] + v[1]*half[1], center[2] + v[2]*half[2]]));
    if (!p) return;
    ps[i] = p; zs += p.z;
  }
  const z = zs / 8, a = alpha == null ? 1 : alpha;
  for (let fi = 0; fi < 6; fi++){
    const f = CUBE_F[fi];
    const n = xfDir(t, CUBE_N[fi]);
    const lam = Math.max(0, n[0]*LIGHT[0] + n[1]*LIGHT[1] + n[2]*LIGHT[2]);
    const k = 0.60 + 0.50 * lam;
    prims.push({ kind:'face', z: z + fi * 0.002, pts: [ps[f[0]], ps[f[1]], ps[f[2]], ps[f[3]]],
      fill: 'rgba(' + Math.round(clamp(rgb[0]*k, 0, 255)) + ',' + Math.round(clamp(rgb[1]*k, 0, 255)) + ',' + Math.round(clamp(rgb[2]*k, 0, 255)) + ',' + a + ')' });
  }
}
function drawBoxWire(ctx, c, mn, mx, color, lw, dash){
  const corners = [];
  for (let i = 0; i < 8; i++){
    const v = CUBE_V[i];
    const p = proj(c, [v[0] < 0 ? mn[0] : mx[0], v[1] < 0 ? mn[1] : mx[1], v[2] < 0 ? mn[2] : mx[2]]);
    if (!p) return;
    corners.push(p);
  }
  const E = [[0,1],[1,2],[2,3],[3,0],[4,5],[5,6],[6,7],[7,4],[0,4],[1,5],[2,6],[3,7]];
  ctx.save();
  ctx.setLineDash(dash || []);
  ctx.strokeStyle = color; ctx.lineWidth = lw || 1;
  ctx.beginPath();
  E.forEach(e => { ctx.moveTo(corners[e[0]].x, corners[e[0]].y); ctx.lineTo(corners[e[1]].x, corners[e[1]].y); });
  ctx.stroke();
  ctx.restore();
}
function drawGround(ctx, c){
  const R = 14, step = 2;
  ctx.lineWidth = 1;
  for (let i = -R; i <= R; i += step){
    const a = proj(c, [i, 0.01, -R]), b = proj(c, [i, 0.01, R]);
    if (a && b){ ctx.strokeStyle = 'rgba(150,200,225,' + (i === 0 ? 0.22 : 0.07) + ')'; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); }
    const a2 = proj(c, [-R, 0.01, i]), b2 = proj(c, [R, 0.01, i]);
    if (a2 && b2){ ctx.strokeStyle = 'rgba(150,200,225,' + (i === 0 ? 0.22 : 0.07) + ')'; ctx.beginPath(); ctx.moveTo(a2.x, a2.y); ctx.lineTo(b2.x, b2.y); ctx.stroke(); }
  }
  ctx.font = '600 8.5px "Cascadia Code",Consolas,monospace';
  ctx.fillStyle = 'rgba(115,135,148,.72)';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  for (let i = -12; i <= 12; i += 4){
    if (i === 0) continue;
    const p = proj(c, [i, 0.01, R + 0.9]); if (p) ctx.fillText(String(i), p.x, p.y);
  }
  ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
  ctx.fillStyle = 'rgba(127,220,247,.7)';
  const px = proj(c, [R + 1.4, 0.06, 0]); if (px) ctx.fillText('X+', px.x, px.y);
  ctx.fillStyle = 'rgba(201,178,255,.7)';
  const pz = proj(c, [0.5, 0.06, R + 1.4]); if (pz) ctx.fillText('Z+', pz.x, pz.y);
}
function drawTriad(ctx, c, W, H){
  const ox = 36, oy = H - 34, L = 21;
  const axes = [[[1,0,0],'X','#7fdcf7'],[[0,1,0],'Y','#ffcf8a'],[[0,0,1],'Z','#c9b2ff']];
  const list = axes.map(a => ({ x: a[0][0]*c.rt[0]+a[0][1]*c.rt[1]+a[0][2]*c.rt[2], y: a[0][0]*c.up[0]+a[0][1]*c.up[1]+a[0][2]*c.up[2], nm: a[1], col: a[2] }));
  list.sort((p, q) => p.y - q.y);
  ctx.font = '600 8px "Cascadia Code",Consolas,monospace';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  list.forEach(a => {
    const ex = ox + a.x * L, ey = oy - a.y * L;
    ctx.globalAlpha = 0.85; ctx.strokeStyle = a.col; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ex, ey); ctx.stroke();
    ctx.fillStyle = a.col; ctx.globalAlpha = 1;
    ctx.fillText(a.nm, ox + a.x * (L + 8), oy - a.y * (L + 8));
  });
  ctx.beginPath(); ctx.arc(ox, oy, 2.2, 0, 6.2832); ctx.fillStyle = 'rgba(230,246,255,.85)'; ctx.fill();
}
function drawSphereWire(ctx, c, t, cen, rad, alpha){
  const rings = [
    [[1,0,0],[0,0,1]], [[1,0,0],[0,1,0]], [[0,0,1],[0,1,0]]
  ];
  ctx.save();
  ctx.strokeStyle = 'rgba(195,169,255,' + alpha + ')';
  ctx.lineWidth = 1;
  rings.forEach(rg => {
    ctx.beginPath(); let started = false;
    for (let i = 0; i <= 40; i++){
      const th = i / 40 * Math.PI * 2, ca = Math.cos(th), sa = Math.sin(th);
      const w = xfPoint(t, [cen[0] + (rg[0][0]*ca + rg[1][0]*sa) * rad, cen[1] + (rg[0][1]*ca + rg[1][1]*sa) * rad, cen[2] + (rg[0][2]*ca + rg[1][2]*sa) * rad]);
      const p = proj(c, w);
      if (!p){ started = false; continue; }
      if (!started){ ctx.moveTo(p.x, p.y); started = true; } else ctx.lineTo(p.x, p.y);
    }
    ctx.stroke();
  });
  ctx.restore();
}

/* ---------- full scene draw ---------- */
function draw(){
  const cv = $('#vp'); if (!cv) return;
  const W = VP.w, H = VP.h;
  if (!W || !H) return;
  const ctx = cv.getContext('2d');
  ctx.setTransform(VP.dpr, 0, 0, VP.dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const c = cam();
  VP.handles = []; VP.hits = []; VP.objRects = {};

  const prim = (S.primary && !isDeleted(S.primary)) ? S.primary : null;
  const dispId = prim || 'attn.2';
  const exposure = Number(resolveVal(dispId, 'exposure')) || 1;
  const precision = resolveVal(dispId, 'precision') || '标准';
  const capRaw = String(resolveVal(dispId, 'pointCap') || '1024');
  const pointCap = capRaw === '不限制' ? 1e9 : (parseInt(capRaw, 10) || 1024);
  const isolateOn = isolateActive();
  const selExp = expandSelObjs(S.sel);
  const selSet = new Set(selExp);
  const view = S.view;
  let dotCount = 0, capHit = false;

  const crect = (id, x0, y0, x1, y1) => {
    const r = VP.objRects[id] || (VP.objRects[id] = { x0: x0, y0: y0, x1: x1, y1: y1 });
    if (x0 < r.x0) r.x0 = x0; if (y0 < r.y0) r.y0 = y0; if (x1 > r.x1) r.x1 = x1; if (y1 > r.y1) r.y1 = y1;
  };
  const addBoxHits = (id, t, cen, size) => {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, zs = 0, n = 0;
    const corners = [];
    for (let i = 0; i < 8; i++){
      const v = CUBE_V[i];
      const p = proj(c, xfPoint(t, [cen[0] + v[0]*size[0]/2, cen[1] + v[1]*size[1]/2, cen[2] + v[2]*size[2]/2]));
      if (!p) continue;
      corners.push(p);
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); zs += p.z; n++;
    }
    if (!n) return;
    crect(id, x0, y0, x1, y1);
    const z = zs / n;
    VP.hits.push({ id: id, x: (x0+x1)/2, y: (y0+y1)/2, r: Math.max(10, Math.min(24, Math.min(x1-x0, y1-y0) * 0.36)), z: z });
    for (let ix = 0; ix < 3; ix++) for (let iy = 0; iy < 3; iy++){
      VP.hits.push({ id: id, x: x0 + (x1-x0) * (0.14 + ix * 0.36), y: y0 + (y1-y0) * (0.14 + iy * 0.36), r: 11, z: z + 0.05 });
    }
  };

  drawGround(ctx, c);

  const prims = [];

  /* ----- box objects (embedding plinth) ----- */
  if (BOXES['embed'] && !isDeleted('embed') && !S.hidden['embed']){
    const b = BOXES['embed'], t = objTransform('embed');
    const a = (isolateOn && !selSet.has('embed')) ? 0.16 : 1;
    pushBox(prims, c, t, b.center, [b.size[0]/2, b.size[1]/2, b.size[2]/2], [88, 104, 118], a);
    addBoxHits('embed', t, b.center, b.size);
  }

  /* ----- blanks ----- */
  Object.keys(S.blanks).forEach(id => {
    if (isDeleted(id) || S.hidden[id]) return;
    const bl = S.blanks[id], t = objTransform(id);
    const sizeW = (resolveVal(id, 'blankSize') || [184,184,184]).map(v => Math.abs(Number(v)) / 20);
    if (bl.shape === 'sphere'){
      const rad = Math.max(0.2, sizeW[0] / 2);
      const a = (isolateOn && !selSet.has(id)) ? 0.14 : 0.5;
      drawSphereWire(ctx, c, t, bl.center, rad, a);
      const pc = proj(c, xfPoint(t, bl.center));
      if (pc){
        const rpx = rad * pc.s;
        crect(id, pc.x - rpx, pc.y - rpx, pc.x + rpx, pc.y + rpx);
        if (rpx > 3){
          VP.hits.push({ id: id, x: pc.x, y: pc.y, r: Math.min(rpx, 26), z: pc.z });
          for (let k = 0; k < 8; k++){
            const an = k * Math.PI / 4;
            VP.hits.push({ id: id, x: pc.x + Math.cos(an) * rpx * 0.62, y: pc.y + Math.sin(an) * rpx * 0.62, r: Math.min(rpx * 0.5, 14), z: pc.z + 0.1 });
          }
        }
      }
      return;
    }
    const a = (isolateOn && !selSet.has(id)) ? 0.16 : 1;
    pushBox(prims, c, t, bl.center, [sizeW[0]/2, sizeW[1]/2, sizeW[2]/2], [66, 78, 92], a);
    addBoxHits(id, t, bl.center, sizeW);
  });

  /* ----- weight cells ----- */
  WOBJS.forEach((id, wi) => {
    const cells = CELLS[id];
    if (!cells || isDeleted(id) || S.hidden[id]) return;
    const t = objTransform(id);
    const inSel = selSet.has(id);
    const dimA = (isolateOn && !inSel) ? 0.13 : 1;
    const cp = view === 'L2' ? {
      window: resolveVal(id, 'window'), blackEnd: resolveVal(id, 'blackEnd'), whiteEnd: resolveVal(id, 'whiteEnd'),
      curve: resolveVal(id, 'curve'), filterEnable: !!resolveVal(id, 'filterEnable'), filterThr: resolveVal(id, 'filterThr'),
      encoding: resolveVal(id, 'encoding'), subcell: resolveVal(id, 'subcell'), solidShape: resolveVal(id, 'solidShape'), solidSub: resolveVal(id, 'solidSub')
    } : null;
    cells.forEach((cell, ci) => {
      if (view === 'L2' && capHit) return;
      const hs = cell.s / 2;
      const pp = proj(c, xfPoint(t, [cell.x, cell.y, cell.z]));
      if (!pp) return;
      const pr = Math.max(5.5, cell.s * pp.s * 0.66);
      VP.hits.push({ id: id, x: pp.x, y: pp.y, r: pr, z: pp.z, cell: ci, g: cell.g });
      crect(id, pp.x - pr, pp.y - pr, pp.x + pr, pp.y + pr);

      if (view === 'prepare'){
        pushBox(prims, c, t, [cell.x, cell.y, cell.z], [hs, hs, hs], [96, 114, 128], dimA);
        return;
      }
      if (view === 'L1'){
        if (precision === '粗' && cell.h < 0.42) return;
        const v = clamp(20 + 228 * exposure * cell.g, 0, 255);
        pushBox(prims, c, t, [cell.x, cell.y, cell.z], [hs, hs, hs], [v * 0.91, v * 0.97, v], dimA);
        return;
      }
      /* L2 */
      const g2 = mapGray(cell.g, cp);
      const ghost = cp.filterEnable && g2 < cp.filterThr;
      if (ghost){
        pushBox(prims, c, t, [cell.x, cell.y, cell.z], [hs * 0.9, hs * 0.9, hs * 0.9], [120, 150, 170], 0.05 * dimA);
        return;
      }
      if (g2 < 0.02) return;
      if (cp.encoding === '实心'){
        const v = clamp(18 + 232 * exposure * g2, 0, 255);
        const rgb = [v * 0.91, v * 0.97, v];
        const k = Math.cbrt(g2);
        if (cp.solidShape !== '椭球'){
          pushBox(prims, c, t, [cell.x, cell.y, cell.z], [hs * k * 0.92, hs * k * 0.92, hs * k * 0.92], rgb, dimA);
        } else {
          const sub = cp.solidSub === '低 (1)' ? 1 : cp.solidSub === '高 (3)' ? 3 : 2;
          const core = sub === 1 ? [0.84, 0.84] : [0.86, 0.72];
          pushBox(prims, c, t, [cell.x, cell.y, cell.z], [hs * k * core[0], hs * k * core[1], hs * k * core[0]], rgb, dimA);
          if (sub >= 2){
            const cw = sub === 2 ? [0.60, 0.30] : [0.64, 0.28];
            pushBox(prims, c, t, [cell.x, cell.y + hs * k * 0.66, cell.z], [hs * k * cw[0], hs * k * cw[1], hs * k * cw[0]], rgb, dimA);
            pushBox(prims, c, t, [cell.x, cell.y - hs * k * 0.66, cell.z], [hs * k * cw[0], hs * k * cw[1], hs * k * cw[0]], rgb, dimA);
          }
          if (sub >= 3){
            pushBox(prims, c, t, [cell.x, cell.y + hs * k * 0.90, cell.z], [hs * k * 0.34, hs * k * 0.16, hs * k * 0.34], rgb, dimA);
            pushBox(prims, c, t, [cell.x, cell.y - hs * k * 0.90, cell.z], [hs * k * 0.34, hs * k * 0.16, hs * k * 0.34], rgb, dimA);
          }
        }
        return;
      }
      /* radial / binary subcell dots */
      const iMax = clamp(Math.round(cp.subcell[0]) || 2, 1, 4), jMax = clamp(Math.round(cp.subcell[1]) || 2, 1, 4), kMax = clamp(Math.round(cp.subcell[2]) || 2, 1, 4);
      const v = clamp(28 + 224 * exposure * g2, 0, 255);
      const col = 'rgba(' + Math.round(v * 0.93) + ',' + Math.round(v * 0.98) + ',' + Math.round(v) + ',' + dimA + ')';
      const dotR = Math.max(0.8, (cell.s / Math.max(iMax, jMax, kMax)) * 0.34 * pp.s);
      for (let si = 0; si < iMax && !capHit; si++) for (let sj = 0; sj < jMax && !capHit; sj++) for (let sk = 0; sk < kMax; sk++){
        if (dotCount >= pointCap){ capHit = true; break; }
        const fx0 = ((si + 0.5) / iMax) * 2 - 1, fy0 = ((sj + 0.5) / jMax) * 2 - 1, fz0 = ((sk + 0.5) / kMax) * 2 - 1;
        let on;
        if (cp.encoding === '径向') on = Math.sqrt(fx0*fx0 + fy0*fy0 + fz0*fz0) / 1.7320508 <= 0.46 + 0.62 * g2;
        else on = hash((cell.h + 0.017 * (wi + 1)) * 91.7 + si * 13.1 + sj * 7.7 + sk * 3.3) <= g2;
        if (!on) continue;
        const sp = proj(c, xfPoint(t, [cell.x + fx0 * hs, cell.y + fy0 * hs, cell.z + fz0 * hs]));
        if (!sp) continue;
        prims.push({ kind:'dot', z: sp.z, x: sp.x, y: sp.y, r: dotR, fill: col });
        dotCount++;
      }
    });
  });

  /* ----- paint primitives (painter's algorithm) ----- */
  prims.sort((a, b) => b.z - a.z);
  for (let i = 0; i < prims.length; i++){
    const p = prims[i];
    if (p.kind === 'dot'){
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.2832); ctx.fillStyle = p.fill; ctx.fill();
    } else {
      const pts = p.pts;
      ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y);
      ctx.lineTo(pts[1].x, pts[1].y); ctx.lineTo(pts[2].x, pts[2].y); ctx.lineTo(pts[3].x, pts[3].y); ctx.closePath();
      ctx.fillStyle = p.fill; ctx.fill();
    }
  }

  /* ----- selection outlines ----- */
  selExp.forEach(id => {
    const b = objBounds(id); if (!b) return;
    const isPrim = id === S.primary;
    drawBoxWire(ctx, c, b.min, b.max, 'rgba(156,230,255,' + (isPrim ? 0.9 : 0.5) + ')', isPrim ? 1.3 : 1, null);
  });
  selExp.forEach(id => {
    const cells = CELLS[id];
    if (!cells || S.hidden[id]) return;
    const t = objTransform(id);
    ctx.strokeStyle = id === S.primary ? 'rgba(232,250,255,.85)' : 'rgba(156,230,255,.5)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    cells.forEach(cell => {
      const hs = cell.s / 2 + 0.015;
      const cs = [[-1,1,-1],[1,1,-1],[1,1,1],[-1,1,1]].map(v => proj(c, xfPoint(t, [cell.x + v[0]*hs, cell.y + v[1]*hs, cell.z + v[2]*hs])));
      if (cs.some(p => !p)) return;
      ctx.moveTo(cs[0].x, cs[0].y); for (let i = 1; i < 4; i++) ctx.lineTo(cs[i].x, cs[i].y); ctx.closePath();
    });
    ctx.stroke();
  });

  /* ----- envelopes ----- */
  if (S.envelope){
    const topIds = [];
    ['embed'].concat(WOBJS).forEach(id => { if ((CELLS[id] || BOXES[id]) && !isDeleted(id) && !S.hidden[id]) topIds.push(id); });
    Object.keys(S.blanks).forEach(id => { if (!isDeleted(id) && !S.hidden[id]) topIds.push(id); });
    Object.keys(S.texts).forEach(id => { if (!isDeleted(id) && !S.hidden[id]) topIds.push(id); });
    S.groups.forEach(g => { if (!isDeleted(g.id) && membersDeep(g.id).length) topIds.push(g.id); });
    topIds.forEach(id => {
      const b = objBounds(id); if (!b) return;
      const grp = !!groupById(id);
      drawBoxWire(ctx, c, b.min, b.max, grp ? 'rgba(195,169,255,.6)' : 'rgba(195,169,255,.26)', 1, grp ? null : [4, 4]);
    });
  }

  /* ----- texts ----- */
  Object.keys(S.texts).forEach(id => {
    if (isDeleted(id) || S.hidden[id]) return;
    const tx = S.texts[id];
    const pa = proj(c, textAnchor(id)); if (!pa) return;
    const followOn = tx.follow && resolveVal(id, 'sourceFollow') !== false;
    const fsize = Number(resolveVal(id, 'fontSize')) || 3.2;
    const fontSel = resolveVal(id, 'font') || '等宽工程体';
    const fam = fontSel === '思源黑体' ? '"HarmonyOS Sans SC","Microsoft YaHei",sans-serif' : fontSel === '宋体' ? 'SimSun,"Songti SC",serif' : '"Cascadia Code","Consolas",monospace';
    const px = clamp(13 * (fsize / 3.2) * clamp(VP.dist / pa.z, 0.55, 1.55), 8, 42);
    ctx.font = '600 ' + px.toFixed(1) + 'px ' + fam;
    const align = resolveVal(id, 'align') || '居中';
    const tgRaw = Number(resolveVal(id, 'textGray'));
    const tg = isNaN(tgRaw) ? 0.92 : tgRaw;
    const alpha = (isolateOn && !selSet.has(id) ? 0.15 : 1) * clamp(0.4 + 0.6 * tg, 0.3, 1) * clamp(exposure, 0.65, 1.25);
    const tw = ctx.measureText(tx.text).width;
    let x0 = pa.x;
    if (align === '居中') x0 = pa.x - tw / 2; else if (align === '右') x0 = pa.x - tw;
    const y0 = pa.y;
    ctx.save();
    ctx.strokeStyle = 'rgba(156,230,255,' + (0.5 * alpha) + ')'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(pa.x, y0 + px * 0.28); ctx.lineTo(pa.x, y0 + px * 0.28 + 8); ctx.stroke();
    ctx.beginPath(); ctx.arc(pa.x, y0 + px * 0.28 + 8, 2, 0, 6.2832); ctx.fillStyle = 'rgba(156,230,255,' + (0.85 * alpha) + ')'; ctx.fill();
    const thk = clamp(Number(resolveVal(id, 'textThk')) || 0.8, 0.1, 8);
    const ext = Math.round(clamp(thk * 1.6, 1, 5));
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    for (let e = ext; e >= 1; e--){ ctx.fillStyle = 'rgba(8,16,24,' + (0.5 * alpha) + ')'; ctx.fillText(tx.text, x0 + e * 0.7, y0 + e * 0.8); }
    const vv = Math.round(140 + 110 * clamp(tg, 0, 1));
    ctx.fillStyle = 'rgba(' + vv + ',' + Math.min(255, vv + 6) + ',' + Math.min(255, vv + 12) + ',' + alpha + ')';
    ctx.fillText(tx.text, x0, y0);
    if (followOn){
      ctx.font = '500 9px "Cascadia Code",Consolas,monospace';
      ctx.fillStyle = 'rgba(156,230,255,' + (0.75 * alpha) + ')';
      ctx.fillText('↳ ' + tx.follow, x0, y0 + 12);
    }
    ctx.restore();
    const r = { x0: x0 - 4, y0: y0 - px - 2, x1: x0 + tw + 4, y1: y0 + px * 0.35 + (followOn ? 13 : 3) };
    crect(id, r.x0, r.y0, r.x1, r.y1);
    VP.hits.push({ id: id, rect: r, z: pa.z });
  });

  /* ----- gizmo ----- */
  const step = activeCmdStep();
  const picking = !!(step && (step.kind === 'select' || step.kind === 'points' || (step.kind === 'form' && step.pick)));
  if (S.gizmo !== 'off' && prim && !picking) drawGizmo(ctx, c, prim);

  /* ----- pick-candidate highlight ----- */
  if (picking && VP.hoverId){
    const b = objBounds(VP.hoverId);
    if (b) drawBoxWire(ctx, c, b.min, b.max, 'rgba(156,230,255,.95)', 1.5, null);
  }

  /* ----- box select ----- */
  if (VP.box){
    const b = VP.box;
    const x = Math.min(b.x0, b.x1), y = Math.min(b.y0, b.y1), w = Math.abs(b.x1 - b.x0), h = Math.abs(b.y1 - b.y0);
    ctx.fillStyle = b.mode === 'contain' ? 'rgba(156,230,255,.08)' : 'rgba(255,190,125,.08)';
    ctx.fillRect(x, y, w, h);
    ctx.save();
    ctx.strokeStyle = b.mode === 'contain' ? 'rgba(156,230,255,.85)' : 'rgba(255,190,125,.85)';
    ctx.lineWidth = 1; if (b.mode === 'intersect') ctx.setLineDash([5, 4]);
    ctx.strokeRect(x + 0.5, y + 0.5, w, h);
    ctx.restore();
    ctx.font = '600 9px "Cascadia Code",Consolas,monospace';
    ctx.fillStyle = b.mode === 'contain' ? 'rgba(156,230,255,.9)' : 'rgba(255,190,125,.9)';
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillText(b.mode === 'contain' ? '完整包含 · 左 → 右' : '相交选择 · 右 → 左', x + 4, y - 5);
  }

  drawTriad(ctx, c, W, H);

  if (capHit){
    ctx.font = '600 9px "Cascadia Code",Consolas,monospace';
    ctx.fillStyle = 'rgba(255,190,125,.85)';
    ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
    ctx.fillText('已达显示点上限 ' + fmt(dotCount), W - 14, H - 14);
  }
  if (!Object.keys(S.objRects || {}).length && prims.length === 0 && Object.keys(VP.objRects).length === 0){
    ctx.font = '500 12px "HarmonyOS Sans SC","Microsoft YaHei",sans-serif';
    ctx.fillStyle = 'rgba(115,135,148,.8)';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('场景为空', W / 2, H / 2);
  }
  syncVpProgressDom();
}
function drawGizmo(ctx, c, id){
  const piv = gizmoPivot(id); if (!piv) return;
  const p0 = proj(c, piv); if (!p0) return;
  const len = clamp(VP.dist * 0.15, 2.4, 4.6);
  const A = [{ a:'x', v:[1,0,0] }, { a:'y', v:[0,1,0] }, { a:'z', v:[0,0,1] }];
  if (S.gizmo === 'move' || S.gizmo === 'scale'){
    A.forEach(ax => {
      const p1 = proj(c, [piv[0] + ax.v[0]*len, piv[1] + ax.v[1]*len, piv[2] + ax.v[2]*len]);
      if (!p1) return;
      ctx.strokeStyle = AXIS_COL[ax.a]; ctx.globalAlpha = 0.92; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.lineTo(p1.x, p1.y); ctx.stroke();
      const ang = Math.atan2(p1.y - p0.y, p1.x - p0.x);
      ctx.beginPath();
      ctx.moveTo(p1.x, p1.y);
      ctx.lineTo(p1.x - 8 * Math.cos(ang - 0.42), p1.y - 8 * Math.sin(ang - 0.42));
      ctx.lineTo(p1.x - 8 * Math.cos(ang + 0.42), p1.y - 8 * Math.sin(ang + 0.42));
      ctx.closePath(); ctx.fillStyle = AXIS_COL[ax.a]; ctx.fill();
      ctx.globalAlpha = 1;
      ctx.beginPath();
      if (S.gizmo === 'scale') ctx.rect(p1.x - 4.5, p1.y - 4.5, 9, 9);
      else ctx.arc(p1.x, p1.y, 5, 0, 6.2832);
      ctx.fillStyle = 'rgba(6,10,15,.9)'; ctx.fill();
      ctx.strokeStyle = AXIS_COL[ax.a]; ctx.lineWidth = 1.6; ctx.stroke();
      VP.handles.push({ axis: ax.a, x: p1.x, y: p1.y });
    });
  } else if (S.gizmo === 'rotate'){
    const R = len * 0.72;
    A.forEach(ax => {
      const u = ax.v, tmp = ax.a === 'y' ? [1,0,0] : [0,1,0];
      const e1 = vnorm(vcross(u, tmp)), e2 = vcross(u, e1);
      ctx.strokeStyle = AXIS_COL[ax.a]; ctx.globalAlpha = 0.8; ctx.lineWidth = 1.8;
      ctx.beginPath(); let started = false, hp = null;
      for (let i = 0; i <= 32; i++){
        const th = i / 32 * Math.PI * 2;
        const p = proj(c, [piv[0] + (e1[0]*Math.cos(th) + e2[0]*Math.sin(th)) * R, piv[1] + (e1[1]*Math.cos(th) + e2[1]*Math.sin(th)) * R, piv[2] + (e1[2]*Math.cos(th) + e2[2]*Math.sin(th)) * R]);
        if (!p){ started = false; continue; }
        if (!started){ ctx.moveTo(p.x, p.y); started = true; } else ctx.lineTo(p.x, p.y);
        if (i === 8) hp = p;
      }
      ctx.stroke(); ctx.globalAlpha = 1;
      if (hp){
        ctx.beginPath(); ctx.arc(hp.x, hp.y, 5, 0, 6.2832);
        ctx.fillStyle = 'rgba(6,10,15,.9)'; ctx.fill(); ctx.strokeStyle = AXIS_COL[ax.a]; ctx.lineWidth = 1.6; ctx.stroke();
        VP.handles.push({ axis: ax.a, x: hp.x, y: hp.y });
      }
    });
  }
  ctx.beginPath(); ctx.arc(p0.x, p0.y, 2.4, 0, 6.2832); ctx.fillStyle = 'rgba(230,248,255,.9)'; ctx.fill();
}

/* ---------- picking / hover ---------- */
function hitHandle(x, y){
  for (let i = 0; i < VP.handles.length; i++){
    const h = VP.handles[i];
    if (Math.hypot(x - h.x, y - h.y) <= 12) return h;
  }
  return null;
}
function pickAt(x, y){
  let best = null, bd = 1e9;
  for (let i = 0; i < VP.hits.length; i++){
    const h = VP.hits[i];
    if (h.rect){
      if (x >= h.rect.x0 && x <= h.rect.x1 && y >= h.rect.y0 && y <= h.rect.y1) return { id: h.id, text: true };
      continue;
    }
    const d = Math.hypot(x - h.x, y - h.y);
    if (d <= h.r){
      const score = d - (h.r - 8) * 0.25;
      if (score < bd - 0.001){ bd = score; best = h; }
    }
  }
  return best || null;
}
function showHover(hit, cx, cy){
  const el = $('#hover-tip');
  if (!hit){ hideHover(); return; }
  VP.hoverId = hit.id;
  let html = '<b>' + esc(displayName(hit.id)) + '</b><span class="ht-sub">' + esc(kindLabel(hit.id));
  if (hit.cell != null) html += ' · cell #' + (hit.cell + 1) + ' · 一级统计 ' + fx(hit.g, 2);
  html += '</span><span class="ht-k">' + (S.cmd && activeCmdStep() && activeCmdStep().kind === 'select' ? '单击选取 · Ctrl 追加' : '单击选择 · Ctrl 跳选 · 右键菜单') + '</span>';
  el.innerHTML = html;
  el.classList.add('show');
  const r = el.getBoundingClientRect();
  let L = cx + 16, T = cy + 18;
  if (L + r.width > innerWidth - 10) L = cx - r.width - 14;
  if (T + r.height > innerHeight - 10) T = cy - r.height - 12;
  el.style.left = Math.max(8, L) + 'px'; el.style.top = Math.max(8, T) + 'px';
}
function hideHover(){
  const el = $('#hover-tip'); if (el) el.classList.remove('show');
  VP.hoverId = null;
}

/* ---------- plane picking for commands ---------- */
function planePickRay(sx, sy, plane){
  const c = cam();
  const nx = (sx - c.w / 2) / c.focal, ny = -(sy - c.h / 2) / c.focal;
  const dir = [c.fw[0] + c.rt[0]*nx + c.up[0]*ny, c.fw[1] + c.rt[1]*nx + c.up[1]*ny, c.fw[2] + c.rt[2]*nx + c.up[2]*ny];
  let t = null;
  if (plane === 'XZ'){ if (Math.abs(dir[1]) < 1e-5) return null; t = (PLANE_Y - c.eye[1]) / dir[1]; }
  else if (plane === 'XY'){ if (Math.abs(dir[2]) < 1e-5) return null; t = (0 - c.eye[2]) / dir[2]; }
  else { if (Math.abs(dir[0]) < 1e-5) return null; t = (0 - c.eye[0]) / dir[0]; }
  if (t == null || t <= 0.2) return null;
  const p = [c.eye[0] + dir[0]*t, c.eye[1] + dir[1]*t, c.eye[2] + dir[2]*t];
  if (plane === 'XZ') p[1] = PLANE_Y;
  if (plane === 'XY') p[2] = 0;
  if (plane === 'YZ') p[0] = 0;
  return p;
}

/* ---------- selection ---------- */
function setSelection(ids, primary){
  ids = (ids || []).filter(id => !isDeleted(id));
  S.sel = ids;
  S.primary = (primary && ids.includes(primary)) ? primary : (ids[ids.length - 1] || null);
  if (S.primary && S.primary.startsWith('txt') && S.texts[S.primary]) S.exp.text = true;
  if (S.primary && S.primary.startsWith('blank')) S.exp.blank = true;
  if (S.primary && S.primary.startsWith('grp')) S.exp.groups = true;
  syncCmdSelection();
  renderTree(); renderProps(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
}
function selectOnly(id){ setSelection([id], id); }
function toggleSel(id){
  if (isDeleted(id)) return;
  const i = S.sel.indexOf(id);
  if (i >= 0){ S.sel.splice(i, 1); if (S.primary === id) S.primary = S.sel[S.sel.length - 1] || null; }
  else { S.sel.push(id); S.primary = id; }
  syncCmdSelection();
  renderTree(); renderProps(); renderVpChrome(); renderStatus(); syncToolbar(); draw();
}
function handleClick(sx, sy, ctrl, shift){
  const step = activeCmdStep();
  if (step && (step.kind === 'points' || (step.kind === 'form' && step.pick))){ cmdPickPoint(sx, sy); return; }
  const hit = pickAt(sx, sy);
  if (hit){
    if (ctrl) toggleSel(hit.id); else selectOnly(hit.id);
  } else if (!ctrl){
    if (S.sel.length) setSelection([], null);
  }
}
function applyBoxSelect(box, ctrl){
  const x0 = Math.min(box.x0, box.x1), x1 = Math.max(box.x0, box.x1), y0 = Math.min(box.y0, box.y1), y1 = Math.max(box.y0, box.y1);
  const matched = [];
  Object.keys(VP.objRects).forEach(id => {
    if (isDeleted(id) || groupById(id) || S.hidden[id]) return;
    const r = VP.objRects[id];
    let ok;
    if (box.mode === 'contain') ok = r.x0 >= x0 && r.x1 <= x1 && r.y0 >= y0 && r.y1 <= y1;
    else ok = !(r.x1 < x0 || r.x0 > x1 || r.y1 < y0 || r.y0 > y1);
    if (ok) matched.push(id);
  });
  if (ctrl){
    const set = new Set(S.sel);
    matched.forEach(id => { if (set.has(id)) set.delete(id); else set.add(id); });
    setSelection(Array.from(set), matched[matched.length - 1] || S.primary);
  } else setSelection(matched, matched[matched.length - 1] || null);
  draw();
  if (matched.length) toast((box.mode === 'contain' ? '框选 · 完整包含 ' : '框选 · 相交 ') + matched.length + ' 个对象', 'info');
}

/* ---------- gizmo dragging ---------- */
function startHandleDrag(h, e, rect){
  const target = S.primary; if (!target) return;
  const piv = gizmoPivot(target); if (!piv) return;
  const p0 = proj(cam(), piv); if (!p0) return;
  const mx0 = e.clientX - rect.left, my0 = e.clientY - rect.top;
  pushUndo(S.gizmo === 'move' ? '移动 ' + displayName(target) : S.gizmo === 'rotate' ? '旋转 ' + displayName(target) : '缩放 ' + displayName(target));
  VP.drag = {
    mode: 'handle', handle: h, target: target, piv: piv, p0: p0, mx0: mx0, my0: my0, sx: e.clientX, sy: e.clientY,
    start: selTargets().map(id => ({ id: id, off: clone(resolveVal(id, 'offset') || [0,0,0]), rot: clone(resolveVal(id, 'rot') || [0,0,0]), sc: clone(resolveVal(id, 'scale') || [1,1,1]) }))
  };
  hideHover();
}
function handleDragMove(e, x, y){
  const d = VP.drag; if (!d) return;
  const h = d.handle, ax = AXI[h.axis];
  if (S.gizmo === 'move'){
    const c = cam();
    const pB = proj(c, [d.piv[0] + (h.axis === 'x' ? 1 : 0), d.piv[1] + (h.axis === 'y' ? 1 : 0), d.piv[2] + (h.axis === 'z' ? 1 : 0)]);
    if (!pB) return;
    const vx = pB.x - d.p0.x, vy = pB.y - d.p0.y, len2 = vx * vx + vy * vy || 1;
    const tW = ((x - d.mx0) * vx + (y - d.my0) * vy) / len2;
    const snap = e.shiftKey ? 0.5 : 0;
    d.start.forEach(s => {
      const off = s.off.slice();
      off[ax] = Math.round((off[ax] + tW) / (snap || 0.01)) * (snap || 0.01);
      off[ax] = Math.round(off[ax] * 100) / 100;
      setOverride(s.id, 'offset', off);
    });
  } else if (S.gizmo === 'rotate'){
    const angNow = Math.atan2(y - d.p0.y, x - d.p0.x);
    const ang0 = Math.atan2(d.my0 - d.p0.y, d.mx0 - d.p0.x);
    let deg = (angNow - ang0) / DEG;
    const q = e.altKey ? 0 : (e.shiftKey ? 15 : 90);
    if (q) deg = Math.round(deg / q) * q; else deg = Math.round(deg * 2) / 2;
    d.start.forEach(s => {
      const rot = s.rot.slice();
      rot[ax] = Math.round(rot[ax] + deg);
      setOverride(s.id, 'rot', rot);
    });
  } else if (S.gizmo === 'scale'){
    const dNow = Math.hypot(x - d.p0.x, y - d.p0.y), dStart = Math.hypot(d.mx0 - d.p0.x, d.my0 - d.p0.y) || 1;
    const f = clamp(dNow / dStart, 0.1, 8);
    d.start.forEach(s => {
      const sc = s.sc.map(v => Math.round(clamp(v * f, 0.05, 8) * 100) / 100);
      setOverride(s.id, 'scale', sc);
    });
  }
  S.project.saved = false;
  renderTopbar();
  syncToolbar();
  draw();
}
function handleDragEnd(){
  rerenderPropsKeepFocus();
  renderAllLight();
}

/* ---------- viewport interactions ---------- */
let vpCursor = '';
function updateCursor(hit, x, y, e){
  const cv = $('#vp');
  const step = activeCmdStep();
  const picking = !!(step && (step.kind === 'select' || step.kind === 'points' || (step.kind === 'form' && step.pick)));
  let cur = 'grab';
  if (picking) cur = 'crosshair';
  else if (hitHandle(x, y)) cur = S.gizmo === 'rotate' ? 'alias' : 'pointer';
  else if (hit) cur = 'pointer';
  if (cur !== vpCursor){ vpCursor = cur; cv.style.cursor = cur; }
  if (hit) showHover(hit, e.clientX, e.clientY); else hideHover();
}
function bindViewportEvents(){
  const cv = $('#vp');
  let downPt = null;
  cv.addEventListener('pointerdown', e => {
    if (e.button === 3) return;
    closePoppers();
    const rect = cv.getBoundingClientRect();
    const x = e.clientX - rect.left, y = e.clientY - rect.top;
    try { cv.setPointerCapture(e.pointerId); } catch (err){}
    if (e.button === 1 || e.button === 2){
      VP.drag = { mode:'pan', lx:e.clientX, ly:e.clientY, moved:0, button:e.button, sx:e.clientX, sy:e.clientY };
      cv.style.cursor = 'grabbing';
      return;
    }
    if (e.button !== 0) return;
    const step = activeCmdStep();
    const picking = !!(step && (step.kind === 'select' || step.kind === 'points' || (step.kind === 'form' && step.pick)));
    if (!picking){
      const h = hitHandle(x, y);
      if (h){ startHandleDrag(h, e, rect); return; }
    }
    if (e.shiftKey && !(step && step.kind === 'points')){
      VP.drag = { mode:'box', x0:x, y0:y, x1:x, y1:y };
      VP.box = { x0:x, y0:y, x1:x, y1:y, mode:'contain' };
      hideHover();
      draw();
      return;
    }
    VP.drag = { mode:'orbit', lx:e.clientX, ly:e.clientY, moved:0, sx:x, sy:y, ctrl:e.ctrlKey || e.metaKey, btn:0 };
  });
  cv.addEventListener('pointermove', e => {
    const rect = cv.getBoundingClientRect();
    const x = e.clientX - rect.left, y = e.clientY - rect.top;
    const d = VP.drag;
    if (!d){
      updateCursor(pickAt(x, y), x, y, e);
      return;
    }
    if (d.mode === 'pan'){
      const dx = e.clientX - d.lx, dy = e.clientY - d.ly;
      d.lx = e.clientX; d.ly = e.clientY;
      d.moved += Math.abs(dx) + Math.abs(dy);
      if (d.moved > 2){
        const c = cam();
        const k = 2 * VP.dist * FOVT / Math.max(1, VP.h);
        VP.target = [
          VP.target[0] - c.rt[0] * dx * k + c.up[0] * dy * k,
          VP.target[1] - c.rt[1] * dx * k + c.up[1] * dy * k,
          VP.target[2] - c.rt[2] * dx * k + c.up[2] * dy * k
        ];
        draw();
      }
      return;
    }
    if (d.mode === 'orbit'){
      const dx = e.clientX - d.lx, dy = e.clientY - d.ly;
      d.moved += Math.abs(dx) + Math.abs(dy);
      d.lx = e.clientX; d.ly = e.clientY;
      if (d.moved > 3){
        VP.yaw -= dx * 0.0048;
        VP.pitch = clamp(VP.pitch + dy * 0.0048, 0.06, 1.42);
        hideHover();
        draw();
      }
      return;
    }
    if (d.mode === 'box'){
      d.x1 = x; d.y1 = y;
      VP.box = { x0: d.x0, y0: d.y0, x1: x, y1: y, mode: x >= d.x0 ? 'contain' : 'intersect' };
      draw();
      return;
    }
    if (d.mode === 'handle'){ handleDragMove(e, x, y); return; }
  });
  cv.addEventListener('pointerup', e => {
    const d = VP.drag; if (!d) return;
    VP.drag = null;
    const rect = cv.getBoundingClientRect();
    const x = e.clientX - rect.left, y = e.clientY - rect.top;
    if (d.mode === 'pan'){
      VP.suppressCtx = d.moved > 5;
      cv.style.cursor = vpCursor || 'grab';
      return;
    }
    if (d.mode === 'orbit'){
      if (d.moved <= 3) handleClick(d.sx, d.sy, d.ctrl, false);
      return;
    }
    if (d.mode === 'box'){
      const box = VP.box; VP.box = null;
      if (box && Math.abs(box.x1 - box.x0) > 4 && Math.abs(box.y1 - box.y0) > 4) applyBoxSelect(box, e.ctrlKey || e.metaKey);
      else draw();
      return;
    }
    if (d.mode === 'handle'){ handleDragEnd(); return; }
  });
  cv.addEventListener('pointercancel', () => {
    if (VP.drag && VP.drag.mode === 'handle') handleDragEnd();
    VP.drag = null; VP.box = null; draw();
  });
  cv.addEventListener('wheel', e => {
    e.preventDefault();
    VP.dist = clamp(VP.dist * Math.exp(e.deltaY * 0.0012), 8, 62);
    hideHover();
    draw();
  }, { passive:false });
  cv.addEventListener('dblclick', e => {
    const rect = cv.getBoundingClientRect();
    const hit = pickAt(e.clientX - rect.left, e.clientY - rect.top);
    if (hit){ selectOnly(hit.id); focusSelected(true); }
  });
  cv.addEventListener('contextmenu', e => {
    e.preventDefault();
    if (VP.suppressCtx){ VP.suppressCtx = false; return; }
    if (VP.drag) return;
    const rect = cv.getBoundingClientRect();
    const hit = pickAt(e.clientX - rect.left, e.clientY - rect.top);
    if (hit){
      if (!S.sel.includes(hit.id)) selectOnly(hit.id);
      openObjMenu(hit.id, e.clientX, e.clientY);
    } else {
      popMenu(viewMenuItems(), e.clientX, e.clientY);
    }
  });
  cv.addEventListener('pointerleave', () => { if (!VP.drag) hideHover(); });
}

/* ---------- view actions ---------- */
function viewMenuItems(){
  return [
    { head:'视图' },
    { label:'全景 · 适配全部对象', icon:'home', kbd:'Home', fn:() => handleVpAct('home') },
    { label:'聚焦所选', icon:'focus', kbd:'F', fn:() => focusSelected() },
    { label:'正面视图', icon:'front', kbd:'', fn:() => handleVpAct('front') },
    { sep:true },
    { label:'隔离选区', icon:'isolate', kbd:'I', radio:true, on: isolateActive(), fn: toggleIsolate },
    { label:'块包络', icon:'cube', kbd:'B', radio:true, on: S.envelope, fn: toggleEnvelope },
    { sep:true },
    { label:'准备视图', kbd:'1', radio:true, on: S.view === 'prepare', fn: () => setView('prepare') },
    { label:'一级预览', kbd:'2', radio:true, on: S.view === 'L1', fn: () => setView('L1') },
    { label:'二级预览', kbd:'3', radio:true, on: S.view === 'L2', fn: () => setView('L2') },
    { sep:true },
    { label:'专注模式', icon:'focus', kbd:'\\', fn: () => toggleFocus(true) },
    { label:'键位帮助', icon:'keyboard', kbd:'?', fn: openKeyHelp }
  ];
}
function handleVpAct(act, el){
  switch (act){
    case 'home': animateCam({ yaw: 0.62, pitch: 0.52, dist: 31, target: [0, 1.7, 0] }); break;
    case 'front': animateCam({ yaw: 0.0001, pitch: 0.10, dist: 27, target: [0, 1.9, 0] }); break;
    case 'focus': focusSelected(); break;
    case 'isolate': toggleIsolate(); break;
    case 'observe': openObserveMenu(el); break;
    case 'keys': openKeyHelp(); break;
    case 'viewmenu': popAt(el, viewMenuItems(), { alignRight:true }); break;
    case 'reslice': resliceCurrent(); break;
    case 'relocate': relocateDlg(); break;
  }
}
function openObserveMenu(anchor){
  const id = (S.primary && !isDeleted(S.primary)) ? S.primary : (S.sel[0] || 'attn.2');
  const curExp = Number(resolveVal(id, 'exposure')) || 1;
  const items = [
    { head:'屏幕曝光（仅显示）' },
    ...([['0.8','柔和 · 0.8'],['1.0','标准 · 1.0'],['1.25','提亮 · 1.25'],['1.5','增亮 · 1.5']].map(p => ({ label:p[1], radio:true, on: Math.abs(curExp - parseFloat(p[0])) < 0.03, fn: () => applyDisplayParam('exposure', parseFloat(p[0])) }))),
    { sep:true },
    { head:'显示精度' },
    ...(['粗','标准','精细'].map(v => ({ label:v, radio:true, on: resolveVal(id, 'precision') === v, fn: () => applyDisplayParam('precision', v) }))),
    { sep:true },
    { head:'显示点上限' },
    ...(['256','512','1024','2048','不限制'].map(v => ({ label:v + (v === '不限制' ? '' : ' 点'), radio:true, on: String(resolveVal(id, 'pointCap')) === v, fn: () => applyDisplayParam('pointCap', v) }))),
    { sep:true },
    { label:'隔离选区', icon:'isolate', radio:true, on: isolateActive(), fn: () => { closePoppers(); toggleIsolate(); } }
  ];
  popAt(anchor, items, { alignRight:true });
}
function applyDisplayParam(key, val){
  const f = FIELD_BY_KEY[key];
  const ids = selTargets().length ? selTargets() : [S.primary || 'attn.2'];
  applyFieldChange(ids, f, val, '显示 · ' + f.label);
  toast('显示设置已更新 · 仅影响视口显示，不改动数据', 'info');
}
function toggleEnvelope(){
  S.envelope = !S.envelope;
  syncToolbar(); renderVpChrome(); renderStatus(); renderDock(); draw();
}
function toggleIsolate(){
  const ids = selTargets();
  if (!ids.length){ toast('先在文件树或视口中选择对象', 'info'); return; }
  const cur = !!resolveVal(S.primary || ids[0], 'isolate');
  closePoppers();
  applyFieldChange(ids, FIELD_BY_KEY['isolate'], !cur, (!cur ? '开启' : '关闭') + '隔离选区');
}
function toggleFocus(on){
  S.focusMode = !!on;
  $('#app').classList.toggle('focus-mode', S.focusMode);
  syncToolbar();
  setTimeout(() => { resizeVp(); draw(); }, 30);
}
function setView(v){
  if (S.view === v) return;
  S.view = v;
  syncToolbar(); renderVpChrome(); renderStatus(); draw();
}
