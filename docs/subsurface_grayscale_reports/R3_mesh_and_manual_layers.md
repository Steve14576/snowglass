# 3D 网格路径与"手动分层"：原始取证报告（R3）

> 归档说明：并行检索子任务原始输出。主会话已用于 `docs/subsurface_grayscale_survey.md` 的 G5、G6、G8、G11、G14、G25、G26 号证据；其中"官方冲突"一节被原样写入正文第 6 节。
> 目标：搞清楚 3D 模型（STL/OBJ/3MF/GLB）进内雕软件时，"灰度/明暗"从模型的哪一部分读出来；以及实操里所谓"手动画图层/分层/分区"到底指什么具体动作。

---

## 带纹理 OBJ：读什么

**结论（有官方原文）：读的是 OBJ 关联的贴图（.mtl + jpg/png），在软件里以"模型表面着色/明暗"呈现；激光侧则是把贴图灰度换成每点的打点时间/驻留，而不是把灰度变成模型的几何厚度。**

【厂商官方｜ComMarker 博客，正文】https://blog.commarker.com/archives/55550

> "OBJ supports surface textures, color maps, and detailed normal information."
> "STL only stores basic geometry—no texture or shading data."
> "Before importing anything, open your OBJ file folder and confirm it includes: .OBJ file (the model itself) / .MTL file (material file) / Texture files (usually .jpg, .png, etc.)"
> "Without these supporting files, the model may import without detail."
> "Confirm That Textures Loaded Successfully — If the OBJ folder was prepared correctly, the software will automatically read and apply the textures. Check the preview window to ensure: The model shows shading / The details appear smooth and not flat"
> "If the model looks plain or untextured, check whether the MTL or texture images are missing."

同页还有一句说明灰度→激光参数的接口存在（**这是"灰度值进参数"的直接证据**）：

> "If you notice missing dots, increase Greyscale 0 Marking Time."

（即软件里有一组按灰度值分级命名的打点时间参数，灰度 0 档的打点时间可调。）

【厂商官方｜ComMarker 博客，正文】https://blog.commarker.com/archives/55567

> "Unlike STL files, OBJ models can contain: Texture maps / Surface brightness information / Fine detail shading"
> "This helps UV lasers generate more lifelike engraving points inside the glass."
> "Preview Your OBJ Texture in Grayscale — Before engraving, take a screenshot of your OBJ model and convert it to black and white."
> "If the grayscale preview looks muddy, blown-out, or lacking contrast, the inner engraving will also appear unclear."
> "Because inner glass engraving relies on marking only one surface."

【厂商官方｜ComMarker 支持文档，正文】https://support.commarker.com/hc/en-us/articles/49718242161561-How-to-Perform-3D-Inner-Engraving

> "STL: Contains only the 3D shape; small and easy to process but offers simpler details for engraving."
> "OBJ: Supports textures, making it ideal for high-quality glass engraving with richer internal effects."
> "GLB: A compact, all-in-one format that includes geometry, textures, and materials embedded in a single file"

**界面上的显示差异（官方原话）**【厂商官方｜ComMarker 博客，正文】https://blog.commarker.com/archives/55343

> "This is an image of using OBJ files for 3D inner engraving. If you use STL files, the model will be displayed in brown in the software."
> "OBJ files allow you to engrave with color depth and texture"

（同页表格：`STL | Simple shapes, logos, basic models | Basic`；`OBJ | Models with textures or realistic forms | High detail`）

【厂商官方｜xTool 支持，正文】https://support.xtool.com/article/2716

> "Textured engraving refers to the process of engraving the surface textures of a model inside the glass, making the model more realistic and vivid."
> "Suitable 3D Model: 3D Mesh Model with texture"
> "When engraving a 3D model with textures, it is not recommended to disable the Textured Engraving option."
> "Advanced Settings > 3D Texture Enhancement … 1. Improve texture contrast. 2. Enhance surface details. 3. Make front-side textures more visible and prominent."

【厂商官方｜Creality Wiki（中文），正文】https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

