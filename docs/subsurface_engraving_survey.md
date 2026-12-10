# 激光内雕工艺、软件流程与文件语义背调

日期：2026-12-05  
范围：透明水晶／玻璃的亚表面激光内雕，重点回答 snowglass 下游软件怎样把模型变成加工点，以及“独立实体是否等于爆点”。普通表面打标、切割和金属浮雕资料不作为内雕证据。

灰度专题另见 `docs/subsurface_grayscale_survey.md`：它回答 0–255 灰度在物理、上游文件、CAM 与交付文件中的落点；原始检索轨迹在其 `subsurface_grayscale_reports/`。据此形成的方向决策见 `decisions.md` D25。本文与灰度专题并列，不互相替换。

## 0. 证据口径

- **A 级**：设备／软件厂商官方页面、官方手册或原始论文；关键页面已由主会话重新抓取核对。
- **B 级**：并行检索取得的官方 PDF／教程摘录，尚未在主会话逐页重抓；引用时保留产品、版本和适用范围。
- **推断**：由几何、物理定义或多项资料推出的工程结论，不冒充厂商算法。
- **未知**：公开资料没有给出答案，不能用普通 3D 打印切片逻辑补齐。

本报告是调研输入，不是 snowglass 已拍板的导出改造指令。

## 1. 先给项目最重要的结论

1. **没有找到“一个 OBJ／STL／STEP 独立实体＝一个激光爆点”的官方依据。** xTool 官方反而明确描述网格模型通过大量离散脉冲形成微爆点；因此不能按对象数量推爆点数。
2. **下游没有一种统一 CAM。** 已核实三类路径：直接网格加工并选择扫描／打点／实体填充；网格在软件内生成点云和层；直接导入点云。
3. **“必须先由用户转点云”不是行业统一要求。** EasyCrystal 明确这样工作；xTool 可直接导入网格或 PLY 点云；ComMarker 可导入 STL/OBJ 后在软件内预览点云。
4. **当前大量贴面独立方块不是已验证的下游交付契约。** 它们只是 snowglass 的几何表示。ComMarker 官方明确警告重叠表面、内部结构会产生额外点、双轮廓或鬼影。
5. **融合值得优先做 A/B 试验，但不能直接宣布为普遍正确。** 对表面导向采样，去内部面有直接工程理由；对理想体积 occupancy 采样，并集可能等价。公开手册没有公开目标软件的实际算法。
6. **17GB OBJ 的确与独立封闭实体、重复顶点和内部面有关，但 OBJ/STL 本身不是 BREP。** 文件小不等于加工语义正确，文件大也不能反推机器按实体打点。

因此当前最稳妥的项目表述是：

> 独立封闭 subcell 是 snowglass 当前的几何导出表示，不是下游软件保证的爆点单位。下游可能按表面、实体填充、点云、点距和层参数处理；目标软件与测试件必须另行确认。

## 2. 激光内雕的物理过程

装饰内雕不是把表面打标头简单伸进玻璃。材料在焦外近似透明，紧聚焦后，焦点区域达到非线性吸收、改性或光学击穿阈值，在内部形成散射可见的改性点／微爆点；表面与焦外区域必须保持在损伤阈值以下。

IMRA 的透明材料加工说明支持“焦点内部吸收产生三维改性”和“阈值可使结构小于光学聚焦光斑”。Stuart 等人的介质损伤研究还说明，不同脉宽区间的损伤机制不同，不能只用一套“多光子吸收”解释所有设备。[1][2]

公开资料同时存在 532 nm、纳秒级内雕机和 355 nm UV 内雕机；飞秒折射率改性、装饰内雕微爆点和普通表面烧蚀不是同一工艺。不能把某篇飞秒论文的参数直接套到 K9 商品机。

以下只是参数关系，不是推荐配方：

