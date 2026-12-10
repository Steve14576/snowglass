# 内雕软件灰度相关参数面板：原始取证报告（R1）

> 归档说明：这是并行检索子任务的**原始输出**，未做二次润色。主会话已把它用于 `docs/subsurface_grayscale_survey.md` 的 G1–G11、G13 号证据；报告中的其余细节（含"找不到的部分"与已查入口清单）原样保留，供后续复核与再次检索时不必从零开始。
> 证据地位：本文件中的每一条都以"一手 = 亲自打开页面/PDF 抓到正文"或"二手 = 仅见搜索摘要"标注。二手内容不得单独作为结论。

目标：拿到激光内雕商用软件里与"灰度/明暗"直接相关的参数面板字段的真实名称、取值范围，以及调节后物理上发生了什么。

---

## Crystal Studio（LaserTools.ai，云端工具，Convert/Props 面板；指南页 PublishedTime 2026-10-29）【一手】

来源性质：这是 LaserTools 自己的 AI 点云工具的界面字段，**并不是**激光机控制软件；导出后要交给机台软件（它自称 "Laser Settings … turns your conversion settings into the numbers to type into your laser's software"）。

- `Layers` | 整数，`2 to 8 on Portrait layers, 4 to 8 on Portrait layers HD` | "Layers — how many depth layers to stack: 2 to 8 on Portrait layers, 4 to 8 on Portrait layers HD. More gives a brighter, more dimensional read; fewer are flatter and faster."（调大=更亮） | https://lasertools.ai/resources/guides/crystal-studio-walkthrough
- `XY Step (mm)` | mm，无上下限数值 | "XY Step (mm) — in-plane point spacing. Smaller gives finer detail and more points; larger is softer and faster." | 同上
- `Z Step (mm)` | mm，无上下限数值 | "Z Step (mm) — spacing between the stacked layers. Smaller packs them tighter; larger spreads the relief deeper." | 同上
- `Surface correction` | 开/关 | "Surface correction — smoother engraved surfaces. It may not work with most laser types, so it starts off, except on Typical green laser (532 nm)." | 同上
- `Tone shaping` | 滑块，无数值范围 | "Tone shaping — shifts the balance between shadows and highlights. Lower flattens contrast; higher deepens shadows." | 同上
- `Back & sides color`（Mesh type = Textured 3D 时） | %，建议"roughly 3–10%" | "The slider becomes Back & sides color and sets only the shell behind that front … Keep it low — roughly 3–10% — so the back stays quiet and the textured face reads clearly." | 同上
- `Color`（Mesh type = Flat 时） | %，建议"Around 50% or more" | "Flat ignores the texture and renders a uniform grey shape. Here the slider is simply Color, and it drives how densely the whole object is engraved. Around 50% or more is a sensible starting point for a flat-colour piece." | 同上
- `Override point density` | 每对象开关 | "Override point density lets one object be engraved more or less densely than the rest of the scene" | 同上
- `Apply crystal-margin fade` | 每对象开关 | "turning off Apply crystal-margin fade keeps an object at an even density right up to the inner margin instead of thinning towards it" | 同上
- `Fade zone` | mm（Crystal 页） | "Fade zone — softens the engraving near the crystal's edges so the image falls off gently instead of stopping dead." | 同上
- Graphics 元素：`width` / `brightness` / 单色或保留明暗 | 无量化 | "set its width, brightness, and whether it engraves as one flat tone or keeps the artwork's own light and dark areas" | 同上
- `Portrait layers HD`（Method） | — | "It stacks several depth layers per point, so brightness builds up along the viewing ray and the whitest areas light every layer — that is what gives a crystal bright highlights and a dimensional read." | 同上

## Photo Studio（同一厂商，指南日期 2026-06-07，中文界面原文）【一手】

- `亮度` | 滑块 | "亮度 — 整体的明暗程度。" | https://lasertools.ai/resources/guides/photo-studio-walkthrough
- `对比度` | 滑块 | "对比度 — 明部与暗部之间的分离度。" | 同上
- `Gamma` | 滑块 | "Gamma — 中间调亮度（数值越低阴影越深，越高则越亮）。" | 同上
- `锐度` | 滑块 | "锐度 — 边缘的清晰度和视觉细节。" | 同上
- `反相` | 开关 | "反相 — 翻转明暗，用于负片或特效。" | 同上
- `黑场` | 滑块（直方图 0–255 语境） | "黑场 — 比此值更暗的像素会变为纯黑（压暗阴影）。" | 同上
- `白场` | 滑块 | "白场 — 比此值更亮的像素会变为纯白（提亮高光）。" | 同上
- `中间调` | 滑块 | "中间调 — 微调两者之间的曲线。" | 同上

