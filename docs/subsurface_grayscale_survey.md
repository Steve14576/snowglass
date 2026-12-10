# 激光内雕的灰度：物理实现、上游表示与文件落点

日期：2026-12-11
定位：与 2026-12-05《subsurface_engraving_survey.md》**并列**，不替换、不复述。那份回答的是"模型怎样变成加工点、独立实体是否等于爆点"；这一份只回答灰度相关的四件事：

1. 内雕的"灰度"在物理上到底是什么可调量；
2. 上游各种文件（位图 / 带纹理 OBJ / 纯 STL / PLY / 3MF）进来后，各自被哪一段代码解释；
3. 0–255 的灰度在链路里哪一步被"花掉"，交付文件里还剩什么；
4. 行业里"没有通用灰度格式、按件收材料费"这套说法，哪一部分有证据、哪一部分没有。

编号使用 G 系列（GRAY-*），与旧文的 1–17 来源编号不共用号段，避免两文互相污染。
本文是调研输入。据此形成的方向决策见 `decisions.md` D25：二级编码全局统一，径向／二进制／实心均接入命名方案，实心 OBJ 面向用户实际遇到的 OBJ-only 代理渠道；该 D 编号才代表项目拍板，本文不替决策。

## 0. 证据口径

- **一手**：本次由并行检索直接打开页面 / 下载 PDF / 读代码仓库正文并逐字摘录；引文后标 URL。
- **二手**：只取得搜索摘要、第三方整理稿、或他人转述。单独成节或显式标注，不与一手混排。
- **推断**：由已证事实推出的工程结论，标明"推断"，不冒充厂商说法。
- **未找到**：查过但公开资料没有。写明查过哪些入口，不用"一般来说"补齐。

厂商页面会改版；引文日期以 2026-12-11 抓取为准。

原始子报告（五路并行检索的完整输出，含未进正文的细节与已查入口清单）在 `docs/subsurface_grayscale_reports/`，索引见该目录 `INDEX.md`。

## 1. 物理结论：灰度只有两条腿，第三条是沿视线叠层

内雕在材料内部形成的是改性点 / 微爆点，靠**散射**可见。单个点没有"灰色"这个状态——它被打出来就是白的，不打就是没有。所以：

> 局部看起来的明暗 = 局部单位面积内的点数（密度） × 单个点的散射强度。

厂商把这句话写得比任何综述都直白：

- LaserTools（Crystal Studio）："These points carry no colour. **Tone and contrast come entirely from point density** — pack the points tightly and that region reads as bright; spread them out and it reads as shadow."（G1）
- 广东光威："内雕机通过控制点的密度来模拟灰度，形成立体感。"（G12）
- xTool："A dot matrix, not a line… **Denser dots read as brighter**, lighter areas of your image."（G13）

第三条腿是沿视线方向叠多层，让同一条视线穿过更多点，亮度累加。LaserTools 把它写成了产品功能名："It **stacks several depth layers per point**, so brightness builds up along the viewing ray and **the whitest areas light every layer** — that is what gives a crystal bright highlights and a dimensional read."（G2）

单点亮度本身由能量决定。设单脉冲能量 $E_p$、脉宽 $\tau$、每点脉冲数 $N$，则峰值功率 $P \approx E_p/\tau$，单点沉积能量约 $N E_p$；实际点径还会随能量变大。这一段是物理关系，不是任何设备的推荐配方。

于是"灰度"在设备侧只有六个可动的旋钮（前三个同属几何密度一族），全部都能在真实软件里找到对应字段（详见第 2 节）：

| 旋钮 | 物理结果 | 真实字段名（原文） | 出处 |
|---|---|---|---|
| 空间点距 | 单位面积点数 | `XY间距` / `XY Step (mm)` / `Point Spacing` | G4 G2 G6 |
| Z 向层距 | 同一条视线穿过的层数密度 | `Z间距` / `Z Step (mm)` / `Layer Height` | G4 G2 G6 |
| 层数 | 沿视线叠几层 | `层数` / `Layers` | G4 G2 |
| 每点驻留 | 单点能量累积 | `打点时间（μs）` / `Greyscale 0 Marking Time` | G4 G9 |
| 每点功率 / 脉宽 | 单脉冲能量 | `功率映射` / `动态功率` / 脉冲宽度 | G3 G29 G30 |
| 重复次数 | 同层重复加厚 | `标刻次数` | G4 |

