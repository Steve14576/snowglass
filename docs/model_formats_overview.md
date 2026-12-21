# 模型格式、配置与架构兼容总览

> 定位：模型生态参考笔记，不是扩展范围承诺，也不是新导入契约的正文。  
> 整理日期：2026-12-22。  
> 基准事实：当前代码的格式支持以 `scripts/model_package.py`、`scripts/safetensors_source.py`、`scripts/model_catalog.py`、`scripts/model_import.py`、`scripts/build_topology_gguf.py` 和 `model_input_spec.md` 为准；本文写“当前 Snowglass”时，指的是 2026-12-21 导入重构后的代码契约。该重构的自动测试尚未运行（用户选择先手动核验），所以“已接入”不等于已完成数值验收。  
> 外部格式说明来自公开规范、官方文档和常见开源实现；这是按用途整理的常见生态图，不是对所有框架历史格式的穷尽列表，也不把外部库的兼容能力算作 Snowglass 已实现能力。

相关文档：

- `model_input_spec.md`：Snowglass 现行导入契约、文件集校验、报告和事务创建。
- `project_format.md`：工程目录、来源与切片缓存的落盘结构。
- `import_reference_netron_transformers.md`：Netron 和 Hugging Face Transformers 两个外部库的源码实现调研。
- `chatref1_howtoimportmodel_chatgpt.md`：外部聊天参考，不是项目决策或现行规范。

---

## 1. 先给结论

### 1.1 目前做的是什么

Snowglass 当前实际接的**权重文件格式**是两种：

- **GGUF**：单文件主权重；可选一个独立视觉附件 GGUF（常见约定名 mmproj）；
- **safetensors**：单文件、显式分片索引，或包含这些文件的模型目录；`config.json` 可选。

配套文件不是“第三种权重格式”：

- `config.json`：Hugging Face Transformers 等生态的模型配置约定；
- `model.safetensors.index.json` 或类似 `*.index.json`：分片到张量名的索引约定；
- tokenizer、preprocessor、generation 配置：推理或输入预处理所需，不是用 safetensors 格式本身定义的。

**`safetensors` 足够存放权重，但不足够单独说明“这是什么模型”。**  
`safetensors` 只有张量名、shape、dtype、偏移和原始字节；架构名、层数、文本/视觉塔划分、量化配置等，需要 `config.json`、外层模型包或架构规则来补。没有 config 时，Snowglass 只能按名字降级列出张量，不能宣称已确定架构和多塔语义。

### 1.2 为什么不能把“格式”和“模型类型”混为一谈

同一个模型架构可以用多种格式保存，同一个格式也可以装完全不同类型的模型：

- ResNet 不是“ONNX 格式”；ONNX 只是它的一种部署格式。
- UNet 不是“PyTorch 格式”；它常被拆成多个 safetensors 组件保存。
- safetensors 也可以保存 CNN、ViT、UNet、T5、多塔 Qwen，并不专属于 LLM。
- GGUF 也不只容纳 Qwen；它承载的是 llama.cpp 生态的模型元数据和（通常已量化的）张量表。

因此，兼容性至少分四条线：**文件容器、模型包/配置、架构解释、数值编码/量化**。后面的章节按这四条线展开。

---

## 2. 四个层次：不要把“格式”当一个词

| 层次 | 回答的问题 | 例子 |
|---|---|---|
| 权重容器/序列化格式 | 张量字节怎样存、怎样读出 | safetensors、GGUF、PyTorch `.bin/.pt`、ONNX、TensorFlow checkpoint |
| 模型包/仓库布局 | 一个完整模型由哪些文件组成，哪些是配置、索引或预处理文件 | `config.json`、`model.safetensors.index.json`、`model_index.json`、`adapter_config.json` |
| 模型架构与语义 | 张量如何组成层、槽位、塔、模块 | Llama、Qwen、BERT、T5、ViT、UNet、ResNet/CNN、CLIP |
| 数值编码/量化 | 每个张量值如何解释 | F16、BF16、F32、FP8、INT8、INT4、Q4_K_M、AWQ、GPTQ |

