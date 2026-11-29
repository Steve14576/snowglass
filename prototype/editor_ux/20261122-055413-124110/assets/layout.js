/* 从旧编辑器逐字提取的4.2配方，仅在独立副本调用。 */
window.SnowLayout=(topo,config={})=>{
const P={widthMode:'equal',squash:.55,depth:6.2,layerGap:0,vision:true,scale:1,...config};
const assembly=new THREE.Matrix4(),manuals={},blockById=Object.fromEntries(topo.blocks.map(b=>[b.id,b]));
const RECIPE = Object.freeze({mixerStart:-9.2,mixerWidth:7.8,mixerGap:.28,ffnStart:.4,ffnWidth:9.6,ffnGap:.32,
  norm1X:-10.2,norm2X:-.55,normWidth:.65,headWidth:14,visionX:23.5});
function groupWidths(total, items, gap) {
  const available = total - gap * (items.length - 1);
  const sum = items.reduce((n,b) => n + (b.params || 0), 0);
  return items.map(b => available * (P.widthMode === "params" && sum ? b.params / sum : 1 / items.length));
}
function boundsOf(solids) {
  const box = new THREE.Box3(); solids.forEach(s => s.corners.forEach(v => box.expandByPoint(v)));
  return box;
}

function layout() {
  const solids = [], warns = [], slots = [];
  const c = topo.model, sq = P.squash, fix = c.n_layers > 45 ? .72 : 1;
  const h = .72 * sq * fix, pitch = 1.17 * sq * fix, H = c.n_layers * pitch, depth = P.depth;
  const global = assembly.clone().multiply(new THREE.Matrix4().makeScale(P.scale,P.scale,P.scale));
  // 多塔：encoder / decoder 各成列，块 id 前缀 E/D 决定左右。
  // 单塔架构的 id 不带这两个前缀，shift 恒为 0，与以前完全一致。
  const towerShift = id => /^E\d\d\./.test(id) ? -12 : /^D\d\d\./.test(id) ? 12 : 0;
  function add(b, center, dims, kind = "block") {
    if (!b) return;
    const cx = center[0] + towerShift(b.id);
    const size = dims.map((v,i) => Math.max(.0001, v - (i < 2 ? P.layerGap : 0)));
    if (dims[0] <= P.layerGap || dims[1] <= P.layerGap) warns.push(b.id + " 间隙已大于块尺寸，仅保留最小数学厚度");
    const anchor = global.clone().multiply(new THREE.Matrix4().makeTranslation(cx, center[1], center[2]));
    const matrix = anchor.clone().multiply(new THREE.Matrix4().fromArray(manuals[b.id] || new THREE.Matrix4().toArray()))
      .multiply(new THREE.Matrix4().makeScale(...size));
    const corners = []; for (const x of [-.5,.5]) for (const y of [-.5,.5]) for (const z of [-.5,.5])
      corners.push(new THREE.Vector3(x,y,z).applyMatrix4(matrix));
    const box = new THREE.Box3().setFromPoints(corners), lengths = [0,1,2].map(i => new THREE.Vector3().setFromMatrixColumn(matrix,i).length());
    solids.push({id:b.id,kind,block:b,role:b.role,slot:{center: [cx, center[1], center[2]],size:dims.slice()},size:lengths,
      localSize:size,anchor,matrix,corners,box,center:new THREE.Vector3().setFromMatrixPosition(matrix),
      x0:box.min.x,x1:box.max.x,y0:box.min.y,y1:box.max.y,z0:box.min.z,z1:box.max.z});
    slots.push({corners:corners.map(v=>v.clone())});
  }
  function group(items,start,width,gap,y) {
    items.sort((a,b)=>a.order-b.order); let cursor = start;
    groupWidths(width,items,gap).forEach((w,i)=>{add(items[i],[cursor+w/2,y,0],[w,h,depth]);cursor += w+gap;});
  }
  const headH = Math.max(1.4,2.5*sq);
  // 没有 ffn 槽位的架构（如 Mamba-1）只有左半边柱体（norm1 + mixer），
  // 起止块如果仍按 x=0 居中，整个模型看起来就“歪”在左侧。
  const hasFFN = topo.blocks.some(b => b.slot === "ffn");
  const CX = hasFFN ? 0 : (RECIPE.norm1X + RECIPE.mixerStart + RECIPE.mixerWidth) / 2;
  // 拓扑不是 Qwen 的四槽（未知架构走 generic 配方）时，不假设每层有几块：
  // 行=层，列=该层内按 slot 名排序的块；无层的块（embedding / 输出）单独一行放下方。
  if (!topo.blocks.some(b => b.slot === "mixer")) {
    const byLayer = new Map(), ends = [];
    for (const b of topo.blocks) {
      if (Number.isInteger(b.layer)) {
        if (!byLayer.has(b.layer)) byLayer.set(b.layer, []);
        byLayer.get(b.layer).push(b);
      } else ends.push(b);
    }
    const keys = [...byLayer.keys()].sort((a, b) => a - b);
    const rows = Math.max(1, keys.length);
    const cols = Math.max(1, ...keys.map(k => byLayer.get(k).length));
    const gapX = .5, blockW = Math.min(4.5, (26 - gapX * (cols - 1)) / cols);
    const gpitch = Math.max(.9, 18 / rows), gH = rows * gpitch;
    keys.forEach((key, i) => {
      const y = -gH / 2 + (i + .5) * gpitch;
      const items = byLayer.get(key).slice().sort((a, b) => String(a.slot).localeCompare(String(b.slot)));
      const width = items.length * blockW + Math.max(0, items.length - 1) * gapX;
      items.forEach((b, j) => add(b, [-width / 2 + j * (blockW + gapX) + blockW / 2, y, 0],
        [blockW, Math.min(1.1, gpitch * .66), depth]));
    });
    if (ends.length) {
      const ew = Math.min(12, (26 - gapX * (ends.length - 1)) / ends.length);
      const etotal = ends.length * ew + (ends.length - 1) * gapX;
      ends.sort((a, b) => String(a.id).localeCompare(String(b.id)));
      ends.forEach((b, j) => add(b, [-etotal / 2 + j * (ew + gapX) + ew / 2, -gH / 2 - 2.4, 0], [ew, 1.3, depth]));
    }
    return finish(gH, gpitch);
  }
  add(blockById.embed,[CX,-H/2-headH/2-1.2,0],[14,headH,depth*1.15]);
  for (let i=0;i<c.n_layers;i++) {
    const y = -H/2+(i+.5)*pitch, items = topo.blocks.filter(b=>b.layer===i);
    // 表里声明了 seq 就按声明的顺序排（post-norm 的 bert 需要：attn → LN → ffn → LN）；
    // 没声明就走原来固定的四槽位置，与以前完全一致。
    if (items.some(b=>Number.isInteger(b.seq))) {
      const cols=["norm1","mixer","norm2","ffn"]
        .map(slot=>({slot, mine:items.filter(b=>b.slot===slot)}))
        .filter(col=>col.mine.length)
        .map(col=>({...col, seq:Math.min(...col.mine.map(b=>b.seq))}))
        .sort((a,b)=>a.seq-b.seq);
      let cursor=-10.5;
      for (const col of cols) {
        const w = col.slot==="mixer" ? RECIPE.mixerWidth
                : col.slot==="ffn" ? RECIPE.ffnWidth : RECIPE.normWidth;
        const gap = col.slot==="ffn" ? RECIPE.ffnGap : RECIPE.mixerGap;
        if (col.slot==="mixer" || col.slot==="ffn") group(col.mine, cursor, w, gap, y);
        else add(col.mine[0], [cursor+w/2, y, 0], [w, h, depth*.6]);
        cursor += w + gap;
      }
      continue;
    }
    add(items.find(b=>b.slot==="norm1"),[-10.2,y,0],[.65,h,depth*.6]);
    group(items.filter(b=>b.slot==="mixer"),RECIPE.mixerStart,RECIPE.mixerWidth,RECIPE.mixerGap,y);
    add(items.find(b=>b.slot==="norm2"),[-.55,y,0],[.65,h,depth*.6]);
    group(items.filter(b=>b.slot==="ffn"),RECIPE.ffnStart,RECIPE.ffnWidth,RECIPE.ffnGap,y);
  }
  add(blockById.final_norm,[CX,H/2+.85,0],[6.5,Math.max(.4,.6*sq),depth*.6]);
  add(blockById.lm_head,[CX,H/2+headH/2+1.8,0],[14,headH,depth*1.15]);
  if(topo.geometry_only.some(b=>b.id==="mtp")) add({id:"mtp",role:"mtp",label:"MTP · 权重未收录",tensors:[],params:0},
    [10.5,H/2+headH/2+1.8,0],[4.2,headH*.85,depth*.9],"mtp");
  if(P.vision&&c.vision_layers) {
    const x=RECIPE.visionX, vp=Math.max(.65,H*.85/c.vision_layers), vh=vp*.62, span=c.vision_layers*vp;
    add(blockById["V.patch"],[x,-span/2-1.4,0],[8.2,Math.max(1.1,1.7*sq),depth*.9]);
    add(blockById["V.merger"],[x,span/2+1.5,0],[8.5,Math.max(1.2,1.9*sq),depth*.95]);
    for(let i=0;i<c.vision_layers;i++) {
      const y=-span/2+(i+.5)*vp, tag="V"+String(i).padStart(2,"0");
      [["norm1",-4.5,.45,.5],["attn",-2.1,3.6,.85],["norm2",.3,.45,.5],["mlp",2.9,4,.85]].forEach(([slot,dx,w,d])=>
        add(blockById[tag+"."+slot],[x+dx,y,0],[w,vh,depth*d]));
    }
  }
  // 槽位尺度独立于间隙；实际外沿可内缩，不推动邻居或改层节距。
  // 抽成函数是因为通用排布分支要提前返回，两路必须用同一套收尾计算。
  function finish(H, pitch) {
    const slotBounds = new THREE.Box3(); solids.forEach(s=>{
      const slotM=s.anchor.clone().multiply(new THREE.Matrix4().makeScale(...s.slot.size));
      for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5])slotBounds.expandByPoint(new THREE.Vector3(x,y,z).applyMatrix4(slotM));
    });
    return {solids,warns,H,pitch,bounds:boundsOf(solids),slotBounds,overlaps:[]};
  }
  // 未被四槽覆盖的块（顶层杂项头、或 generic 分组剩下的）：平铺在底部一排，
  // 与柱体明确分开。以前排在右侧一列，视觉上会冒充第二根塔——那是在骗人：
  // 它既不是一层，也不是一个塔，只是一些没找到位置的头。
  const placed = new Set(solids.map(s => s.id));
  const rest = topo.blocks.filter(b => !placed.has(b.id));
  if (rest.length) {
    const gapX = .6;
    const ew = Math.min(4.2, (26 - gapX * (rest.length - 1)) / rest.length);
    const etotal = rest.length * ew + (rest.length - 1) * gapX;
    rest.sort((a, b) => String(a.id).localeCompare(String(b.id)));
    rest.forEach((b, i) => add(b, [-etotal / 2 + i * (ew + gapX) + ew / 2, -H / 2 - 4.2, 0],
      [ew, 1.1, depth * .7]));
    warns.push(rest.length + ' 个块未归入四槽，已平铺在底部（不属于柱体）：' +
      rest.map(b => b.id).slice(0, 4).join('、') + '…');
  }
  return finish(H, pitch);
}

/* ============================================================
   几何量：框与壳的有效厚度（块太小会被收窄）、每块的内部体积
   与点数无关，只由毫米尺寸和两个厚度参数决定
   ============================================================ */

return UXCoordinates.layout(layout());
};