点云与明暗的对应关系【一手】

- 无字段名，结论句 | — | "Tone and contrast come entirely from point density — pack the points tightly and that region reads as bright; spread them out and it reads as shadow." / "Closely packed points engrave as bright, solid areas; sparse points read as shadow" / "Most crystal jobs sit between fifty thousand and a million points" | https://lasertools.ai/resources/guides/what-is-a-point-cloud

分区灰度：有，但以"密度/百分比"实现，而非 0–255 灰度值——见 `Override point density` 与每对象 `Color`（引文同上）。

## EasyCrystal（easycrystal.de，主页标注 "Neue Version erhältlich: V 1.3.1"）【一手】

结论：**查不到任何 brightness / contrast / Gamma / Grau / Helligkeit 参数字段。**

官方 "Symbolerklärung Software"（/download/funktionen.pdf，以浏览器渲染后读图）逐字列出全部按钮，与图像明暗相关的只有：

- `Beleuchtungseinstellung`（预览打光设置） | — | 释义仅符号名，PDF 未给文字说明 | https://www.easycrystal.de/download/funktionen.pdf
- `Punktwolke erstellen`（生成点云） | — | 同上 | 同上
- 其余按钮：`Ansicht drehen / Ansicht vergrössern / Ansicht verkleinern / Ansicht verschieben / Ansicht zentrieren / Ansicht schattiert / Automatisches Drehen / Screenshot`；`Datei neu / Datei öffnen / Datei speichern / Drucken / Druckvorschau / Ebene auswählen / Berechnung abbrechen / Rückgängig / Wiederherstellen / Text einlesen / Grafik laden / Elemente Löschen / Elemente verschieben / Elemente drehen / Elemente skalieren / Elemente ausrichten` | 同上

软件流程只到 6 步，无灰度步骤：

> "Benutzen Sie das Menue 'Assistent': 1. 3D-Modell öffnen 2. gewünschtes Koordinatensystem auswählen 3. gewünschte Glasgrösse auswählen 4. 3D-Modell in Laserdatei übersetzen 5. Datei abspeichern 6. Laserdatei versenden"

（页面编码为 ISO-8859-1，浏览器显示为替换字符，字母已还原）| https://www.easycrystal.de/de/software.html

分区灰度：`Ebene auswählen`（选层）是唯一与"层"相关的按钮，无证据表明可对单层设灰度。

## RK-CAD / RK-CAD-LE（广州瑞柯齐科技有限公司，@2024）

《RK-CAD 使用手册》103 页正文 +《内雕使用手册》18 页正文，PDF 原文文本层逐字提取【一手】。
手册下载入口：https://rkqgz.com/xzzx → 文件直链 https://rkqgz.com/filedownload/809574（RK-CAD软件使用手册.pdf）、https://rkqgz.com/filedownload/825353（内雕使用手册.pdf）

位图（2.1.8.1 标刻设置）相关字段：