最容易出错的地方，是把“文件扩展名”当成了全部信息。例如 `.safetensors` 既可以是普通 BF16 权重，也可以是 AWQ/GPTQ 等预量化包的一部分；后者虽然仍装在 safetensors 容器里，却不能当普通浮点矩阵直接解读。

---

## 3. safetensors：容器、分片与 `config.json`

### 3.1 safetensors 文件里有什么

safetensors 是一个只保存张量数值的简单容器，通常结构是：

```text
8 字节小端无符号整数：header 的字节长度
header：JSON 对象
  张量名 → {
    "dtype": "F16" / "BF16" / "F32" / ...,
    "shape": [4096, 4096],
    "data_offsets": [start, end]
  }
  可选 "__metadata__": { ... 字符串元数据 ... }
数据区：各张量连续排列的原始字节
```

Snowglass 当前的读取和校验逻辑含义：

- header 不从文件名猜格式，而是读 8 字节长度再解析 JSON；长度有上限、不能超过文件大小；
- JSON 不能重复字段，必须是对象、必须能解析为有限值；
- 每个张量检查 dtype、shape、`data_offsets` 是否合法且在数据区内；
- 已知存储类型要满足 `字节数 = 元素数 × 每元素位数 / 8`（向上取整）；
- 非空张量的数据区间不能重叠、不能有空洞、不能留下未声明的尾部；
- 文件 `__metadata__` 是字符串映射；safetensors 规范的这个字段本身不承载模型架构定义。

这些校验保证“容器布局说得通”，**不保证权重数值算得对、权重是否训练过、架构是否解释对了**。

### 3.2 单文件、分片与多塔不是一回事

一个 safetensors 文件可以放一个模型的所有张量，也可以只放其中一部分。分片是外部约定：

```text
model/
  config.json
  model.safetensors
```

```text
model/
  config.json
  model.safetensors.index.json
  model-00001-of-00002.safetensors
  model-00002-of-00002.safetensors
```

`model.safetensors.index.json` 常见内容是用 `weight_map` 把每个张量名指向所在 shard。它不是 safetensors 容器的必需组成部分，而是 Hugging Face 生态的分片约定。Snowglass 要求：

- 选单文件时，它不能只是某个分片集合里的一个分片；
- 选索引时，索引声明的 shard 要齐全、索引张量名集合要和实际分片一致，且每个张量出现在索引指定的分片；
- 目录存在多套独立文件或索引时，不自动合并，必须先让用户选择一套；
- 同一文件集可以在内部包含文本塔、视觉塔等多个前缀组；**shard 文件名不决定塔角色**。

Qwen3.5 这类多塔模型在 GGUF 侧常是主文件 + mmproj；在 safetensors 侧可能是一个文件集里的文本/视觉命名，也可能拆成独立组件文件。Snowglass 当前对 Qwen 的文本/视觉命名有显式映射，但不能把“任意命名、任意组件目录”都自动当成已支持多塔。

### 3.3 为什么还要 `config.json`

`config.json` 属于外层模型包/框架配置，并非 safetensors 格式的一部分。对 Snowglass 来说它至少提供：

- `model_type`、`architectures`：判断架构，决定是否命中架构表；
- `num_hidden_layers` 等：协助核验层数；
- `text_config` / `vision_config`：识别文本/视觉等组件边界；
- `quantization_config`：识别 AWQ/GPTQ/FP8/bitsandbytes 等预量化配置；
- 其他结构化字段：head 数、hidden 大小、专家数等（各架构字段不统一）。

注意：

- `config.json` 不是计算图，不能单靠它知道算子连接、激活方式或运行时行为；
- `model_type` 是优先线索，`architectures[0]` 常带 `ForCausalLM` 之类类名后缀，只作兜底；只对已登记别名做规范化，不猜测任意类名；
- `config.json` 没有标准统一 schema，不同生态可能用 `model_index.json`、组件子目录或其他文件组织模型。

