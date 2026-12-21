3.14 BUT LIZ IS THE COLLEST: 12-21 22:02:10
对，但我想稍微纠正一下：我说的不是单纯的模型下载兼容性，而是模型格式、架构解析和真实权重读取这三个层次的兼容性。

这几个项目确实做得很好，而且可以作为 Snowglass 的技术参考。

### 1\. Netron：模型格式兼容性做得非常好

![Netron download | SourceForge.net](https://images.openai.com/static-rsc-4/YDYXqI8cC-vpTDkyAJjoLAkAR9eS2bM5XWyQY5CSJlr5u5F8QbmB6bmbjLtZvD0x3rpHLsejrAd5R4_VDzMyMkR9XYx4VVkL8cGSeDKOrQoD8Ln9yD3nsgWNEajTqp4cNCOSkc2lLckEB8pRax_77dlZpFx4NZqD0iatySP83uqOt3W8mU2e8-21jO1xsJXK?purpose=fullsize)

Netron

[GitHub 仓库](https://github.com/lutzroeder/netron?utm_source=chatgpt.com)值得重点参考

它支持很多格式：

* ONNX

* PyTorch

* TensorFlow

* Keras

* Safetensors

* Core ML

* OpenVINO

* TensorFlow Lite

还有 GGUF、JAX 等实验性支持。GitHub

它厉害的地方是：不同框架、不同格式的模型，都能通过统一的解析和展示体系处理。

但要注意，Netron 主要解析模型结构，并不意味着它对所有格式都能完整读取和分析原始权重。

### 2\. Hugging Face Transformers：模型架构兼容性

![Hugging Face Transformers APIs | Niklas Heidloff](https://images.openai.com/static-rsc-4/QzDG7MQVcj1rtVqavzKhT21e2VWUts3iGAzXTVZuykC9IkSj_7wC04TRCtwyzdc_qXUh7B8NOstV6qYft1ffl3qDYFEustuiwkRIPK2eLLOQOcDO4yVad841guex7qBMU6T_LACehywGPb5hZXnOIJarnfDSsUxPskDlyqj4-q6PHRiufj_Y2KyAus_WDUTh?purpose=fullsize)

Hugging Face Transformers

[GitHub 仓库](https://github.com/huggingface/transformers?utm_source=chatgpt.com)

它的 `from_pretrained()` 可以根据模型配置加载相应架构和权重。

例如：

```python
from transformers import AutoModelForCausalLM

model = AutoModelForCausalLM.from_pretrained(
    "模型仓库",
    device_map="auto"
)
```

它处理了模型配置、权重分片、Safetensors、内存分配等大量复杂问题。Hugging Face

如果 Snowglass 想支持更多模型架构，我认为 Transformers 是非常值得借鉴的基础设施。

### 3\. GGUF / llama.cpp：量化权重兼容性

![GGUF: квантизация с калибровкой (imatrix) / Хабр](https://images.openai.com/static-rsc-4/Bm1_u_9S0uRZnitEgbWFAbvlVmLjzUM0NzDuqhzIrdOEfeaQGFKRgdAjNJ8rWoI-LFX5eBQDBCeknPuN83cDeRR2H7lGh7qX6iULR66_Dzt7ABEgTW96SkQC1lEvz035XBe1JacgtPy2qCCg84V4WUh5N6R5VhNT0t-xoyYHr3wedfXEHfLbX6XFQ3SOXYe3?purpose=fullsize)

llama.cpp

[GitHub 仓库](https://github.com/ggml-org/llama.cpp?utm_source=chatgpt.com)

这类项目处理的是另一类问题：

* Q4、Q5、Q8 等量化格式。

* 不同张量类型。

* 分块存储。

* 权重解码。

* 不同模型架构的张量命名和布局。

特别值得注意：GGUF 不只是权重文件，它还包含模型元数据和张量信息。Hugging Face +1

### 4\. 对 Snowglass 来说，应该怎么借鉴？

我会这样划分：

| 能力             | 参考项目              |
| -------------- | ----------------- |
| 模型文件格式解析       | Netron            |
| 模型架构识别         | Transformers      |
| Safetensors 读取 | Safetensors       |
| GGUF 量化解析      | llama.cpp / GGUF  |
| 张量到三维空间映射      | Snowglass 自己的核心算法 |
| 三维编辑和制造导出      | Snowglass 自己的核心工具 |

这里有个非常重要的判断：

Snowglass 没必要自己重新发明所有模型加载器。

它真正应该自己掌握的是：如何把不同模型的真实张量转换成具有一致语义的三维表达。

不过，不能简单地把 Netron 接进来就认为兼容性问题解决了。Netron 的图结构解析和 Snowglass 需要的完整权重读取，是不同层次的工作。

### 我还想指出一个更有意思的方向

假设 Snowglass 将来支持：

* Qwen

* Llama

* DeepSeek

* Gemma

* Mistral

* 各种 GGUF 量化版本

那么它需要一个统一的内部数据模型：

```text
Model Adapter
    │
    ├── Qwen Adapter
    ├── Llama Adapter
    ├── DeepSeek Adapter
    ├── GGUF Adapter
    └── Safetensors Adapter
           │
           ▼
    Canonical Tensor Model
           │
           ▼
    Snowglass Geometry Engine
           │
           ▼
    3D Editor / Export
```

这里最关键的是 `Canonical Tensor Model`。

它负责消除不同模型架构、张量命名和文件格式之间的差异，让后面的三维引擎不必知道模型究竟来自 Qwen 还是 Llama。

我认为这可能是 Snowglass 下一阶段最有价值的架构方向：不是继续把编辑器做大，而是把模型兼容层做扎实。

这样它才有机会从一个 Qwen3.5-9B 的专用工具，变成真正通用的 AI 模型实体化平台。

3.14 BUT LIZ IS THE COLLEST: 12-21 22:04:14
先把一个容易混淆的概念拆开：“模型格式”不是一种东西，而是好几层东西叠在一起。

一个模型通常至少涉及四个层次：

* 模型结构：它由什么组成？例如 Transformer、CNN、ViT、扩散模型。

* 权重存储格式：参数具体以什么文件格式保存？例如 Safetensors、PyTorch、GGUF。

* 模型描述或计算图格式：如何描述网络结构、算子和张量之间的连接？例如 ONNX。

* 模型发布与打包方式：配置文件、权重分片、Tokenizer、预处理配置、代码等，如何组织成一个可以下载和加载的模型包？

所以，“兼容更多模型”并不只是让程序认得更多文件后缀。真正的兼容性，是从一个模型仓库或模型文件中，正确地还原出它的结构、参数及其语义，再交给后续系统处理。

### 一、常见模型到底有哪些存储格式？

先按“文件里究竟存了什么”分类。下面这些是实际工程中经常遇到的格式。

### 1\. 只存权重的格式

这类文件主要保存张量（Tensor）的数值，不一定包含完整模型结构。

| 格式                    | 常见扩展名                | 典型用途          | 文件里主要有什么                  |
| --------------------- | -------------------- | ------------- | ------------------------- |
| Safetensors           | .safetensors         | LLM、视觉模型、扩散模型 | 张量名称、形状、数据类型、权重数据         |
| PyTorch Checkpoint    | .pt、.pth             | PyTorch 各类模型  | State dict、权重，也可能包含优化器状态等 |
| TensorFlow Checkpoint | .ckpt、.index、.data-* | TensorFlow 模型 | 变量及其数值                    |
| NumPy                 | .npy、.npz            | 通用数值数据、模型权重   | 数组及其形状、数据类型               |
| HDF5                  | .h5、.hdf5            | Keras、科学计算    | 分层组织的数据集和元数据              |

举个具体例子，一个 Transformer 可能有这样的权重：

```text
model.layers.0.self_attn.q_proj.weight
model.layers.0.self_attn.k_proj.weight
model.layers.0.self_attn.v_proj.weight
model.layers.0.self_attn.o_proj.weight
model.layers.0.mlp.gate_proj.weight
model.layers.0.mlp.up_proj.weight
model.layers.0.mlp.down_proj.weight
```

其中一个权重可能是：

```text
name: model.layers.0.self_attn.q_proj.weight
shape: [4096, 4096]
dtype: BF16
```

这说明它是一个 4096×4096 的 BF16 矩阵。

但注意：光看这个矩阵，你还不知道它属于哪个模型、哪一层、承担什么功能。 名称提供了一些线索，模型配置和架构定义才能帮助你正确解释它。

Safetensors 和 PyTorch 的 `.pt/.pth` 都可以存权重，但不能简单视为同一种格式。尤其是 PyTorch checkpoint 可能包含 Python pickle 序列化内容，加载不可信文件时需要考虑安全风险。Hugging Face +1

### 2\. 同时存模型结构和权重的格式

这类格式通常更接近一个完整的模型工件。

| 格式                    | 常见形式   | 特点                      |
| --------------------- | ------ | ----------------------- |
| ONNX                  | .onnx  | 包含计算图、算子、张量及相关元数据       |
| Keras                 | .keras | 通常包含模型配置、权重及训练配置        |
| TensorFlow SavedModel | 一个目录   | 包含计算图、变量、资源和模型签名        |
| HDF5 模型               | .h5    | 可以保存 Keras 模型结构、权重及训练信息 |

这里最值得注意的是 ONNX。

普通 Safetensors 文件更像：

```text
张量 A：数值
张量 B：数值
张量 C：数值
```

而 ONNX 更接近：

```text
Input
  ↓
MatMul
  ↓
Add
  ↓
Relu
  ↓
MatMul
  ↓
Output
```

也就是说，ONNX 不只是存储参数，还能表达计算过程。它把模型表示成由节点、算子和张量连接组成的计算图。Hugging Face

Keras 的 `.keras` 是 ZIP 格式的模型包，通常包含 JSON 配置和权重文件；TensorFlow SavedModel 则是一个目录结构，包含程序图和变量等内容。TensorFlow +2

### 3\. 专门为推理和部署设计的格式

这类格式往往已经考虑了量化、硬件执行和加载效率。

| 格式              | 常见扩展名               | 典型用途                |
| --------------- | ------------------- | ------------------- |
| GGUF            | .gguf               | llama.cpp 生态、量化 LLM |
| GGML            | .ggml 等历史格式         | 早期 llama.cpp 生态     |
| TensorRT Engine | .engine、.plan       | NVIDIA GPU 推理       |
| TFLite          | .tflite             | 移动端、边缘设备            |
| Core ML         | .mlmodel、.mlpackage | Apple 设备            |
| OpenVINO IR     | .xml + .bin         | Intel 推理部署          |
| ExecuTorch      | .pte                | PyTorch 移动端和边缘设备    |

这里有一个重要区别：

Safetensors 更像通用权重容器，GGUF 则是包含更多模型元数据和推理相关信息的模型格式。

例如，GGUF 可以保存量化后的张量及相关量化类型信息。一个 BF16 权重转换成 Q4 量化权重后，不只是文件变小了，数据的表示方式也改变了。Hugging Face

如果你要分析模型的原始参数，就不能把量化后的 Q4 数据直接当作原始 BF16 或 FP32 数值处理。

### 二、不同类型的模型，格式也不完全一样

不能只盯着 LLM。不同模型领域有不同的文件习惯。

| 模型领域           | 典型模型                       | 常见格式或文件                       |
| -------------- | -------------------------- | ----------------------------- |
| LLM            | Qwen、Llama、DeepSeek        | Safetensors、GGUF、PyTorch      |
| CNN            | ResNet、EfficientNet        | PyTorch、ONNX、SavedModel       |
| 视觉 Transformer | ViT、DINO、SAM               | Safetensors、PyTorch、ONNX      |
| 扩散模型           | Stable Diffusion、SDXL、Flux | Safetensors、Checkpoint        |
| 语音识别           | Whisper、Wav2Vec 2.0        | PyTorch、Safetensors、ONNX      |
| 语音合成           | VITS、部分 TTS 模型             | PyTorch、ONNX                  |
| 多模态模型          | Qwen-VL、LLaVA              | Safetensors、PyTorch、GGUF 等    |
| 推荐系统           | DeepFM、DLRM                | PyTorch、TensorFlow Checkpoint |
| 图神经网络          | GCN、GAT                    | PyTorch、PyG 相关 checkpoint     |
| 强化学习           | PPO、SAC、DQN                | PyTorch、TensorFlow checkpoint |

但这里还有个容易忽略的情况：同一种模型架构，可能有很多不同的存储方式；同一种存储格式，也可能装完全不同的模型。

例如：

* Qwen 可以用 Hugging Face 的 Safetensors 权重发布，也可以有 GGUF 转换版本。

* ResNet 可以存成 PyTorch checkpoint，也可以导出成 ONNX。



3.14 BUT LIZ IS THE COLLEST: 12-21 22:04:35
对，但我想稍微纠正一下：我说的不是单纯的模型下载兼容性，而是模型格式、架构解析和真实权重读取这三个层次的兼容性。

这几个项目确实做得很好，而且可以作为 Snowglass 的技术参考。

### 1\. Netron：模型格式兼容性做得非常好

![Netron download | SourceForge.net](https://images.openai.com/static-rsc-4/YDYXqI8cC-vpTDkyAJjoLAkAR9eS2bM5XWyQY5CSJlr5u5F8QbmB6bmbjLtZvD0x3rpHLsejrAd5R4_VDzMyMkR9XYx4VVkL8cGSeDKOrQoD8Ln9yD3nsgWNEajTqp4cNCOSkc2lLckEB8pRax_77dlZpFx4NZqD0iatySP83uqOt3W8mU2e8-21jO1xsJXK?purpose=fullsize)

Netron

[GitHub 仓库](https://github.com/lutzroeder/netron?utm_source=chatgpt.com)值得重点参考

它支持很多格式：

* ONNX

* PyTorch

* TensorFlow

* Keras

* Safetensors

* Core ML

* OpenVINO

* TensorFlow Lite

还有 GGUF、JAX 等实验性支持。GitHub

它厉害的地方是：不同框架、不同格式的模型，都能通过统一的解析和展示体系处理。

但要注意，Netron 主要解析模型结构，并不意味着它对所有格式都能完整读取和分析原始权重。

### 2\. Hugging Face Transformers：模型架构兼容性

![Hugging Face Transformers APIs | Niklas Heidloff](https://images.openai.com/static-rsc-4/QzDG7MQVcj1rtVqavzKhT21e2VWUts3iGAzXTVZuykC9IkSj_7wC04TRCtwyzdc_qXUh7B8NOstV6qYft1ffl3qDYFEustuiwkRIPK2eLLOQOcDO4yVad841guex7qBMU6T_LACehywGPb5hZXnOIJarnfDSsUxPskDlyqj4-q6PHRiufj_Y2KyAus_WDUTh?purpose=fullsize)

Hugging Face Transformers

[GitHub 仓库](https://github.com/huggingface/transformers?utm_source=chatgpt.com)

它的 `from_pretrained()` 可以根据模型配置加载相应架构和权重。

例如：

```python
from transformers import AutoModelForCausalLM

model = AutoModelForCausalLM.from_pretrained(
    "模型仓库",
    device_map="auto"
)
```

它处理了模型配置、权重分片、Safetensors、内存分配等大量复杂问题。Hugging Face

如果 Snowglass 想支持更多模型架构，我认为 Transformers 是非常值得借鉴的基础设施。

### 3\. GGUF / llama.cpp：量化权重兼容性

![GGUF: квантизация с калибровкой (imatrix) / Хабр](https://images.openai.com/static-rsc-4/Bm1_u_9S0uRZnitEgbWFAbvlVmLjzUM0NzDuqhzIrdOEfeaQGFKRgdAjNJ8rWoI-LFX5eBQDBCeknPuN83cDeRR2H7lGh7qX6iULR66_Dzt7ABEgTW96SkQC1lEvz035XBe1JacgtPy2qCCg84V4WUh5N6R5VhNT0t-xoyYHr3wedfXEHfLbX6XFQ3SOXYe3?purpose=fullsize)

llama.cpp

[GitHub 仓库](https://github.com/ggml-org/llama.cpp?utm_source=chatgpt.com)

这类项目处理的是另一类问题：

* Q4、Q5、Q8 等量化格式。

* 不同张量类型。

* 分块存储。

* 权重解码。

* 不同模型架构的张量命名和布局。

特别值得注意：GGUF 不只是权重文件，它还包含模型元数据和张量信息。Hugging Face +1

### 4\. 对 Snowglass 来说，应该怎么借鉴？

我会这样划分：

| 能力             | 参考项目              |
| -------------- | ----------------- |
| 模型文件格式解析       | Netron            |
| 模型架构识别         | Transformers      |
| Safetensors 读取 | Safetensors       |
| GGUF 量化解析      | llama.cpp / GGUF  |
| 张量到三维空间映射      | Snowglass 自己的核心算法 |
| 三维编辑和制造导出      | Snowglass 自己的核心工具 |

这里有个非常重要的判断：

Snowglass 没必要自己重新发明所有模型加载器。

它真正应该自己掌握的是：如何把不同模型的真实张量转换成具有一致语义的三维表达。

不过，不能简单地把 Netron 接进来就认为兼容性问题解决了。Netron 的图结构解析和 Snowglass 需要的完整权重读取，是不同层次的工作。

### 我还想指出一个更有意思的方向

假设 Snowglass 将来支持：

* Qwen

* Llama

* DeepSeek

* Gemma

* Mistral

* 各种 GGUF 量化版本

那么它需要一个统一的内部数据模型：

```text
Model Adapter
    │
    ├── Qwen Adapter
    ├── Llama Adapter
    ├── DeepSeek Adapter
    ├── GGUF Adapter
    └── Safetensors Adapter
           │
           ▼
    Canonical Tensor Model
           │
           ▼
    Snowglass Geometry Engine
           │
           ▼
    3D Editor / Export
```

这里最关键的是 `Canonical Tensor Model`。

它负责消除不同模型架构、张量命名和文件格式之间的差异，让后面的三维引擎不必知道模型究竟来自 Qwen 还是 Llama。

我认为这可能是 Snowglass 下一阶段最有价值的架构方向：不是继续把编辑器做大，而是把模型兼容层做扎实。

这样它才有机会从一个 Qwen3.5-9B 的专用工具，变成真正通用的 AI 模型实体化平台。
