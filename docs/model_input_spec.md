# 模型输入规范：从陌生模型到拓扑

这份文档回答：**如何把一个逻辑模型包安全、明确地导入 Snowglass；有哪些文件、能读哪些权重、按什么规则解释、确认后如何创建工程。**

2026-12-21 导入重构已实施，尚待本轮测试和用户核验。本文现行契约覆盖本地与 Hugging Face 两条来源；历史探针结果不作为新实现已通过的证据。外部库调研保存在 `import_reference_netron_transformers.md`，它是参考材料，不代替这里的已确认边界。文件格式、`config.json`、不同模型类型与其它生态格式的说明见 `model_formats_overview.md`，同样是参考笔记，不是扩展现有支持范围的承诺。

它只管「模型文件 → 内部表示 → 拓扑」这一段。拓扑怎么落盘、工程目录怎么组织，见 `project_format.md`；具体算法与排版参数见 `editor_spec.md`。

---

## 1. 目标与非目标

**目标**

- 一个新工程只对应一个逻辑模型包；一个包可以有主塔、视觉附件、多文件和 safetensors 分片，不等于只能有一个文件。
- 输入支持 GGUF 单文件、可选 mmproj；safetensors 单文件、显式分片索引或模型目录。config 可缺失，缺失时按名字降级，不因不像柱体而拒绝。
- HF 来源先指定 repo/revision，解析为固定 commit，显式选主文件集及可选视觉附件，只下载这些文件。
- 输出先是检查报告和拓扑草稿，不写工程、不计算权重；用户确认创建后才事务发布一个新工程。文件集歧义必须让用户选，不能把多套量化/多个独立模型自动并集。

**非目标**

- 不推断计算图的连接顺序（文件里没有，见 §9）。
- 不保证语义槽位 100% 正确；判断不了时必须显式降级，不得静默猜测。
- 不为没有层栈的结构造层；CNN 的 safetensors 可以平铺查看。ONNX、PyTorch bin/pickle 等其他格式明确拒绝。
- 不执行远程建模代码，不引入 Transformers/PyTorch runtime；分片 GGUF 本版明确拒绝，不能当独立模型数组处理。
- 不迁移或重生成已导入工程，不重切旧缓存。新产物的报告真实化不要求旧错误元数据逐字延续。

**判据**：一个陌生模型进来的结果只允许规则匹配、明确降级或阻断。规则匹配必须给出实际匹配和原名降级的数量，不能用“架构在表里”冒充所有张量都已解释，更不等于真实计算图已验证。

---

## 2. 流水线四段

```
[1] 适配器       GGUF / safetensors+config → 统一内部表示 IR
[2] 栈路径识别   把张量名拆成（tower, layer, role）
[2.5] 命名归一化  HF 的 self_attn.q_proj → 表认识的 attn_q
[3] 归类         表内 arch → 槽位；表外 → 按 role 前缀降级
[4] 自检         覆盖 / 形状 / 层一致 / 可画性；不过就不出拓扑
```

第 2.5 步是实际落地时才发现的必要条件：同一个模型从 GGUF 进来能命中表，
从 safetensors 进来 0 命中——因为表是按 llama.cpp 的命名写的。
不归一化，两个入口结果天差地别。

四段构造前增加独立的文件集解析与字节布局校验，构造后产生完整检查报告。任一失败都会阻止创建；可读性或解释保真度不足属于有明确清单的警告，不冒充完整识别。

现行模块分工：
- `scripts/model_package.py`：候选文件集、路径约束、JSON/index、safetensors 字节布局、文件 stat 指纹。
- `scripts/model_catalog.py`：GGUF/safetensors 张量目录、解码能力、架构别名、Qwen 多塔命名视图；解释名称最后绑定回原始张量名。
- `scripts/build_topology_gguf.py::build_catalogs`：接收预读目录，纯构造拓扑并返回本次诊断；架构表仍在该模块，新路径不靠 `LAST_NOTES` 全局变量传状态。
- `scripts/model_import.py`：检查 session、报告、输入变更校验和事务建工程。
- `scripts/model_hub.py`：固定 commit 的 HF 仓库详情、候选解析和独立下载作业；`model_discovery.py` 只读取官方模型列表并管理搜索分页，不写工程。
- `scripts/model_import_preview.py`：从已检查目录与既有展示块派生文件组成、真实层级和三项能力摘要，不改拓扑或创建指纹。
- `assets/import_ui.js`：选择/下载 → 检查 → 确认创建；`import_browser.js` 管搜索响应，`import_view.js` 管只读详情与按需展开；三者不是切片入口。

---

## 3. 内部表示 IR

适配器的唯一产物。后续所有步骤只读 IR，不再碰原始文件。