### 3.4 “safetensors 够不够”按目标回答

| 目标 | 仅靠 safetensors 是否够 | 说明 |
|---|---|---|
| 保存/传输全部权重 | 够 | 单文件或多分片均可，也可保存多塔的所有张量 |
| 列张量名、shape、dtype、字节布局 | 够 | 这正是 safetensors 容器直接提供的信息 |
| 知道模型架构、层数、塔关系 | 不够 | 需要 config 和外层约定/架构规则 |
| 还原完整计算图、执行推理 | 不够 | 还需模型代码、tokenizer/预处理、框架/设备环境 |
| 在 Snowglass 中做语义拓扑与三维排布 | 通常不够 | 无 config 时只能通用分组/按名降级；缺 config 不阻止列出张量，但不能确认架构 |

**对 Snowglass 的权重可视化定位**：tokenizer、generation config、preprocessor 配置通常不是三维权重展示的必需文件；但如果模型是多模态、需要验证输入或以后要做推理，它们就分别承担输入处理和生成配置的职责，不能把“可视化不需要”说成“模型不需要”。

### 3.5 HF 仓库的常见配套示例

```text
普通文本模型（单文件）/
  config.json
  model.safetensors
  tokenizer.json
  tokenizer_config.json

普通文本模型（分片）/
  config.json
  model.safetensors.index.json
  model-00001-of-00004.safetensors
  ...
  tokenizer.json

多模态模型（示意，具体文件名以仓库为准）/
  config.json                 # 可能含 text_config / vision_config
  model.safetensors.index.json
  ...                         # 可能文本/视觉都在同一组，也可能分文件
  tokenizer.json
  preprocessor_config.json

PEFT/LoRA 适配器/
  adapter_config.json         # 指明基础模型与适配方式
  adapter_model.safetensors   # 增量权重，不是完整基础模型
```

另有一个历史区别：PyTorch 旧权重可能是 `pytorch_model.bin` + `pytorch_model.bin.index.json`；它不是 safetensors，不能只靠改后缀变成 safetensors。

---

## 4. GGUF：带元数据的量化权重容器

GGUF 的常见结构：

1. magic：`GGUF`；
2. 版本号；
3. 张量数量、KV 元数据数量；
4. KV 表：架构名、参数量/结构参数、tokenizer 等元数据；
5. 张量描述表：名称、维度、ggml 量化/存储类型、偏移等；
6. 按对齐规则排列的权重字节。

它和 safetensors 的主要区别：

- **GGUF 自带一层模型元数据**，例如 `general.architecture` 和架构参数；safetensors 通常依赖外部 `config.json`；
- **GGUF 原生围绕量化类型设计**，Q4_K_M、Q5_K_M、Q6_K、IQ 系列等很常见；同一文件内不同张量也可能有不同量化类型；
- **GGUF 通常不是完整计算图**。llama.cpp 根据架构名、张量名和元数据组织执行；其他查看器/导入器也可能从张量名推断展示结构，这不等于文件里存了精确算子图；
- **多模态常见约定是主 GGUF + mmproj GGUF**。这是目录/仓库中的两文件约定，不意味着“多塔只能是两个文件”或“多个 GGUF 自动等于一份模型”；
- **GGUF 分片**是另一套约定，不能把同一模型的分片 GGUF 或多个量化候选直接当成多个独立模型拼接。

GGUF 的量化块需要专用解码函数；能打开文件、能看到 shape 和量化类型，不代表能够把权重数值还原为 FP32。Snowglass 当前会先检查当前 `gguf` 库对量化解码的支持能力，未知或不可解码类型只报告元信息；当前代码要求 GGUF v2/v3、拒绝分片 GGUF，这是**当前实现边界**，不是 GGUF 标准的全部边界。

---

## 5. 其他常见格式：按用途而不是只按扩展名记

这一节是生态备忘，不是 Snowglass 支持清单。实际实现新格式需要独立 reader、格式校验和失败报告，不能仅放宽扩展名过滤。