- `分辨率`/`当前分辨率` | DPI 或缩放比例 | "通过调整图像的 [ 分辨率 DPI 值 ]，或图片的 [ 缩放比例 ]，输出最终的图片尺寸。" | 第 43 页
- `点间距` | 由 DPI 换算 | "点间距 换算成点间距显示" | 第 43 页
- `灰度反转` | 256 级 | "将彩色图片转变为 256 级的灰度图。在灰度图状态中，可以对图片进行 [ 对比度 ] 与 [ 亮度 ] 的调整，能达到更好的打标效果。" ＋ "当前图片每个点的颜色值取反，类似照片底片的效果。适合被标刻材料表面原色为深色，标刻后显浅色的应用场合。" | 第 44 页
- `灰度值以下下不标刻（0-255）`（原文如此，两个"下"字） | 0–255 | "设置 0-255 之间的参数后，在此参数灰度值下的图像不标刻" | 第 44 页
- `单点模式` | 打点时间（当前笔号参数） | "加工位图转换点，每个点出光开光时间为当前设置的打点时间" | 第 45 页
- `半色调模式` | — | "以不同疏密程度的黑色点来产生近似灰度图案，黑色点越密，相应的区域也就显得越暗，反之就显得较为明亮。" | 第 45 页
- `二话值模式`（原文错字，即二值化） | — | "整个图像呈现出明显的只有黑和白的视觉效果。" | 第 45 页
- `动态功率模式` | — | "设置不同的灰度值和功率值呈现标刻效果" | 第 45 页
- `阈值`（填充方式对话框内） | — | "设置图形标刻临界值" | 第 46 页
- `功率映射` 的 `灰度值` | 灰度范围 | "设置 对应范围内的不同灰度值（颜色深浅）。" | 第 47 页
- `功率映射` 的 `功率` | 打点功率 | "不同像素点映射不同的打点功率。" | 第 47 页

标刻参数栏（2.3，主手册第 63–64 页）：

- `功率` | **1%–100%**，"单位为百分比（%）" | "激光的相对功率 (实际功率取决于激光器的能量大小)，范围为（1%-100%）。" | 第 63 页
- `频率` | kHz | "为单位时间的脉冲数，即每秒钟出光的光点个数。在其他参数不变的情况下，频率越低，峰值功率越高，对材料有更好的直接气化效果；高频表现出来的光能效应更接近平均功率，即反应为更多的热效应。" | 第 63 页
- `电流` | — | "此参数，仅对 YAG 激光器有效。" | 第 63 页
- `脉宽` | ns | "在同等频率下，脉冲宽度越大，峰值功率越小。" | 第 63 页
- `开光延时` | us | "标刻开始时激光开启的延时时间。" | 第 63 页
- `标刻速度` | mm/s | "为扫描头内部 X.Y 两路振镜在出光打标时所摆动的速度。速度值直接影响到标刻的工作效率和效果。" | 第 64 页
- `结束延时` / `拐角延时` | us | "拐角延时设置太大会导致标刻时间增加，且拐角处会有重点现象。" | 第 64 页
- `标刻步距` | — | "在步距模式下每一步的距离。" | 第 64 页
- `跳转速度` / `最小跳转延时` / `最大跳转延时` / `最大跳转距离` | mm/s、us、mm | 原文分项，见页 | 第 64 页

内雕（RK-CAD-LE，内雕使用手册）专有字段：

- `水晶`→`尺寸 XYZ` | mm（手册只写"设置水晶 XYZ 面的尺寸"） | — | 第 9 页，3.5
- `XY 间距` / `Z 间距` | 手册未给单位与范围 | "XY 间距 设置 XY 间距距离 / Z 间距 设置 Z 间距距离" | 第 9 页
- `轴深度` / `校正深度` | 手册未给单位 | "轴深度 设置标刻模型的起点到水晶顶部的距离 / 校正深度 实际标刻模型的起点到水晶顶部的距离" | 第 10 页
- `层厚` / `层数` | 手册未给数值范围 | "层厚 设置每层的厚度 / 层数 设置整体模型打标的层数" | 第 10 页
- `笔号` | — | "设置笔号参数" | 第 10 页
- `单点模式` | — | "开启单点模式后标刻后模型更加细致和均匀" | 第 10 页
- `层级`（预览面板） | 逐层勾选 | "查看当前标刻所有层数，单点层数可查看当前层，取消勾选则不标刻该层" | 第 11 页，3.6.1
- `3.6.3 标刻参数` 本身无数值 | — | "参考《 RD-CAD 用户使用手册》 2.3 部分"（原文把 RK 写作 RD） | 第 12 页
- `像素反转`（2D 文件） | — | "设置模型像素反转" | 第 8 页

分区灰度：内雕界面只能**逐层开关**（`层级` 勾选），未发现"每层单独设灰度/亮度"的字段。

## Sculpfun SGD Laser（V5 内雕教程）【一手】

https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving

