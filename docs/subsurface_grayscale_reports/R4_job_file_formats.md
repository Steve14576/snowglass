# 加工文件格式与灰度字段：原始取证报告（R4）

> 归档说明：并行检索子任务原始输出。主会话已用于 `docs/subsurface_grayscale_survey.md` 的 G2、G5、G15、G17、G18、G19、G24 号证据；第 3 节"点是否携带灰度/能量"的八条证据是正文第 3 节的骨架。
> 目标：搞清楚内雕软件输出的加工文件里，到底有没有"灰度"这个字段，以及这些专有格式的已知结构。

---

## 已知输出格式清单（软件 → 扩展名 → 原话 | URL）

**1) LaserTools Crystal Studio（云端内雕专用）→ 13 种：PLY（默认）/ .xs / .lpc / .cbf / .wws / .tkbr / .pcd / .xyz / .dxf / .dxf(alt) / .glb / .stl / .stl(alt)**

导出对话框截图说明原话（含全部扩展名）：

> "The Export Point Cloud dialog with the format list open, showing PLY, xTool (.xs), LaserControl (.lpc), CBF (.cbf), WeCreat (.wws), TKBR (.tkbr), PCD, XYZ, DXF, DXF (alt), GLB, STL and STL (alt)"
> "PLY — the default for most lasers, and what most subsurface engravers expect."
> "xTool (.xs) — … A complete job file for xTool machines rather than raw geometry"
> "LaserControl (.lpc), CBF (.cbf), WeCreat (.wws) and TKBR (.tkbr) — the other straight-to-machine formats, marked highly experimental. None has been verified on a machine yet"
> "PCD, XYZ and DXF — plain point and CAD formats for software that asks for them. DXF (alt) lays the same dots out the way some engraving software expects — centred, one layer per height — and has a Header fix (empty size fields) switch"
> "WeCreat file is a whole project for WeCreat's own software."

URL: https://lasertools.ai/resources/guides/crystal-studio-walkthrough

同页中文版补充（`.lpc/.cbf/.wws/.tkbr` 的性质）：

> "LaserControl (.lpc)、CBF (.cbf)、WeCreat (.wws) 和 TKBR (.tkbr) 各写一份整机作业（whole job），而不是纯几何"

URL: https://lasertools.ai/solutions/subsurface-crystal-engraving

**2) xTool Studio（F2 Ultra UV 内雕）→ 工程文件 .xs（1.7 起）；输入侧是网格/点云，不是灰度点云**

> "Supported 3D Model Formats: STL, OBJ, AMF, 3MF, GLB, PLY"
> "When you use F2 Ultra UV and select 'Inner Engraving,' the software will activate 3D Mode."
URL: https://support.xtool.com/academy/lesson/2708?courseId=281

> 格式×加工方式矩阵：STL→Scanning/Dotting/Solid；GLB、OBJ/3MF→Scanning/Dotting/Textured；**PLY→Point Cloud Engraving / 3D Photo**；SVG, DXF, JPG, JPEG, GIF, PNG, BMP, WEBP→2D Image
> "Point Cloud Engraving … This process directly imports your point cloud, faithfully preserving all details while intelligently optimizing data."
URL: https://support.xtool.com/article/2716

> "Starting from xTool Studio v1.7, newly saved projects will use a new file format: .xs. Older .xcs files can still be opened and edited"
URL: https://support.xtool.com/article/3386

**3) Creality Falcon T1（UV 内雕）/ FDS 软件 → .fds 工程**

> "支持的3D格式：GLTF，GLB，OBJ，FBX，STL，3MF，PLY；支持的图形格式：BMP，JPG，JPEG，PNG，TIF，TIFF，SVG，DXF"
> "支持导入3D模型/图片/矢量/FDS工程文件"
URL: https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

**4) 正天激光 ZT-532（绿光三维内雕机）→ .dxf 点云**

> "打开计算点云软件，导入雕刻图形，设置水晶尺寸，调整图像大小，设置最佳参数，转化点云格式，保存为 .dxf 文件"
URL: http://work.ztcnc.com/vod/cv-1225.aspx