## 2. 上游每种输入，走的是不同的解释器

这是本次最重要的结构性发现：**没有"一个通用的模型解释器"，而是按文件类型硬编码了四条互不相同的路径。** 下面逐条给证据。

### 2.1 2D 位图：唯一有完整灰度工具链的入口

RK-CAD（广州瑞柯齐，@2024）《RK-CAD 软件使用手册》PDF 正文，2.1.8.1 标刻设置逐字段抄录（G3）：

- `灰度反转`："将彩色图片转变为 **256 级的灰度图**。在灰度图状态中，可以对图片进行 [ 对比度 ] 与 [ 亮度 ] 的调整，能达到更好的打标效果。"
- `灰度值以下不标刻（0-255）`（原文如此，两个"下"字）："设置 0-255 之间的参数后，在此参数灰度值下的图像不标刻"
- `半色调模式`："以不同疏密程度的黑色点来产生近似灰度图案，黑色点越密，相应区域也就显得越暗"
- `二话值模式`（原文错字，即二值化）："整个图像呈现出明显的只有黑和白的视觉效果"
- `动态功率模式`："设置不同的灰度值和功率值呈现标刻效果"
- `功率映射`：`灰度值` → `功率`，"不同像素点映射不同的**打点功率**"

LaserTools Photo Studio 的中文界面（G7）：`亮度`、`对比度`、`Gamma`、`锐度`、`反相`、`黑场`、`白场`、`中间调`，原文释义例如"Gamma — 中间调亮度（数值越低阴影越深，越高则越亮）"、"黑场 — 比此值更暗的像素会变为纯黑（压暗阴影）"。

要点：**位图路径里，灰度是真正参与计算的 0–255 标量**，它映射到驻留时间或打点功率，或先被阈值压成二值。

### 2.2 带纹理网格（OBJ + MTL + JPG/PNG）：读贴图灰度

ComMarker 官方教程原文（G8）："OBJ supports surface textures, color maps, and detailed normal information."、"STL only stores basic geometry—no texture or shading data."、"Before importing anything, open your OBJ file folder and confirm it includes: .OBJ file / .MTL file / Texture files"。

同一家的故障排查页直接暴露了界面字段（G9）："If you notice missing dots, **increase Greyscale 0 Marking Time**." 这说明软件里有一组按灰度档位命名的打点时间参数（至少灰度 0 档与 255 档），中间插值。

ComMarker 还给出了人肉预判的做法（G8）："Preview Your OBJ Texture in Grayscale — take a screenshot of your OBJ model and convert it to black and white. If the grayscale preview looks muddy, blown-out, or lacking contrast, the inner engraving will also appear unclear."

Creality 侧同义（G10）："系统默认选择'灰度滤镜'。建议根据原始模型/图像的效果，适当调整对比度、亮度及灰度参数。原则上，模型/图像中**颜色越偏白的区域，雕刻效果越明显**（白化度越高）。"

### 2.3 纯几何 STL：没有灰度，明暗来自几何朝向

xTool 官方对 Scanning 模式的说明（G6）："When using the 'Scanning' method, the angle between the scanning lines and the model surface varies: this angle is larger on the top and bottom surfaces, resulting in **relatively sparse points**, while it is smaller on the side surfaces, leading to a **denser point distribution**."

而 xTool 的文件×模式矩阵里，**STL 行的 Textured / Point Cloud / 3D Photo 三列是空的**，只允许 Scanning / Dotting / Solid；GLB、OBJ/3MF 才有 Textured；PLY 才有 Point Cloud 与 3D Photo（G5）。

想要"层次"只剩两条路：调 `Layer Height` / `Point Spacing`（G6），或者换到表面浮雕模式——ComMarker 的浮雕工作流是"set layer count (recommended start: 40 layers)"（G11），那是**表面**的层，不是体内灰度。

从业者一手实测（Reddit 评论正文经 PullPush 归档读取，G14）：

