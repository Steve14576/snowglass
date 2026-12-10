# 照片灰度到点云：原始取证报告（R2）

> 归档说明：并行检索子任务原始输出，未二次润色。主会话已用于 `docs/subsurface_grayscale_survey.md` 的 G13、G23、G24、G29、G30 号证据；"未找到"清单原样保留。
> 目标：搞清楚一张 2D 照片（0-255 灰度）进入内雕软件后，到底被变成什么——具体数学操作、公式或伪代码、参数名。

---

## 路线A 抖动/网点

**A1 结论：内雕里"灰度→亮度"不是 2D 半调抖动，而是"点阵密度"（3D 点云的空间密度）。**

- xTool（一手厂商文档）："A dot matrix, not a line. Instead of 'drawing,' the laser plots a 3D grid of points. **Denser dots read as brighter**, lighter areas of your image." → https://www.xtool.eu/blogs/how-to/subsurface-laser-engraving
- LaserTools（Crystal Studio）："These points carry no colour. **Tone and contrast come entirely from point density** — pack the points tightly and that region reads as bright; spread them out and it reads as shadow. Your eye blends the varying dot density into a greyscale image floating in the crystal." / "**Each point in the file becomes one dot in the crystal**, and together those dots form the image." / "Most crystal jobs sit between **fifty thousand and a million points**" → https://lasertools.ai/resources/guides/what-is-a-point-cloud
- Sculpfun V5（参数名级）："**XY间距**：同一层内相邻坐标点的水平间距。值越小，点越密集，模型细节越丰富，但雕刻时间越长。""**Z间距**：相邻两层之间的垂直间距。""**背部密度**：调整模型背部雕刻点的疏密程度，值越大点越密集。" → https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving

**A2 结论：灰度并不直接决定点是否存在；软件先对它做二值化（阈值），低于阈值完全不雕刻。所以进入点云前，灰度已被压成 1 bit。**

- Sculpfun 原文："**模型处理灰度阈值**：设置灰度图像的**二值化阈值**，灰度值高于此阈值的区域将会被雕刻，低于此阈值则不雕刻。" → 同上
- Creality UV 水晶球内雕："系统默认选择'灰度滤镜'……原则上，模型/图像中颜色越偏白的区域，雕刻效果越明显（白化度越高）" → https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving

**A3 结论（开源代码，最硬）：灰度只用于"取阈值"，之后被整体丢弃；点密度是一个全局标量参数，不随像素灰度变化。**

`image_preprocess.py`（灰度化用 BT.601 权重）：

```python
gray = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

def otsu_threshold(arr):
    hist, _ = np.histogram(arr.ravel(), bins=256, range=(0, 256))
    ...
            var = w_b * w_f * (m_b - m_f) ** 2
            if var > best_var: best_var = var; best_t = t
    return best_t

def extract_mask(gray, threshold=None, invert=None, *, denoise=True):
    work = np.asarray(Image.fromarray(gray).filter(ImageFilter.MedianFilter(size=3)))
    t = otsu_threshold(work) if threshold is None else int(threshold)
    mask = work <= t if inv else work >= t        # ← 0-255 在这里被压成布尔
    mask_img = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    return mask.astype(np.bool_), t, inv
```
→ https://github.com/Valkqs/CrystalEngraving/blob/main/image_preprocess.py

`sparsify.py`（密度是常数，不是 f(g)）：

```python
density = float(np.clip(density, 0.05, 1.0))      # 调用方传 0.75
...
n = max(1, int(np.ceil(z_cands.size * density)))  # 逐列按比例保留
keep = _evenly_pick(z_cands, n)
```
→ https://github.com/Valkqs/CrystalEngraving/blob/main/sparsify.py

`voxel.py`（两视图二值掩膜直接做体素雕刻，全程无灰度通道）：