**5) LaserImage（国产内雕控制系统，点云转换+控制+板卡三件套，2013）→ .dxf / .las / .lss**

> "LaserImage将点云路径数据输出为通用标准格式：dxf，las，lss。第三方激光内雕控制软件可以直接导入文件进行激光内雕。"
> "点云转换软件用来将BMP, ASC, DXF等二维或三维图像文件转换成由大量的微小点组成的图像"
URL: https://www.cnblogs.com/ucancad/archive/2013/05/01/3052772.html

**6) EasyCrystal → 只写"laser file"，扩展名未公开**

> "Convert the 3D model into a laser file / Store the file / Send the laser file"（输入侧："preferably in STL or DXF format"）
URL: http://www.easycrystal.de/eng/software.html

**7) 3DConversions → OBJ 网格 + DXF / CAD / CBF 点云**

> "下载 OBJ 格式的 3D 网格，或为您的激光工作流程导出可直接雕刻的 DXF、CAD 或 CBF 点云。输出格式：OBJ 网格 · DXF、CAD 或 CBF 点云"
（该句取自该页被搜索引擎索引的正文摘要，页面本体为 JS 渲染，抓取只回传标题/上传弹窗图）
URL: https://new.3dconversions.com/

**8) 三个猜测扩展名的核查结果**

- **.cz**：未找到任何内雕/水晶加工语境下的出现。已查：LaserTools 全格式表、xTool 格式文、Creality 格式文、EasyCrystal、正天、LaserImage、GitHub 检索、Bing/百度。→ **无此扩展名的加工文件证据**
- **.rj**：同上，**未找到**。
- **.3dp**：内雕语境**未找到**；它出现的位置是 3D 打印格式清单："Readable formats: .3dp, .3ds, .3mf, .obj, .ply, .stl"（Leopoly）— https://rpitst.com/img/ebook/1711177096_0843fedd62529d055d68.pdf 。即 `.3dp` 是 3D 打印侧格式，与内雕无关。
- **.las**：只在 LaserImage 的输出清单里出现，原文未说明是否为 ASPRS LAS。

## 是否有公开字段级文档

| 格式 | 字段级文档 | 依据 |
|---|---|---|
| **DXF（POINT 实体）** | 有，且有可跑的样例 | Paul Bourke 一手样例（下节引全文），Autodesk DXF 公开规范 |
| **PLY / PCD / XYZ** | 有（通用点云规范） | 任意属性/字段列表；XYZ 即三列坐标 |
| **LAS** | 有（ASPRS）：点记录含 Intensity uint16 | PDAL 维度表："Intensity \| uint16 \| Representation of the pulse return magnitude" — https://pdal.io/en/latest/dimensions.html |
| **.xcs / .xs（xTool 工程）** | 有社区逆向（非官方） | 下引 kerfview 结论 |
| **.lpc / .cbf / .wws / .tkbr / .lss / .fds** | **无** | 见"未找到"节 |

xTool `.xcs/.xs` 逆向结论原文：

> ".xcs 是单个 UTF-8 JSON…keys such as canvasId, canvas, device, version"
> "Every object records a processingType, such as VECTOR_CUTTING… plus a block for each type with **power in percent, speed in mm/s, repeat for passes** and, for engraving, **density in lines per centimetre**."
> ".xs: a ZIP holding project.json, profiles.json, one JSON file per canvas, **displays in chunks**, and a device file whose bindings tie objects to setting profiles."

URL: https://kerfview.com/xcs-file-format/

→ 字段层级是 **对象/图层级**（power%、speed、repeat、density），**没有"每点灰度"字段**。

**明确结论：`.lpc`、`.cbf`、`.wws`、`.tkbr`、`.lss`、`.fds` 这六个"整机作业/工程"容器，公开资料里没有任何字段级文档（无规格书、无逆向、无 hex dump）。** 其中 `.lpc/.cbf/.wws/.tkbr` 连厂商自己都标注 "highly experimental. None has been verified on a machine yet"。

## 点是否携带灰度/能量（证据）