```
{
  "format": "gguf" | "safetensors",
  "arch": "llama" | "qwen35" | "rwkv7" | ... | null,
  "config": { ... },                       // GGUF 的 KV 表，或 config.json 的原样内容
  "tensors": {
    "<name>": { "shape": [...], "dtype": "q4_k" | "bf16" | ..., "params": 12345 }
  },
  "towers": {
    "text":    { "0": { "attn_q.weight": "blk.0.attn_q.weight", ... }, ... },
    "vision":  { ... },
    "encoder": { ... },
    "decoder": { ... }
  },
  "globals": { "token_embd.weight": "token_embd.weight", ... }
}
```

要点：

- `towers` 的键是可选的塔名，值为「层号 → (role → 原始张量名)」。**所有后续步骤只认 role，不认原始名**，这样两种格式共享同一套归类逻辑。
- `globals` 装所有不带层号的张量（embedding / 最终 norm / lm_head / 各种头）。
- `arch` 允许为 `null`（safetensors 缺 config 时）。`null` 不是失败，是「表内查不到」，走降级。

---

## 4. 栈路径识别（已实现，2026-11-30）

原先写死只认 `blk.N.` 和 `v.blk.N.`，whisper 的 `encoder.blocks.0.attn.query` 会整批落进 `globals`，画出来是一排横条而不是柱子。

现已改为**按顺序匹配的路径表**（`build_topology_gguf.STACK_PATTERNS`），第一条命中即用：

| 模式 | 塔 | 说明 |
|---|---|---|
`^blk\.(\d+)\.(.+)$` | text | llama.cpp 全家族 |
`^v\.blk\.(\d+)\.(.+)$` | vision | llama.cpp 视觉塔 |
`^encoder\.blocks\.(\d+)\.(.+)$` | encoder | whisper |
`^decoder\.blocks\.(\d+)\.(.+)$` | decoder | whisper |
`^model\.layers\.(\d+)\.(.+)$` | text | HF 原生 safetensors |
`^transformer\.h\.(\d+)\.(.+)$` | text | GPT-2 系 |
`^layers\.(\d+)\.(.+)$` | text | 若干自定义实现 |

规则：

- 表内顺序即优先级；都不命中 → 全部进 `globals`，并在报告里写明「未识别到层栈」。
- 加一种新命名 = 加一行正则，不改代码分支。
- 同一模型内出现多个塔（whisper 的 encoder/decoder）时，**两个塔各自成栈**，不合并编号。

---

## 5. 适配器

### 5.1 GGUF（已有）

读 `general.architecture` 与 `<arch>.*` 结构参数，张量表来自文件本身。已实现。

### 5.2 safetensors + config.json（已实现，2026-11-30）

HF 的主流分发形态是 safetensors，不是 GGUF。它其实**更好解析**：

- `model.safetensors.index.json`（分片时）或单文件 header，给出全部张量名 + shape + dtype；
- safetensors 的 header 是「8 字节长度 + JSON」，**只读 header 就能拿到全部元信息，不需要碰权重数据**；
- `config.json` 提供结构化字段：`model_type`、`architectures`、`num_hidden_layers`、`hidden_size`、`intermediate_size`、`num_attention_heads`、`num_key_value_heads`、`num_experts`、`vision_config`…

注意两个坑：

1. 有些仓库把视觉塔放在**子目录**（`vision_model/`）或独立 repo，需要按目录探。
2. 架构优先 `config.model_type`，缺失才参考 `architectures[0]`；只对已登记别名规范化（如 `qwen3_5` / `qwen3_5_text` → `qwen35`），不猜任意类名的对应关系。

### 5.3 本地文件集与 safetensors 校验

目录只有一套候选时可直接检查；含多个独立文件、多个索引/变体时返回 `choose`，前端让用户明确选择。显式索引相对自身目录解释 shard 路径；每个 shard 必须存在，不能有 `..`、绝对路径或符号链接越界。索引的 key 集合必须与所选分片的实际张量集合一致，每个 key 必须出现在索引指定的 shard 中。

JSON 重复字段、非法 UTF-8、非对象内容、非有限 JSON 数值都拒绝。safetensors header 上限 100,000,000 字节是安全读取上限，不限制模型大小。shape 必须是非负整数数组；偏移有序且不越数据区；已知 dtype 的长度必须等于元素数乘存储位数。非空张量区间不能重叠、有空洞或未声明尾部数据。检查读取 header/index 和 stat，不扫描真实权重数值。

普通 F16/F32/F64/BF16、整数和 BOOL 可解码。低比特浮点、未知 dtype、预量化配置及零元素张量只记录元信息，不假称可切片；报告列出受影响的 `blocked_blocks`，服务拒绝对这些块启动一级计算。未知 dtype 的数值语义没有背书，不凭名称推断解码。

### 5.4 Hugging Face 文件集与下载