### 5.1 原生权重/检查点容器

| 格式/家族 | 常见形态 | 文件里主要有什么 | 解析难点 |
|---|---|---|---|
| safetensors | `.safetensors`、分片 + 索引 | JSON 张量目录 + 原始字节；无图 | 需外部 config/约定补架构；分片/多组件要显式选 |
| GGUF | `.gguf` | 元数据 KV + 张量表 + 量化/浮点权重 | 量化类型多；图需要从命名/元数据推；mmproj/分片约定 |
| PyTorch checkpoint | `.bin`、`.pt`、`.pth` | 多为 ZIP/ pickle/ storages，可能含优化器/训练状态 | 安全加载；pickle 不可信；并非所有 `.pt` 都是同一个结构 |
| PyTorch 单文件 TorchScript / Exported | `.pt`、`.pth` 等，内容可能是归档或程序 | 代码/图/状态混合 | 可能要求执行或解释模型，不是纯张量表 |
| TensorFlow checkpoint | `.index` + `.data-00000-of-00001` 等 | 变量名与分片变量值 | TF 运行时/变量布局；需要 TF 生态解析 |
| TensorFlow SavedModel | 目录：`saved_model.pb`、`variables/` 等 | 计算图、变量、签名 | 目录语义；图与变量不一定按架构表命名 |
| Keras `.keras` / H5 | `.keras`（ZIP 包）、`.h5`/`.hdf5` | 模型配置 + 权重；H5 也可能只有权重 | Keras 版本、HDF5 层级、是否含结构 |
| Flax/JAX | `.msgpack`、Orbax checkpoint 目录等 | PyTree 参数树/检查点 | 序列化格式和键路径 |
| PaddlePaddle | `.pdparams`、`.pdiparams.info` 等 | 框架张量/参数 | 需要 Paddle 生态的 reader |
| NumPy / 通用数值文件 | `.npy`、`.npz` | 数组，可能是手写导出或某组件权重 | 没有统一模型语义；不能仅凭扩展名当完整模型 |

补充：

- `torch.save` 的 `.pt/.pth` 可能是 PyTorch 1.6+ ZIP（内部 `data.pkl` 和 storage），也可能是旧式 pickle；加载前要区分，不可直接把任意 pickle 文件反序列化。
- PyTorch 安全加载主要是降低风险，不等于对完全未知来源可无条件信任。
- `.pt` 既可以存 state_dict，也可以存整个模型、TorchScript、优化器或自定义对象；仅凭后缀不能确定怎么解析。

### 5.2 图/部署/运行时格式

| 格式/家族 | 常见形态 | 有什么 | 与 safetensors/GGUF 的关键差别 |
|---|---|---|---|
| ONNX | `.onnx`，可能配 `.onnx.data` 等外部数据 | protobuf 计算图：节点、算子、输入输出、initializer | 图是显式的一部分；不需推理引擎也可用 protobuf 解析结构/权重；大模型常把权重放外部文件 |
| ONNX Runtime 优化模型 | `.ort` 等 | 运行时优化后的图/权重 | 不是普通 ONNX protobuf，解析方式不同 |
| TensorFlow SavedModel | 目录 | 图 + 变量 + 签名 | 模型是一组文件，不是单一权重容器 |
| TFLite | `.tflite` | FlatBuffer 图/算子/权重，偏推理部署 | 面向移动/边缘运行时，不一定保留原始训练命名 |
| Core ML | `.mlmodel`、`.mlpackage` | 模型描述与权重，偏 Apple 运行时 | 常按计算图而非“层-角色”表组织 |
| OpenVINO IR | `.xml` + `.bin` | 图 XML + 权重二进制 | 图和权重分文件，面向 Intel 推理 |
| TensorRT Engine | `.engine`、`.plan` | 已针对 GPU 优化/编译的引擎 | 与硬件和 TensorRT 版本绑定，通常不适合当通用源码模型 |
| ExecuTorch | `.pte` | PyTorch 移动/边缘导出程序 | 运行时程序形态，不等同于原始 state_dict |
| RKNN / NCNN 等 | 各框架专用 | 硬件/运行时专用模型 | 需要各自工具和语义；本表不逐一展开 |