- 单脉冲能量为 $E_p$、脉宽为 $\tau$ 时，忽略脉冲形状因子，$P_{\rm peak}\approx E_p/\tau$。
- 重复频率为 $f$ 且每脉冲能量相同时，$P_{\rm avg}=E_pf$。
- 每点需要 $N$ 个脉冲时，仅考虑出光能力，$r_{\rm dot}\le f/N$；实际点速还受振镜、Z 轴、跳转和通信限制。
- 总加工时间的理想下限量级为 $t\approx N_{\rm dot}/r_{\rm dot}$，实际还要加换层与运动开销。
- 点距、层距和有效点径共同决定白度、重叠、热与应力。光学光斑、显微改性点和厂商“雕刻点大小”不能混为一谈。

## 3. 已核实的三类数据制备流程

### 3.1 网格直接进入设备软件，由用户选择加工模式

xTool F2 Ultra UV 官方流程是：安装内雕镜头与平台，测量水晶，输入 XYZ、位置和折射率，导入模型，缩放到材料内部，选择 K9 以载入推荐参数，然后 Process、Preview、Start。[3]

官方列出的模型格式包括 STL、OBJ、AMF、3MF、GLB、PLY，并建议模型不超过 100MB；这是加载性能建议，不是三角面上限。[3]

其加工模式表进一步区分：[4]

- STL：Scanning、Dotting、Solid；
- OBJ／3MF：Scanning、Dotting、Textured；
- PLY：Point Cloud、3D Photo。

Dotting 官方定义为大量离散脉冲形成微爆点；Point Cloud 则是直接导入点云。**这套资料同时否定“所有模型都按同一算法处理”和“一对象一点”。**

### 3.2 网格在软件内生成点云和分层数据

EasyCrystal 的官方 Assistant 明确是：打开模型、选坐标系、选水晶尺寸、转成激光文件、保存、发送；输入推荐 STL/DXF，输出 3D point cloud／激光文件。[5]

并行检索到的 RK-CAD 官方手册也明确写出 STL/OBJ 导入、XY 间距、Z 间距、层厚、层数，以及“生成点云数据并完成切片”。这是 B 级资料，具体算法仍未公开。[6]

ComMarker Omni X 的公开流程则包括 STL/OBJ 导入、水晶尺寸、模型定位、Point Cloud Preview、参数、Preview、Start。说明用户不必先提供独立点云文件，但软件内部仍有点云阶段。[7]

### 3.3 直接点云输入

xTool 的 PLY Point Cloud 路径和 Cockpit3D 的数据表示都支持“内部 XYZ 点”作为加工数据，而不是把封闭实体当加工单位。[4][8]

Cockpit3D 明确说每个点对应位于特定 XYZ 坐标的一次聚焦脉冲；这是其系统描述，不能推广为所有机器永远“一脉冲一点”。它同时指出不同机器需要不同点密度和层距。

## 4. “切片”在这里到底做什么

公开资料可确认的阶段是：

```text
模型／照片／点云
  → 材料尺寸、位置与折射率
  → 模型姿态和内部位置
  → 表面、纹理、实体或体积数据制备
  → 点云、分层坐标或扫描路径
  → 点距、层距、驻留／脉冲／运动参数
  → 焦点与折射补偿
  → 预览和设备执行
```

没有找到跨设备统一的 G-code、通用中间格式或统一点云生成算法。

Sculpfun／SGD Laser 对切片参数定义得最清楚：同层为 XY 点距，相邻层为 Z 间距，层数为垂直分层总数。它还公开了纹理灰度到打点时间的映射、标刻次数、速度、功率、频率、Q 脉宽和振镜延时等设置。[9]

这些参数只证明该产品怎样工作，不能给所有机器补出相同界面。

## 5. 工艺参数的实际含义