**2026-12-26 补齐模型浏览（已实施，待手动核验）。** 正式页保留参考原型的操作与排布逻辑，只使用编辑器的配色和设计语言：左侧“在线模型库／本地文件”直接切换，搜索／筛选与列表常驻；右侧随选中仓库或文件显示候选和检查，下载／检查／创建集中在其底部。工程名与创建按钮仅在取得有效检查 session 后显示，不提前堆成静态表单。手填 `组织/仓库` 与 revision 收进补充折叠区；仍只接 Hugging Face，不以原型里的 ModelScope 示意冒充已接入。

进入没有结果的在线区会读取官方模型列表；改关键词后显式搜索，改格式或排序重新查询。搜索不自动选中仓库、下载权重或创建工程。四步指示反映来源、文件集、下载／检查和创建状态；源站提示、本机清单提示和检查报告各自作用域明确，不串用上一来源的文案。

`POST /api/import/hf/search {query,format,sort,page?,previous?,max_results?}` 经本机服务读取 `https://huggingface.co/api/models`。搜索词最长200字符，`format` 为 `all/gguf/safetensors`；格式条件是源站标签筛选，不是权重格式或文件完备性的认证。`sort` 为默认相关排序、最近更新、下载量或喜欢数，对应不传 sort、`lastModified/downloads/likes`；明确排序使用降序。每页20是显示初值，不限制总模型数。**新搜索默认最多取100项，可选50／100／200／500**，是主动浏览的数量上限，不是全站模型数量声明。结果包含 `items`、当前 `page`、可选 `next/previous/max_results`；空结果真实显示空态，不自动塞示例仓库。

结果区底部为显式分页：上一页、当前页、下一页和数量上限。`page` 是不透明下一页标识，`previous` 是历史导航的前序 token；本机服务只接受绑定当前条件的有效 token，不提供任意 URL 或任意页码入口。默认上限时可前进5页，上限到最后一页后 `next` 为空；上一页可回到之前的结果，不在前端累积整库。改关键词、格式、排序或上限重新从第一页查询，取消／切换来源后的迟到响应不覆盖界面。

每个结果只呈现源站实际提供的仓库名、作者、简介、任务标签、下载／喜欢数、更新时间和候选格式。缺字段写未知／未提供，不根据名称伪造介绍或层数。没有抓网页、执行仓库代码或加载远程图片。服务使用现有 `HF_TOKEN` 环境授权，但凭据不返回浏览器。

分页跟随官方响应的 `Link`，只接受同一 HTTPS HF `/api/models` 路径；实际 URL 留在服务进程内，浏览器拿不透明分页标识。标识绑定搜索词、格式、排序和结果上限，一小时过期、最多32份是连接资源初值。条件改变后必须重新搜索，不接受用户提交的任意下载或分页 URL。到达结果上限后不再发后续查询；条件已改的 token 直接拒绝。限流429、权限、网络和解析失败都有明确错误，不自动反复触发搜索；搜索条件改变、取消或来源切换后的迟到结果不更新界面。

现有 `/api/slice1/capabilities` 新增 `import_features:{search:1,preview:1}`。搜索前检查声明，旧进程只有基础能力时明确提示接口过旧；服务返回未知接口时提示在任务结束后重启本机服务再刷新。不会自动终止进程，不把旧服务或网络失败呈现为成功的空搜索结果。

搜索结果点选后调用下面的固定版本解析；它会读取元信息和分片索引，尚不下载权重。仓库没有支持的包时，仍返回详情与文件清单，但候选为空、下载不可用。作者等计数可能由源站提供仓库级数据，固定 commit 只约束选定文件，不把计数也说成文件版本的历史快照。

1. `POST /api/import/hf/resolve {repo, revision}` 仅读仓库元信息与索引，返回固定 commit 和候选。主权重分片以 index 为准，未被索引引用的 safetensors 是独立候选；不同 GGUF 量化版本不合并。
2. `POST /api/import/hf/download {resolution, main, vision?}` 下载所选文件集和同目录的 config，不下载 tokenizer、代码或其他变体。
3. `GET /api/import/hf/jobs/<id>` 读取累计/单文件进度、失败和校验结果；`POST /api/import/hf/jobs/<id>/cancel {}` 请求取消。
4. 完成后用户另点检查，再确认创建；下载结束和取消都不会自动建工程或重载页面。

解析返回的 `repository` 是实际仓库摘要；`files` 列全仓文件的名称、角色、已知大小；候选另外带 `file_details/bytes/size_complete/error/warnings/attachment_hint`。未知大小不是零字节，合计仅表示已知部分。索引缺片的候选明确禁选；缺同目录 config 是降级警告。`attachment_hint` 仅来自文件名，不自动选 mmproj，也不声称已识别文本／视觉塔。

模型页可展开候选文件、以 GGUF／safetensors 过滤当前候选，同时选择一个主文件集和一个可选视觉附件；所选组合按文件名去重展示，不合并两个量化主模型。文件角色由后缀识别，是否能作为视觉附件仍须下载后的目录／架构检查。全仓清单是供查看，不等于下载范围；索引与同目录 config 随所选权重下载，其余 tokenizer、代码和变体不因“完整包”一词被自动拉取。