ONNX 特别容易和 safetensors 混淆：**ONNX 的主要价值是“带图”**，权重只是 initializer 等图内容的一部分；而 safetensors/GGUF 更常是“权重表 + 架构规则推断”。如果把 ONNX 接入 Snowglass，后续解释层不能简单假定“每层固定几个槽位”。

### 5.3 多组件模型包（Diffusers 等）

扩散模型、部分语音/多模态管线常不是一个“大模型文件”，而是一个文件夹包：

```text
pipeline/
  model_index.json
  unet/
    config.json
    diffusion_pytorch_model.safetensors
  vae/
    config.json
    diffusion_pytorch_model.safetensors
  text_encoder/
    config.json
    model.safetensors
  scheduler/
    scheduler_config.json
```

这里的每个 safetensors 只是一个组件。根目录的 `model_index.json` 和组件子目录说明它们不属于同一个简单的 `model.layers.N` 堆叠。老式 Stable Diffusion `.ckpt` 也常见，但它通常是 PyTorch pickle/checkpoint，需要不同的安全解析路径。

**当前 Snowglass 只自动识别根目录/选定目录中的 GGUF 或 safetensors 文件集，尚未理解 `model_index.json` 管线清单和组件目录。** 即使某个组件文件能被 safetensors 容器读取，也不等于“扩散整包已支持”。

### 5.4 适配器与量化配置

- **LoRA/PEFT**：`adapter_config.json` + `adapter_model.safetensors`（或 `.bin`）是增量适配器；它描述对基础模型某些层的增量变换，不是完整基础权重。Snowglass 当前没有“adapter 与 base model 合并/单独展示”的契约。
- **AWQ / GPTQ / bitsandbytes / FP8 / compressed-tensors 等**：很多容器仍是 safetensors，但张量可能是打包整数、量化尺度/零点，或者 config 带 `quantization_config`。扩展名相同不代表可以按普通 BF16/F16 解码。
- Snowglass 当前代码会识别部分 `quantization_config`（包括嵌套的文本/视觉配置），将相关权重标为仅元信息，不把它伪装成普通可切片浮点权重。具体量化方案的支持必须逐个核实。

### 5.5 这些不是全部

上面列的是常见主线，不是完整格式目录：还会有各框架专用格式、压缩/加密/归档形态、MLX 量化、图/编译产物等。判断一个新格式能否纳入，重点不是“名字”，而是：

1. 它是否值得作为独立 reader；
2. 能否安全读取头信息和张量表；
3. 能不能确认数值编码；
4. 能否获得架构语义或至少诚实降级；
5. 是否与 Snowglass 的可视化目标相符。

---

## 6. 按模型类型看：常见格式、companion 文件与难点

下表是“常见生态实践”，不是格式与架构的一一对应表。一个模型可能有多种格式，也可能同一格式同时装多塔。