> "系统默认选择'灰度滤镜'。建议根据原始模型/图像的效果，适当调整对比度、亮度及灰度参数。原则上，模型/图像中颜色越偏白的区域，雕刻效果越明显（白化度越高）。"
> "带纹理模型建议开启'纹理雕刻'功能，以获得更丰富的细节呈现。"

（同一句"越白越明显"出现在 Falcon T1 UV 内雕教程：https://wiki.creality.com/zh/laser-engraver/falcon-t1/uv-internal-engraving）

## 纯几何 STL：明暗从哪来

**证据指向：STL 没有纹理/明暗数据，进"体内点云"模式时只有"打不打点、点多密"，靠点密度与表面朝向产生亮度差；要"厚度/层数"造明暗，要么换到表面浮雕模式（层数参数），要么在中文系软件里用"层数/层距"叠多排点。**

① **STL 不被允许进"纹理"模式**【厂商官方｜xTool 支持，正文】https://support.xtool.com/article/2716

> 表头：`Scanning Engraving | Dotting Engraving | Textured Engraving | Solid Engraving | Point Cloud Engraving | 3D Photo | 2D Image`
> `STL | √ | √ | | √ | | |`（Textured、Point Cloud、3D Photo 三列为空）
> "Solid Engraving … the fill engraving method allows the designated area to be fully filled along a complete path, achieving a solid fill effect that accurately reproduces the graphic contours and delivers a uniform texture."

（同表：`GLB | √ | √ | √`；`OBJ/3MF | √ | √ | √`；`PLY | | | | | √ | √（Point Cloud / 3D Photo）`。同一矩阵在 https://support.xtool.com/article/2811 第 3.1 节重复出现，STL 行的 Solid Engraving 亦为 √。）

② **STL 的亮度差来自"表面朝向→点密度"**【厂商官方｜xTool 支持，正文】https://support.xtool.com/article/2811

> "When using the 'Scanning' method, the angle between the scanning lines and the model surface varies: this angle is larger on the top and bottom surfaces, resulting in relatively sparse points, while it is smaller on the side surfaces, leading to a denser point distribution."
> "You can adjust the engraving density in Advanced Settings > End Face Fill Density to balance the appearance on the model's top and bottom surfaces."
> "Improper point spacing and layer height settings … Incorrect layer height settings—too high resulting in harsh transitions between layers, too low leading to overly dense layering and energy accumulation—will disrupt the 3D model's depth and detail gradation"

（"layer height"在此处是 Z 向分层间距，属于密度/连贯性参数，不是表面灰度映射。）

③ **STL 只有几何 → 结果就是"壳/实心"**【厂商官方｜ComMarker 博客，正文】https://blog.commarker.com/archives/55343

> "Low model density | Incomplete or hollow 3D design"
> "If the preview shows sparse dots or broken areas, your 3D model does not have enough detail for engraving."

④ **"层数/厚度"造明暗确实存在，但属于另一个模式（表面浮雕）**【厂商官方｜ComMarker 博客，正文】https://blog.commarker.com/archives/55361

> "3D relief engraving creates depth on the surface by converting grayscale or model data into layered energy distribution."
> 工作流原文："import STL model / adjust scale and position / set layer count (recommended start: 40 layers) / preview engraving area / start engraving"
> 参数原文："Layer count: 40 (starting point)"

【厂商官方｜Creality FAQ，正文】https://wiki.creality.com/zh/laser-engraver/falcon-t1/t1-faq

> "以深度图还原3D 模型并进行分层切片，激光按灰度深浅实现渐变式立体层次，雕刻效果呈现自然渐变的立体层次，侧重纹理与造型表现，主要适用于MOPA/Fiber 模组在金属、石板等材质上的加工。"
> "雕支持矢量图与位图两种格式，通过激光在同一区域多次加工，逐层去除材料以实现深雕加工"（"深雕"条目）

⑤ **中文内雕软件里，STL/网格也能"叠层数"加亮度**【个人／二手整理，正文】https://blog.csdn.net/weixin_29189987/article/details/166173115（文章自述整理自"清华大学基础工业训练中心"的《激光内雕操作规程》，未见原规程）