下载写到 `data/models/<org__repo>/<commit>/<job-id>/`，每次任务独立，不覆盖旧模型。文件先写 `.part`，大小/哈希匹配才改成终文件名。LFS 有 SHA256 时校验 SHA256；普通 Git 文件有 blobId 与大小时校验 Git blob SHA1；没有可用哈希时明确记录 `size-only`，不冒充密码学完整性保证。仅 `model-package.json` 完成标记的任务进入本地列表；失败和取消目录不发布。

网络单次 timeout 20 秒、网络错误最多尝试 3 次，是当前实现的连接防护值，不是模型参数；取消在下一分块或当前网络读取返回/超时后响应，不保证瞬时停止。下载失败/取消的未发布目录保留排查，不自动删除用户可能想检查的文件。私有仓库可由服务环境 `HF_TOKEN` 授权，凭据不写进工程或报告，不执行仓库代码。

#### 主体＋通用附件的待实施修正（2026-12-26 用户确认方向；本轮仅落档，未实施）

本节记录下一轮已确认的修正，不改写上面的现行代码事实：**当前接口仍是 `main + vision?`，`model_catalog.views()` 也只把附件当视觉组件处理。只改按钮文案为“附件”是不够的，后续必须把接口、下载、检查、指纹与报告一起改为通用附件。** 在本节实施前，不能声称 MTP／N-Gram 已支持挂接。

用户确认的模型包表达为：

- **主体**：一套基础模型文件集，可以是一个 GGUF，也可以是 safetensors 单文件或索引＋完整分片及 config。
- **附件**：零个、一个或多个可选相关文件。界面不再要求用户把某份文件声明为“视觉附件”，也不再为 MTP、N-Gram 等各造一个角色按钮。
- **解释保持宽松**：程序能识别视觉、MTP、N-Gram 等角色时如实标注；不能识别时按“附加权重文件／未识别模块”保留原文件名和张量名，不强行完整分类，不把未知文件静默丢掉。
- **组合约束仍然严格**：索引与分片必须完整，不自动混合不同量化版本或独立模型；文件冲突、明显混入另一主体等情况要警告或阻止。严格的是文件组合，不是要求每种模块先登记才能读取。
- 已在主体文件集内部的视觉、MTP、N-Gram 等张量直接在同一包中识别，**不先拆出再挂回**。外接文件是否属于附件、是否兼容，由实际目录、配置和架构检查判断，不能只凭 `mmproj/vision/mtp/ngram` 文件名猜。

后续实施需要同时完成：通用附件选择与移除、多个附件的请求和来源记录、下载与检查 session 指纹、通用目录视图、报告中的已识别／未识别模块、旧 `vision` 输入的兼容处理。保留现有 GGUF／safetensors 两条容器主线，不借“通用附件”之名承诺 ONNX、pickle、Diffusers 或任意插件均已支持，也不引入 AST 或远程建模代码执行。

**本轮格式证据（只读元信息，不下载权重）**：

1. llama.cpp 官方 [`docs/multimodal.md`](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md) 明确支持 `-m 主模型.gguf --mmproj 多模态投影.gguf`，说明视觉／多模态投影确实可以独立成 GGUF 附件。
2. llama.cpp 的推测解码既有使用主模型模块的方式，也有独立 draft GGUF 的角色；独立 draft model 不能一律等同为“主模型的 MTP 附件”。其 [`docs/speculative.md`](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md) 的 N-Gram cache／map 是推测算法与统计，不等于 Qwen 权重里的 N-Gram embedding。
3. 2026-12-26 直接读取官方 `Qwen/Qwen3.8-Flash-Next` 元信息，固定 commit 为 `812d96e10a0dd82b69d749e68693698cf6c36daa`。`config.json` 为 `qwen4_exp / qwen4_exp_text`，同时存在视觉配置、MTP 配置与 N-Gram 参数；`ngram_size=3`、`ngram_vocab_size_base=20000000`、`split_ngram_parts=128`、`mtp_num_hidden_layers=1`。同一 `model.safetensors.index.json` 含 **131 个分片、1658 个张量**；按名称匹配有 N-Gram 130 个、MTP 31 个、视觉333个张量，示例包括 `mtp.fc_embedding.weight`、`model.visual.blocks.0.attn.proj.weight` 和位于文本层 PLE 下的 `ngram_embedding.shard_*.weight`。这证明该官方包把这些模块放在同一文件集内，**不是三个独立附件，也不支持“先拆出再挂回”的做法**。

可用 `uv run --no-project python scripts/probe_qwen38_package.py` 复查上述官方元信息。脚本 `scripts/probe_qwen38_package.py` 先固定当前 commit 再读 config 与索引，只输出配置摘要、分片与命名匹配计数，不读取任何权重字节；名称计数只是结构证据，不是对模块语义的自动判定，也不表示 Snowglass 已支持 `qwen4_exp`。