| 模型类型/领域 | 典型模型 | 常见权重格式 | 常见配套/组织方式 | 解析和可视化难点 |
|---|---|---|---|---|
| Decoder-only LLM | Llama、Qwen、Mistral 等 | GGUF；HF safetensors；旧 `.bin` | `config.json`、index、tokenizer；多模态加 mmproj 或视觉组件 | 架构表、GQA/MoE、量化类型、多塔、HF/llama.cpp 命名差异 |
| Encoder/Embedding/Reranker | BERT、RoBERTa、embedding 模型 | safetensors + config；旧 `.bin`；少量 GGUF | tokenizer；sentence-transformers 可能有 pooling/模块子目录 | post-norm 等层顺序差异；pooling/分类头；根目录不是唯一位置 |
| Encoder-Decoder / ASR | T5、BART、Whisper | safetensors + config；部分 GGUF | tokenizer、vocab、`preprocessor_config.json`、音频前端 | encoder/decoder 双塔、cross-attention；音频预处理不属于权重 |
| MoE | Mixtral、Qwen-MoE、OLMoE | GGUF；safetensors + config | index、config、router/专家结构 | 专家权重常是 3D 张量；router、共享专家与普通层不同 |
| SSM/线性 RNN | Mamba、RWKV | GGUF；safetensors + config | config、层参数 | 不是标准 Attention 四槽；层类型从名字/结构推断 |
| 视觉 Transformer / 双塔编码器 | ViT、CLIP、DINO | safetensors + config；PyTorch `.pth`；ONNX 部署 | `preprocessor_config.json`、image config、标签映射 | 视觉命名规范、图像预处理、塔归属；某些仓库单文件包含多塔 |
| CNN/检测/分类 | ResNet、EfficientNet、YOLO 等 | PyTorch `.pt/.pth` 最普遍；部分 HF safetensors/config；ONNX/TFLite/CoreML | 预处理、类别表、anchors/后处理配置 | `.pt` 可能是 pickle/custom module；CNN 不是同构层柱；不同检测器结构差异大 |
| 扩散模型/UNet/DiT | Stable Diffusion、SDXL、Flux 等 | Diffusers 目录（多组件 safetensors）；旧 `.ckpt`；部分量化/编译/部署格式 | `model_index.json`、每组件 `config.json`、scheduler、tokenizer/VAE | 多组件管线；UNet/VAE/文本编码器/调度器分开；不能套 LLM 层堆叠 |
| 多模态 LLM | Qwen-VL、LLaVA 等 | GGUF 文本主模型 + mmproj；或 safetensors 文本/视觉权重 | `config.json` 的 text/vision 配置、processor、vision attachment | 多塔、投影器、命名各异；不能按 shard 文件名推断塔 |
| TTS/语音生成 | VITS、Kokoro 等 | ONNX、TFLite、CoreML、GGUF/专用格式 | 音色/分词器/声码器配置 | 很多是推理引擎专用工件，不是通用架构表；不能一概按权重表展示 |
| LoRA/PEFT 适配器 | 任意基础模型 | safetensors（少数 `.bin`） | `adapter_config.json`、base model 引用 | 增量权重不是完整模型；需要声明基础模型与合并语义 |

### 6.1 这一节对 Snowglass 的直接含义

- **不要按模型类别写死格式**：LLM 也有 GGUF 和 safetensors；CNN 也可以导出 safetensors；UNet 常用 safetensors 组件。
- **先解决包识别，再解决架构识别**：文本、视觉、UNet、VAE 等可能是不同组件或不同配置文件；不能只扫描目录里的全部 `.safetensors`。
- **“能读张量”和“能还原结构”分层**：ResNet 的权重能读，但当前没有专门的 CNN 拓扑；扩散模型组件能读，不等于有 UNet 的布局与切片语义。
- **以后扩架构和扩格式是两条线**：增加 UNet/CNN/新的 LLM 架构主要是架构解释与语义规则；增加 ONNX/PyTorch pickle/其他 reader 才是文件格式适配。

---

## 7. 总体解析流程

不论哪种格式，一个相对可靠的导入链应该按下面的顺序处理，而不是先认扩展名就宣布成功：

```text
1. 发现模型包和候选文件集
2. 按内容/magic/索引确认真实格式
3. 校验容器、索引、分片和数据布局
4. 读取元数据/配置和只读张量目录
5. 按架构规则解释层、槽位、塔和组件
6. 报告：规则命中 / 降级 / 缺失 / 不可解码 / 阻断
7. 用户确认后创建工程；显式触发切片时再读真实权重值
```

### 7.1 safetensors 解析步骤