**判定：点云类加工文件（DXF/XYZ/PLY/PCD）不带灰度通道；灰度在"转点云"这一步就被空间化（抖动/密度/层堆叠）。能量与重复次数是机器软件侧参数，不进入点云文件。**

证据 1｜亮度 = 沿视线堆叠的层数（不是数值）

> "Portrait layers HD … **It stacks several depth layers per point, so brightness builds up along the viewing ray and the whitest areas light every layer** — that is what gives a crystal bright highlights"
> "Portrait layers — … The same stacking, **with every layer on the same spot**."
> "Layers — how many depth layers to stack: 2 to 8 on Portrait layers, 4 to 8 on Portrait layers HD."
URL: https://lasertools.ai/resources/guides/crystal-studio-walkthrough

证据 2｜"暗" = 点更密（同一软件对灰块给出的机制）

> "Flat ignores the texture and engraves a uniform grey shape. Here the slider is simply Color, and **it drives how densely the whole object is engraved**."
同上 URL。

证据 3｜导出的文件只是几何，功率/时间是"照着抄进机器软件的数字"

> "Laser Settings … turns your conversion settings into **the numbers to type into your laser's software** … you get the dot spacing along with **power and timing**"
> "do not rotate or scale the point cloud in your laser software"
同上 URL。

证据 4｜灰度→打点时间 的转换发生在机器软件内部（不是文件字段）

> "纹理图模块…系统会将导入的纹理转换成灰度处理（**灰度值0-255**），并根据图像的明暗程度**自动调整激光打点时间**"
> "灰度值为0/255的打点时间：根据灰度值设置雕刻该点的打点时间…值为0时不雕刻"
> "打点时间（μs）：激光对水晶单个点的作用时长，时间长，单个点能量累积多，更明亮…在内雕中用于调节图案明暗层次"
> "标刻次数：每一层激光的重复雕刻次数。次数越多，该层的雕刻深度和颜色越深"
URL: https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving

（→ 单点能量确实可以被调制，但载体是"纹理图 + 全局参数"，由 SGD Laser 在建作业时算出，属于机器侧，不是交换文件里的字段。）

证据 5｜同样机制在 Creality 侧：默认"灰度滤镜"

> "系统默认选择'灰度滤镜'…模型/图像中颜色越偏白的区域，雕刻效果越明显（白化度越高）"
URL: https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

证据 6｜开源实现把灰度直接二值化后只写坐标

> "Apply Floyd-Steinberg dithering (**grayscale → binary**) … Export as PLY or XYZ point cloud"
> "**Point cloud files are unitless.**"（只有坐标，无其它量纲）
> "--brightness-max 0.6 filter excludes bright pixels (the sky)"
URL: https://github.com/yz3440/pano2points

同一项目的一手记录："filter out bright pixels (sky) → Floyd-Steinberg dithering → map to spherical shell → **export as PLY**"；"The xTool software imports the PLY and handles layer-by-layer slicing." — https://fab.cba.mit.edu/classes/863.25/people/YufengZhao/projects/week-14-glass-engraving-with-uv-laser/

证据 7｜DXF POINT 实体只有 XYZ（Paul Bourke，2008）

> "the data is supplied as a point cloud as a DXF file"
> 最小结构：`0/SECTION/2/ENTITIES/[point description goes here]/0/ENDSEC/0/EOF`
> 每点：`0 / POINT / 8 / LAYER1 / 10 / -29.2 / 20 / -42.5 / 30 / -252.0`
> "the actual 3D positions of the point are the numbers following the '10', '20', and '30' lines"
URL: https://paulbourke.net/miscellaneous/crystalengraving/

→ 组码 10/20/30 = X/Y/Z，无颜色组码 62、无厚度/强度组码、无扩展数据。**纯 XYZ，无灰度位。**

证据 8｜厂商侧同样只谈"层/密度"，不谈"点带灰度值"