旧的 `/api/models/fetch` 和“文件名留空拉整仓”模式已退役；操作系统文件关联仍不做。

### 5.5 切片也走适配器（2026-11-30）

一级切片原先只认 GGUF：`survey_data.TensorSource` 直接依赖 `gguf.quants.dequantize` 与 `GGML_QUANT_SIZES`。但下游（`preprocess.dense` / `survey_math` / 池化 / 写结果）只通过四个接口用源：

```
source.decode()   # 整个矩阵
source.rows(a,b)  # 按行读
source.shape
source.ref
```

所以只在“建 source”这一层分派，下游一行未改：

| 位置 | 改了什么 |
|---|---|
`safetensors_source.SafetensorsTensor` | 读取指定字节区间，BF16 还原；新导入绑定在切片时计算实际原始字节 SHA256，旧工程保持历史指纹口径 |
`preprocess.Source` | 按 tensor 类型分派 `decode` / `rows`；safetensors 不反量化，但保留 `restore` |
`slice1` | 建 source 处（主流程与 reusable 各一处）按“目录 or 文件”分派；目录指纹；convention 默认值 |

**三个必须记住的坑**：

1. **bf16**：numpy 没原生 bf16，当 uint16 读会静默得到整数（实测均值 31414 vs 正确 0.0158）。必须 `(u16.astype(uint32) << 16).view(float32)`。
2. **目录指纹**：`path.stat()` 对目录不反映内容变化。用“文件数 + 总字节 + 最新 mtime”，与 `projects.source_identity` 同一口径。
3. **数值约定默认值**：原来写死 `'gguf'` 且从 block 级取。safetensors 走这个默认会跳过 HF 的还原规则。改为按源类型：目录 → `hf`，文件 → `gguf`。

**当前限制（未验证 / 已知弱）**：

- `rows()` 已按二维行区间读字节，不先读整块；`read()` 仍需为整个张量分配 float32。真实数值的非有限检查仍由切片负责。
- `rows()` 只支持 2D；1D 走 `read()`。
- `feature` / `residual`（SVD 通道）：已在 512×512 的真实矩阵上验过（t5-small 的 `decoder.block.0.SelfAttention.q`，retained=10、energy_fraction=0.0975，feature+residual 与 full 量级一致）。更大的矩阵（>1 亿元素）有 `stream_spectral` 分支，但该分支只支持无需约定还原的二维张量，尚未在 safetensors 与大模型上验证。

## 6. 归类：表内精确，表外降级

- **表内**（`ARCH_SPECS`）：按 §（见 `build_topology_gguf.py`）的槽位与子组定义，输出 `norm1 / mixer / norm2 / ffn / embed / final_norm / lm_head`，并记录每条命中依据。
- **表外**：按 role 的名字前缀分组成槽位（现有 `classify()`），标签即原名，不做翻译。
- 两种情况都要在报告里写明用的是哪条路径。

表要满足两条才能无人值守：

1. **可独立更新**：表是数据不是代码，能随包分发、能覆盖本地版本；
2. **表外可运行**：查不到 arch 时不报错、不阻塞，直接走降级。

### 6.1 表能声明的三件事（2026-11-30）

一开始的表只能表达“一层里有四个槽、每个槽按名字正则取张量”。实际做下来发现不够，于是加了三个字段，每个都对应一类真实存在的结构：

| 字段 | 加在哪 | 解决的问题 | 不使用时 |
|---|---|---|---|
| `towers: {encoder: spec, decoder: spec}` | 架构级 | T5 那种一个文件里两个同构层栈 | 写单塔 spec，块 id 不带前缀 |
| `seq: 0..3` | 槽位级 | BERT 的 post-norm（attn→LN→ffn→LN）与四槽固定顺序相反 | 不写，layout 用默认位置 |
| `parallel: N` | 不写在表里，由 3D 张量自动推 | MoE 的 expert 是一个张量、N 份权重 | 2D 张量不会带这个字段 |

三个字段的**共同约束**：不声明就不写入拓扑。qwen35 / llama / rwkv / mamba 一条都没声明，所以它们的 `topology.json` 仍逐字节相同（sha `ac432fe115e7`）。

`parallel` 为什么由 shape 推而不是表里写：专家数是模型属性（`experts.gate_up_proj` 的 shape[0]），不是“怎么画”的选择。写进表就等于把模型参数抄一遍，抄错了不报错。

---

## 7. 自检四条（无人值守的安全网）

这四条不过，就不写拓扑文件。理由很实在：本轮对话里已经出现过三次「看着对、其实错」——块 id 撞名、Mamba 被误判成线性层、杂项块缺几何。有人在旁边时能发现，无人值守时会直接变成一件错作品。