1. 先找到文件集：单文件、目录、索引还是组件目录；
2. 读取 8 字节 header 长度和 JSON；严格解析重复键、非有限值和非对象内容；
3. 枚举张量名、dtype、shape、`data_offsets`；
4. 校验偏移范围、长度、重叠、尾部和文件截断；
5. 若有 index，核对张量名所属 shard 与实际文件一致；
6. 寻找同层 `config.json`（若存在）理解 `model_type`、层数、多塔配置等；
7. 选择或推断架构表，拆栈、归一化命名、分块；
8. 分块引用绑定回原 shard/原张量名；切片时按字节范围读取，再解码 dtype。

### 7.2 GGUF 解析步骤

1. 校验 magic、版本与是否分片；
2. 读取 KV 元数据和 tensor table；
3. 校验每个张量维度、量化类型、偏移和字节区间；
4. 检测当前解码库是否支持各 `ggml_type`（不要把“读取 head”当成“能解量化”）；
5. 用 `general.architecture` 查架构表，按命名识别层和角色；
6. 可选 mmproj 作为另一个角色读取，不能当成多个独立模型或自动合并量化候选；
7. 切片时按类型调用量化/浮点解码，报告不能把不可读块算作已可切。

### 7.3 PyTorch `.bin/.pt/.pth` 若未来接入

- 先识别是 ZIP/pickle、TorchScript、完整 module 还是纯 state_dict；
- 使用安全权重加载，避免不信任 pickle 任意执行；
- 读取键名、shape、dtype、storage 布局（可能共享 storage/stride）；
- 找 config/模型定义或仅按名字降级；
- **当前 Snowglass 明确未接入**；不能仅靠把 `.bin` 改名成 `.safetensors` 解决。

### 7.4 ONNX 若未来接入

- 解析 protobuf 的 graph、nodes、inputs/outputs、initializers、opset；
- 处理外部 `.data` 文件与张量类型；
- 可以直接得到图结构，但不能假定它符合 Transformer 的层槽位命名；
- **当前 Snowglass 未接入**；独立于 GGUF/safetensors 架构表，需要新的图解释路径。

### 7.5 TF / TFLite / CoreML / OpenVINO / TensorRT 等若未来接入

- 主要是运行时/部署工件，需对应格式 reader 和版本理解；
- 不能只凭扩展名判断是否含可读图或权重；
- 是否需要本地安装相应框架/引擎，要在引入前评估；
- **当前 Snowglass 未接入，也不作为近期承诺**。

### 7.6 Diffusers 多组件若未来接入

1. 读根目录 `model_index.json`；
2. 识别组件及其配置类型；
3. 对每个组件单独发现 safetensors/权重和 config；
4. 在模型包层建立组件关系，不能把不同组件的张量混进一个扁平架构表；
5. 选择要可视化/切片的组件或整体管线；
6. **当前 Snowglass 未实现这条管线，只是生态说明。**

---

## 8. 当前 Snowglass 的实际支持矩阵（代码契约）

以下是 **2026-12-21 导入重构后的代码状态**，不是未来路线图。自动测试未运行；旧工程未改，切片核心 `slice1.py`、`preprocess.py`、`survey_math.py` 未改。

