'use strict';
/* ============================================================
   0. HELPERS
   ============================================================ */
const $  = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const clone = v => JSON.parse(JSON.stringify(v));
const fmt = n => Number(n).toLocaleString('en-US');
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fx = (n, d) => (Math.round(n * Math.pow(10, d === undefined ? 2 : d)) / Math.pow(10, d === undefined ? 2 : d)).toString();
const DEG = Math.PI / 180;

const IC = {
  chevD:'<path d="M4 6l4 4 4-4"/>',
  chevR:'<path d="M6 4l4 4-4 4"/>',
  search:'<circle cx="7" cy="7" r="4.2"/><path d="M10.2 10.2L14 14"/>',
  refresh:'<path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9"/><path d="M13.6 2.6v2.6h-2.6"/>',
  folder:'<path d="M1.8 4.2h4.1l1.5 1.6h6.8v7.2a.9.9 0 0 1-.9.9H2.7a.9.9 0 0 1-.9-.9z"/>',
  save:'<path d="M2.5 2.5h8.3l2.7 2.8v8.2H2.5z"/><path d="M5 2.5v3.6h5.2V2.5M5 13.5V9.4h6v4.1"/>',
  x:'<path d="M4 4l8 8M12 4l-8 8"/>',
  check:'<path d="M3 8.6l3.2 3.2L13 4.6"/>',
  warn:'<path d="M8 2.2l6.2 11H1.8z"/><path d="M8 6.4v3.4M8 11.6v.2"/>',
  info:'<circle cx="8" cy="8" r="6"/><path d="M8 7.2v3.6M8 5v.2"/>',
  plus:'<path d="M8 3v10M3 8h10"/>',
  group:'<rect x="2.2" y="2.2" width="6.4" height="6.4" rx="1"/><rect x="7.4" y="7.4" width="6.4" height="6.4" rx="1"/>',
  ungroup:'<rect x="2" y="2" width="5.4" height="5.4" rx="1"/><rect x="8.6" y="8.6" width="5.4" height="5.4" rx="1"/><path d="M10 3l3 3M13 3l-3 3" stroke-width="1.2"/>',
  ungroupKeep:'<rect x="2" y="2" width="5.4" height="5.4" rx="1"/><rect x="8.6" y="8.6" width="5.4" height="5.4" rx="1"/><path d="M3.4 10.2l2.6 2.6M6 10.2L3.4 12.8" stroke-width="1.2"/>',
  trash:'<path d="M2.6 4.2h10.8M6 4.2V2.8h4v1.4M4 4.2l.6 9h6.8l.6-9M6.6 6.8v4M9.4 6.8v4"/>',
  eye:'<path d="M1.6 8s2.4-4.2 6.4-4.2S14.4 8 14.4 8s-2.4 4.2-6.4 4.2S1.6 8 1.6 8z"/><circle cx="8" cy="8" r="1.9"/>',
  eyeOff:'<path d="M1.6 8s2.4-4.2 6.4-4.2S14.4 8 14.4 8s-2.4 4.2-6.4 4.2S1.6 8 1.6 8z"/><path d="M2.4 2.4l11.2 11.2"/>',
  focus:'<path d="M2.2 5.6V2.2h3.4M10.4 2.2h3.4v3.4M13.8 10.4v3.4h-3.4M5.6 13.8H2.2v-3.4"/><circle cx="8" cy="8" r="2"/>',
  home:'<path d="M2.4 7.4L8 2.4l5.6 5v6.2h-3.8V9.8H6.2v3.8H2.4z"/>',
  front:'<rect x="3.4" y="3.4" width="9.2" height="9.2" rx="1"/><path d="M8 1.4v2M8 12.6v2M1.4 8h2M12.6 8h2"/>',
  isolate:'<rect x="2" y="2" width="12" height="12" rx="1.6"/><rect x="5.2" y="5.2" width="5.6" height="5.6" rx=".8" fill="currentColor" fill-opacity=".28"/>',
  sliders:'<path d="M2 4.4h6M11 4.4h3M2 11.6h3M8 11.6h6"/><circle cx="9.5" cy="4.4" r="1.5"/><circle cx="6.5" cy="11.6" r="1.5"/>',
  keyboard:'<rect x="1.4" y="3.6" width="13.2" height="8.8" rx="1.4"/><path d="M3.6 6.2h.2M6 6.2h.2M8.4 6.2h.2M10.8 6.2h.2M3.6 8.4h.2M12.4 6.2h.2M5 10h6"/>',
  move:'<path d="M8 1.8v12.4M1.8 8h12.4"/><path d="M8 1.8L6.2 3.6M8 1.8l1.8 1.8M8 14.2l-1.8-1.8M8 14.2l1.8-1.8M1.8 8l1.8-1.8M1.8 8l1.8 1.8M14.2 8l-1.8-1.8M14.2 8l-1.8 1.8"/>',
  rotate:'<path d="M13.2 8A5.2 5.2 0 1 1 11 3.6"/><path d="M11.4 1.6v2.4h-2.4"/><circle cx="8" cy="8" r="1.1"/>',
  scale:'<path d="M2.4 2.4h4.2M2.4 2.4v4.2M13.6 13.6h-4.2M13.6 13.6v-4.2M2.4 2.4l11.2 11.2"/>',
  off:'<circle cx="8" cy="8" r="5.6" stroke-dasharray="2.6 2.2"/>',
  undo:'<path d="M5.6 2.6L2.6 5.6l3 3"/><path d="M2.6 5.6h6.6a4 4 0 0 1 0 8H6.2"/>',
  redo:'<path d="M10.4 2.6l3 3-3 3"/><path d="M13.4 5.6H6.8a4 4 0 0 0 0 8h3"/>',
  report:'<path d="M4 1.8h5.6l2.6 2.6v9.8H4z"/><path d="M9.4 1.8v2.8h2.8M6 8h4M6 10.4h4M6 12.4h2.4"/>',
  export:'<path d="M8 10.2V2.2M5 5l3-3 3 3"/><path d="M2.6 9.4v3.4a.9.9 0 0 0 .9.9h9a.9.9 0 0 0 .9-.9V9.4"/>',
  download:'<path d="M8 2.2v8M5 7.4l3 3 3-3"/><path d="M2.6 11.6v1.2a.9.9 0 0 0 .9.9h9a.9.9 0 0 0 .9-.9v-1.2"/>',
  slice:'<path d="M2.2 4.4h11.6M2.2 8h11.6M2.2 11.6h11.6"/><path d="M5.2 2.6v2.6M9.2 6.2v2.6M10.8 9.8v2.6" stroke-width="1.8"/>',
  lock:'<rect x="3.2" y="7" width="9.6" height="6.6" rx="1.2"/><path d="M5.2 7V5.2a2.8 2.8 0 0 1 5.6 0V7"/>',
  unlock:'<rect x="3.2" y="7" width="9.6" height="6.6" rx="1.2"/><path d="M5.2 7V5.2a2.8 2.8 0 0 1 5.4-1"/>',
  reset:'<path d="M3.2 8a4.8 4.8 0 1 0 1.4-3.4"/><path d="M2.4 2.6l.4 2.6 2.6-.6"/>',
  locate:'<circle cx="8" cy="8" r="3.4"/><path d="M8 1.4v2.4M8 12.2v2.4M1.4 8h2.4M12.2 8h2.4"/><circle cx="8" cy="8" r=".8" fill="currentColor"/>',
  help:'<circle cx="8" cy="8" r="6"/><path d="M6.2 6.2a1.9 1.9 0 1 1 2.9 1.6c-.7.4-1.1.8-1.1 1.6M8 11.6v.2"/>',
  cube:'<path d="M8 1.8l5.4 3v6.4L8 14.2l-5.4-3V4.8z"/><path d="M2.6 4.8L8 7.8l5.4-3M8 7.8v6.4"/>',
  sphere:'<circle cx="8" cy="8" r="5.8"/><ellipse cx="8" cy="8" rx="5.8" ry="2.2"/><path d="M8 2.2v11.6"/>',
  text:'<path d="M3 3.4h10M8 3.4v9.8M6.2 13.2h3.6"/>',
  weight:'<rect x="2.4" y="2.4" width="4" height="4" rx=".6"/><rect x="9.6" y="2.4" width="4" height="4" rx=".6"/><rect x="2.4" y="9.6" width="4" height="4" rx=".6"/><rect x="9.6" y="9.6" width="4" height="4" rx=".6" fill="currentColor" fill-opacity=".3"/>',
  layers:'<path d="M8 2l6 3.2L8 8.4 2 5.2z"/><path d="M2 8.2l6 3.2 6-3.2M2 11l6 3.2 6-3.2"/>',
  file:'<path d="M4 1.8h5.6l2.6 2.6v9.8H4z"/><path d="M9.4 1.8v2.8h2.8"/>',
  arrowR:'<path d="M2.6 8h10.4M9.4 4.4L13 8l-3.6 3.6"/>',
  edit:'<path d="M10.6 2.6l2.8 2.8-7.4 7.4-3.4.6.6-3.4z"/><path d="M9 4.2l2.8 2.8"/>',
  more:'<circle cx="3.4" cy="8" r="1"/><circle cx="8" cy="8" r="1"/><circle cx="12.6" cy="8" r="1"/>',
  play:'<path d="M4.4 2.6l8.6 5.4-8.6 5.4z"/>',
  cancel:'<circle cx="8" cy="8" r="6"/><path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4"/>',
  collapse:'<path d="M3 8h10"/>',
  external:'<path d="M9.4 2.4h4.2v4.2M13.6 2.4L7.4 8.6"/><path d="M12 9.4v3.2a1 1 0 0 1-1 1H3.4a1 1 0 0 1-1-1V4.9a1 1 0 0 1 1-1h3.2"/>',
  link:'<path d="M6.6 9.4a2.8 2.8 0 0 0 4 0l2-2a2.8 2.8 0 0 0-4-4l-1 1"/><path d="M9.4 6.6a2.8 2.8 0 0 0-4 0l-2 2a2.8 2.8 0 0 0 4 4l1-1"/>',
  unlink:'<path d="M6.6 9.4a2.8 2.8 0 0 0 4 0l.9-.9M9.4 6.6a2.8 2.8 0 0 0-2.6-.7"/><path d="M3.4 12.6l1-1M12.6 3.4l-1 1M2.6 7.4l1.6.5M13.4 8.6l-1.6-.5M7.4 13.4l.5-1.6M8.6 2.6l-.5 1.6"/>',
  dot:'<circle cx="8" cy="8" r="3" fill="currentColor" stroke="none"/>'
};
function ic(n, cls){ return '<svg class="ic '+(cls||'')+'" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(IC[n]||'')+'</svg>'; }

/* ============================================================
   1. PARAMETER SCHEMA (two-layer tab system)
   ============================================================ */
const CATS = {
  space:  { name:'空间与排布', code:'A · SPACE' },
  m2d:    { name:'模型到数据', code:'B · MODEL→DATA' },
  d2g:    { name:'数据到灰度', code:'C · DATA→GRAY' },
  filter: { name:'位置筛选',   code:'D · FILTER' },
  cell:   { name:'cell 尺寸',  code:'E · CELL' },
  g2m:    { name:'灰度到加工', code:'F · GRAY→TOOL' },
  frame:  { name:'框壳与文字', code:'G · FRAME·TEXT' },
  display:{ name:'显示与参照', code:'H · DISPLAY' },
  result: { name:'结果与边界', code:'I · RESULT' },
  blank:  { name:'毛坯',       code:'J · BLANK' }
};
const VIEW_CATS = {
  all: ['space','m2d','d2g','filter','cell','g2m','frame','display','result','blank'],
  l1:  ['m2d','result'],
  l2:  ['d2g','filter','g2m','frame','display','result']
};
const VIEW_NAME = { all:'通用', l1:'一级 Critical', l2:'二级 Critical' };

// applies: 'all' 任意作用域 | 'obj' 非组对象 | 'text' 含文字对象 | 'blank' 含毛坯对象 | 'group' 含组
const FIELDS = [
  /* ---- space ---- */
  { key:'offset', cat:'space', label:'偏移 XYZ', type:'xyz', unit:'mm', eff:'instant', def:[0,0,0], step:0.1, applies:'all', tip:'相对局部零点的平移量。' },
  { key:'rot', cat:'space', label:'旋转 XYZ', type:'xyz', unit:'°', eff:'instant', def:[0,0,0], step:1, applies:'all', tip:'欧拉角旋转，单位度。' },
  { key:'scale', cat:'space', label:'缩放 XYZ', type:'xyz', unit:'×', eff:'instant', def:[1,1,1], step:0.01, applies:'all', tip:'相对对象自身中心的缩放。' },
  { key:'centerMode', cat:'space', label:'中心模式', type:'select', eff:'instant', def:'总体中心', opts:['总体中心','各自中心'], applies:'all', tip:'多个对象时按总体包围盒还是各自中心对齐。' },
  { key:'worldRead', cat:'space', label:'世界读数', type:'world', eff:'instant', applies:'obj', tip:'由偏移 / 旋转 / 缩放推导出的世界坐标读数。' },
  { key:'gap', cat:'space', label:'排布配方 · 间隙', type:'num', unit:'mm', eff:'L1', def:1.6, min:0, max:20, step:0.1, applies:'group', tip:'组内成员之间的排布间隙。' },
  { key:'groupWidth', cat:'space', label:'排布配方 · 宽度', type:'select', eff:'L1', def:'同组等宽', opts:['同组等宽','按参数规模'], applies:'group', tip:'组内成员等宽排列或按参数量分配宽度。' },
  { key:'groupComp', cat:'space', label:'排布配方 · 纵向压缩', type:'slider', unit:'%', eff:'L1', def:12, min:0, max:100, step:1, applies:'group', tip:'纵向压缩比例。' },
  { key:'groupDepth', cat:'space', label:'排布配方 · 基础深度', type:'num', unit:'mm', eff:'L1', def:4.0, min:0, max:60, step:0.1, applies:'group', tip:'排布的基础深度。' },
  /* ---- m2d ---- */
  { key:'cellsXYZ', cat:'m2d', label:'局部格数 XYZ', type:'xyz', unit:'格', eff:'L1', def:[24,8,18], step:1, int:true, applies:'obj', tip:'一级统计在每个局部轴向上划分的 cell 数量。' },
  { key:'statSource', cat:'m2d', label:'统计来源', type:'select', eff:'L1', def:'绝对均值', opts:['绝对均值','均方根','峰值'], applies:'obj', tip:'每个 cell 内汇总权重的方式。' },
  { key:'numConv', cat:'m2d', label:'数值约定', type:'select', eff:'L1', def:'GGUF 块量化', opts:['GGUF 块量化','HF 浮点权重','自动识别'], applies:'obj', tip:'读取数值时采用的约定。' },
  { key:'extraDiag', cat:'m2d', label:'额外诊断', type:'toggle', eff:'L1', def:false, applies:'obj', tip:'记录额外诊断信息（耗时略增）。' },
  /* ---- d2g ---- */
  { key:'window', cat:'d2g', label:'输入窗口（下限 / 上限）', type:'range', eff:'L2', def:[0.02,0.98], min:0, max:1, step:0.01, applies:'obj', tip:'输入统计值进入映射前的裁剪窗口。' },
  { key:'blackEnd', cat:'d2g', label:'黑端', type:'num', eff:'L2', def:0.04, min:0, max:1, step:0.01, applies:'obj', tip:'映射输出的黑端灰度。' },
  { key:'whiteEnd', cat:'d2g', label:'白端', type:'num', eff:'L2', def:0.96, min:0, max:1, step:0.01, applies:'obj', tip:'映射输出的白端灰度。' },
  { key:'curve', cat:'d2g', label:'灰度曲线（非单调 · 5 点）', type:'curve', eff:'L2', def:[[0,0],[0.25,0.22],[0.5,0.78],[0.72,0.52],[1,1]], applies:'obj', tip:'拖动控制点编辑非单调多点曲线；双击空白处可追加点。' },
  /* ---- filter ---- */
  { key:'filterEnable', cat:'filter', label:'启用位置筛选', type:'toggle', eff:'L2', def:false, applies:'obj', tip:'开启后低于门槛的 cell 不参与二级离散化。' },
  { key:'filterThr', cat:'filter', label:'门槛', type:'slider', unit:'', eff:'L2', def:0.08, min:0, max:1, step:0.01, applies:'obj', tip:'映射后灰度低于该值的 cell 被筛除。' },
  /* ---- cell ---- */
  { key:'cellSize', cat:'cell', label:'a / b / c（X / Y / Z）', type:'xyz', unit:'mm', eff:'L1', def:[0.62,0.48,0.62], step:0.01, applies:'obj', tip:'cell 在对象局部 X / Y / Z 方向的尺寸，依次记为 a / b / c。' },
  /* ---- g2m ---- */
  { key:'encoding', cat:'g2m', label:'二级编码', type:'select', eff:'L2', def:'径向', opts:['径向','二进制','实心'], applies:'obj', tip:'二级离散化的编码方式。' },
  { key:'subcell', cat:'g2m', label:'subcell i / j / k', type:'xyz', unit:'', eff:'L2', def:[2,2,2], step:1, int:true, min:1, max:4, applies:'obj', tip:'每个 cell 沿 i / j / k 三个方向划分的 subcell 数。' },
  { key:'solidShape', cat:'g2m', label:'实心形状', type:'select', eff:'L2', def:'椭球', opts:['长方体','椭球'], applies:'obj', tip:'「实心」编码下实体填充的形状。' },
  { key:'solidSub', cat:'g2m', label:'椭球细分', type:'select', eff:'L2', def:'中 (2)', opts:['低 (1)','中 (2)','高 (3)'], applies:'obj', tip:'实心椭球的分面细分档位。' },
  { key:'toolPitch', cat:'g2m', label:'机台参照 · 点距', type:'num', unit:'mm', eff:'instant', def:0.14, min:0.02, max:2, step:0.01, applies:'obj', tip:'打点加工的最小点间距，用于导出前核验。' },
  { key:'toolDia', cat:'g2m', label:'机台参照 · 点径', type:'num', unit:'mm', eff:'instant', def:0.09, min:0.01, max:2, step:0.01, applies:'obj', tip:'激光打点的有效点径。' },
  { key:'toolSpeed', cat:'g2m', label:'机台参照 · 打点速度', type:'num', unit:'点/秒', eff:'instant', def:38, min:1, max:500, step:1, applies:'obj', tip:'打点速度，用于估算加工耗时。' },
  /* ---- frame ---- */
  { key:'frameThk', cat:'frame', label:'框厚度', type:'num', unit:'mm', eff:'L2', def:0.30, min:0, max:5, step:0.01, applies:'obj', tip:'每个 cell 外框的厚度。' },
  { key:'frameGray', cat:'frame', label:'框灰度', type:'num', unit:'', eff:'L2', def:0.86, min:0, max:1, step:0.01, applies:'obj', tip:'外框的灰度值。' },
  { key:'shellThk', cat:'frame', label:'壳厚度 · 包络壳', type:'num', unit:'mm', eff:'L2', def:0.45, min:0, max:10, step:0.01, applies:'obj', tip:'对象外包络壳的厚度。' },
  { key:'shellGray', cat:'frame', label:'壳灰度', type:'num', unit:'', eff:'L2', def:0.32, min:0, max:1, step:0.01, applies:'obj', tip:'外包络壳的灰度值。' },
  { key:'font', cat:'frame', label:'字体', type:'select', eff:'L2', def:'等宽工程体', opts:['等宽工程体','思源黑体','宋体'], applies:'text', tip:'文字对象使用的字体。' },
  { key:'fontSize', cat:'frame', label:'统一字号', type:'num', unit:'mm', eff:'L2', def:3.2, min:0.5, max:20, step:0.1, applies:'text', tip:'文字的统一字号。' },
  { key:'textThk', cat:'frame', label:'厚度', type:'num', unit:'mm', eff:'L2', def:0.8, min:0.1, max:8, step:0.1, applies:'text', tip:'文字雕刻/打点的厚度。' },
  { key:'textGray', cat:'frame', label:'灰度', type:'num', unit:'', eff:'L2', def:0.92, min:0, max:1, step:0.01, applies:'text', tip:'文字的灰度值。' },
  { key:'align', cat:'frame', label:'对齐', type:'select', eff:'L2', def:'居中', opts:['左','居中','右'], applies:'text', tip:'文字相对锚点的对齐方式。' },
  { key:'sourceFollow', cat:'frame', label:'源跟随', type:'toggle', eff:'L2', def:true, applies:'text', tip:'文字跟随源对象移动；解绑后保持当前位置与内容。' },
  { key:'labelAxis', cat:'frame', label:'标签生成 · 排列轴', type:'select', eff:'L2', def:'X', opts:['X','Y','Z'], applies:'text', tip:'自动生成的标签沿哪个轴排列。' },
  { key:'labelAgg', cat:'frame', label:'标签生成 · 聚合方式', type:'select', eff:'L2', def:'均值', opts:['均值','最大','求和'], applies:'text', tip:'标签文本所展示的聚合方式。' },
  { key:'labelSide', cat:'frame', label:'标签生成 · 放置侧', type:'select', eff:'L2', def:'上', opts:['上','下','左','右'], applies:'text', tip:'标签相对对象放置在哪一侧。' },
  { key:'labelGap', cat:'frame', label:'标签生成 · 间距', type:'num', unit:'mm', eff:'L2', def:1.4, min:0, max:40, step:0.1, applies:'text', tip:'标签与对象之间的间距。' },
  /* ---- display ---- */
  { key:'exposure', cat:'display', label:'曝光', type:'slider', unit:'', eff:'instant', def:1.0, min:0.5, max:1.8, step:0.01, applies:'all', tip:'仅影响视口屏幕曝光，不改动数据。' },
  { key:'precision', cat:'display', label:'显示精度', type:'select', eff:'instant', def:'标准', opts:['粗','标准','精细'], applies:'all', tip:'仅影响视口渲染的采样密度，不改动切片结果。' },
  { key:'pointCap', cat:'display', label:'显示点上限', type:'select', eff:'instant', def:'1024', opts:['256','512','1024','2048','不限制'], applies:'all', tip:'二级预览中最多绘制的 subcell 点数，仅影响显示。' },
  { key:'isolate', cat:'display', label:'隔离选区', type:'toggle', eff:'instant', def:false, applies:'all', tip:'仅突出显示当前选择，其余对象淡出。' },
  /* ---- result (readonly) ---- */
  { key:'resSource', cat:'result', label:'来源', type:'ro', eff:'instant', applies:'obj', tip:'当前结果对应的计算来源。' },
  { key:'resStatus', cat:'result', label:'状态', type:'ro', eff:'instant', applies:'obj', tip:'一级 / 二级结果是否与当前参数同步。' },
  { key:'resCand', cat:'result', label:'候选格', type:'ro', eff:'instant', applies:'obj', tip:'一级统计产生的候选 cell 总数。' },
  { key:'resPos', cat:'result', label:'正灰度格', type:'ro', eff:'instant', applies:'obj', tip:'灰度大于零的 cell 数。' },
  { key:'resMerge', cat:'result', label:'每格合并量', type:'ro', eff:'instant', applies:'obj', tip:'每个 cell 内被合并的权重数量统计。' },
  { key:'resGeo', cat:'result', label:'几何与风险', type:'ro', eff:'instant', applies:'obj', tip:'几何自检结果。' },
  { key:'resReport', cat:'result', label:'详细报告', type:'action', eff:'instant', applies:'all', tip:'打开后验报告。' },
  /* ---- blank ---- */
  { key:'blankShape', cat:'blank', label:'毛坯形状', type:'select', eff:'L1', def:'球', opts:['长方体','球'], applies:'blank', tip:'毛坯参照的几何形状。' },
  { key:'blankSize', cat:'blank', label:'尺寸 XYZ', type:'xyz', unit:'mm', eff:'L1', def:[184,184,184], step:1, applies:'blank', tip:'长方体为 X/Y/Z 尺寸，球以 X 为直径。' },
  { key:'blankReserve', cat:'blank', label:'向内预留', type:'num', unit:'mm', eff:'L1', def:6.0, min:0, max:60, step:0.1, applies:'blank', tip:'工件表面与毛坯之间的安全余量。' },
  { key:'blankRef', cat:'blank', label:'主参照', type:'select', eff:'instant', def:'中心', opts:['中心','底边'], applies:'blank', tip:'毛坯对齐时使用的主参照。' }
];
const DEFAULT = {};
FIELDS.forEach(f => { if ('def' in f) DEFAULT[f.key] = clone(f.def); });
const FIELD_BY_KEY = {};
FIELDS.forEach(f => { FIELD_BY_KEY[f.key] = f; });

/* ============================================================
   2. SCENE DATA (voxel snowflake)
   ============================================================ */
const SQ3 = Math.sqrt(3) / 2;
const DIRS = [[1,0],[1,-1],[0,-1],[-1,0],[-1,1],[0,1]];
function hash(n){ const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }

const CELL_PLATE_Y = 2.35;
const CELL_SIZE = 0.84;
const CELLS = {};      // objId -> [{x,y,z,s,g,h}]
const BOXES = {};      // objId -> {center:[x,y,z], size:[w,h,d], color:'stone'|'basalt'|'plinth'}
const PIVOT = {};      // objId -> [x,y,z]
const OBJ_INFO = {};   // id -> {name, kind:'weight'|'blank'|'text'|'group'|'layer', typeLabel, layer, note}
const ARM_OBJS = ['attn.0','mlp.0','attn.1','mlp.1','attn.2','mlp.2'];

(function genScene(){
  let counter = 1;
  function mkCell(x, y, z, obj, size){
    const s = size || CELL_SIZE;
    const rad = Math.hypot(x, z);
    const h = hash(counter * 1.317 + 4.2);
    const g = clamp(0.14 + 0.76 * Math.pow(h, 0.9) + 0.10 * Math.cos(rad * 0.72) + (hash(counter * 7.7) > 0.9 ? 0.22 : 0), 0.06, 0.98);
    (CELLS[obj] = CELLS[obj] || []).push({ x, y, z, s, g, h: hash(counter * 3.1) });
    counter++;
  }
  // main 6 arms
  ARM_OBJS.forEach((obj, i) => {
    const d = DIRS[i], p1 = DIRS[(i+1)%6], p2 = DIRS[(i+5)%6];
    for (let k = 1; k <= 9; k++){ const q = d[0]*k, r = d[1]*k; mkCell(q + r*0.5, CELL_PLATE_Y, r*SQ3, obj); }
    [[3,2],[5,2],[7,3]].forEach(([k, len]) => {
      const bq = d[0]*k, br = d[1]*k;
      [p1, p2].forEach(sd => {
        for (let j = 1; j <= len; j++){ const q = bq + sd[0]*j, r = br + sd[1]*j; mkCell(q + r*0.5, CELL_PLATE_Y, r*SQ3, obj); }
      });
    });
  });
  // secondary arms for layer 3
  [['attn.3', 30], ['mlp.3', 150]].forEach(([obj, deg]) => {
    const a = deg * DEG, cx = Math.cos(a), cz = Math.sin(a), px = -cz, pz = cx;
    for (let k = 1; k <= 5; k++){ mkCell(cx * k * 0.96, CELL_PLATE_Y, cz * k * 0.96, obj); }
    for (let j = 1; j <= 2; j++){
      mkCell(cx*4*0.96 + px*j*0.9, CELL_PLATE_Y, cz*4*0.96 + pz*j*0.9, obj);
      mkCell(cx*4*0.96 - px*j*0.9, CELL_PLATE_Y, cz*4*0.96 - pz*j*0.9, obj);
    }
  });
  // norm center ring
  mkCell(0, CELL_PLATE_Y, 0, 'norm', 0.9);
  DIRS.forEach(d => mkCell(d[0] + d[1]*0.5, CELL_PLATE_Y, d[1]*SQ3, 'norm', 0.9));
  // lm_head crown spire
  mkCell(0, CELL_PLATE_Y + 1.02, 0, 'lm_head', 0.70);
  mkCell(0, CELL_PLATE_Y + 1.84, 0, 'lm_head', 0.54);
  mkCell(0, CELL_PLATE_Y + 2.50, 0, 'lm_head', 0.38);
  // pivots for cell objects
  Object.keys(CELLS).forEach(id => {
    const cs = CELLS[id]; let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9,z0=1e9,z1=-1e9;
    cs.forEach(c => { x0=Math.min(x0,c.x); x1=Math.max(x1,c.x); y0=Math.min(y0,c.y); y1=Math.max(y1,c.y); z0=Math.min(z0,c.z); z1=Math.max(z1,c.z); });
    PIVOT[id] = [(x0+x1)/2, (y0+y1)/2, (z0+z1)/2];
  });
  // boxes
  BOXES['embed'] = { center:[0, 0.98, 0], size:[7.4, 1.12, 7.4], color:'plinth' };
  BOXES['blank.base'] = { center:[0, 0.2, 0], size:[21, 0.4, 21], color:'basalt' };
  PIVOT['embed'] = [0, 0.98, 0];
  PIVOT['blank.base'] = [0, 0.2, 0];
})();

// object info
(function buildInfo(){
  const layerName = n => '第 ' + String(n).padStart(2, '0') + ' 层';
  ['embed','norm','lm_head'].forEach(id => {
    OBJ_INFO[id] = {
      embed:   { name:'embedding', kind:'weight', typeLabel:'词嵌入 · token_embd', meta:'4096×151936' },
      norm:    { name:'norm', kind:'weight', typeLabel:'输出归一化 · output_norm', meta:'7 格' },
      lm_head: { name:'lm_head', kind:'weight', typeLabel:'输出头 · 投影', meta:'3 格' }
    }[id];
  });
  for (let l = 0; l < 4; l++){
    OBJ_INFO['layer' + l] = { name:'层 ' + String(l).padStart(2,'0'), kind:'layer', typeLabel:'Transformer 层', meta:'2 块' };
    ['attn.' + l, 'mlp.' + l].forEach((id, i) => {
      const cs = CELLS[id] || [];
      OBJ_INFO[id] = { name:id, kind:'weight', typeLabel:(i === 0 ? '权重功能块 · Attention' : '权重功能块 · MLP'), layerName:layerName(l), meta:cs.length + ' 格' };
    });
  }
  OBJ_INFO['blank.base'] = { name:'毛坯 · 底台', kind:'blank', typeLabel:'毛坯参照 · 长方体', meta:'基座' };
  OBJ_INFO['blank.sphere'] = { name:'毛坯 · 球 Ø184', kind:'blank', typeLabel:'毛坯参照 · 球', meta:'主参照' };
  OBJ_INFO['txt.title'] = { name:'标题 · Qwen3.5-4B', kind:'text', typeLabel:'文本与标注', meta:'自由文本' };
  OBJ_INFO['txt.layer'] = { name:'标签 · 第 02 层 ATTENTION', kind:'text', typeLabel:'文本与标注', meta:'跟随 attn.2' };
  OBJ_INFO['txt.mark'] = { name:'标记 · SNOWGLASS A1', kind:'text', typeLabel:'文本与标注', meta:'自由文本' };
  OBJ_INFO['grp.outer'] = { name:'外壳结构组', kind:'group', typeLabel:'操作组', meta:'3 成员' };
})();

/* ============================================================
   3. MODEL WORKSPACE DATA
   ============================================================ */
const REPOS = [
  { id:'Qwen/Qwen3.5-4B-GGUF', model:'Qwen3.5-4B', fmt:'GGUF', dl:12480, likes:486, upd:'2 天前', ts:20261226, size:'3.84 – 8.12 GB',
    desc:'Qwen3.5 4B 指令模型的官方 GGUF 量化版本，含 Q3_K_XL / Q4_K_M / Q5_K_M / Q8_0 四档，附 F16 视觉投影附件。',
    struct:'4 层 · 11 个功能块 · 151,936 词表',
    warns:['词表规模较大，一级统计耗时预计 +18%'], blocks:[],
    vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    bundles:[
      { id:'Q3_K_XL', size:'3.84 GB', file:'Qwen3.5-4B-Q3_K_XL.gguf', fileSize:'3.84 GB' },
      { id:'Q4_K_M',  size:'4.92 GB', file:'Qwen3.5-4B-Q4_K_M.gguf',  fileSize:'4.92 GB' },
      { id:'Q5_K_M',  size:'5.68 GB', file:'Qwen3.5-4B-Q5_K_M.gguf',  fileSize:'5.68 GB' },
      { id:'Q8_0',    size:'8.12 GB', file:'Qwen3.5-4B-Q8_0.gguf',    fileSize:'8.12 GB' }
    ] },
  { id:'unsloth/Qwen3.5-4B-GGUF', model:'Qwen3.5-4B', fmt:'GGUF', dl:9640, likes:322, upd:'5 天前', ts:20261223, size:'3.61 – 7.94 GB',
    desc:'unsloth 动态量化版本，显存占用更低，适合中小显存设备。',
    struct:'4 层 · 11 个功能块 · 151,936 词表',
    warns:['动态量化在个别张量上存在非均匀缩放'], blocks:[],
    vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    bundles:[
      { id:'Q3_K_XL', size:'3.61 GB', file:'Qwen3.5-4B-UD-Q3_K_XL.gguf', fileSize:'3.61 GB' },
      { id:'Q4_K_XL', size:'4.71 GB', file:'Qwen3.5-4B-UD-Q4_K_XL.gguf', fileSize:'4.71 GB' }
    ] },
  { id:'bartowski/Qwen3.5-4B-GGUF', model:'Qwen3.5-4B', fmt:'GGUF', dl:6120, likes:214, upd:'1 周前', ts:20261220, size:'3.88 – 8.20 GB',
    desc:'bartowski 转换版本；当前仓库的 mmproj 与主体版本不一致。',
    struct:'4 层 · 11 个功能块 · 151,936 词表',
    warns:['README 缺少量化说明'], blocks:['mmproj 版本与主体版本不一致 — 阻断'],
    vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    bundles:[
      { id:'Q3_K_L', size:'3.88 GB', file:'Qwen3.5-4B-Q3_K_L.gguf', fileSize:'3.88 GB' },
      { id:'Q4_K_M', size:'4.95 GB', file:'Qwen3.5-4B-Q4_K_M.gguf', fileSize:'4.95 GB' }
    ] },
  { id:'Qwen/Qwen3.5-8B-GGUF', model:'Qwen3.5-8B', fmt:'GGUF', dl:15840, likes:702, upd:'3 天前', ts:20261225, size:'5.12 – 10.6 GB',
    desc:'Qwen3.5 8B 的官方 GGUF 量化版本。',
    struct:'6 层 · 15 个功能块 · 151,936 词表',
    warns:[], blocks:[],
    vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    bundles:[
      { id:'Q4_K_M', size:'5.12 GB', file:'Qwen3.5-8B-Q4_K_M.gguf', fileSize:'5.12 GB' },
      { id:'Q6_K',   size:'7.36 GB', file:'Qwen3.5-8B-Q6_K.gguf',   fileSize:'7.36 GB' },
      { id:'Q8_0',   size:'10.6 GB', file:'Qwen3.5-8B-Q8_0.gguf',   fileSize:'10.6 GB' }
    ] },
  { id:'Qwen/Qwen3.5-0.8B-Instruct-GGUF', model:'Qwen3.5-0.8B', fmt:'GGUF', dl:4310, likes:158, upd:'1 周前', ts:20261219, size:'0.64 – 1.21 GB',
    desc:'轻量版本，适合快速验证拓扑与切片流程。',
    struct:'2 层 · 5 个功能块 · 151,936 词表',
    warns:[], blocks:[],
    bundles:[
      { id:'Q4_K_M', size:'0.64 GB', file:'Qwen3.5-0.8B-Q4_K_M.gguf', fileSize:'0.64 GB' },
      { id:'Q8_0',   size:'1.21 GB', file:'Qwen3.5-0.8B-Q8_0.gguf',   fileSize:'1.21 GB' }
    ] },
  { id:'Qwen/Qwen3.5-4B', model:'Qwen3.5-4B', fmt:'safetensors', dl:28100, likes:1210, upd:'4 天前', ts:20261224, size:'8.04 GB',
    desc:'原始 BF16 浮点权重（safetensors 分片），含 config 与索引文件。',
    struct:'4 层 · 11 个功能块 · 151,936 词表',
    warns:['浮点权重体积较大，建议先做量化'], blocks:[],
    bundles:[ { id:'BF16', size:'8.04 GB', sf:true, files:['model-00001-of-00003.safetensors','model-00002-of-00003.safetensors','model-00003-of-00003.safetensors','config.json','model.safetensors.index.json','tokenizer.json'] } ] },
  { id:'unsloth/Qwen3.5-8B-bnb-4bit', model:'Qwen3.5-8B', fmt:'safetensors', dl:7330, likes:265, upd:'2 周前', ts:20261212, size:'4.92 GB',
    desc:'4bit 量化 safetensors 权重，含 config 与索引。',
    struct:'6 层 · 15 个功能块 · 151,936 词表',
    warns:[], blocks:[],
    bundles:[ { id:'BF16-4bit', size:'4.92 GB', sf:true, files:['model-00001-of-00002.safetensors','model-00002-of-00002.safetensors','config.json','model.safetensors.index.json'] } ] },
  { id:'lmstudio-community/Qwen3.5-4B-GGUF', model:'Qwen3.5-4B', fmt:'GGUF', dl:3890, likes:96, upd:'3 周前', ts:20261205, size:'3.84 GB',
    desc:'社区转换版本；Q4_K_M 候选当前不完整。',
    struct:'4 层 · 11 个功能块 · 151,936 词表',
    warns:['仅保留主体文件'], blocks:['缺少分片 2/2 — 阻断'],
    vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    bundles:[ { id:'Q4_K_M', size:'4.92 GB', file:'Qwen3.5-4B-Q4_K_M-00001-of-00002.gguf', fileSize:'2.41 GB' } ] },
  { id:'meta-llama/Llama-3.2-3B-Instruct', model:'Llama-3.2-3B', fmt:'safetensors', dl:51200, likes:2380, upd:'1 个月前', ts:20261120, size:'6.43 GB',
    desc:'Llama 3.2 3B 指令模型原始权重。',
    struct:'4 层 · 9 个功能块 · 128,256 词表',
    warns:[], blocks:[],
    bundles:[ { id:'BF16', size:'6.43 GB', sf:true, files:['model-00001-of-00002.safetensors','model-00002-of-00002.safetensors','config.json','model.safetensors.index.json','tokenizer.json'] } ] },
  { id:'mistralai/Mistral-Small-3.2-24B-Instruct', model:'Mistral-Small-24B', fmt:'safetensors', dl:21900, likes:840, upd:'1 个月前', ts:20261116, size:'48.2 GB',
    desc:'Mistral Small 3.2 24B 指令模型，分片较多。',
    struct:'12 层 · 31 个功能块 · 131,072 词表',
    warns:['分片 9 个，一级切片预计耗时较长'], blocks:[],
    bundles:[ { id:'BF16', size:'48.2 GB', sf:true, files:['model-00001-of-00009.safetensors','model-00002-of-00009.safetensors','… 其余 7 个分片','config.json','model.safetensors.index.json'] } ] }
];
const LOCAL_MODELS = [
  { id:'qwen3.5-4b-q3_k_xl', name:'qwen3.5-4b-q3_k_xl', fmt:'GGUF', dir:'E:\\models\\qwen3.5-4b-q3_k_xl\\', size:'3.84 GB', mtime:'2026-12-27 22:14',
    struct:'4 层 · 11 个功能块 · 151,936 词表', warns:['词表规模较大，一级统计耗时预计 +18%'], blocks:[], vision:{ n:'mmproj-F16.gguf', s:'612 MB' },
    files:[ { n:'Qwen3.5-4B-Q3_K_XL.gguf', s:'3.84 GB', t:'主体' }, { n:'mmproj-F16.gguf', s:'612 MB', t:'视觉附件 · 可选' }, { n:'tokenizer.json', s:'11.4 MB', t:'分词器' } ] },
  { id:'qwen3.5-8b-q4km.gguf', name:'qwen3.5-8b-q4km.gguf', fmt:'GGUF', dir:'E:\\models\\qwen3.5-8b\\', size:'5.12 GB', mtime:'2026-12-26 19:03',
    struct:'6 层 · 15 个功能块 · 151,936 词表', warns:[], blocks:[],
    files:[ { n:'qwen3.5-8b-q4km.gguf', s:'5.12 GB', t:'主体' } ] },
  { id:'llama-3.2-3b-instruct', name:'llama-3.2-3b-instruct', fmt:'safetensors', dir:'E:\\models\\llama-3.2-3b-instruct\\', size:'6.43 GB', mtime:'2026-12-24 11:27',
    struct:'4 层 · 9 个功能块 · 128,256 词表', warns:[], blocks:[],
    files:[ { n:'model-00001-of-00002.safetensors', s:'3.21 GB', t:'分片' }, { n:'model-00002-of-00002.safetensors', s:'3.22 GB', t:'分片' }, { n:'config.json', s:'1.2 KB', t:'配置' }, { n:'model.safetensors.index.json', s:'42 KB', t:'索引' } ] },
  { id:'deepseek-r1-distill-7b', name:'deepseek-r1-distill-7b', fmt:'safetensors', dir:'E:\\models\\deepseek-r1-distill-7b\\', size:'14.8 GB', mtime:'2026-12-20 09:41',
    struct:'6 层 · 15 个功能块 · 128,000 词表', warns:['分片 4 个'], blocks:[],
    files:[ { n:'model-00001-of-00004.safetensors', s:'3.7 GB', t:'分片' }, { n:'model-00002-of-00004.safetensors', s:'3.7 GB', t:'分片' }, { n:'config.json', s:'1.1 KB', t:'配置' }, { n:'model.safetensors.index.json', s:'51 KB', t:'索引' } ] },
  { id:'gemma-3-4b-it-qat.gguf', name:'gemma-3-4b-it-qat.gguf', fmt:'GGUF', dir:'E:\\models\\gemma3\\', size:'3.07 GB', mtime:'2026-12-18 16:52',
    struct:'—', warns:[], blocks:['GGUF 头校验失败，无法读取张量索引 — 阻断'],
    files:[ { n:'gemma-3-4b-it-qat.gguf', s:'3.07 GB', t:'主体' } ] }
];
const SCAN_ADD = { id:'phi-4-mini-instruct-Q4_K_M.gguf', name:'phi-4-mini-instruct-Q4_K_M.gguf', fmt:'GGUF', dir:'E:\\models\\phi-4-mini\\', size:'2.42 GB', mtime:'2026-12-28 07:58',
  struct:'3 层 · 7 个功能块 · 100,352 词表', warns:[], blocks:[],
  files:[ { n:'phi-4-mini-instruct-Q4_K_M.gguf', s:'2.42 GB', t:'主体' } ] };
const EXISTING = [
  { id:'A1_qwen_3.5_4B_Q3KXL', name:'A1_qwen_3.5_4B_Q3KXL', model:'Qwen3.5-4B · Q3_K_XL', mtime:'2026-12-28 07:42', dir:'E:\\snowglass\\projects\\', ok:true,
    has:{ topo:true, l1:true, manifest:true, prov:true }, src:{ path:'E:\\models\\qwen3.5-4b-q3_k_xl', missing:false },
    legacy:{ file:'legacy_editor_state_2026-11-30.json', date:'2026-11-30', note:'旧 JSON 编辑状态：3 个对象的位置与文字设置' } },
  { id:'B2_llama3.2_3B_Q4KM', name:'B2_llama3.2_3B_Q4KM', model:'Llama-3.2-3B · Q4_K_M', mtime:'2026-12-26 18:20', dir:'E:\\snowglass\\projects\\', ok:true,
    has:{ topo:true, l1:true, manifest:true, prov:true }, src:{ path:'E:\\models\\llama-3.2-3b\\', missing:true } },
  { id:'C1_deepseek_r1_7B_Q4', name:'C1_deepseek_r1_7B_Q4', model:'DeepSeek-R1-7B · Q4_K_M', mtime:'2026-12-25 10:05', dir:'E:\\snowglass\\projects\\', ok:true,
    has:{ topo:true, l1:false, manifest:true, prov:true }, src:{ path:'E:\\models\\deepseek-r1-distill-7b', missing:false },
    note:'缺少一级数据，打开后需要重新执行一级切片。' },
  { id:'D3_gemma3_4B_Q4KM', name:'D3_gemma3_4B_Q4KM', model:'Gemma-3-4B · Q4_K_M', mtime:'2026-12-21 14:44', dir:'E:\\snowglass\\projects\\', ok:true,
    has:{ topo:true, l1:true, manifest:true, prov:true }, src:{ path:'E:\\models\\gemma3\\gemma-3-4b-it-qat.gguf', missing:false } },
  { id:'A0_qwen_3.5_4B_test', name:'A0_qwen_3.5_4B_test', model:'Qwen3.5-4B · Q3_K_XL', mtime:'2026-12-18 09:12', dir:'E:\\snowglass\\archive\\', ok:false,
    has:{ topo:false, l1:true, manifest:true, prov:false }, src:{ path:'—', missing:true },
    note:'拓扑文件损坏，无法打开。' }
];
const EXISTING_ADDED = { id:'E0_qwen_2.5_3B_Q4', name:'E0_qwen_2.5_3B_Q4', model:'Qwen2.5-3B · Q4_K_M', mtime:'2026-11-30 17:20', dir:'E:\\snowglass\\projects_old\\', ok:true,
  has:{ topo:true, l1:true, manifest:true, prov:true }, src:{ path:'E:\\models\\qwen2.5-3b', missing:false } };

/* ============================================================
   4. STATE
   ============================================================ */
const S = {
  ws: 'editor',
  project: { name:'A1_qwen_3.5_4B_Q3KXL', saved:false, source:'E:\\models\\qwen3.5-4b-q3_k_xl', sourceMissing:false },
  view: 'L1', envelope: false, gizmo: 'move', focusMode: false,
  sel: ['attn.2'], primary: 'attn.2',
  hidden: {}, deleted: {},
  ov: {
    'attn.2': { window:[0.08, 0.94] },
    'grp.outer': { filterEnable:true, filterThr:0.12 },
    'blank.base': { blankSize:[420, 8, 420] },
    'txt.layer': { fontSize:2.7, labelAgg:'均值' }
  },
  groups: [
    { id:'grp.outer', name:'外壳结构组', members:['attn.2','mlp.2','txt.layer'] }
  ],
  exp: { weight:true, layer2:true, groups:true, 'grp.outer':true },
  treeQ: '',
  l1: { cur:'A1 标准灰度', names:['A1 标准灰度','A1 高对比'], stale:false, range:'作品范围' },
  l2: { cur:'径向·标准', names:['径向·标准','实心·粗粒'], stale:true },
  grayMapDirty: false,
  pview: 'all', pcat: null, phelp: {}, pcoll: {},
  dockMini: false, cmd: null,
  undo: [], redo: [],
  blanks: {
    'blank.base':   { shape:'cuboid', center:[0, 0.2, 0], baseSize:[21, 0.4, 21] },
    'blank.sphere': { shape:'sphere', center:[0, 2.2, 0] }
  },
  texts: {
    'txt.title': { text:'Qwen3.5-4B', pos:[-7.4, 3.5, 5.2], follow:null },
    'txt.layer': { text:'第 02 层 · ATTENTION', pos:[6.9, 3.4, 5.4], follow:'attn.2' },
    'txt.mark':  { text:'SNOWGLASS · A1', pos:[-7.2, 0.9, 6.4], follow:null }
  },
  deletedTexts: {},
  extraSeq: 1,
  activeGroupSel: null,
  task: null,
  mw: {
    mode:'import', src:'online',
    q:'', fmt:'全部', sort:'相关度', page:1, selRepo:'Qwen/Qwen3.5-4B-GGUF', bundle:'Q3_K_XL', useVision:true,
    manualRepo:'', manualRev:'main', loading:false,
    cached:{ 'Qwen/Qwen3.5-4B-GGUF/Q3_K_XL':true }, downloading:null,
    checks:{}, checking:null, customRepos:[],
    lq:'', lfmt:'全部', lsel:'qwen3.5-4b-q3_k_xl', lpath:'E:\\models\\', lscanning:false, lscanned:false, lcheck:null, checkingLocal:null,
    exQ:'', exSel:'A1_qwen_3.5_4B_Q3KXL', exDir:'', exAdding:false, exAdded:false, exLegacy:false,
    exportReportFlash:null
  }
};

/* ============================================================
   5. STATE HELPERS
   ============================================================ */
function objExists(id){ return !!(OBJ_INFO[id] || CELLS[id] || BOXES[id] || S.texts[id] || S.blanks[id]); }
function groupById(id){ return S.groups.find(g => g.id === id); }
function isDeleted(id){ return !!S.deleted[id] || !!S.deletedTexts[id]; }
function selTargets(){ return S.sel.filter(id => !isDeleted(id)); }
function groupParentOf(id){
  // nearest group whose members include id (search breadth: direct members)
  for (const g of S.groups){ if (g.members.includes(id)) return g; }
  return null;
}
function resolveVal(id, key){
  const own = S.ov[id];
  if (own && Object.prototype.hasOwnProperty.call(own, key)) return own[key];
  let cur = id, guard = 0;
  while (guard++ < 6){
    const g = groupParentOf(cur);
    if (!g) break;
    const gov = S.ov[g.id];
    if (gov && Object.prototype.hasOwnProperty.call(gov, key)) return gov[key];
    cur = g.id;
  }
  return DEFAULT[key];
}
function fieldStateOf(id, key){
  const own = S.ov[id];
  if (own && Object.prototype.hasOwnProperty.call(own, key)) return 'ov';
  let cur = id, guard = 0;
  while (guard++ < 6){
    const g = groupParentOf(cur);
    if (!g) break;
    const gov = S.ov[g.id];
    if (gov && Object.prototype.hasOwnProperty.call(gov, key)) return 'inh';
    cur = g.id;
  }
  return 'def';
}
function setOverride(id, key, val){
  S.ov[id] = S.ov[id] || {};
  S.ov[id][key] = clone(val);
}
function delOverride(id, key){
  if (!S.ov[id]) return;
  delete S.ov[id][key];
  if (!Object.keys(S.ov[id]).length) delete S.ov[id];
}
function membersDeep(id, out){
  out = out || [];
  const g = groupById(id);
  if (g){ g.members.forEach(m => { if (isDeleted(m)) return; if (groupById(m)) membersDeep(m, out); else out.push(m); }); }
  else if (objExists(id) && !isDeleted(id)) out.push(id);
  return out;
}
function expandSelObjs(sel){
  const out = [];
  (sel || S.sel).forEach(id => { if (isDeleted(id)) return; if (groupById(id)) membersDeep(id, out); else out.push(id); });
  return Array.from(new Set(out));
}
function applyFieldChange(ids, f, val, label){
  pushUndo(label || ('修改 ' + f.label));
  ids.forEach(id => setOverride(id, f.key, val));
  afterEffect(f);
  S.project.saved = false;
  rerenderPropsKeepFocus();
  renderAllLight();
}
function afterEffect(f){
  if (f.eff === 'L1'){ S.l1.stale = true; S.l2.stale = true; }
  else if (f.eff === 'L2'){ S.l2.stale = true; }
  if (f.cat === 'd2g' || f.cat === 'filter' || f.cat === 'g2m') S.grayMapDirty = true;
}
function clearOverrideField(ids, f){
  pushUndo('恢复继承 · ' + f.label);
  ids.forEach(id => delOverride(id, f.key));
  rerenderPropsKeepFocus();
  renderAllLight();
  toast('已恢复继承 · ' + f.label, 'info');
}
function fixCurrentValue(id, f){
  const v = resolveVal(id, f.key);
  pushUndo('固定当前值 · ' + f.label);
  setOverride(id, f.key, v);
  rerenderPropsKeepFocus();
  renderAllLight();
  toast('已固定为本地覆盖 · ' + f.label, 'info');
}

/* ---------- history ---------- */
function snapCore(){
  return clone({
    ov:S.ov, groups:S.groups, hidden:S.hidden, deleted:S.deleted, sel:S.sel, primary:S.primary,
    view:S.view, envelope:S.envelope, gizmo:S.gizmo, exp:S.exp, l1:S.l1, l2:S.l2, l1range:S.l1.range,
    texts:S.texts, blanks:S.blanks, deletedTexts:S.deletedTexts, grayMapDirty:S.grayMapDirty,
    extraSeq:S.extraSeq, project:{ name:S.project.name, saved:S.project.saved, source:S.project.source, sourceMissing:S.project.sourceMissing }
  });
}
function applyCore(c){
  S.ov = c.ov; S.groups = c.groups; S.hidden = c.hidden; S.deleted = c.deleted; S.sel = c.sel; S.primary = c.primary;
  S.view = c.view; S.envelope = c.envelope; S.gizmo = c.gizmo; S.exp = c.exp; S.l1 = c.l1; S.l2 = c.l2;
  S.texts = c.texts; S.blanks = c.blanks; S.deletedTexts = c.deletedTexts || {}; S.grayMapDirty = c.grayMapDirty;
  S.extraSeq = c.extraSeq || 1; S.project = c.project;
}
function pushUndo(label){
  S.undo.push({ label: label || '操作', snap: snapCore() });
  if (S.undo.length > 50) S.undo.shift();
  S.redo.length = 0;
  syncToolbar();
}
function undo(){
  if (!S.undo.length) return;
  const u = S.undo.pop();
  S.redo.push({ label: u.label, snap: snapCore() });
  applyCore(u.snap);
  toast('已撤销 · ' + u.label, 'info');
  renderAll();
}
function redo(){
  if (!S.redo.length) return;
  const r = S.redo.pop();
  S.undo.push({ label: r.label, snap: snapCore() });
  applyCore(r.snap);
  toast('已重做 · ' + r.label, 'info');
  renderAll();
}