```python
front, t_front, inv_front = extract_mask(front_gray, threshold, user_invert, denoise=True)
side,  t_side,  inv_side  = extract_mask(side_gray,  threshold, user_invert, denoise=True)
voxels = carve_dual_cover(front, side, depth_face_bridge=..., edge_strip_fill=..., edge_wall_wrap=...)
voxels = sparsify_uniform(voxels, density=0.75, uniform_strength=0.25, target_front=front, target_side=side, ...)
return VoxelResult(points=[[float(x), float(y), float(z)] for y, x, z in zip(*np.where(voxels))], ...)
```
→ https://github.com/Valkqs/CrystalEngraving/blob/main/voxel.py

**A4 结论："网点/半调"只以勾选项形式存在，未见算法内核。**
抖音内雕教学贴（视频文案）："图像处理参数：勾选 **灰度反转 网点** 功能"——仅见搜索摘要，无直达页（入口：`https://www.so.com/s?q=内雕+灰度+打点次数+能量`，结果项域名 www.douyin.com）。标注为【弱证据】。

**A5 结论：Floyd–Steinberg / ordered dither 用在内雕上：未找到。**
已查：https://patents.google.com/patent/CN103625189A/zh、https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving、https://lasertools.ai/resources/guides/what-is-a-point-cloud、https://www.xtool.eu/blogs/how-to/subsurface-laser-engraving、https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving、https://github.com/Valkqs/CrystalEngraving；Floyd–Steinberg 相关结果全部指向**表面**雕刻（LightBurn / 玻璃表面 dither），与内雕无关。

## 路线B 每点重复/能量

**B1 结论：亮度 = 沿视线方向"叠层数"，最白处点亮全部层；旧版本是"所有层打在同一位置"，即同一点重复打 N 次。**

LaserTools Crystal Studio 逐字原文：

- "**Portrait layers HD** — …It **stacks several depth layers per point, so brightness builds up along the viewing ray and the whitest areas light every layer** — that is what gives a crystal bright highlights and a dimensional read. It also spreads the stacked layers across a finer grid instead of repeating the same spot…"
- "**Portrait layers** — marked legacy. The same stacking, **with every layer on the same spot**."
- "**Layers** — how many depth layers to stack: **2 to 8 on Portrait layers, 4 to 8 on Portrait layers HD**. **More gives a brighter**, more dimensional read; fewer are flatter and faster."
- "**Z Step (mm)** — spacing between the stacked layers."
- "**Tone shaping** — shifts the balance between shadows and highlights. Lower flattens contrast; higher deepens shadows."
→ https://lasertools.ai/resources/guides/crystal-studio-walkthrough

即：$N_{\text{layers}} \in [4,8]$（HD）/ $[2,8]$（legacy），局部亮度↑ ⇒ 被点亮的层数↑（"whitest areas light every layer"）。**$N=g$ 的插值表达式未公开 → 未找到。**

**B2 结论：单点亮度还由"打点时间（dwell, μs）"直接控制，灰度 0–255 映射到两个端点时间。**

Sculpfun 原文：

- "纹理图模块支持调整纹理效果，系统会将导入的纹理转换成灰度处理（**灰度值0-255**），并**根据图像的明暗程度自动调整激光打点时间**，实现灰度渐变的雕刻效果"
- "**灰度值为0/255的打点时间**：根据灰度值设置雕刻该点的打点时间。数值越大，雕刻越深。**值为0时不雕刻**。"
- "**打点时间（μs）**：激光对水晶**单个点的作用时长**，**时间长，单个点能量累积多，更明亮**但尺寸可能大；时间短，点暗且小，在内雕中用于调节图案明暗层次。"
- "**标刻次数**：**每一层激光的重复雕刻次数**。次数越多，该层的雕刻深度和颜色越深，可用于实现加厚效果。"
- 能量侧参数：标刻速度(mm/s)、功率(%)、频率(KHZ)、Q脉宽(μs)、开光延时、关光延时、结束延时、拐角延时、跳转速度、跳转延时、打点时间(μs)
→ https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving

即：$t(g)$ 由 $t(0)$（=不雕）与 $t(255)$ 两个端点定义；**插值律（线性/伽马/查表）文档未给 → 未找到。**

**B3 结论（专利，步骤级）：灰度→能量→点阵打点，三步。**
CN103625189A《一种浮雕实现装置及其实现方法》摘要原话："步骤1）**提取照片中的灰度值**；步骤2）**将所述灰度值转换为激光能量值**；步骤3）根据所述激光能量值进行**点阵式打点**" → https://patents.google.com/patent/CN103625189A/zh （仅获摘要，权利要求全文抓取失败）

**B4 结论（专利，权利要求级）：灰度可直接映射到"脉冲宽度"。**
CN105057892A 权利要求 3 原话："将**脉冲宽度与灰度值**对应起来，从而实现**雕刻深度与灰度值**的对应。" → https://patents.google.com/patent/CN105057892A/zh （仅获权利要求片段，全文抓取失败）

**B5 结论（机理侧）：亮度来自"微爆裂点的散射"，单点能量由脉冲能量×脉冲数×点间距共同决定。**

- jiale laser："The software then automatically processes the data into a point cloud, performing layer segmentation, path planning, and optimization of the marking sequence… **managing pulse energy and point spacing**" → https://jialelaser.com/creating-opacity-within-transparency-how-3d-subsurface-laser-engraving-machines-work/
- Teng et al. 2011 摘要："Traditional white internal engraving is formed by scanning pulsed laser when the light intensity at the focal point inside the transparent glass is much higher than the glass damage threshold, resulting in the formation of **micro-cracks** near the focal point… 3D white color internal engraving is realized due to **the light scattering of the micro-cracks**."（Teng Y., Zhou J., Lin G., Jiang X., Qiu J., *Journal of the Chinese Ceramic Society* 39(4):657-661, 2011）→ http://hdl.handle.net/10453/116356 （Closed Access，仅摘要）
- Mottay E. P. et al., "Industrial ultrafast internal engraving laser system for anti-counterfeiting applications", 2008 → https://doi.org/10.1117/761189 （未获正文）

**B6 "同一点打 N 次、$N=f(g)$" 的显式公式：未找到。**
已查：https://patents.google.com/patent/US5637244A/en、patents 镜像（`patents.glgoo.top` 返回 468）、patents.justia.com/patent/5637244、freepatentsonline.com/5637244.html、worldwide.espacenet.com、patentguru.com/US5637244A、https://patent.su/?p=11641（RU2153988C1 全文，仅浸液/增透板，无灰度式）、patenton.ru/patent/RU2295506C2（403）、patentdb.ru/patent/2295506（403）、allpatents.ru/patent/2295506.html（403）、freepatent.ru/patents/2295506（DNS 失败）。

## 深度来源

**D1 结论：单张照片的深度来自"单目深度估计模型"，有具体模型名，非视差、非亮度当深度。**
"**Mesh Studio estimates depth from a single image and builds a 3D mesh from it** — no 3D modelling required." 模式与模型名：

- 2D — Flat v2 / Flat v1（平面网格，免费）
- **2.5D — "depth relief from a single photo"**：Dimensional v4（默认，人/宠物/多数场景）、Scenic v2（风景建筑街景）、Persona v1（人像）
- 3D — **3Dimensional v2**，Beta，100 credits，360° 彩色纹理网格
→ https://lasertools.ai/resources/guides/mesh-studio-walkthrough

**D2 结论：Cockpit3D 用"用实测三维数据训练的重建系统"推断深度，明确否认照片自带深度。**
"A photograph contains brightness and color information but **no physical depth**… the system estimates spatial structure including foreground separation, facial contours, hair volume, and body proportions. Cockpit3D performs this conversion **using a trained reconstruction system derived from measured three-dimensional subject data**." 流程：Image segmentation → Depth reconstruction → Volumetric interpretation → Point optimization → Laser preparation；输出 X,Y,Z + 层序 + "density adjusted for optical clarity" → https://www.cockpit3d.com/what-is-cockpit3d