> u/Polysculpt："I use the outline, the default settings for K9 crystal. My only testing with the solid mode **exploded my piece of glass**."
> u/flyrockets："I used outline but… I switched to 'slice' and they were all under a minute and with the STL I really don't notice a quality difference. I think if doing images where i want some shades I'll explore 'Dot' some more"

### 2.4 PLY 点云：逐点照搬，不读强度

xTool 对 Point Cloud Engraving 的全部官方描述只有一句（G5）："This process directly imports your point cloud, **faithfully preserving all details** while intelligently optimizing data." **没有任何一句提到读取点的 intensity 值。**

我专门检索"点云 intensity → 激光强度"是否被任一内雕软件支持：**零证据**。格式层面确实允许——PLY 任意属性、PCD `intensity`、LAS `Intensity uint16`（G15，PDAL 维度表原文 "Representation of the pulse return magnitude"）——但内雕侧没有一家声明会解释它。

### 2.5 3MF 体素扩展：标准已存在，内雕侧零支持

3MF Consortium 的《Volumetric & Implicit Extensions》已正式发布：`1.0.0`，`Status: Published`，`1.0 | First published version | November 13, 2025`，依赖 Core 1.3+（G16）。规范引言原文："**Every point in space has a scalar (grey-scale) value.**"；`<v:image3d>` 是体素网格，`<v:functionfromimage3d>` "define a function which can be sampled at any point in space from values on a voxel grid"。

也就是说，"体素带灰度标量"这件事在标准层面**早就成立了**。但内雕侧：Vitro / EasyCrystal / Cockpit3D / RKQ 四家的官方导入清单里 3MF、PLY、`.vdb` **一条都没有**（G19 G20 G21 G22）；xTool 与 Creality 虽然列 3MF，但把它归在"3D Mesh Model"一行，走网格路径，不走体素路径（G5）。

## 3. 0–255 的灰度在哪一步被"花掉"

结论先写死：**交付文件里没有灰度通道。灰度在"转点云"那一步就被消耗成空间分布、层堆叠数量或机器侧参数。**

证据逐条：

**LaserTools 导出对话框穷举了 13 种格式**（G2）：`PLY / .xs / .lpc / .cbf / .wws / .tkbr / .pcd / .xyz / .dxf / .dxf(alt) / .glb / .stl / .stl(alt)`，选项只有 Format / Header fix / +90° 绕 X / Append settings to filename。**没有任何 intensity / energy / grey 开关。**

同一页还说明了它把自己摆在什么位置："Laser Settings … turns your conversion settings into **the numbers to type into your laser's software** … you get the dot spacing along with **power and timing**." 即：点云文件只管几何，功率与时间是人手抄进机台软件的。

**DXF POINT 实体（Paul Bourke 2008 实机案例，G17）**：每点只有组码 10/20/30：

```text
0 / POINT / 8 / LAYER1 / 10 / -29.2 / 20 / -42.5 / 30 / -252.0
```

无颜色组码 62、无强度、无扩展数据。**纯 XYZ。**

**xTool `.xs` 工程（社区逆向，G18）**：字段是对象/图层级的——"power in percent, speed in mm/s, **repeat for passes** and, for engraving, **density in lines per centimetre**"。**没有 per-point 灰度。**

**开源实现（Valkqs/CrystalEngraving，G23）**：灰度在预处理里就被压成布尔——

```python
mask = work <= t if inv else work >= t     # 0–255 在这里变成布尔
```

其 `sparsify.py` 的密度是调用方传入的常数（`density=0.75`），**不是像素灰度的函数**：`n = max(1, int(np.ceil(z_cands.size * density)))`。

另一开源项目 pano2points 的 README 把链路写成一句话（G24）："Apply Floyd-Steinberg dithering (**grayscale → binary**) … Export as PLY or XYZ point cloud"，并注明 "**Point cloud files are unitless.**"

汇总成表：