> "通过专业软件将3D模型转换为分层点云数据，每一层代表不同的雕刻深度…通过精细控制每一层的点阵密度和深度"；"抖动算法通过黑白点的排列保留灰度信息"；"灰度-深度映射…使暗部区域雕刻更深，亮部区域雕刻更浅"
URL: https://baijiahao.baidu.com/s?id=1849183152750684532（厂商宣传稿，非规范文档）

**反向检索结果（找"每点带能量/重复次数"的文件证据）：未找到。** 未找到任何一条一手材料显示内雕加工文件里存在 per-point 强度/能量/重复次数字段，也未找到任何 hex dump。唯一存在的"每点能量"是机器软件内部的派生量（证据 4），由纹理灰度 0–255 映射成打点时间。
需要标注的边界：PLY（任意属性）、PCD（intensity 字段）、LAS（intensity uint16）**格式层面允许**带强度；但没有任何证据显示内雕流程写入或读取该字段。LaserTools 只说 "PLY is the most common carrier for coloured point clouds"（颜色），未说明机器使用该颜色值。

## 未找到 / 已查入口

**明确未找到的**：

1. `.cz`、`.rj` 作为内雕加工文件——无任何出现。
2. `.lpc / .cbf / .wws / .tkbr / .lss / .fds` 的字段级文档、逆向分析、解析脚本、hex 样例——全部未找到。
3. 任何"内雕加工文件的 ASCII/二进制样例"公开贴（除 Paul Bourke 的 DXF POINT 与 pano2points 的 PLY/XYZ 生成器外）。
4. LaserTools / Crystal Studio 是否有 "export point cloud with intensity" 选项：**没有**。导出对话框选项穷举为 Format / Header fix（DXF alt，空尺寸字段）/ +90°绕X（STL alt、DXF alt、CBF）/ Append conversion settings to filename，无任何 intensity/energy/grey 开关。URL: https://lasertools.ai/resources/guides/crystal-studio-walkthrough
5. 广州瑞柯齐《内雕使用手册》2024（24 页）与英文版 "Manual of Inner Carving"——这是最可能含字段定义的一手文档，PDF 可下载但 CDN 持续返回 429，正文未取得。入口：https://rkqgz.com/xzzx （文件：https://rkqgz.com/filedownload/825353 、https://rkqgz.com/filedownload/877026）

**已查但因技术原因拿不到正文的入口**：

- https://www.ezcad.com/products/crystalmark-3d-3d-laser-glass-inner-engraving-software/ （CrystalMark 3D，JCZ 系内雕软件）— TLS handshake timeout
- https://www.heatsign.com/the-5-best-3d-laser-engraving-software-for-crystal-engravings/ — 403
- http://m.yiwushiningcrystal.com/blog/what-file-formats-are-accepted-for-3d-crystal-engraving-2058711.html — 403
- https://en.wikipedia.org/wiki/LAS_file_format — 连接超时（改用 PDAL 维度表佐证 intensity 字段）
- https://www.facebook.com/groups/ssle3dcrystal/ （SSLE 3D Crystal 群）— 需登录，无法抓取
- http://www.easycrystal.de/eng/help.html 、/eng/software.html — 均未出现扩展名
- https://rkqgz.com/filedownload/825353 、/877026 — 429
- 百度搜索结果页顶部的 "内雕点云文件格式" AI 汇总（列 DXF/LAS/LSS/ASC/TXT/XYZ/PTS/PCD/CSV）——**页面自标"以上内容均由AI生成"，未采信**；其中 LSS 仅由 cnblogs 一手文本独立佐证。

**已查且已采信的入口（供复核）**：lasertools.ai 两页、support.xtool.com/article/2716、/2708、/3386、wiki.creality.com、wiki.sculpfun.com、work.ztcnc.com/vod/cv-1225.aspx、cnblogs.com/ucancad/2013/05/01/3052772、paulbourke.net/miscellaneous/crystalengraving、github.com/yz3440/pano2points、fab.cba.mit.edu/…/week-14-glass-engraving-with-uv-laser、kerfview.com/xcs-file-format、pdal.io/en/latest/dimensions.html、easycrystal.de/eng/software、baijiahao.baidu.com/s?id=1849183152750684532。