> "点间距决定了晶体内部损伤点的空间密度，层数决定点云在 Z 向叠几层，层间距决定层与层之间的垂直距离。三者共同决定了雕刻结果的亮度、细腻度和是否炸裂，不能只调某一个。"
> 参数表原文行："三维人像 | 层数 3~4 层，层距 0.35 mm | 层数越多越亮，但点数和加工时间同步上升"
> "三维配饰 | 层数 1 层 | 追求通透感，不做分层叠加"
> "文字 | 层数 3 层，层距 0.35 mm | 需按雕刻机特性适度调整"

⑥ **从业者实测：STL 只出"轮廓/边界"，想要"shades"要用 Dot**
【从业者个人｜Reddit r/xToolOfficial 评论区，1pu04ni】https://www.reddit.com/r/xToolOfficial/comments/1pu04ni/stl_files_for_interior_engraving/

> 主帖（u/PraetorianMyst）："Quick question.... I have a bunch of .stl files that I use for 3d printing. Has anyone tried using them for interior engraving on k9 crystals? If so, what were your results?"
> u/Polysculpt："No problem at all, but consider that all the boundaries, including internal, will be engraved."
> u/Polysculpt："I use the outline, the default settings for K9 crystal. My only testing with the solid mode exploded my piece of glass."
> u/flyrockets："I used outline but parrot one I did 'dot' it took 12 min. The others and a second parrot I switched to 'slice' and they were all under a minute and with the STL I really don't notice a quality difference. I think if doing images where i want some shades I'll explore 'Dot' some more"
> u/mallardducky："I didn't explode it, but solid looks like a bad fdm print…density varies, etc."
> （官方客服在同一帖回复）u/xToolAda："You can directly import STL files; F2 Ultra UV can sculpt complete 3D patterns inside the cube."

## "手动分层/图层"的实证含义

**实证结论：中文实操语境里的"分层"几乎都不是"手绘图层"，而是 (b)+(c) 的混合——按 Z 向叠层数（层数/层距）加亮度，以及把模型拆成多个对象/文件分别设参数；只有在照片/图片路径上才出现 (a) 调对比度/灰度。核查未发现把"手动画图层"当作固定术语的原文。**

(c)/(b) 一体的原文证据【个人／二手整理，正文】https://blog.csdn.net/weixin_29189987/article/details/166173115

> "层数决定点云在 Z 向叠几层，层间距决定层与层之间的垂直距离。"
> "三维配饰 | 层数 1 层 | 追求通透感，不做分层叠加"
> "合并前务必确认每个子模型的点间距一致，否则合并后整个模型会呈现出密度不均匀的明暗区块。"
> "当激光器扫描范围覆盖不了完整数据时，就必须用拼接雕刻…超出这个范围的数据要切块，每块单独雕刻"（分块参数：`平面点云 | 5~25 mm | 5~25 mm`、`带贴图模型 | 5~25 mm | 5~20 mm | 45° 左右`）

"把模型拆成多块分别设参数"=(b) 的从业者直接证言【从业者个人｜Reddit 评论区，1uf6lz9】https://www.reddit.com/r/xToolOfficial/comments/1uf6lz9/update_bobtail_skink_3d_model_using_f2_ultra_uv/

> u/Infamous_Army2005："That's awesome how did you get it to do the different dot densities to contrast the bone from the rest of the model?"
> u/hazardous1222（楼主）："seperated into two different obj files, and that lets you do different setting for each one"
> u/hazardous1222："I dropped the power by 10% and increased the dot spacing by 10% to make the skin more see through"

"分层=按深度分多套点阵"的厂商软文表述【厂商软文｜光威激光内雕 百家号，正文】https://baijiahao.baidu.com/s?id=1849183152750684532

> "多点云分层技术实现了真正的三维立体效果。通过专业软件将3D模型转换为分层点云数据，每一层代表不同的雕刻深度。现代激光内雕系统允许设置多达100个以上的雕刻层，通过精细控制每一层的点阵密度和深度，可以创造出极具真实感的立体作品。"
> "灰度-深度映射是创造立体感的关键技术。通过建立图像灰度值与雕刻深度的对应关系，使暗部区域雕刻更深，亮部区域雕刻更浅，自然形成立体视觉效果。"
> "需合理设置点间距（通常0.1mm）和层距（通常0.12mm），过密的点云会导致雕刻时间延长且可能在材料内部产生裂纹。"