**D3 结论：内雕软件里的"深度"其实是采样出来的（层数×Z间隔），不是图像推出来的。**
"Crystal Studio engraves meshes, not flat images. Create a 2D mesh from your photo in Mesh Studio, send it across… **the conversion is what builds the depth**." + `Layers 2–8` + `Z Step (mm)` → https://lasertools.ai/resources/guides/crystal-studio-walkthrough
Sculpfun 同义参数："**层数**：模型被划分的垂直分层总数……默认值为1，表示仅单层雕刻，无立体厚度。" → https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving

**D4 结论：开源实现用"双图视觉外壳（visual hull）"，即前视+侧视双投影体素雕刻；单图做不了立体。**
README："从两张 2D 图片生成 3D 立体点阵雕刻：从正视图（-Z）方向看到第一张图，从侧视图（-Y）方向看到第二张图"；模块 `carve_dual_cover(front, side, ...)`、`pick_z_for_front`、`pick_y_for_side`、`_align_side_x`、`close_side_z_gaps` → https://github.com/Valkqs/CrystalEngraving/blob/main/voxel.py

**D5 结论："把灰度当深度（高度图）"只出现在表面浮雕支路，不在内雕主链。**

- LaserTools 产品线明确分叉：Embossing Studio "Load an image, generate a **bas-relief height map with emBOSS v1.0**, fine-tune the depth and crop, then export an **8-bit PNG**" → https://lasertools.ai/resources/guides（列表页原文）
- xTool 表面 3D 雕刻："灰度图像在3D激光雕刻中的作用……什么决定了深度呢？**灰度图像或高度图**" → https://wiki.xtool.cn/zh/xtool-school/3d-engraving

**D6 补充（点云软件侧一手功能清单，无灰度→密度公式）**：LaserImage 点云转换软件"利用层的概念，可以分别控制不同三维实体的表面点密度，棱边点密度""提供3种点云分布方式：（1）均匀布点方式Uniform，（2）随机布点方式Non-uniform，（3）交叉布点方式Cross""通过设定点云炸裂的距离来进行点云过滤" → https://www.cnblogs.com/ucancad/archive/2013/05/01/3052772.html

## 未找到（含已查入口）

- **Floyd–Steinberg / ordered dither 在内雕灰度处理中的实现或文档**：已查 https://www.xtool.eu/blogs/how-to/subsurface-laser-engraving、https://lasertools.ai/resources/guides/what-is-a-point-cloud、https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving、https://github.com/Valkqs/CrystalEngraving/blob/main/image_preprocess.py、https://www.so.com/s?q=内雕+网点+算法
- **脉冲数 N 与灰度 g 的显式表达式 $N=f(g)$**：已查 https://patents.google.com/patent/US5637244A/en、CN103625189A、CN105057892A、https://patent.su/?p=11641、http://hdl.handle.net/10453/116356
- **"灰度值为0/255的打点时间"之间的插值律（线性/伽马/查表）**：厂商仅给两端点
- **LaserTools "Layers" 与局部亮度之间的具体映射函数**：仅有 "whitest areas light every layer"
- **CN103625189A 权利要求/说明书全文**：Google Patents 抓取超时/被拦截；`patents.glgoo.top` 468；`patentguru.com` 468
- **US5637244A（Erokhin / Podarok International，1993 优先，1997-06-10 授权）全文与权利要求**：已查 patents.justia.com、freepatentsonline、espacenet、patentguru、glgoo 镜像，均未取得
- **RU2295506C2 / RU2472629 全文**：patenton.ru、patentdb.ru、allpatents.ru、freepatent.ru 全部 403 或 DNS 失败
- **CN1394659A 正文**：PDF 为 CCITT 扫描件，文本层为乱码
- **Teng 2011 综述全文**：Closed Access，仅摘要
- **《基于DXF文件的激光雕刻系统的设计与实现》(2015, 137页) 正文**：豆丁需登录
