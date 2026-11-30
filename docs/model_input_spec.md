# 模型输入规范：从陌生模型到拓扑

这份文档回答一个问题：**拿到一个从 HF / MS 扒来的陌生模型，在没有人看着、也没有人补代码的前提下，能不能自动张成拓扑；不能时怎么如实地说不能。**

它只管「模型文件 → 内部表示 → 拓扑」这一段。拓扑怎么落盘、工程目录怎么组织，见 `project_format.md`；具体算法与排版参数见 `editor_spec.md`。

---

## 1. 目标与非目标

**目标**

- 输入：一个 GGUF，或一个 `safetensors` + `config.json` 目录，或一个 HF repo id。
- 输出：一份可用的拓扑（`blocks` / `layers` / `sources`），带一份「我识别到哪一步」的报告。
- 全程无人值守：不得出现"需要人补一条规则才能跑完"的路径。

**非目标**

- 不推断计算图的连接顺序（文件里没有，见 §9）。
- 不保证语义槽位 100% 正确；判断不了时必须显式降级，不得静默猜测。
- 不为没有层栈的结构强行造一个层栈（CNN / ONNX 明确拒绝）。

**判据**：一个陌生模型进来的结果只允许三种——**精确识别**、**降级但不假**、**明确拒绝**。不存在第四种「看起来像真的」。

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

四段是串行的，任何一段失败都要在第 4 段之前停下来并报出原因。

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
2. `arch` 要取 `config.model_type` 还是 `architectures[0]`，两者不一致时以 `model_type` 为准并记录差异。

### 5.3 repo id（可选）

传 `org/repo` 时先取 `config.json` 与 `*.index.json`，按需只下载 header 部分；不下载权重。

---

### 5.4 从 HuggingFace 直接拉（2026-11-30）

`Downloads` 支持两种模式，入口同一个：`POST /api/models/fetch {repo, file?}`。

| 模式 | 何时触发 | 落到哪里 | 拉什么 |
|---|---|---|---|
单文件 | `file` 非空（如 `xxx.Q4_K_M.gguf`） | `data/gguf/<file>` | 就这一个文件 |
整个仓库 | `file` 为空或 null | `data/models/<org__repo>/` | 只取 `config.json` + `*.safetensors` + `*.safetensors.index.json` |

为什么仓库模式只拉三类：拓扑要 `config.json`，切片要权重与分片索引；tokenizer、`.bin`、README 与切片无关，拉下来只是浪费带宽。

进度按文件计数（`file_index` / `file_count`），单个文件内再按字节。拉完 `path` 是目录，直接能当 `POST /api/project/new` 的源。

实测：`hf-internal-testing/tiny-random-bert` → 2 个文件（config + 508 KB 权重）→ 建工程 53 块 → 切片 2/2 → ingest 成功。

**仍缺**：操作系统层“双击 .gguf 用 Snowglass 打开”的关联。那是注册表与进程复用，不是代码逻辑，暂不做。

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
`safetensors_source.SafetensorsTensor` | 新增：memmap 读字节 + bf16 还原；`sha` 用“分片名 + 大小 + mtime + offset”算 |
`preprocess.Source` | 按 tensor 类型分派 `decode` / `rows`；safetensors 不反量化，但保留 `restore` |
`slice1` | 建 source 处（主流程与 reusable 各一处）按“目录 or 文件”分派；目录指纹；convention 默认值 |

**三个必须记住的坑**：

1. **bf16**：numpy 没原生 bf16，当 uint16 读会静默得到整数（实测均值 31414 vs 正确 0.0158）。必须 `(u16.astype(uint32) << 16).view(float32)`。
2. **目录指纹**：`path.stat()` 对目录不反映内容变化。用“文件数 + 总字节 + 最新 mtime”，与 `projects.source_identity` 同一口径。
3. **数值约定默认值**：原来写死 `'gguf'` 且从 block 级取。safetensors 走这个默认会跳过 HF 的还原规则。改为按源类型：目录 → `hf`，文件 → `gguf`。

**当前限制（未验证 / 已知弱）**：

- `rows()` 是“整块读再切片”，不是真流式。单张量最大约 235 MB（fp16→fp32），比 GGUF 的量化流式重。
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

第 4 条是拒绝的理由，不是失败的遮羞布：CNN、纯卷积 OCR、传统 MLP 确实没有可堆叠的层栈，画出来会骗人。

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
精确识别 | `arch=llama，命中架构表，92 块 / 201 张量，自检 4/4 通过` |
降级 | `arch=x-foo 未登记，按名字分组；未识别 12 张量（列前 5）；结果可看但语义槽位不保证正确` |
拒绝 | `未识别到层栈（无 stack.N. 结构）；该结构不在本工具射程内` |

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

| 层 | 覆盖 | 现状 |
|---|---|---|
L1 结构提取（层数 / 每层张量 / 形状） | ≈100% | GGUF 与 safetensors **都已实现** |
L2 语义槽位（表内 arch） | 主流 90%+ | 已登记 **qwen35 / rwkv7 / mamba / llama / bert / vit / t5 / mixtral / olmoe / qwen2_moe** |
L2 语义槽位（表外） | 降级但可看 | 已实现（按名字分组 + `top.*` 兜底） |
L3 形态判断 | 可自动 | 已实现：full/linear、MoE（`parallel`）、多塔（`towers`）、tower 识别 |
L4 可画性（无层栈就拒绝） | 可判定 | **待补**（自检第 4 条还没写） |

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

「十有八九能成」指的是 L1+L2(表内) 合计；剩下那一两成必须走 §8 的降级或拒绝，不靠猜。

---

## 11. 落地顺序

1. ~~栈路径表化~~ **已完成（2026-11-30）**：`STACK_PATTERNS` + `layer_index` 返回多塔 + 主塔选择。等价证据：qwen35 拓扑逐字节相同（sha `ac432fe115e7`）、RWKV/Mamba/Llama 块数不变（99/98/201）、`test_stack_paths` 11 项全过、`test_arch_probe` 3/3。
   已知缺口：多塔时只取主塔（text 或层数最多者），其余塔目前**静默忽略**，待补“发现额外塔 N 层，未排布”的报告。
2. ~~safetensors 适配器~~ **已完成（2026-11-30）**：`scripts/safetensors_source.py` 只读 header + config。
   实测：bert-tiny 28 块/100 张量、llama-tiny 21/21、vit-tiny 41/200、t5-small 27/83（encoder 未排布已报告）。
   服务端可直接以目录为源新建工程（`zz-hf-bert`，`binding=safetensors`）。
3. **自检四条**：先做 1、4（最容易出错的覆盖与可画性），再做 2、3。
4. **表扩容 + 独立更新**：把 `ARCH_SPECS` 移到可覆盖的数据文件，代码只保留读取逻辑。
5. **报告结构**：把 §8 的三种口径做进 `provenance.json`，前端模型卡直接读。

第 1 步是分水岭：做完之后 whisper 类命名能进「可画」范畴；不做，任何非 `blk.N.` 的模型都只能进 globals。

---

## 12. 待定

1. safetensors 的 `arch` 取 `model_type` 还是 `architectures[0]` 不一致时，是否要在工程里记一条「两者不同」的警告。
2. 层一致检查遇到「只有最后一层不同」（如输出层带额外 norm）时，算差异还是算正常收尾。
3. 表外降级时，槽位名用原名还是做一次「归一化」（如把 `attn_q` / `query` / `q_proj` 都显示成 `Q`）——前者诚实、后者好看，需要定。
4. 是否支持「一次加载多个 repo 组成双塔」（视觉塔独立仓库是常见情况）。