- `XY间距` | 未给范围；单位随模型为 mm | "同一层内相邻坐标点的水平间距。值越小，点越密集，模型细节越丰富，但雕刻时间越长。" | 同上
- `Z间距` | 未给范围 | "相邻两层之间的垂直间距。值越小，层与层过渡越平滑，曲面效果越好。" | 同上
- `层数` | **默认值 1** | "模型被划分的垂直分层总数。层数越多，Z方向细节越丰富。默认值为1，表示仅单层雕刻，无立体厚度。" | 同上
- `标刻次数` | 次数 | "每一层激光的重复雕刻次数。次数越多，该层的雕刻深度和颜色越深，可用于实现加厚效果。"（调大=更深/更浓） | 同上
- `轴深度` / `目标深度` | — | "轴深度：雕刻开始时激光器抬升移动的距离…目标深度：激光器抬升移动的实际距离。用于补偿雕刻的深度偏差。" | 同上
- `纹理图` 模块（"系统会将导入的纹理转换成灰度处理（灰度值0-255）"） | 0–255 | "并根据图像的明暗程度自动调整激光打点时间，实现灰度渐变的雕刻效果，让模型呈现更丰富的细节和层次感。" | 同上
- `灰度值为0/255的打点时间` | 时间；值为 0 时不雕刻 | "根据灰度值设置雕刻该点的打点时间。数值越大，雕刻越深。值为0时不雕刻。" | 同上
- `处理背部` | 六面选正面 | "选择后，软件会对模型的背面应用纹理雕刻进行疏密度处理，强化正面淡化背面。可以选择六个面中的某面为正面。" | 同上
- `灰度增强` | 勾选 | "勾选后，软件会自动优化图像的灰度对比度，让明暗层次更分明。" | 同上
- `背部密度` | 值越大点越密集 | "调整模型背部雕刻点的疏密程度，值越大点越密集。" | 同上
- `模型处理灰度阈值` | 二值化阈值 | "设置灰度图像的二值化阈值，灰度值高于此阈值的区域将会被雕刻，低于此阈值则不雕刻。" | 同上
- 笔号设置：`标刻速度（mm/s）` / `功率（%）` / `频率（KHZ）` / `Q 脉宽（μs）` / `开光延时` / `关光延时` / `结束延时` / `拐角延时` / `跳转速度` / `跳转延时` / `打点时间（μs）` | 单位如括号 | "打点时间（μs）：激光对水晶单个点的作用时长，时间长，单个点能量累积多，更明亮但尺寸可能大；时间短，点暗且小，在内雕中用于调节图案明暗层次。"（调大=更明亮） | 同上

分区灰度：纹理图"可以选择六个面中的某面为正面"＋`处理背部`/`背部密度`，即按"正面/背部"分别控制疏密，属分区（分面）密度控制；未见"每层灰度"。

## Creality FDS（水晶球内雕教程，Creality Wiki）【一手】

https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

- `灰度滤镜`（默认） | — | "系统默认选择'灰度滤镜'。建议根据原始模型/图像的效果，适当调整对比度、亮度及灰度参数。原则上，模型/图像中颜色越偏白的区域，雕刻效果越明显（白化度越高）。" | 同上
- `对比度` / `亮度` / `灰度参数` | 手册未给范围 | 同上句；作者未列出数值区间 | 同上
- `纹理雕刻` | 开/关 | "注：带纹理模型建议开启'纹理雕刻'功能，以获得更丰富的细节呈现。" | 同上
- 加工参数 | 未列字段名 | "软件内置专业内雕参数，鼠标悬浮可查看参数说明。"（页面截图内参数名不可文本提取） | 同上

## xTool Studio（xTool F2 Ultra UV 内雕模式）【一手】