| 类别 | 参数 | 已确认含义与边界 |
|---|---|---|
| 几何 | 水晶 XYZ、模型位置与缩放 | 决定可加工范围、焦点路径和内容是否在材料内；不是导出后才补的包装信息 |
| 光学 | 折射率、焦点深度、Z 校准 | 错误会造成深度偏移、畸变或层距异常；不同材料／曲面需标定 |
| 点阵 | XY 点距、Z 层距／层数 | 控制空间采样密度；过疏缺点，过密会能量重叠、细节融合、时间和应力增加 |
| 激光 | 单脉冲能量、频率、脉宽、功率界面 | 各机器控制方式不同；百分比功率不等于跨设备统一物理量 |
| 点加工 | 驻留／打点时间、每点脉冲数 | 影响单点能量累积、亮度和点形貌；一脉冲一点不是通用事实 |
| 运动 | 振镜速度、跳转、开光／关光／稳定延时 | 实际点速不只由激光频率决定 |
| 图像 | 灰度、纹理、密度、阈值、重复次数 | 可通过点密度、驻留或重复加工改变明暗；具体映射是产品相关的 |

一个 B 级产品实例：ComMarker Omni X 教程给出 40kHz、10ns、XY/Z 0.06mm、驻留 400µs 等示例，但它绑定设备、功率版本和镜头，**不是 snowglass 或 K9 的通用推荐值**。[7]

## 6. 格式与“实体＝爆点”核查

| 格式 | 格式本身能表达什么 | 不能据此推出什么 |
|---|---|---|
| OBJ | 顶点、面、可选 `o/g` 对象名与分组 | 不保证导入器保留分组；不保证一个对象是封闭 solid；不保证一对象一爆点 |
| STL | 三角面片、法线和顶点 | 没有可靠的多对象场景和逐 subcell 身份；导入器按连通性拆壳也不是格式保证 |
| STEP | solid、closed shell、装配与 BREP | 本次核查的主要内雕输入列表未列 STEP；即使可读，也不保证逐 solid 打点 |
| 3MF | 三角网格容器及扩展 | xTool 接受普通 3MF 不等于接受 snowglass 自定义体积灰度扩展；需按目标软件测试 |
| PLY 等点云 | XYZ 点及可能的属性 | 仍需确认目标软件是否直接按点加工、怎样优化／去重、支持哪些属性 |

**本次没有任何资料支持按 OBJ 对象数、STL 壳体数或 STEP solid 数决定爆点数。**

## 7. 相邻独立方块与融合体

两者几何上不同：

- 独立封闭方块：接触处保留两套内部界面，每个实体有完整外壳和重复顶点。
- 真正布尔并集：只保留并集外边界，内部面消失；总体积不变，外表面积与拓扑数量下降。
- 只改 OBJ 编组或 STEP 装配名：不删除任何内部面，不是融合。

对结果的影响取决于软件算法：

1. **表面导向采样**：内部面可能被当成真实表面，融合或至少去内部面值得优先验证。ComMarker 对重叠面、内部结构的额外点／鬼影警告支持这个试验方向。[10]
2. **理想体积 occupancy 采样**：同一全局格点、按几何并集判内外并正确去重时，独立贴面方块与并集理论上可能相同；没有公开资料证明实际软件满足这些条件。
3. **逐对象独立采样**：每个对象分别对齐采样原点或接触面重复采样时，两者可能不同；本次也未找到厂商公开算法可确认这一点。

所以“融合一定更好”和“两者一定等价”都超出证据。可以确认的是：**当前独立实体假设没有资格阻止融合试验。**

## 8. 建议的最小 A/B 试件

在选定目标软件后，用同一水晶、同一位置与同一组加工参数比较：

1. 两个精确贴面的独立封闭立方体；
2. 同样外形的真正布尔并集；
3. 两个立方体仅编组、不并集；
4. 若支持直接点云，再加入相同目标 XYZ 坐标的显式点云组。

先比较软件内的导入对象数、点云／层预览、点数和接触界面的点分布，再做小样，观察额外点、双轮廓、鬼影、局部过密与缺点。不要用大作品做第一次试验。