(a) 只在"图片/照片"这条路上被官方要求【厂商官方】https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

> "系统默认选择'灰度滤镜'。建议根据原始模型/图像的效果，适当调整对比度、亮度及灰度参数。"

【厂商官方】https://blog.commarker.com/archives/55567

> "Before engraving, take a screenshot of your OBJ model and convert it to black and white."（把模型渲染图转黑白来预判灰度，属于人工判读，不是画图层）

术语层面的缺口（明确写清）：

- **未找到**任何把"手动画图层"作为固定说法的中文教程原文；已查：so.com 检索"内雕 分层 灰度"（https://www.so.com/s?q=内雕+分层+灰度）、Baidu 检索"内雕 灰度 不够 怎么办"（https://www.baidu.com/s?wd=内雕%20灰度%20不够%20怎么办）、贴吧站内检索"内雕 灰度"（https://tieba.baidu.com/f/search/res?ie=utf-8&qw=内雕%20灰度），结果均为厂商 SEO 贴。

## 从业者抱怨与土办法

【从业者个人｜Reddit 评论区，1uf6lz9】https://www.reddit.com/r/xToolOfficial/comments/1uf6lz9/update_bobtail_skink_3d_model_using_f2_ultra_uv/

> u/Infamous_Army2005："i tried doing the textured engraving thinking it would do it in the software but i couldn't get it to work. Second question in your experience what do you find settings wise affects the contrast the most I've been going round and round and through a couple crystals with test matrixes to see what settings affect the contrast and opacity and they all seem to look almost exactly the same."

（抱怨点：对比度调不动；"在软件里做纹理会失败"。解决方式即上文"拆成两个 obj 分别设参数"。）

【从业者个人｜Reddit 主帖+评论，1v0xvyp】https://www.reddit.com/r/xToolOfficial/comments/1v0xvyp/crystal_inner_engrave_too_light_near_bottom_of/

> 主帖 u/ByteMePlz："Using an 80mm tall x 50mm x 50mm K9 crystal, I've noticed that the engraving near the bottom of the crystal is so faint it fades off. Are there any auto-adjust settings to increase the power at the beginning of the engrave? If not, how can I engrave very close to the bottom without over-powering the top engraving?"
> 官方客服 u/xToolAda（该帖评论）："This is typically caused by insufficient processing power. We would suggest trying to increase the power by about 10%…"
> 从业者 u/Shot-Contribution658："My workaround is to engrave 50x80mm horizontally. 60x100mm is too big to do horizontally, so I do it vertically, but upside down (point cloud and text rotated 180 degrees, i.e. so the text is actually up near the top of the crystal). That works much better."

（土办法=旋转摆放/颠倒装夹，不是改灰度算法。）

【厂商官方转述用户症状｜ComMarker】https://blog.commarker.com/archives/55567

> "Some models appear too bright, lose face details, or show unwanted marks inside the glass."
> "Ghost shadows inside the glass"
> "The outer shell appears as a bright white mass in grayscale / The face (with softer white levels) blends into it and disappears"

【厂商官方｜xTool 支持，正文】https://support.xtool.com/article/2811

> "4.2 Blurry or Unclear Engraving Result … Excessive laser power: … producing a cloudy or diffused effect in the engraved area."
> "If the point spacing is too large, the laser impact points become sparse, leaving detail gaps, visible graininess, and blank areas that produce an overall blurry effect."

【厂商软文｜光威激光，正文】http://www.neidiaoji.com/nd.jsp?fromColId=2&id=119

> "雕刻强度不足或过强 … 强度不足：雕刻点模糊、不清晰、图像整体暗淡，甚至部分区域无雕刻痕迹。"
> "点过大/间距过小：图像细节丢失，显得臃肿，缺乏层次感。点过小/间距过大：图像不连续，显得稀疏、苍白，缺乏立体感和饱满度。"
> "图像灰度转换问题 … 内雕机通过控制点的密度来模拟灰度，形成立体感。如果原始图片对比度不足、分辨率低，或转换软件的参数（如网点类型、灰度曲线）设置不当，就无法生成理想的三维点云数据。"