- `Point Spacing` / `Layer Height` | 未给范围（软件按材料自动加载推荐值） | "Improper point spacing and layer height settings: If the point spacing is too large, the laser impact points become sparse, leaving detail gaps, visible graininess, and blank areas that produce an overall blurry effect. If the point spacing is too small, energy overlap causes adjacent details to fuse together. Incorrect layer height settings—too high resulting in harsh transitions between layers, too low leading to overly dense layering and energy accumulation" | https://support.xtool.com/article/2811（Updated Jan 7, 2026）
- `点间距` / `层高`（中文版同文） | — | "如果点间距过大，激光冲击点变得稀疏，会产生细节间隙、可见颗粒感和空白区域，导致整体效果模糊。如果点间距过小，能量重叠会导致相邻细节融合在一起。不正确的层高设置——过高导致层间过渡生硬，过低导致分层过于密集和能量累积——会破坏3D模型的深度和细节层次" | https://wiki.xtool.cn/zh/f2-ultra-uv/inner-engraving-operation-guide
- `Power` / `Processing Speed` | 未给范围 | "The engraved pattern is not clear. → Reduce the layer height or point spacing value." / "Some areas of the engraved pattern are not clear. → Increase the power or reduce the processing speed for the entire pattern." / "Flickering or cracks appear. → Reduce the power or increase the processing speed, or increase the point spacing." | https://support.xtool.com/article/2899（Updated May 25, 2026）
- `Texture contrast is not clear` | — | "Choose textured models with distinct color contrasts in their patterns. Avoid textured models that contain a large amount of black." | 同上
- `Textured Engraving`（纹理雕刻） | 开/关 | "When engraving a 3D model with textures, it is not recommended to disable the Textured Engraving option." | 同上
- `Auto Adjust`（自动调整） | 一键 | "The image imported into the software can be processed with Auto Adjust, and the auto-adjustment feature combines device and material parameters to achieve better engraving results." | 同上
- `depth`（3D 照片） | — | "Adjust the depth to control the level of dimensionality." | 同上

xTool Studio 通用位图/打点参数（wiki.xtool.cn 加工参数说明，F2 页面）：

- `功率（%）` | "参数范围：[1, 100]，整数。" | "功率越大，激光加工的痕迹越深。" | https://wiki.xtool.cn/f2/processing-parameters
- `加工次数` | "激光雕刻时，可设置的参数范围：[1, 10]，整数；激光切割时：[1, 10000]" | "加工次数越多，则激光加工的痕迹越深。" | 同上
- `打点时间` | μs，"建议设置超过100μs … 但通常在100到500之间" | "打点时间越长，则整体的加工时间越长，雕刻痕迹越深…请注意，过长的打点时间可能导致发白效应和更长的加工时间。" | 同上
- `DPI` | "设置范围为 [1, 1270]" | "当 DPI 超过位图的像素分布时，过于密集的点可能会产生适得其反的效果，使得较暗的材料看起来更白" | 同上
- `图像模式`（`灰度`/`拜耳`/`Floyd`/`Stucki`/`Atkinson`/`Jarvis`/`Sierra`，灰度默认） | — | "灰度值越大，激光雕刻深度越深。" | 同上

分区灰度：xTool 内雕按对象设参数（"Select the object on the canvas. On the right side of xTool Studio, set parameters for the object."，https://support.xtool.com/article/2708），未见"按图层设灰度"的字段。

## 3D Vision / 3DCrystal / 3DCraft（第三方博客整理，2026-09-20）【二手】

自称基于"清华大学基础工业训练中心"内雕操作规程 docx，原文未见。
https://blog.csdn.net/weixin_29189987/article/details/166173115

- 【点云】→【参数设置】里的 `XY 平面点间距` / `Z 向点间距` / `层数` / `层距` | 推荐 0.1 mm / 0.1 mm / 3~4 层 / 0.35 mm（平面照片 3~6 层、0.3~0.5 mm） | "点间距决定了晶体内部损伤点的空间密度，层数决定点云在 Z 向叠几层，层间距决定层与层之间的垂直距离。三者共同决定了雕刻结果的亮度、细腻度和是否炸裂" ／表内"层数越多越亮，但点数和加工时间同步上升" | 同上
- 静态 2D 点云主界面 `亮度`、`对比度` | 未给范围 | "点【确定】后回到主界面调节'亮度'和'对比度'，让人物面部轮廓清晰" | 同上
- 3DCrystal `图形灰度优化` | 强度可拉 | "灰度优化的作用是让照片里亮度接近的区域不至于生成过密或过疏的点…拉太狠会让细节糊成一片" | 同上
- 3DCrystal `纹理优化`（滑杆）/【设置】→【纹理设置】 | — | "生成后如果纹理层次不理想，通过'纹理优化'滑杆做微调。" | 同上
- 3DCraft `分块参数`（含 `模糊带`） | 平面点云 XY 点距 5~25 mm、边界 5~25 mm；带贴图模型角度 45° 左右 | "模糊带的作用是让相邻两块之间有一个过渡区域，避免拼接边界处出现肉眼可见的断层线。" | 同上
- 明暗制度（无字段，但给了因果） | — | "合并前务必确认每个子模型的点间距一致，否则合并后整个模型会呈现出密度不均匀的明暗区块。" | 同上