若目标软件支持直接点云，snowglass 已有确定性占用坐标，直接点云是应优先评估的交付路径；但是否保留原径向填充、是否按设备点距重采样，属于后续产品决策，本报告不擅自改算法。

## 9. 仍然必须向设备方或实测确认的事项

- 目标软件在指定模式下是表面采样、实体填充还是直接点云加工；
- 是否保留 OBJ 分组、是否按对象分别采样、是否跨对象去重；
- 实际接受的 3MF 扩展和点云字段；
- K9 批次在该机器上的波长、脉宽、单脉冲能量、NA、有效点径、点距和层距窗口；
- 每点脉冲数、有效持续点速和运动开销；
- 灰度 LUT、纹理到驻留／密度的映射；
- 模型文件大小、对象数、三角面数和点数的实际限制。

本次没有找到一份公开资料同时给全上述参数，因此不提供所谓通用 K9 工艺配方。

## 10. 核心来源

1. IMRA，Transparent Materials Processing：https://www.imra.com/applications/transparent-materials-processing （A，焦点内部非线性吸收与阈值）
2. Stuart 等，Nanosecond-to-femtosecond laser-induced breakdown in dielectrics：https://www.osti.gov/biblio/278537 （A，脉宽与损伤机制）
3. xTool，Start Inner Engraving with F2 Ultra UV：https://support.xtool.com/article/2708 （A，格式、材料、折射率、流程、点距与层距）
4. xTool，Inner Engraving File Types：https://support.xtool.com/article/2716 （A，网格加工模式、Dotting、PLY 点云）
5. EasyCrystal Software：http://www.easycrystal.de/eng/software.html （A，模型→点云／激光文件）
6. RK-CAD 手册索引：https://rkqgz.com/xzzx （B，STL/OBJ→点云与切片）
7. ComMarker Omni X Operation Tutorial：https://commarker.com/dist/js/uploads/Machines/OmniSeries/OmniX/Manual/OmniXOperationTutorial.pdf （B，产品流程与参数示例）
8. Cockpit3D，Subsurface Laser Engraving Software：https://www.cockpit3d.com/subsurface-laser-engraving-software （A，点坐标、脉冲与设备相关层距）
9. Sculpfun V5 内雕教程：https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving （A，XY/Z、层数、纹理与打点时间）
10. ComMarker，OBJ 模型清理建议：https://blog.commarker.com/archives/55567 （A，重叠面与内部结构缺陷）
11. Schaffer 等，Micromachining bulk glass by femtosecond pulses：https://doi.org/10.1364/OL.26.000093 （A，论文实验背景，不作设备配方）
12. Full Spectrum Laser，照片到三维内雕流程：https://fslaser.com/blog/a-photo-into-a-3d-subsurface-glass-engraving （B，照片→深度→体素／点密度）

证据映射可离线复核：

```powershell
uv run --offline --script scripts/check_subsurface_sources.py
```

脚本也支持 `--online` 重新抓取核心网页；网络失败只表示当次抓取失败，不自动推翻已经保存的证据文本。

## 11. 追加核查：点云与灰度实体的具体输入格式

### 11.1 点云确实能吃，但按目标软件区分

| 目标／资料 | 已查到的格式 | 能确认什么 | 仍缺什么 |
|---|---|---|---|
| xTool F2 Ultra UV 官方 | PLY Point Cloud／3D Photo | 官方明确存在直接点云加工路径，不只是把 PLY 当网格列出 | 官方公开页未给点仅 PLY 的字段表、ASCII／binary 版本、单位与坐标轴规范 |
| Creality Falcon Design Space 官方 | PLY 与 GLTF/GLB/OBJ/FBX/STL/3MF 并列 | PLY 扩展名可导入，带纹理模型可走纹理雕刻 | 没明确说无三角面的纯点 PLY 是否一定进入直接点云加工，不能仅凭扩展名保证 |
| LaserTools／Crystal Studio | 点云导出 PLY、PCD、XYZ、DXF；另有机器项目格式 | PLY 是默认通用交换；PLY 可含 XYZ、RGB、intensity 等字段，但内雕指南明确说点本身无颜色，明暗来自密度 | 第三方工具自称“多数激光器默认”不能替代每台机器官方字段规范 |
| Paul Bourke 的实际科学内雕案例 | 最小 DXF `POINT` 实体，代码 10/20/30 存 XYZ | 实际机器曾直接用点云 DXF，案例达 150万、170万点 | 是 2008 年特定机器，不代表现代设备统一支持 |