| # | 检查 | 判据 | 不过时 |
|---|---|---|---|
1 | **覆盖** | 每个张量被且仅被吸收一次；未吸收 = 0，重复 = 0 | 报「未吸收 N 个，例如 …」，不出拓扑 |
| 2 | **绝对形状**（**未实现**） | `head_count × head_dim` == Q 投影行数；`ffn_down` 列数 == `hidden` | — |
| 3 | **层间槽位一致** | 某层缺了某个槽（如 L5 没 ffn）时点名；**不报“块数不同”** | 允许出拓扑，报告里列出缺哪层缺什么 |
| 4 | **可画性** | 有层号即认定有层栈；层宽比值 > 4 时标警告 | 无层号 → 标 `no_stack`，块平铺但**不拒绝** |

**为什么第 2 条没做**：绝对形状校验需要 config 里的 `head_count` / `hidden`，而各架构的形状约定并不统一（有的转置、有的存 GQA 的 kv 维度、mamba 根本没有 q 投影）。写一条“看起来能查”的检查，结果是在合法模型上误报，比不查更糟。所以它挂着，而不是做个半成品。

**第 3 条为什么只报“缺槽”不报“块数不同”**：qwen 的 linear / full 层块数本来就不同，t5 decoder 多一个 cross-attention——都是设计，不是错。把它们当异常报，用户会学会忽略所有警告。只报“某层少了一个本该有的槽”，才是真信号。

第 4 条限制的是柱形解释，不是模型准入：CNN、纯卷积 OCR、传统 MLP 可保留真实张量并平铺，必须明确它不是同构层塔。

### 第 4 条的三档（2026-11-30 落地）

“层”这个词在两边不是一回事：Transformer 的层是**同构、等宽、可等距堆叠**的块；CNN 的层是**空间尺寸在变的数据流**。所以判据不能只查“有没有层”，要分三档：

| 情况 | 处理 | 字段 |
|---|---|---|
无层号（命名不匹配任何栈模式） | 块平铺，允许打开与查张量，但明确声明不能画柱 | `model.no_stack = true` |
有层号，但层宽差异 > 4 倍 | 照画，同时声明柱体等宽会失真 | `model.layer_width_ratio` |
有层号，且层宽一致 | 正常画柱 | 不写额外字段 |

**为什么无层不拒绝**：拒绝会把“这个模型里到底有哪些张量”一起关在门外，而那是用户拿这个工具的第一需求。降级保留了块清单，只是不再假装它是柱。

**层宽比怎么算**：每层所属张量的参数总量，取最大/最小。阈值 4 是当场选的，未做敏感性分析。实测 Transformer 族比值为 1（每层完全等宽）；ResNet-18 的 stage 间通道数翻倍，若被识别成层会落在 8 左右。

**第二档的验证**：现实中拿不到这一档的样本（CNN 的命名进不了栈模式），所以用合成样本验的：两层结构相同、尺寸差 5 倍（64 vs 320）→ 参数量比 25 → 字段正确写出，同时不误标 `no_stack`。见 `tests/test_safetensors_source.py::test_layer_width_mismatch_warns`。

### 验收方式（2026-11-30 追加）

改完生成器后跑两个脚本：

| 脚本 | 验什么 | 当前 |
|---|---|---|
`scripts/check_models.py` | 拓扑：全部样本批量断言（覆盖 / 层数 / id / 声明数） | **12/12**（含 1 个 NO-STACK） |
`scripts/check_slices.py` | 切片：每个样本建工程 → plan → start → ingest | **12/12** |

两个都不靠“打开一个工程看”——那种验收不可复现，也只盖住一个实例。

注意跑单测需带依赖：`uv run --no-project --with numpy --with gguf --with safetensors --with psutil --with threadpoolctl python -m unittest ...`（`safetensors` 是合成 bf16 样本用的）。

---

## 8. 失败口径

三种结果，三种说法：

| 情形 | 报告怎么写 |
|---|---|
规则匹配 | 报告原始架构、命中规则、实际匹配/降级/未排布张量数；不说“真实图已验证”或“自检4/4” |
降级 | `arch=x-foo 未登记，按名字分组；未识别 12 张量（列前 5）；结果可看但语义槽位不保证正确` |
拒绝 | 文件损坏、索引缺失/越界、模型包歧义未解决或明确不支持格式；无层栈本身不是拒绝理由 |

硬规则：**不得出现「成功」但没有说明识别路径的报告。** 也不得把降级结果当成精确结果展示。

---

## 9. 边界：GGUF / safetensors 里有与没有的东西

| 有 | 没有 |
|---|---|
张量名、形状、dtype、量化类型 | 计算图（谁连谁） |
架构名（GGUF `general.architecture` / HF `model_type`） | 语义槽位（这个张量是 Q 还是 K） |
结构超参（层数、hidden、头数、专家数） | 层类型序列（哪层是 full、哪层是 linear），只能从张量存在性推 |
safetensors 的分片索引 | 任何布局、排布、视觉信息 |