| 交付物 | 是否携带灰度/强度 | 依据 |
|---|---|---|
| DXF POINT | 否，仅 XYZ | G17 组码 10/20/30 |
| PLY / XYZ / PCD（内雕导出） | 格式允许，内雕流程不写不读 | G2 无 intensity 开关；G5 无读取声明 |
| xTool `.xs` | 否，对象级 power/speed/repeat/density | G18 |
| `.lpc / .cbf / .wws / .tkbr / .lss / .fds` | 未知：**无任何字段级文档、逆向或 hex 样例** | 见第 5 节"未找到" |
| 3MF volumetric | 规范支持体素标量场，内雕软件不用 | G16 G5 |
| 设备作业文件（机器侧） | 灰度→打点时间在此处才算出来 | G4 两端点时间；G8 `Greyscale 0 Marking Time` |

## 4. "手动画图层"到底指什么

先说否定答案：**"手动画图层"作为固定说法，本次没有找到任何中文原文。** 检索了百度、360、贴吧站内，命中的全是厂商 SEO 稿。

实操里被叫做"分层/分区"的，是四件不同的事，各有硬证据。

**(a) 层数 / 层距参数**——不是画图，是 Z 向叠点提亮。清华基础工业训练中心《激光内雕操作规程》的整理稿（二手，原文未见，G25）："点间距决定了晶体内部损伤点的空间密度，层数决定点云在 Z 向叠几层…三者共同决定了雕刻结果的**亮度**、细腻度和是否炸裂"；参数表"三维人像 | 层数 3~4 层，层距 0.35 mm | 层数越多越亮"。

**(b) 拆成多个对象 / 文件，各设一套参数**——这是最接近"人在 CAM 里读懂语义"的真实动作，一手证言在 G26：

> 提问者 u/Infamous_Army2005："how did you get it to do the different dot densities to contrast the bone from the rest of the model?"
> 作者 u/hazardous1222："**seperated into two different obj files, and that lets you do different setting for each one**" / "I dropped the power by 10% and increased the dot spacing by 10% to make the skin more see through"

同一帖里另一人的抱怨正好说明软件自动做不好这件事："i tried doing the textured engraving thinking it would do it in the software but i couldn't get it to work… **they all seem to look almost exactly the same**"。

**(c) 超出扫描范围的拼接分块**，靠"模糊带"过渡（G25）："当激光器扫描范围覆盖不了完整数据时，就必须用拼接雕刻…每块单独雕刻"；"**模糊带**的作用是让相邻两块之间有一个过渡区域，避免拼接边界处出现肉眼可见的断层线"。

**(d) 服务商侧的人工判读**，只发生在算法覆盖不到的地方：

- EasyCrystal 官方 FAQ 直接拒绝自助流程（G20）："Leider funktioniert das nicht mit EasyCrystal. **Texturen werden derzeit nicht unterstützt.** … Wir benötigen von Ihnen lediglich ein texturiertes Modell, vorzugsweise im Format obj mit allen maps"（我们做不了，你把带全部贴图的 obj 给我们，我们人工报价）。
- Cockpit3D 承认自动转换之后仍需人工（G21）："resizing scenes, adjusting depth, modifying text, and **cleaning backgrounds** after conversion"。
- 3dcrystal.com 宣称："Every piece is laser-etched by **a real artist**, includes a free proof"。

**精确版判定**：不是"人在 CAM 里逐点判读灰度"，而是——**软件按输入类型硬编码了四种解释器；人做的是选解释器（网格走哪条路）、补解释器覆盖不到的语义（贴图缺失、背景、多主体、超范围分块、逐对象调参）。**

## 5. 生态：材料费与"通用格式"

### 5.1 按件 / 按材料计价：支持

EasyCrystal 的价目表就是玻璃坯料尺寸本身，没有加工费分项（G19）：

- `Glasquader 50*50*80 mm³ 39,90 €`
- `Glasquader 80*80*120 mm³ 89,90 €`
- `Glaswürfel 50*50*50 mm³ 34,90 €`
- `Schlüsselanhänger 15,90 €`

流程终点是付款而非交付可自用文件："Nach dem Versenden Ihrer Punktwolke zur Laserinnengravur werden Sie zur Bezahlabwicklung weitergeleitet." / "Das Produkt wird ausschliesslich in Ihrem Auftrage als Dienstleitung gefertigt."

Cockpit3D："raw material on HQ+ is **sold by the case**… By registering with Cockpit3D, you gain access to the **wholesale pricing of the crystals**"（G21）。1688 上另有坯料单卖条目"透明K9水晶玻璃摆件…刻字3D激光内雕材料 ¥5"。本次查到的十家报价里，**没有一家给出"仅数据 / 仅加工"的分项价**。