**关键格式细节：PLY 同时能装网格和纯点。** Crystal Studio 的“导入网格”会拒绝无三角面的纯点 PLY，但它的“导出加工点云”又生成纯点数据。因此测试时必须检查 header 的 `element vertex`、`property x/y/z` 和是否存在 `element face`，不能只看 `.ply` 后缀。

PLY 容器允许 RGB/intensity，不代表激光器会把它解释成能量或驻留。当前最稳妥的公共语义仍是 **XYZ 坐标＋空间密度**；若要逐点能量，必须取得目标机器的项目格式或明确文档。

### 11.2 带灰度实体有支持，但主要是表面纹理，不是体灰度

- **ComMarker 官方明确支持 OBJ＋MTL＋JPG/PNG 等纹理文件。** 软件读取表面纹理，缺失文件会丢细节；这是带灰度／颜色表面纹理的实体工作流。[13]
- **Sculpfun／SGD Laser 明确把模型纹理转成 0–255 灰度，并按明暗调整打点时间。** 这是已查到的最清楚“纹理灰度→加工量”映射，但页面没有给完整输入扩展名表。[9]
- **xTool 的 OBJ／3MF 可走 Textured，Creality 接受 GLTF/GLB/OBJ/FBX/STL/3MF/PLY 并建议带纹理模型开启纹理雕刻。** 这些证明表面纹理路线存在，不证明任意体素标量字段会被读取。[4][14]

因此必须区分：

1. **表面纹理灰度**：有明确产品路径，格式以 OBJ＋MTL＋纹理图最有官方操作依据，其他 textured GLB/GLTF/FBX/3MF 按设备核实。
2. **内部每个体素一个连续灰度值**：本次没有找到目标内雕软件直接接受的公开证据。普通 3MF 可导入不等于读取 snowglass 的体积灰度／`sg:gray`。
3. **用空间点密度表达内部灰度**：有点云加工依据，也是当前与 snowglass 二级占用最接近的路线。

### 11.3 对 snowglass 的实际格式候选

- 第一候选应是**纯点 PLY 小样**：顶点元素只含 XYZ，不带面；先 ASCII 便于检查，再评估 binary little-endian 以控制体量。这是试验起点，不冒充 xTool／Creality 已公布完整 schema。
- 为老式或明确要求的软件保留 **XYZ 文本、DXF POINT** 作为候选；不要在未确认前全量生成数千万点。
- 当前带灰度 3MF 继续定位为工程存档／转换源。若做 textured OBJ，那是另建“表面纹理作品”，不是现有内部灰度体数据的无损导出。

追加来源：

13. ComMarker，OBJ＋MTL＋纹理内雕教程：https://blog.commarker.com/archives/55550
14. Creality，UV 水晶内雕教程：https://wiki.creality.com/zh/laser-engraver/falcon-t1/uv-internal-engraving
15. LaserTools，PLY／PCD／XYZ 格式指南：https://lasertools.ai/resources/guides/point-cloud-formats-ply-pcd-xyz
16. LaserTools，Crystal Studio 点云导出流程：https://lasertools.ai/resources/guides/crystal-studio-walkthrough
17. Paul Bourke，Data visualisation in crystal：https://paulbourke.net/miscellaneous/crystalengraving/