## 广东光威（neidiaoji.com 技术文章，2025-10-09）【一手】

- 无字段名，点密度即灰度 | — | "点的大小和密度直接决定了图像的精度和灰度表现。" / "内雕机通过控制点的密度来模拟灰度，形成立体感。如果原始图片对比度不足、分辨率低，或转换软件的参数（如网点类型、灰度曲线）设置不当，就无法生成理想的三维点云数据。" | http://www.neidiaoji.com/nd.jsp?fromColId=2&id=119
- 同一站点 id=136【二手·仅搜索摘要】："浅层通常需要较低的能量或更小的点…深层则可能需要更高的能量或更大的'点'密度"

## 二手参数值（仅作"实际在用的数值"参考，非厂商原文）

- xTool 内雕用户帖：`Point Spacing .03`、`Layer height .03`、`Lines per cm 3000`、`Frequency 40 kHz`、`Power 35`、`Speed 1200`（mm/s）| https://www.facebook.com/groups/1930501284484427/posts/2038618757006012/
- 同群另一帖摘要：`Power 80 / Speed 400 / Layer Height 0.07 / Lines Per Cm 175 / Frequency 60`（搜索摘要，原帖未打开）| https://www.facebook.com/groups/1930501284484427/

## 找不到的部分（已查入口）

- **RK-CAD 英文版/浮雕版正文未取到**：https://rkqgz.com/filedownload/826705 、https://rkqgz.com/filedownload/877026 、https://rkqgz.com/filedownload/1008430 未逐页提取；`https://rkqgz.com/xzzx` 与 `https://rkqgz.com/` 经 WebFetch 返回 429；`https://manuals.plus/m/8874982e1ea330d23441746bccea804e69658a0ced82bd4258baac8629f50b0b` 与 `https://manuals.plus/m/b029b33ea0649b1b787d783f72f71e87efb8b9d1d050532ab3095d2ad71206f0` 均 403；`https://manuals.plus/category/rkq` 403；`https://www.scribd.com/document/1004025387/RK-CAD用户使用手册2024-05-20` 连接超时；`https://r.jina.ai/https://rkqgz.com/filedownload/825353` 连接失败。**已取到的是** 809574 与 825353 两册中文 PDF 的正文文本。
- **EasyCrystal 手册正文无文本层**：`https://www.easycrystal.de/de/hilfe.html`（导航）、`/download/funktionen.pdf`（仅符号名）、`/download/faq.pdf`、`/download/erste_schritte.pdf`、`/video/first_steps.html`（页面仅标题 "EasyCrystal - Software Video Tutorial"）——**均未出现任何灰度/亮度/对比度参数字段**。
- **国内厂商无公开参数表**：搜索"迪信 激光内雕 软件 灰度 参数""楚天激光 内雕软件 说明 灰度 参数 光谷 博业 内雕机 软件手册""水晶内雕软件 教程 灰度""3D激光内雕 软件 参数 灰度""内雕 点间距 层间距 灰度 打点"，命中结果为 Creality/xTool/twoTrees/RDWorks/HypCut 等无关或非内雕文档（https://www.rdacs.com/download?type=manual 、https://wiki.twotrees3d.com/zh/LaserEngravingMachine/Beginner's-utorial 、https://wiki.elecfreaks.com/tooca-l1-laser-engraver/Download-and-install-software/lightburn-user-guide/ ）——**光谷/楚天/博业/迪信/科英/华工的公开参数面板未找到**。
- **英文生态未见更多厂商参数表**：搜索"subsurface laser engraving software grayscale parameter""3D crystal engraving software settings brightness contrast"未命中厂商文档，仅命中论坛与无关论文（如 https://opg.optica.org/fulltext.cfm?uri=aop-5-4-456 ）；`https://www.lumepoint.com/` 取页超时——**Lumepoint 软件参数未取得**。
- **YouTube 教程只有标题/简介层可用**：未取到任何逐字参数面板文字（如 "I Tested Crystal Engraving Settings…" 仅见 "dot spacing and strength settings" 摘要）。