### 5.2 软件授权形态：三种机理，不能概括成一句

| 主体 | 锁定对象 | 原文 | 出处 |
|---|---|---|---|
| Vitro Laser | 机器 | "VitroMark is our program for preparing the engraving and **for machine control**"；"Our job format is unique… enables individual mass production on all systems **from our company**" | G22 |
| EasyCrystal | 玻璃（软件免费） | "Mit unserer einzigartigen Software 'EasyCrystal' erhalten Sie ein **kostenloses** Tool"；注册审核最长 48h | G19 G20 |
| Cockpit3D | 订阅，不绑机 | "works with **any subsurface laser you own**" | G21 |
| 广州瑞柯齐 | 板卡 | 内雕是"激光打标卡"的功能项；"拥有自主源代码" | G27 |
| EzCad2 / 金橙子 | 加密狗 | 淘宝单卖"加密狗 EzCad2"，并存在"免加密狗"破解版，反证正常版带狗 | G28 |

**"软件绑加密狗"成立于打标卡/控制层，不成立于内雕礼品软件层。**

### 5.3 格式互不通用：支持

Vitro 用 `.3dc` + unique job；EasyCrystal 用未公开的 "laser file"（只回传给他）；RKQ 用板卡固件 + RK-CAD；Cockpit3D 用云端点云；ActionLaser 用 3D Crystal Studio 多层点云。五家五种私有中间件，彼此读不了对方的作业文件；六家的"支持格式"清单互不相同（`STL/DXF` vs `STL/OBJ/3DS` vs `BMP JPG DXF OBJ WRL 3DS STL`）。

### 5.4 但"行业没有通用格式"是假的

- 3MF Volumetric 已 Published（G16），体素标量场是规范内的东西。
- xTool F2 Ultra UV 直接收 `PLY`（Point Cloud Engraving）与 `JPG/PNG/BMP`（2D Image）；Creality Falcon T1 收 `GLTF/GLB/OBJ/FBX/STL/3MF/PLY`；ComMarker 直接吃 `STL/GLB/OBJ`（G5 G10 G8）。**不需要中转服务，也不需要人工判读。**

### 5.5 逐条判定

| 命题 | 判定 | 依据 |
|---|---|---|
| 服务商按实物件（材料）计价，材料由服务商提供 | **支持** | G19 G21 报价结构 |
| 加工与材料捆绑、客户买不到"仅加工" | **支持（就服务形态而言）** | G19 流程终点是付款 |
| 软件授权绑机器/绑加密狗 | **部分支持** | G22 机器；G28 打标卡；但 G19 G21 反证礼品软件层不绑 |
| 行业"故意不提供通用灰度格式" | **削弱；"故意"零证据** | G16 已 Published；G5 G10 已直收通用输入；四大家对动机零表述 |
| 客户把千奇百怪格式交服务商、CAM 环节人工判读 | **现象支持；"为锁费"无证据** | G20 G21 人工环节确实存在，但成因是贴图/背景/多主体等算法未覆盖项 |

**推断（有支撑，但仍是推断）**：真正锁住的不是格式，是**标定**。厂商只给两个端点——`灰度值为0的打点时间` / `灰度值为255的打点时间`（G4），中间靠插值；这两个端点随机型、功率版本、镜头、材料批次而变。xTool 的 `Auto Adjust` 官方描述是"combines **device and material** parameters"（G6）。一份跨机通用的"灰度点云"必须携带那台机器的标定曲线，这与"送一份 XYZ"完全不是一回事。这也解释了为什么材料费能收得住：你要么买他的机器和参数，要么把活交给他。

## 6. 冲突与未决

**一处必须点明的官方冲突**（不调和）：ComMarker 要求单层表面、不得有空腔——"**inner glass engraving relies on marking only one surface**"、"Single-surface / No internal cavities"（G8）；中文系软件则用"层数 3~4 层、层距 0.35mm"在 Z 向叠点提亮（G25）。两者对"一个模型该打几层"给出相反要求。这一条与 snowglass 的空腔 / 贴面方块直接相关，但本文不给结论，需要目标软件实测。