所以「解析」的真实含义是：**读出可读的，用一张可枚举的表补上不可读的，剩下的显式承认**。

---

## 10. 覆盖率声明（当前能承诺的范围）

本版不声称市场覆盖百分比。已有架构表登记 qwen35、rwkv7、mamba、llama、bert、vit、t5、mixtral、olmoe、qwen2_moe；登记仅代表有解释规则，不代表其所有权重布局/版本都经过数值验收。

Qwen 主 GGUF + mmproj 两塔是同一个模型包；HF Qwen 同一 safetensors 文件集里的 `model.language_model.*` 与 `model.visual.*` 通过配置和已登记前缀分开解释，但输出仍绑定原张量名及原文件。shard 不决定塔角色。T5 的 encoder/decoder 使用已有分塔规则。未知塔会列入未排布名单；表外视觉参数可按原名平铺。三个以上独立塔、任意组件组合、分片 GGUF都不宣称完整支持。

当前阶段的单元测试是 `tests/test_model_import.py`（合成文件/mock HF），UI 测试是 `tests/test_model_import_ui.py`（隔离 DOM/mock API）。2026-12-26 增加搜索参数、分页绑定与外站拒绝、429错误、仓库无支持格式、稀疏层实计数、同文件多塔和源文件关联；UI 补搜索选库、主／附件组合、迟到响应和懒展开。二者均尚未运行；没有读取真实模型或下载权重做本轮验收，下面的 2026-11-30 数量仅是历史探针。

资料依据是 HF 的 Hub API／`list_models` 参数说明（https://huggingface.co/docs/hub/api ，https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api ）。本轮直连文档遇 DNS／超时，检索可见官方搜索和方向参数说明，但没有实测在线搜索、固定版本解析与下载；因此代码接入不等于在线链路已通过。后端改动需在用户确认安全后重启服务，刷新页面只更新前端。

**实测覆盖（2026-11-30，`check_models.py` 10/10）**：

| 模型 | 结构 | 块 / 张量 |
|---|---|---|
bert-tiny | 单塔 + post-norm（`seq`） | 53 / 100 |
llama-tiny | 单塔（HF 命名） | 21 / 21 |
mixtral-tiny | MoE（`parallel=4`） | 21 / 21 |
olmoe-tiny | MoE + QK-Norm | 23 / 25 |
qwen2moe-tiny | MoE + 共享专家 + 共享门控 | 25 / 35 |
t5-small | 双塔 + cross-attn | 107 / 132 |
vit-tiny | 单塔（pre-norm） | 99 / 200 |
mamba-130m | SSM，无 FFN | 98 / 242 |
rwkv7-0.1B | 线性 RNN | 99 / 342 |
tinyllama-1.1B | 单塔（GGUF） | 201 / 201 |

这些历史样本不能外推成“主流90%”或“十有八九”的兼容性承诺。具体包的读取能力、未识别项和是否能切片，以其实际检查报告和后续数值测试为准。

---

## 11. 历史接入记录与现行创建契约

1. ~~栈路径表化~~ **已完成（2026-11-30）**：`STACK_PATTERNS` + `layer_index` 返回多塔 + 主塔选择。等价证据：qwen35 拓扑逐字节相同（sha `ac432fe115e7`）、RWKV/Mamba/Llama 块数不变（99/98/201）、`test_stack_paths` 11 项全过、`test_arch_probe` 3/3。
   该阶段的额外塔处理后来补了诊断；现行检查还返回所有未排布张量的名字，不以一句“有其他塔”代替完整清单。
2. ~~safetensors 适配器~~ **已完成（2026-11-30）**：`scripts/safetensors_source.py` 只读 header + config。
   实测：bert-tiny 28 块/100 张量、llama-tiny 21/21、vit-tiny 41/200、t5-small 27/83（encoder 未排布已报告）。
   服务端可直接以目录为源新建工程（`zz-hf-bert`，`binding=safetensors`）。
3. **自检四条**：先做 1、4（最容易出错的覆盖与可画性），再做 2、3。
4. 架构表目前保留在构造模块内，并未宣称实现外部分发/热覆盖；纯构造函数与导入控制层已经分离。
5. 新检查报告独立保存为 `import-report.json`，旧 provenance 不重写，也不把旧 `degrade/gguf_only` 当现行判断。

### 现行检查与事务创建

`POST /api/import/inspect {source:{path,selection?}, vision?:{path,selection?}, origin?}` 返回 `session` 与报告。`choose` 需要先选文件集；`blocked` 没有有效 session；`ready/warning` 可在看过报告后创建。报告包含原始架构/规则、dtype计数、读取能力、张量明细、未排布/不可读清单、受影响块、警告与错误。origin 是输入带来的来源记录，不是对第三方签名的认证。