【厂商软文｜光威激光内雕 百家号，正文】https://baijiahao.baidu.com/s?id=1849183152750684532

> "特别是对于人像类作品，通过灰度调整可以加强面部轮廓的立体感，避免成品显得'平淡'或'发灰'。"
> "抖动算法通过黑白点的排列保留灰度信息，特别适合在低成本激光器上获得良好效果。"

**未找到可读正文的渠道（仅见搜索摘要，未读到评论区）**：

- B站/抖音/小红书/知乎：未取得正文（知乎正文页返回 403 或被重定向；B站仅有无关视频）。
- 已查入口：https://zhuanlan.zhihu.com/p/373913941（403）、https://www.baidu.com/s?wd=%E5%86%85%E9%9B%95%20%E7%81%B0%E5%BA%A6%20%E4%B8%8D%E5%A4%9F%20%E6%80%8E%E4%B9%88%E5%8A%9E（部分返回 403）、https://www.bing.com/search?q=%E5%86%85%E9%9B%95+%E5%88%86%E5%B1%82+%E7%81%B0%E5%BA%A6（安全验证拦截）。

## 点云逐点灰度是否被支持

**分层结论：格式与数据层面存在（3MF 体素标量值、PLY/LiDAR intensity）；但在内雕软件这一侧，未找到任何"读取每点 intensity 并映射为激光强度"的官方说明。现有软件把灰度写进"点的密度/每点驻留时间"，不是写进点属性。**

① **软件支持 PLY 点云，但只描述"保真导入"，不提 intensity**【厂商官方｜xTool，正文】https://support.xtool.com/article/2716

> "3.1 Point Cloud Engraving — This process directly imports your point cloud, faithfully preserving all details while intelligently optimizing data. It prioritizes precision, delivering high-quality engraved results."
> `PLY | | | | | √ | √`（Point Cloud Engraving、3D Photo）

② **灰度在软件里被编码成密度/时间，而不是点属性**

- 【厂商软文】http://www.neidiaoji.com/nd.jsp?fromColId=2&id=119 → "内雕机通过控制点的密度来模拟灰度，形成立体感。"
- 【厂商官方 ComMarker】https://blog.commarker.com/archives/55550 → "increase Greyscale 0 Marking Time."（灰度档位→每点打点时间）
- 【个人／二手】https://blog.csdn.net/weixin_29189987/article/details/166173115 → "灰度优化的作用是让照片里亮度接近的区域不至于生成过密或过疏的点"

③ **格式层面确有"体素带灰度值"的规范（但与本类设备无衔接证据）**

https://github.com/3MFConsortium/spec_volumetric（《3MF Volumetric & Implicit Extensions v1.0.0》，正文）

> "Every point in space has a scalar (grey-scale) value. The iso-surface at value 0 describes the surface of the same object…"
> "Elements of type `<functionfromimage3d>` define a function which can be sampled at any point in space from values on a voxel grid defined in the `<image3d>` element."

（注：xTool 的格式矩阵把 3MF 只放在 Textured Engraving 一列，未提体素值被读取：https://support.xtool.com/article/2716）

④ **"每点一个强度值"在点云数据里是常规属性，但用途是可视化/分类，不是内雕功率**

https://blog.csdn.net/YouAnKeJi/article/details/128005853（正文）

> "LiDAR点云数据中所包含的反射强度（Intensity）信息常见的取值范围有0~255和0~65535两种类型。"
> "在点云数据无RGB色彩信息的情况下为点云数据提供如黑白照片一样的可视化效果。让反射强度高的目标位置看起来明亮，让反射强度低的目标位置看起来灰暗。"