**明确未找到**（不要在这些点上补结论）：

1. 灰度 0→255 到打点时间 / 脉冲数的插值律（线性？Gamma？查表？）——厂商只给两个端点。
2. 每点脉冲数 $N=f(g)$ 的显式公式——专利只到"灰度值→能量值"（G29）与"脉冲宽度与灰度值对应"（G30）这一步，两步之后的插值式未公开；两篇专利本次都只读到摘要/权利要求片段。
3. 任一内雕软件读 per-point intensity 的证据——零。
4. `.lpc / .cbf / .wws / .tkbr / .lss / .fds` 的字段级文档——零；前四种连厂商都标 "highly experimental. None has been verified on a machine yet"。
5. B站 / 知乎 / 抖音正文——403 或需登录，只拿到搜索摘要，未采信。
6. 广州瑞柯齐《内雕使用手册》英文版与 RK-CAD 浮雕版 PDF——CDN 返回 429，未逐页取得；已取到的是中文《使用手册》与《内雕使用手册》两册正文。

**对 snowglass 的直接含义**（标为推断，待拍板，不是本报告的决定）：

- 灰度不能靠"往文件里塞一个标量"交付给现有软件——没有软件读它。要么走密度（几何），要么走机器侧参数（拆对象）。
- 若走纯点 PLY，灰度必须在导出前就转成点的空间分布；这与二级切片的占用语义天然对齐，但与"每个 subcell 一个灰度"的工程存储不同构。
- "拆对象分别设参数"是目前唯一被一手证据支持的分级亮度手段；它比"每点灰度"粗，但可用。
- 表面纹理（OBJ+MTL）是另一条独立路径，不能拿它无损承载体内灰度。

## 7. 来源