**2026-12-26 增加只读预览字段，未改统计与拓扑算法。** `choose` 候选带本地文件组成与存在性，递归范围是用户提供的目录，不扫描整机。检查成功后，`package_files` 按主权重／附件列实际权重、配置和索引路径；`structure.towers` 列由现有命名规则识别的塔／模块、实际层号、展示块及其张量索引。张量另外记录 `tower/layer/blocks/file_path`，可以从结构追到原始文件。一个文件可对应多塔、一个塔可跨分片，文件组成和展示结构分开呈现。

层数是实际识别层号集合的大小，不使用 `max(layer)+1` 冒充实际层数；原拓扑中为编辑器容器使用的 `n_layers` 不改。没有层号的共享／未知参数单独列，不补造空层。配置中的明确层数字段另列 `expected_layers`，与实际数不符报告警告；缺字段就写未声明。只有已登记的命名转换参与识别，不根据文件名猜 UNet／RNN 架构。

`assessment` 分成文件完整性、架构解释、数值读取能力。文件项说明所选索引和字节布局已检查，不保证任意架构所有必要参数齐全；架构项只表示规则匹配／降级，不是执行图；读取项只验证解码能力、仍有 `values_verified:false`，不承诺真实数值有限性、推理可运行或制造安全。阻断或未解决候选时未完成的项目不得显示为通过。

前端按塔→层→块逐次展开，到张量层每次增加100条；另可检索原始张量名与文件路径。折叠和筛选只影响 DOM 呈现，不删报告、切片源或导出内容，完整 JSON 仍可导出。模型预览不是一级雪花预览，检查阶段不执行切片。旧后端没有这些字段时明确未报告，不能空白当作成功。

`POST /api/import/create {session,name,expected_project}` 再次检查文件 stat 和选择，与检查 session 的指纹比对；新 config 出现、shard/索引改变等都要求重新检查。session 为进程内一次性记录，1小时过期、最多16份是当前资源上限，服务重启后需重新检查。指纹基于路径/大小/mtime，不把它说成真实权重内容哈希；真实权重不会在检查阶段全文件扫描。

所有文件先写 `projects/.import-<uuid>/`，完整后 rename 为新工程目录；同名拒绝，失败只清理此次 staging。创建前检查当前工程身份与活动切片/导出任务，成功后才绑定切片源和记住新工程。UI 有未保存修改确认，取消不会从检查/下载的迟到响应进入创建。

**创建成功时工程已经落盘，不是首次“保存”才生成工程。** staging 发布后即存在 `project.json/topology.json/manifest.json/provenance.json/import-report.json/tensors/`，随后打开的是这个目录；保存只更新之后的编辑状态。模型权重仍位于所选来源目录，工程以相对路径引用，不依赖全局临时的未保存文档。新建后应能直接一级切片。

**2026-12-26 修复 Windows 新工程拓扑哈希分叉。** 原实现先对内存中的 `json.dumps(..., indent=1)` 字符串算 SHA256，再以文本模式写 `topology.json`；Windows 将 LF 转成 CRLF，切片按磁盘原始字节另算哈希，导致 `268717…` 与 `d900ce…` 不一致，`slice_schemes.freeze()` 因“冻结方案拓扑不匹配”拒绝启动。现统一用 `newline='\n'` 写拓扑，并在创建回归中断言文件无 CRLF、provenance 与 document 的拓扑哈希都等于文件字节 SHA256。当前 `A1_qwen_3.5_4B_Q3KXL` 仅做 CRLF→LF 规范化，替换前后 JSON 完全一致，文件哈希已恢复为工程记录的 `2687170b8793fc4b50984479705920de57458ed61d23df88c1bccce95cf84140`；未改模型、拓扑语义、其他工程或缓存，也未自动启动切片。

新工程 `sources` 的 safetensors 条目保留原目录与明确 `selection`；服务通过 `SNOWGLASS_SAFETENSORS_SELECTION` 传给适配器，父/子进程一致。`slice1.py`、`preprocess.py`、`survey_math.py` 不改，避免源码哈希使旧缓存失效。新导入不重生成旧 topology；新 topology 可修正旧错误格式字段，因此新导入产生自己的身份，不伪装复用旧拓扑哈希。

第 1 步是分水岭：做完之后 whisper 类命名能进「可画」范畴；不做，任何非 `blk.N.` 的模型都只能进 globals。

---

## 12. 待定

1. 对更多架构的配置声明与张量形状做专门交叉校验；当前报告仅检查已识别层数的明显差异，不宣称统一 head/hidden 校验已完成。
2. 层一致检查遇到「只有最后一层不同」（如输出层带额外 norm）时，算差异还是算正常收尾。
3. 表外降级时，槽位名用原名还是做一次「归一化」（如把 `attn_q` / `query` / `q_proj` 都显示成 `Q`）——前者诚实、后者好看，需要定。
4. 是否支持「一次加载多个 repo 组成双塔」（视觉塔独立仓库是常见情况）。