⑤ **未找到**："PLY intensity laser engraving""point cloud grayscale engraving""点云 强度 内雕"均无软件官方条目。
已查入口：https://support.xtool.com/article/2716（唯一提到 PLY 的官方页）；https://www.so.com/s?q=点云+强度+灰度+激光+内雕+每点+亮度+值+支持；https://www.lumepoint.com/（正文为纯 JS 空壳，未取得文字）。

## 未找到 / 已查入口

**未找到（含已查 URL）**

1. "手动画图层"作为固定术语的任何中文原文 —— 已查：https://www.so.com/s?q=内雕+分层+灰度、https://www.baidu.com/s?wd=内雕%20分层%20加工%20层次、https://tieba.baidu.com/f/search/res?ie=utf-8&qw=内雕%20灰度。
2. 官方明确写出"读取贴图 RGB 亮度值→映射为每点功率"的算法说明 —— 最接近的是 Creality 的"颜色越偏白的区域，雕刻效果越明显"与 ComMarker 的"Greyscale 0 Marking Time"，均未给出映射细节。
3. 任何内雕软件支持"点云逐点 intensity → 激光强度" —— 已查 https://support.xtool.com/article/2716、https://support.xtool.com/article/2811、https://blog.commarker.com/archives/55550、https://wiki.creality.com/zh/laser-engraver/falcon-t1/uv-internal-engraving。
4. RKQ（广州瑞柯齐）《内雕使用手册.pdf》正文 —— 下载入口 https://rkqgz.com/filedownload/825353（页面存在：https://rkqgz.com/xzzx），PDF 无法在本次工具链中解析；Scribd 抓取页 https://www.scribd.com/document/1004025387/ 被网络拒绝（ERR_CONNECTION_REFUSED）。仅搜索引擎摘要可见其术语："将彩色图片转变为256 级的灰度图。在灰度图状态下，可以对图片进行[对比度]与[亮度]的调整"。

**读不到正文的大流量渠道（仅标题/摘要级）**

- Facebook 群组（内雕实操主战场）全部连接重置，例：https://www.facebook.com/groups/1930501284484427/posts/2112720546262499/（摘要："Has anyone found good setting for inner engravings of full 3D models/meshes? Mine come out very transparent and hard to see, especially details."——**仅读到搜索结果摘要，未读到正文/评论**）。
- YouTube 全站 ERR_CONNECTION_RESET，例：https://www.youtube.com/watch?v=1X0SsUpDBzs（标题 "I Tested Crystal Engraving Settings… Here's What Actually…"——**仅标题**）。
- Reddit 网页直连被重置，本文所有 Reddit 引文均通过 PullPush 归档 API 读取正文/评论（`https://api.pullpush.io/reddit/search/comment/?link_id=…`），permalink 已给出可核对路径。

**已完整读到正文的入口（供复核）**
https://blog.commarker.com/archives/55550 ｜ https://blog.commarker.com/archives/55567 ｜ https://blog.commarker.com/archives/55343 ｜ https://blog.commarker.com/archives/55361 ｜ https://support.commarker.com/hc/en-us/articles/49718242161561-How-to-Perform-3D-Inner-Engraving ｜ https://support.xtool.com/article/2716 ｜ https://support.xtool.com/article/2811 ｜ https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving ｜ https://wiki.creality.com/zh/laser-engraver/falcon-t1/uv-internal-engraving ｜ https://wiki.creality.com/zh/laser-engraver/falcon-t1/t1-faq ｜ http://www.neidiaoji.com/nd.jsp?fromColId=2&id=119 ｜ https://baijiahao.baidu.com/s?id=1849183152750684532 ｜ https://blog.csdn.net/weixin_29189987/article/details/166173115 ｜ https://blog.csdn.net/YouAnKeJi/article/details/128005853 ｜ https://github.com/3MFConsortium/spec_volumetric

**一处必须点明的官方冲突（供判断，不做调和）**

ComMarker 要求"单层表面、不得有空腔"（"inner glass engraving relies on marking only one surface"，https://blog.commarker.com/archives/55567）；中文系软件则用"层数 3~4 层、层距 0.35mm"在 Z 向叠点来提亮（https://blog.csdn.net/weixin_29189987/article/details/166173115）。两者对"一个模型该被打几层"给出相反要求。