| 编号 | 等级 | 来源 | URL |
|---|---|---|---|
| G1 | 一手 | LaserTools，What Is a Point Cloud（"Tone and contrast come entirely from point density"） | https://lasertools.ai/resources/guides/what-is-a-point-cloud |
| G2 | 一手 | LaserTools，Crystal Studio Walkthrough（Layers / XY Step / Z Step / 13 种导出格式 / Portrait layers HD） | https://lasertools.ai/resources/guides/crystal-studio-walkthrough |
| G3 | 一手 | RK-CAD《软件使用手册》PDF 正文第 43–47、63–64 页（灰度 256 级、灰度值以下不标刻、半色调、二话值、动态功率、功率映射） | https://rkqgz.com/filedownload/809574 |
| G4 | 一手 | Sculpfun V5 内雕教程（XY间距 / Z间距 / 层数 / 标刻次数 / 灰度值为0与255的打点时间 / 模型处理灰度阈值 / 打点时间） | https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving |
| G5 | 一手 | xTool，Inner Engraving File Types（文件×模式矩阵：STL 无 Textured/Point Cloud；PLY 走 Point Cloud；"faithfully preserving all details"） | https://support.xtool.com/article/2716 |
| G6 | 一手 | xTool，内雕加工指南与故障排查（扫描线角度→点密度差异；Layer Height / Point Spacing；Auto Adjust 结合 device and material） | https://support.xtool.com/article/2811 |
| G7 | 一手 | LaserTools，Photo Studio Walkthrough（亮度/对比度/Gamma/黑场/白场 中文界面原文） | https://lasertools.ai/resources/guides/photo-studio-walkthrough |
| G8 | 一手 | ComMarker，OBJ+MTL+贴图内雕教程（含"仅单层表面 / 不得有空腔"与灰度预判的做法） | https://blog.commarker.com/archives/55567 |
| G9 | 一手 | ComMarker，OBJ 内雕教程（"increase Greyscale 0 Marking Time"） | https://blog.commarker.com/archives/55550 |
| G10 | 一手 | Creality Wiki，UV 水晶球内雕（默认灰度滤镜；越偏白越明显；支持格式清单） | https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving |
| G11 | 一手 | ComMarker，表面浮雕工作流（"set layer count (recommended start: 40 layers)"） | https://blog.commarker.com/archives/55361 |
| G12 | 一手 | 广东光威，内雕灰度与点密度（"通过控制点的密度来模拟灰度"） | http://www.neidiaoji.com/nd.jsp?fromColId=2&id=119 |
| G13 | 一手 | xTool 博客，Subsurface Laser Engraving（"Denser dots read as brighter"） | https://www.xtool.eu/blogs/how-to/subsurface-laser-engraving |
| G14 | 一手 | Reddit r/xToolOfficial：STL 内雕实测（经 PullPush 归档读评论正文） | https://www.reddit.com/r/xToolOfficial/comments/1pu04ni/ |
| G15 | 一手 | PDAL 维度表（LAS Intensity uint16 "Representation of the pulse return magnitude"） | https://pdal.io/en/latest/dimensions.html |
| G16 | 一手 | 3MF Consortium，Volumetric & Implicit Extensions 1.0.0（Published 2025-11-13；"Every point in space has a scalar (grey-scale) value"） | https://github.com/3MFConsortium/spec_volumetric |
| G17 | 一手 | Paul Bourke，Data visualisation in crystal（DXF POINT 组码 10/20/30 样例） | https://paulbourke.net/miscellaneous/crystalengraving/ |
| G18 | 一手（社区逆向） | kerfview，.xcs/.xs 文件格式（对象级 power/speed/repeat/density） | https://kerfview.com/xcs-file-format/ |
| G19 | 一手 | EasyCrystal，Konditionen 价目与代工条款（玻璃尺寸计价、发点云→付款） | https://www.easycrystal.de/de/konditionen.html |
| G20 | 一手 | EasyCrystal，Hilfe/FAQ（贴图不支持，需人工报价；软件免费、注册审核） | https://www.easycrystal.de/de/hilfe.html |
| G21 | 一手 | Cockpit3D 官网（按箱卖坯料、批发需注册、订阅制、works with any subsurface laser、转换后仍需 cleaning backgrounds） | https://www.cockpit3d.com/ |
| G22 | 一手 | Vitro Laser，Software 页（VitroMark 即 machine control；job format unique） | https://www.vitro.de/en/software/ |
| G23 | 一手（代码） | Valkqs/CrystalEngraving（阈值二值化 + 常数密度稀疏化，无逐像素灰度映射） | https://github.com/Valkqs/CrystalEngraving |
| G24 | 一手（代码） | yz3440/pano2points（"grayscale → binary"、Floyd–Steinberg、导出 PLY/XYZ、"Point cloud files are unitless"） | https://github.com/yz3440/pano2points |
| G25 | 二手 | CSDN 整理稿（自述源自清华基础工业训练中心《激光内雕操作规程》，原文未见）：层数/层距/分块模糊带 | https://blog.csdn.net/weixin_29189987/article/details/166173115 |
| G26 | 一手 | Reddit r/xToolOfficial：拆成两个 obj 分别设参（经 PullPush 归档读评论正文） | https://www.reddit.com/r/xToolOfficial/comments/1uf6lz9/ |
| G27 | 一手 | 广州瑞柯齐官网（激光打标卡含内雕功能；自主源代码） | https://www.rkq-gz.com/ |
| G28 | 一手（商品页） | 淘宝 EzCad2 加密狗 / 免狗版商品页（反证正常版带狗） | https://world.taobao.com/item/Vkl5cUdYakk5TWFVbkZ2OFpJSUdIdz09.htm |
| G29 | 一手（仅摘要） | CN103625189A《一种浮雕实现装置及其实现方法》摘要（"提取照片中的灰度值→将灰度值转换为激光能量值→点阵式打点"）；权利要求全文抓取失败 | https://patents.google.com/patent/CN103625189A/zh |
| G30 | 一手（仅片段） | CN105057892A 权利要求 3（"将脉冲宽度与灰度值对应起来，从而实现雕刻深度与灰度值的对应"）；全文抓取失败 | https://patents.google.com/patent/CN105057892A/zh |

证据映射可离线复核（脚本收录其中 18 条可自动或需人工归档核对的证据子集；完整 30 条来源见第 7 节）：

```powershell
uv run --script scripts/check_grayscale_sources.py
```

加 `--online` 会重新抓取页面核对关键词；网络失败只表示当次抓取失败，不自动推翻已保存的引文。