| 项目 | 当前状态 |
|---|---|
| GGUF 主文件 | 支持单文件；当前代码检查 v2/v3、magic、张量表及偏移/截断；分片 GGUF 明确拒绝 |
| GGUF 视觉附件 | 支持可选一个 mmproj GGUF 作为一个模型包里的视觉组件 |
| safetensors 单文件 | 支持；严格校验 header/数据区间，不要求必须有 config |
| safetensors 分片 | 支持显式 index，校验索引/张量/shard 一致性；单个中间分片文件名不会被当完整模型 |
| safetensors 目录 | 只有一套候选时可解析；多候选返回选择；不自动合并多套文件集 |
| `config.json` | 读取用于架构、别名、层数校验、文本/视觉配置、量化标记；缺失也可降级列出，但不算确认架构 |
| 多塔 | Qwen 主 GGUF + mmproj；同一 safetensors 文件集里的 Qwen 文本/视觉命名；任意 N 塔与 Diffusers 管线未支持 |
| 普通 safetensors dtype | 当前代码支持 F16/F32/F64/BF16、整数和 BOOL 的读取能力标记；低比特浮点/未知 dtype/预量化配置标为仅元信息 |
| 架构表 | 当前 `ARCH_SPECS` 登记 10 项：`qwen35`、`rwkv7`、`mamba`、`llama`、`bert`、`vit`、`t5`、`mixtral`、`olmoe`、`qwen2_moe`；`VISION_SPECS` 当前仅 `qwen35` |
| CNN/UNet | 没有 UNet 专门架构表；CNN 的 ResNet 有“无层栈、按张量平铺”的路径/历史样本，不等于完整 CNN 计算图支持 |
| 其他文件格式 | PyTorch `.bin/.pt/.pth`、ONNX、TFLite、CoreML、OpenVINO、Flax/JAX/Paddle、Diffusers `model_index.json`、LoRA 适配器均未接入 |
| 值读取 | 检查阶段不读取真实权重；切片阶段才按字节范围/量化类型读取；是否可切以报告和张量能力为准 |

### 8.1 “20 多种”的术语校正

截至本次核实，Snowglass 在代码中能确认的是：

- 2 种主要权重文件格式：GGUF、safetensors；
- 10 个文本/通用架构表项；
- 1 个视觉架构表项（qwen35）；
- 通用名字分组/原名降级路径。

**没有查到“已实现 20 多种文件格式”或“已完整支持 UNet”的证据。** “兼容从 UNet 到 CNN 的各种模型”是应保留的后续架构目标，不是现有实现。后续扩到更多模型时，应先区分新增的是模型架构规则还是新的文件读取器，避免再次把“多格式适配器”和“多架构解释器”混成一个任务。

---

## 9. 后续扩展时的原则（待讨论，不是本次已批准任务）

1. **格式 reader 与架构解释器分离**：safetensors/GGUF/未来格式只产出统一的只读张量目录和值能力；UNet/CNN/Llama 等属于解释层。
2. **包清单先于文件后缀**：模型包先表达“有哪些组件、角色、文件、索引、配置”，不要让下游根据文件名猜塔或模型类型。
3. **多组件作为一等包**：做扩散模型/多模态时，先支持 `model_index.json`/组件目录或显式组件清单，再谈组件内拓扑。
4. **不把未验证的数值能力写进报告**：可以打开展示结构，不等于能解码、切成雪花或还原精度。
5. **优先顺序建议**：先把 GGUF + safetensors + config/index + 多塔边界做稳；再补 HF/ModelScope 内嵌搜索与仓库预览；再按需求扩架构表和多组件包；其他文件格式（PyTorch 安全读取、ONNX 等）另行立项。

---

## 10. 参考与核实范围

- **本仓库当前实现**：`scripts/model_package.py`、`scripts/safetensors_source.py`、`scripts/model_catalog.py`、`scripts/model_import.py`、`scripts/build_topology_gguf.py`、`scripts/slice1.py`、`scripts/preprocess.py`、`scripts/projects.py`、`scripts/serve_editor.py`。
- **本仓库现行文档**：`model_input_spec.md`、`project_format.md`、`decisions.md`、`import_reference_netron_transformers.md`。
- **外部格式说明**：safetensors/GGUF 的公开格式规范与常见实现；Hugging Face Hub/Transformers/Diffusers 的文件组织约定；ONNX/TensorFlow/TFLite/CoreML/OpenVINO 等官方或通用文档。本文没有对表中每一种外部格式在 Snowglass 内做端到端读取实测，也不保证外部生态的具体版本/命名细节长期不变。

**一句话总结**：GGUF 和 safetensors 是当前真正接通的两种权重容器；safetensors 足够存权重，但不够独自说明架构和模型包；`config.json` 负责补一部分语义，仍不等于完整计算图；UNet、CNN、ONNX、Diffusers 多组件等问题分属架构、格式和包布局三个不同层次，后续要分开推进。
