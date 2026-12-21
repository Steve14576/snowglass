# Netron 与 Hugging Face Transformers 模型导入实现调研笔记

> 性质：外部开源库源码调研参考材料，供讨论 Snowglass 导入兼容层时使用。  
> **不是 Snowglass 已拍板的设计方案，不构成对现有规范的事实性修改。**  
> 调研日期：2026-12-21。  
> 调研对象：按前文语境，指 **Netron** 与 **Hugging Face Transformers**。safetensors、llama.cpp/GGUF 在本笔记中只作为两者的读取对象或依赖出现，不单独展开。
>
> 取证方式：主代理直接读取两个项目的官方 `main` 源码。由于本地环境访问 GitHub 直连超时，源码通过 jsDelivr 的 GitHub 镜像读取；因此版本是调查时点快照。曾尝试并行派发两个 Subagent，工具返回 `Agent disabled by user`，均未启动；本文没有子代理报告内容。
>
> 版本快照：
> - Netron：`package.json` 的 `version` 为 `9.4.1`，`date` 为 `2026-12-18 15:36:29`，`main` 为 `source/app.js`。
> - Transformers：`src/transformers/__init__.py` 中 `__version__ = "5.28.0.dev0"`。
>
> 方法限制：
> - 本次是源码阅读，不包含运行实测、性能测试、模型下载或导入验收。
> - `src/transformers/integrations/gguf/utils.py` 获取时返回 403；因此不列出它内部的 GGUF 支持架构名单，只记录能从其他已读源码确认的调用关系和限制。
> - 两个上游库变化较快，具体函数位置以当前 `main` 为准；本笔记记录的是调查时点的实现模式，而不是它们的长期 API 承诺。

---

## 1. 背景：Snowglass 现有导入链路和已确认问题

这一节不是 Netron/Transformers 的内容，而是本次调研要对照的本地基线。内容来自前一轮对当前代码的只读调查，写在这里是为了不依赖上下文记忆。

### 1.1 当前链路

当前主要服务器是 `scripts/serve_editor.py`，创建一个工程时走：

1. 前端 `new-dialog`（`prototype/editor_ux/20261122-055413-124110/index.html`）收集：
   - 工程名；
   - 来源：本地 `data/gguf`、手填本地路径、HuggingFace 云端；
   - 模型路径或仓库/文件名；
   - 可选 mmproj 路径。
2. 前端 `prepareNewDialog()` 列出 `project.models`，目前由 `pj.list_models()` 提供，而 `list_models()` 只扫描 `data/gguf/*.gguf`。
3. 若来源是云端，前端调用 `/api/models/fetch`，后端 `Downloads.start(repo, file)`：
   - `file` 非空：下载单个文件到 `data/gguf/<file>`；
   - `file` 为空：调用 `_list_repo(repo)`，从 HF API 列表里筛选 `config.json`、`*.safetensors`、`*.safetensors.index.json`，下载到 `data/models/<repo.replace('/','__')>/`；
   - 前端 `waitDownload()` 每 1.5 秒轮询 `/api/models/fetch`。
4. 前端以轮询返回的 `state.path` 作为 `ggufs` 数组元素，再请求 `/api/project/new`。
5. `/api/project/new` 做：
   - 检查每个路径是文件或目录；
   - 用 `run_model.read_arch(path)` 探测 `arch`；若没有 arch 或 `arch === 'clip'`，拒绝并提示“请填视觉塔 mmproj”；
   - `ProjectState.create(name, ggufs, mmproj)` 创建工程目录、`project.json`、空 `tensors/`；
   - `prepare_project(project)` 只取 `models[0]` 的 `sources['text']`，调 `rm.make_topology` 并写 `topology.json`、空 `manifest.json`、`provenance.json`；
   - 失败时 `discard(project)` 删除半成品，并恢复上一个打开的工程。
6. 解析与切片的底层入口：
   - `build_topology_gguf.open_tensors(path, source)` 按“目录或 `.safetensors` 后缀”走 `safetensors_source.SafetensorsSet`，否则走 GGUF `TensorSet`；
   - `ARCH_SPECS`、`VISION_SPECS` 在 `scripts/build_topology_gguf.py`；
   - `scripts/slice1.py` 在主流程和 reusable 两处按“目录或文件”建 `SafetensorsSet` 或 `GGUFReader`；`scripts/preprocess.py` 的 `Source` 在 `SafetensorsTensor.read()/read_rows()` 与 GGUF 解量化之间分派；
   - 因此 safetensors 已经进入一级切片，不是“只能看拓扑”；但读取实现仍有 dtype 和内存限制。

### 1.2 已记录的主要问题

以下是源码中已经确认的事实，不是本次对上游库的推断：

1. **多模型接口与拓扑只处理第一份不一致。**
   - `/api/project/new` 接受 `ggufs` 数组；`projects.create()` 为每个输入建 `m1`, `m2`, ... 并各挂一条 `sources['text']`。
   - `prepare_project()` 只取 `models[0]` 生成唯一拓扑。
   - `ProjectState._sync_slicer()` 循环写 `files[role] = found`，多个模型都填同一个 `'text'` 键，后写覆盖前写，可能形成“第一份模型的拓扑 + 最后一份模型的源路径”。
   - 当前前端只传一个 `ggufs=[path]`，暂时没有暴露这个冲突。

2. **新建工程没有未保存修改保护。**
   - 打开另一个工程时，`enterProject()` 会 `if (dirty && !confirm(...)) return`。
   - `createProject()` 成功后直接 `location.reload()`，没有 `dirty` 检查。

3. **取消只关闭对话框，不取消后台流程。**
   - `new-cancel` 关闭 dialog 后，`createProject()` 里的 `await waitDownload()` 仍继续；
   - 下载完成后仍会 `projectApi('/api/project/new', ...)` 并 `location.reload()`。

4. **云端格式选择藏在“文件名是否留空”里。**
   - 文件名非空：下载单个文件，按文件名落到 `data/gguf`；
   - 文件名留空：下载仓库里筛出的所有 config/safetensors/index；
   - UI 的 placeholder 却是 Qwen GGUF 仓库和 GGUF 文件名，没有说明留空会切换到 safetensors 模式；
   - 如果仓库没有 safetensors，留空会失败；若有多套 safetensors（不同变体、不同目录布局），全部下载可能混入多个文件集或触发重名冲突。

5. **下载得到的 safetensors 不进入“本地已有模型”列表。**
   - `list_models()` 只扫描 `data/gguf/*.gguf`；`data/models` 下的目录必须通过“本地路径”手工填入；输入框标签仍写“GGUF 路径”。

6. **`read_arch()` 入口与 `ARCH_SPECS` 的实际能力不一致。**
   - `run_model.make_topology()` 传的 `profile` 来自 `KNOWN_PROFILES`，其只映射 `qwen35 → qwen35`，其他架构得到 `generic`；
   - `build_topology_gguf.build()` 实际按 `ARCH_SPECS.get(text.arch)` 选表，已经有 llama/bert/t5/vit/mixtral/olmoe/qwen2_moe/mamba/rwkv7/qwen35 等架构的表（具体列表以该文件为准）；表内架构不会被 `generic` 覆盖；
   - `provenance.degrade` 来自 `PROFILE_HINT.get(profile)`，会把表内非 Qwen 架构写成“未命中已知配方，按前缀分组，属正常降级”，与真实命中表的事实可能矛盾；
   - `prepare_project` 的 `arch` 探测对缺 `config.json` 的 safetensors 目录返回 `None`，随后 `/api/project/new` 的 `if not arch` 拒绝；而 `SafetensorsSet` 本身允许 `config.json` 缺失或 `arch=None` 并继续按张量名降级；
   - `build()` 产出的 `config.source` 写死 `gguf_only`、`policy.source` 写死 `gguf_only`、`config_used=False`、`coverage.source` 写死 `gguf_header_only`，对 safetensors 输入不真实。

7. **TOPO 生成前后的来源记录口径不同。**
   - `projects.source_identity()` 对目录记录 `kind=directory`、`files`、`size`、`mtime_ns`；
   - `build_topology_gguf.source_identity()` 只有 `path`、`path_kind`、`size`、`mtime_ns`，且对目录使用目录自身的 `stat()`，不是目录内容指纹；
   - 对同一路径，`project.json` 里的来源与 `topology.sources` 里的身份字段不一致；目录内容变化时拓扑侧记录也不反映内容变化。

8. **下载器不是完整的文件集解决器。**
   - `Downloads._run` 只按名称下载：没有 manifest/commit 固定、校验和、分片清单检查、重试、断点续传或认证入口；
   - 单文件落到 `self.dir / file`，不同 repo 的同名文件会共用同一个落点；
   - `_list_repo` 只按名字过滤；只有 `config.json` 的仓库也会显示下载完成，随后建工程才失败；
   - 下载文件用 `part.replace(target)` 覆盖已有目标（是否覆盖旧源取决于 rename 语义）；
   - `Content-Length` 缺失时进度是 0/0，前端显示 `0.00 / ?`。

9. **解析器与测试的覆盖边界。**
   - `safetensors_source.SafetensorsTensor.read()` 对整张量 `np.memmap(dtype=uint8) -> view/reshape -> astype/float32`，`read_rows()` 也是先整块读再切片；没有真正的按行/按区域流式读取；
   - `_find_shards()` 只查固定文件名 `model.safetensors.index.json`，没有查其他索引命名或按目录扫描多个 variant；
   - `DTYPES` 只列 F16/F32/F64/I8/U8/I16/I32/I64，BF16 单独处理；不能泛化为“支持任意 safetensors dtype”；
   - `tests/test_safetensors_source.py`、`tests/check_models.py` 多用 `data/models` 的 tiny fixture 或合成数据；`check_slices.py` 每个样本只切第一个块，验证“链路能通”，不等于全模型张量类型全覆盖；本轮没有重跑这些测试。
   - 这些测试和 fixtures 是本地已有材料，不能把它们的过去结果当成“现在所有导入修复已通过”。

---

## 2. Netron 源码实现模式

### 2.1 仓库与运行入口

Netron 主体是 JS/Electron 查看器，`package.json`：

```json
{
  "name": "netron",
  "main": "source/app.js",
  "version": "9.4.1",
  "type": "module"
}
```

截图和格式查看的核心在 `source/view.js`、各格式的 `source/<format>.js`、`source/base.js`。

`source/view.js` 中与导入最相关的类和职责：

- `view.ModelFactoryService`：注册格式、筛选候选、调用解析器、处理归档与错误。
- `view.Context`：当前文件/子文件的解析上下文；缓存 `peek(type)` 的解析结果；`set(type, value)` 记录匹配结果。
- `view.Container`：ZIP/TAR 解出的条目或辅助资源；`fetch(file)` 取同级/子级资源。
- `view.TensorView`：按需展开、格式化张量数值。

Python 包（`pip install netron`）不是主要的格式解析实现。`source/__init__.py` 和 `source/server.py`：

- `server.py` 的 `_ContentProvider` 读取一个本地文件（或传入的 bytes）以及它所在目录下的同级文件；
- `_HTTPRequestHandler.do_GET()` 提供：
  - `/data/<path>`：原始模型文件字节；
  - 其他静态 JS/CSS；
  - 访问 `/index.html` 时把 `<meta name="type" content="Python">`、`<meta name="version">`、`<meta name="file" content="/data/...">`、`<meta name="identifier">`、`<meta name="name">` 注入 HTML；
- `start(file)` 启动本地线程 HTTP 服务器并打开浏览器；
- `_open(data)` 只针对少数 Python 对象（如 `onnx.onnx_ml_pb2.ModelProto`、`torch.jit._script.ScriptModule`、`torch.Graph`、`torch.nn.modules.module.Module`）按类 MRO 找对应 `.onnx`/`.pytorch` 模块的 `ModelFactory.open(data)` 来转成 Netron 的 JSON；常规本地文件仍交给浏览器中的 JS 解析。

### 2.2 格式注册和候选筛选

`source/view.js` 的 `view.ModelFactoryService` 构造函数中有一长串：

```js
this._patterns = new Set(['.zip', '.tar', '.tar.gz', '.tgz', '.gz']);
this._factories = [];
this.register('./safetensors', ['.safetensors', '.safetensors.index.json', 'safetensors-index.json']);
this.register('./gguf', ['.gguf', /^[^.]+$/], [], [/^GGUF/]);
// ...
this.register('./pytorch', [...], [...], [/^\x80.\x8a.../]);
this.register('./transformers', ['.json']);
```

`register(module, extensions, containers, contents)` 做三件事：

- 每个 `extension` 推入 `_factories` 的 `{ extension, module }`，并加入 `_patterns`；
- 每个 `content`（正则）推入 `{ content, module }`；
- 每个 `container` 加入 `_patterns`。

这里“后缀冲突”是预期存在的：`.bin`、`.pt`、`.pth`、`.json`、`.model` 等同后缀会被多个格式模块认领。`_filter(context)` 返回候选模块时也只是缩小范围，不直接作最终判断：

```js
_filter(context) {
  const identifier = context.identifier.toLowerCase().split('/').pop();
  const stream = context.stream;
  if (stream) {
    const buffer = stream.peek(Math.min(4096, stream.length));
    const content = String.fromCharCode.apply(null, buffer);
    const list = this._factories.filter((entry) =>
      (typeof entry.extension === 'string' && identifier.endsWith(entry.extension)) ||
      (entry.extension instanceof RegExp && entry.extension.test(identifier)) ||
      (entry.content instanceof RegExp && entry.content.test(content)));
    return Array.from(new Set(list.map((entry) => entry.module)));
  }
  return [];
}
```

`_openContext(context)` 才是真正依序解析：

```js
async _openContext(context) {
  const modules = this._filter(context);
  const errors = [];
  for (const module of modules) {
    const factory = await this._require(module);
    const type = await factory.match(context);
    if (context.stream && context.stream.position !== 0) {
      throw new view.Error('Invalid stream position.');
    }
    if (type) {
      try {
        const model = await factory.open(context);
        ...
        return model;
      } catch (error) {
        delete context.type;
        delete context.value;
        const stream = context.stream;
        if (stream && stream.position !== 0) stream.seek(0);
        errors.push(error);
      }
    }
    if (context.stream && context.stream.position !== 0) {
      throw new view.Error('Invalid stream position.');
    }
  }
  if (errors.length > 0) {
    if (errors.length === 1) throw errors[0];
    throw new view.Error(errors.map((err) => err.message).join('\n'));
  }
  return null;
}
```

这里可用的模式：

- 格式模块通过 `match(context)` 自行验证内容，而不是由一个中央 if/else 硬编码决定；
- `match()` 可以用 `context.peek('json')`、`context.peek('zip')` 等共享解析结果；
- `open()` 失败会清理上下文并继续尝试下一个候选，保留错误；
- 强制流位置归零，防止解析器之间互相污染。

各格式的 `match()` 具体例子：

- `safetensors.Reader.open(context)`：`stream.length > 9` 时读取 9 字节，检查 `buffer[4..7]===0`、`buffer[8]==='{'`，并以小端 u32 读 header 长度；长度小于文件长度才认；
- `gguf.Reader.open(context)`：读前 4 字节，要求字符串是 `"GGUF"`；v2 及以上才按当前 reader 的字段解析；
- `onnx.ModelFactory.match()`：根据扩展名、protobuf 起始字节特征、`ir_version:` 文本、ORT 模型字节 `ORTM` 等判断；
- `pytorch.Reader.open()`：按 `Zip → Pickle → Tar → data_pkl → torch_utils → Mobile → ModelJson → IR → Index → ExportedProgram` 顺序试多种 PyTorch 容器；
- `transformers.ModelFactory.match()`：用 JSON 字段判断 `architectures` + `model_type/transformers_version` 的 config；`tokenizer_class`、`vocab.json` 特定 token、生成配置字段等分别识别 tokenizer/generation/preprocessor；这并不识别神经网络图。

`ModelFactoryService.import()` 在 Browser/Python 环境只预载一组核心模块和 metadata（`./message`, `./onnx`, `./pytorch`, `./tflite`, `./mlnet`, `./onnx-proto`, `./onnx-schema`, `./tflite-schema` 与 metadata JSON）；其他格式由 `_require()` 在候选命中时按需加载。这样启动无需导入全部解析器。

### 2.3 容器与模型包

`ModelFactoryService.open(context)`：

1. 先做 `_openSignature(context)` 对明显非模型内容做识别/拒绝（空内容、Git LFS pointer、HTML、加密文件、可执行文件、某些压缩包的零填充等）。
2. 调 `_openContext(content)` 尝试直接解析。
3. 未找到模型时，依次尝试把流解为：
   - ZIP（`context.peek('zip')`）；
   - TAR（`context.peek('tar')`）；
   - GZIP（`context.peek('gzip')`）。
4. 对拆出的 `entries` 调 `_openEntries(entries, identifier)`。

`_openEntries` 的重要细节：

- 过滤目录项、Unix 隐藏文件和点开头路径；
- 计算所有文件共同的根目录（如果 zip 里有一个总目录），重映射条目名；
- 先检查根目录下的文件（路径中没有 `/`），没有命中再检查子目录里的文件；
- 对每个候选文件建一个 `view.Context(container, identifier, stream)`，运行 `_filter`、`factory.match(context)`；
- 如果多个文件都能匹配，允许 `factory.filter(context, match)` 做优先级仲裁。`source/transformers.js` 实现了这样的优先级表：
  - `transformers.config` 7；
  - `transformers.tokenizer` 6；
  - `transformers.tokenizer.config` 5；
  - `transformers.vocab` 4；
  - `transformers.generation_config` 3；
  - `transformers.preprocessor_config.json` 2；
  - `transformers.dtypes` 1；
  - `safetensors.json` 0；
  - `safetensors` 0。
- 最后若仍多于一个匹配，抛 `ArchiveError("Archive contains multiple model files '...'")`；这相当于显式拒绝含多个候选模型文件的包，而不是随便选一个。

### 2.4 辅助文件与资源取用

`view.Context`：

- `identifier` 是当前文件名（去掉父目录）；`_base` 保存父目录部分；
- `fetch(file)` 调 `this._context.fetch(file, null, this._base)`，再返回新的 `view.Context`；
- `context(identifier, stream, entries)` 在有 `entries` 时包装为 `new view.Container(...)`；
- `asset(file)` 取 Netron 自带资源，如 `gguf-metadata.json`；
- `peek(type)` 会调用 `json.TextReader`、动态 import 的 `zip.js`/`tar.js`/`hdf5.js`/`flatbuffers.js` 等，按需把流解析并缓存到 `_content` Map。不同 `type` 的解析器在 `peek()`/`read()` 的 switch 分支里实现。

`view.Container.fetch(file, encoding, base)`：

```js
if (typeof base === 'string') {
  stream = this._entries.get(`${base}/${file}`) || this._entries.get(`${base}\\${file}`);
} else {
  stream = this._entries.get(file);
}
if (!stream) throw new view.Error('File not found.');
```

这解决了“主文件与同一模型包内配套文件”的定位问题，例如：

- safetensors index JSON 中列出的 shard 文件名；
- ONNX 外部张量数据文件；
- Transformers config 同目录的 tokenizer/config 文件。

### 2.5 流与内存行为

Netron 的内存行为不能笼统说成“全部懒加载”或“全部全量读取”，它取决于运行环境：

- `base.BinaryStream`：内存中的 `Uint8Array`。`peek()` 返回 `subarray` 视图，`read()` 返回 `subarray`，`stream(length)` 执行 `this.read(length).slice(0)`，即创建一个独立拷贝。
  - 浏览器 `source/browser.js` 的 `_fetch()` 使用 XHR `responseType='arraybuffer'` 把 HTTP 文件整体下载后 `new base.BinaryStream(buffer)`，所以浏览器读取单文件是整文件载入；
  - Python 包启动的本地 HTTP 服务让浏览器读取 `/data/<path>`，对浏览器而言同样是把文件读入内存；Python 的 `_ContentProvider.read()` 也是 `f.read()` 全文件返回。
- `node.FileStream`（桌面 Node 路径）：
  - `stream(length)` 只创建子流 `new node.FileStream(this._file, this._start + this._position, length, this._mtime)` 并移动父流位置，不立即读数据；
  - `peek()`/`read()` 才 `_fill`：一次最多读 `0x10000000` 字节（约 256 MB）到复用 buffer，再通过 `fs.readSync` 读取文件；
  - 每次读前用 `fs.statSync(self._file).mtimeMs !== self._mtime` 检测文件是否变更；超过单次读取块大小会分块读，以绕开 `fs.readSync` 的 32 位 length 限制；
  - `read()` 大块路径可能一次性分配 `Uint8Array(length)`。

`safetensors.js` 的 `Reader.read()` 对每个 tensor **只调用 `stream.stream(end - start)` 建立子流**，不立刻解码数值。这个子流在内存 BinaryStream 上会拷贝该字节区间；在 Node FileStream 上只是记录在原文件中的偏移和长度，等到实际读取才访问磁盘。因此：

- safetensors 的 header 解析一定是小的；
- 真正的权重数值只有 `base.Tensor` 的 `values`/`toString`/metrics 等需要时才会解；
- 但 Python 包或浏览器进程本身已经有整文件载入的成本，不能把这套行为宣传成“浏览器端按需分页”。

### 2.6 统一结构及具体格式

Netron 的解析器最终返回类似模型对象，核心字段一般是：

- `format`：如 `'Safetensors'`、`'GGUF v3'`、`'ONNX'`、PyTorch 版本字符串；
- `name`、`description`、`producer`、`metadata`（部分格式）；
- `modules` 或 `graphs`：图中节点/模块的集合；
- 每个模块/图：`nodes`、`inputs`、`outputs`、`metadata`、`attributes`；
- 每个节点：`type`（可带 `name`/`category`）、`name`、`inputs`、`outputs`、`attributes`；
- 每个 argument：`name`、`value`（Value/Argument/基本类型/数组）；
- 每个 Value：`name`、`type`、`initializer`（如 Tensor）、`quantization`（如适用）；
- 每个 Tensor：`type.dataType`、`type.shape`、`encoding`、原始 `data` stream、`values` getter；量化张量可能只有 quantization 信息而没有可解码值。

不同格式往这个形状里填的内容不一样，不能把它们当同一种真实计算图：

#### 2.6.1 Safetensors

`source/safetensors.js`：

- `safetensors.ModelFactory.match(context)`：
  - `safetensors.Reader.open(context)` 在头部校验通过时返回 `context.set('safetensors', container)`；
  - 否则 `await context.peek('json')`；若 JSON 含 `weight_map` 且所有值是 `.safetensors` 结尾的字符串，返回 `context.set('safetensors.json', entries)`。
- `open(context)`：
  - 对普通 safetensors：`container.read()` 后 `new safetensors.Model(container.entries)`；
  - 对 index JSON：取 `weight_map` 的 keys 和唯一 shard 文件名；`Promise.all(files.map(name => context.fetch(name)))` 取每个 shard；对每个 shard `safetensors.Reader.open(context)` 并 `read()`；最后只保留 index 中声明的 key，合并成 `entries`，返回 `safetensors.Model(entries)`。
- `safetensors.Reader`：
  - 识别前 9 字节：前 4 字节是 header 长度（little endian u32），后 4 字节要求 `0`，第 9 字节为 `{`；
  - `read()`：`stream.seek(8); buffer = stream.read(size); JSON.parse(buffer)`；`offset` 是数据区开头（`stream.position`，即 `8+size`）；
  - 对每个 tensor：`[start, end] = value.data_offsets; stream.seek(offset + start); value.__data__ = stream.stream(end - start)`；
  - 结束后恢复 `stream.position`；
  - header 上限注释是“Safetensors implementation caps headers length at 100 MB”。
- `safetensors.TensorType`：显式 dtype 映射 `I8/I16/I32/I64/U8/U16/U32/U64/BF16/F16/F32/F64/BOOL/F8_E4M3/F8_E5M2/F8_E8M0` 到显示类型；未知 dtype 抛 `Unsupported data type`。
- `safetensors.Tensor`：
  - `shape = new safetensors.TensorShape(obj.shape)`；
  - `type = new safetensors.TensorType(obj.dtype, shape)`；
  - `encoding='<'`；`data=obj.__data__`；
  - `get values()`：数据是 `Uint8Array` 直接返回；有 `peek()` 就调 `peek()`；否则返回 `null`。
- `safetensors.Module`：按最后一个 `.` 拆分，前缀作为层/模块名，最后一节作为参数名，创建 `Node`；每个参数包装成 `Argument(name, [Value(identifier, tensor)])`；没有张量间的计算边。
- `safetensors.Reader` 不解码字节；解码在 `base.Tensor` 中懒做。`size` 只做基本范围判断，不等同于完整的文件/索引完整性校验；index 中重复/缺失/额外 shard 的校验也不超过这里所见的逻辑。

#### 2.6.2 GGUF

`source/gguf.js`：

- `gguf.Reader.open(context)` 仅检测 **前 4 字节 `GGUF`**；
- `gguf.Reader.read()` 步骤：
  1. 读 magic（4 字节）和 `uint32 version`；
  2. 若 `version >= 2`：读 `n_tensors`（u64）、`n_kv`（u64）；
  3. 循环 `n_kv` 次：`BinaryReader.value()` 读取 metadata：名字字符串、类型 u32、值；类型 0–12 包含 UINT8、INT8、UINT16、INT16、UINT32、INT32、FLOAT32、BOOL、STRING、ARRAY、UINT64、INT64、FLOAT64；数组类型再读元素类型、数量，并循环读取；
  4. 循环 `n_tensors` 次：`BinaryReader.tensor()` 读 name、n_dims、每维长度、ggml_type u32、offset u64；
  5. `alignment = metadata.get('general.alignment') || 32`，把 reader 对齐到数据区的 alignment 倍数；
  6. 对每个 tensor 查 `gguf.QuantizationType[tensor.type]`，未知类型直接抛 `Unsupported tensor quantization type`；
  7. `n_elements = ne.reduce((a,b)=>a*b,1)`；`n_bytes = Math.floor((n_elements * type.type_size) / type.block_size)`；`reader.seek(offset + tensor.offset); tensor.data = reader.stream(n_bytes)`；
  8. 回到流开头。
- `gguf.QuantizationType` 是数组表（编号 0–41）：包含 `float32`, `float16`, `q4_0`, `q4_1`, `q5_0`, `q5_1`, `q8_0`, `q8_1`, `q2_K`...`q8_K`, `iq2_xxs`, `iq3_xxs`, `iq4_nl`, `iq4_xs`, `int8/16/32/64`, `float64`, `bfloat16`, `mxfp4`, `nvfp4`, 等；每项有 `name`、`block_size`、`type_size`。表中存在某些标为 deprecated 的类型。其依据注释指向 llama.cpp/gguf-py 的 `GGML_QUANT_SIZES`。
- `gguf.Model`：
  - 遍历 `target.metadata`，遇到 `general.name` 写 `this.name`，`general.architecture` 写 `architecture`，`general.description` 写 `description`；其余 `general.*` 整理为 `this.metadata`（Argument），其他 metadata 保留在 Map；
  - `graph.type = architecture`；`graph.metadata` 放 `<architecture>.*` 去掉前缀的 Argument；`tokenizer.*` 整理为 tokenizer 节点；剩余未知 metadata 仍放进 `this.metadata`，不丢；
  - 从 `source/gguf-metadata.json` 查 architecture schema（若 `kolibri1` 用 `bienenelfe1` schema）；构造 `gguf.Context(schema, target, metadata, architecture)`；`graph.layers = context.build()`；
  - 若存在 tokenizer metadata，把 tokenizer 对象塞到 graph.layers 头部；structured 情况下尾部再放一个空 tokenizer 占位。
- `gguf.Context`：
  - `_blockCount = metadata.get(`${architecture}.block_count`) || 0`；
  - `_blockTypes`/`_classifierRules` 来自 `gguf-metadata.json` 的 `graph.input / blocks / output`；可有 encoder/decoder 子图；最长模式优先（如 `ffn_gate.{N}` 比 `ffn_gate` 优先）；
  - `_typeAttributes` 把架构类型映射到要显示的参数，如 RMS_NORM → `attention.layer_norm_rms_epsilon`，MULTI_HEAD_ATTENTION → `attention.head_count`、`head_count_kv`、`key_length`、`value_length`、`sliding_window` 等，MAMBA → `ssm.state_size`, `ssm.conv_kernel`...；
  - 块发现用正则 `/^(?:(enc|dec)\.)?blk\.(\d+)\./`（当前实现因此依赖 `blk.N` 形态来发现 GGUF 层；schema 的 `block_count` 会展开缺失的索引，但无张量的空块跳过；未被规则命中的张量最终作为 `type:'weights'` 的平铺节点刷出，不丢）。
- `gguf.Graph`：
  - 不只是把图层摊平，还按张量名模式构造可视化节点，例如：
    - `buildLinearFfn(input, gate, up, down, route)` 生成 `ffn_gate`, `ffn_up`, `ffn_down` 的 MUL_MAT 节点及输入输出 Value；
    - `ffn_gate_inp` → 路由，`ffn_gate_exps` / `ffn_up_exps` / `ffn_down_exps` 或 fused `ffn_gate_up_exps` 的 MoE 专家节点；共享专家 `ffn_gate_shexp`/`ffn_up_shexp`/`ffn_down_shexp`，再 ADD；
    - `nextn.eh_proj`、`nextn.enorm`、`nextn.hnorm` 的 MTP 结构、`hc_attn`/`hc_ffn` 超连接、部分模型 `engram` 等；
    - 注意力使用 `attention` 节点，可选 `rope_freqs` 作为输入之一。
  - 这些“算子图”是从张量名/架构类型推出来的展示结构，**GGUF 文件不包含这些连接**。不同架构有针对性的代码，schema 只解决块/属性/别名；复杂模式（MoE、MTP、超连接）仍有手写分支。
- 量化张量的读取边界（关键）：
  ```js
  const type = gguf.QuantizationType[tensor.type];
  if (type.block_size > 1) {
    this.quantization = { type: type.name.toLowerCase() };
  } else {
    this.encoding = '<';
    this._data = tensor.data;
  }
  ```
  `gguf.Tensor.values` 只有 `this._data` 存在才 `return this._data.peek()`，否则 `return null`。所以 Netron 对 Q4_K_M 中量化块可以展示 dtype/量化类型、shape、offset，并利用 `block_size/type_size` 定位块和算字节数，**不进行反量化出具体权重值**；普通 float32/float16 等才在 `base.Tensor` 中按 dtype 解码。不能把 Netron 的 GGUF 支持解读为“可分析量化后真实浮点权重”。

#### 2.6.3 Transformers config / tokenizer

`source/transformers.js` 经 `ModelFactoryService.register('./transformers', ['.json'])` 注册。它处理的是 Hugging Face **配置/词表类 JSON**，不是模型计算图。`match(context)` 用 JSON 字段区分：

- `architectures` 且（`model_type` 或 `transformers_version`）→ `transformers.config`；
- `version` 且 `added_tokens` 且 `model` → `transformers.tokenizer`；
- `tokenizer_class` 或特定 `bos_token/eos_token/unk_token` 组合或 `additional_special_tokens` 等 → `transformers.tokenizer.config`；
- `transformers_version` + `do_sample` + `temperature` 等 → `transformers.generation_config`；
- `crop_size`、`do_center_crop`、`image_mean`、`image_std`、`do_resize` → `transformers.preprocessor_config.json`；
- 特定 token 出现于 vocab JSON → `transformers.vocab`；
- 全部值在 `BF16/FP4/UE8` 中的薄 JSON → `transformers.dtypes`。

`open(context)` 会尝试 `fetch('config.json')`、`fetch('tokenizer.json')`、`fetch('tokenizer_config.json')`、`fetch('vocab.json')`、`fetch('generation_config.json')`、`fetch('preprocessor_config.json')`，然后返回一个 `transformers.Model`，其图节点是配置字段和 `Tokenizer` 属性对象。`filter()` 只是上文提到的优先级仲裁。

所以 Netron 对 `config.json` 的支持是“**展示 config 元信息**”，不会据此做 Transformer 层的推断或读取对应权重。不要把“Netron 能打开 config.json”和“Netron 能显示该架构的权重图”混为一谈。

#### 2.6.4 ONNX

`source/onnx.js`：

- `onnx.ModelFactory.match(context)` 通过：
  - identifier 后缀（`.onnx`, `.onnx.data`, `.onnx.meta`, `.onn`, `.pb`, `.onnxtxt`, `.pbtxt`, `.prototxt`, `.txt`, `.model`, `.pt`, `.pth`, `.pkl`, `.ort`, `.ort.onnx`, `.ngf`, `.json`, `.bin`, `onnxmodel` 等）；
  - 文件头字节特征（protobuf 起始、`ORTM`、文本 `ir_version:` 等）；
  - 对扩展名不唯一的文件依次试 protobuf / OrtReader / JsonReader / TextReader。
- `onnx.ProtoReader` 配合 `onnx-proto.js` 和 `onnx-schema.js` 读 protobuf，不依赖 ONNX Runtime；`onnx.OrtReader` 处理 ONNX Runtime 优化格式。
- `onnx.Model`/`Graph` 解析：
  - `graph.input`、`graph.initializer`、`graph.node`、`graph.output`、`graph.value_info`；
  - `opset_import`、`quantization_annotation`、`doc_string`；
  - `onnx.Graph` 里面把 node 的 op_type/name/domain/attribute/input/output 填到 Node/Argument；
  - 支持 functions/subgraphs 等结构。
- 张量数据：
  - `onnx.Tensor` 依据 `float_data`、`double_data`、`int32_data` 等 typed array；若使用 `raw_data`，最后 `this._data = tensor.raw_data`；
  - `tensor.data_location === EXTERNAL` 时读取 `tensor.external_data` 中 `location`、`offset`、`length` 等，并通过 `context.fetch()` 取外部数据；
  - 显示数值由 `base.Tensor` 按 `TensorType` 解码；这意味着 ONNX 的原始字节是按类型在展示层解释，而不是 ONNX parser 手工转成浮点数组。
- 还支持 `onnx.JsonReader`、`onnx.TextReader`、`onnx.MetaReader` 等路径；这是“同一格式多个容器/序列化变体”的例子。

#### 2.6.5 PyTorch 与 Python 模拟执行

`source/pytorch.js`：

- `pytorch.Reader.open(context)` 尝试多个 Reader 类：
  - `Tar`：有 `pickle` 条目的 PyTorch v0.1.x tar；
  - `Pickle`：检查 pickle 魔数 `0x80` 和 PyTorch 特征签名；
  - `Zip`：有 `data.pkl` 的 zip，或有 `.data/version` 且无 `archive_format`（存 legacy / package 变体）；
  - `data_pkl`：普通 pickle 里含 `__torch__.*` 类、Tensor 或 OrderedDict module；
  - `torch_utils`：含 `torch_utils` 字符串的 pickle；
  - `Mobile`：FlatBuffers 标识 `PTMF`；
  - `ModelJson`、`IR`、`Index`、`ExportedProgram`：不同序列化/导出形态。
- 关键点是它不调用本机 CPython 的 `pickle.load` 或 PyTorch runtime，而是自带 `source/python.js` 的解释层：
  ```js
  const execution = new pytorch.Execution(null, metadata);
  const torch = execution.__import__('torch');
  ...
  this.module = torch.load(data);
  ```
  `pytorch.Execution extends python.Execution` 中预先 `registerType(...)` 了：
  - `__torch__.torch.classes.quantized.LinearPackedParamsBase`
  - `Conv2dPackedParamsBase` / `Conv3dPackedParamsBase`
  - `EmbeddingPackedParamsBase`
  - `rnn.CellParamsBase`
  - `xnnpack.LinearOpContext` / `Conv2dOpContext` / `TransposeConv2dOpContext`
  - `tensorrt.Engine`、`_nnapi.Compilation` 等。
- PyTorch Tensor 包装：
  - 取 `tensor.data` 或 tensor 本身，保留 storage、stride、storage_offset、layout；
  - 稀疏张量保留 `indices` 与 `values`；
  - 普通张量保留 byteorder、dtype（含 `torch.quint4x2`/`quint2x4` 打包）和原始数据流；
  - `values` getter 支持按 `_offset/_length` 从流中 `peek(length)`，不是一开始拼接所有浮点数组。

**从 Netron 可学到的模式**：

- “格式匹配与打开”是解析器自己的责任，注册表只解决候选发现和懒加载；
- 容器/归档/外部数据需要单独的解析上下文与 `fetch()`，不是每个 parser 把路径查找写死；
- 统一模型结构要允许不同格式填入不同保真度：safetensors 只能填模块与权重，ONNX 可填真实图，GGUF 可填由张量名推断的近似图和量化元数据；
- 模型是否能读值，要有明确状态；Netron 没有假装为 GGUF 量化块生成数值。

**不能不加判断照搬的**：

- `source/python.js` + `pytorch.js` 为了在浏览器/JS 里读 Torch 序列化文件，自己实现了一个 Python 解释层与大量 Torch 类型模拟。这是一项非常大的兼容性工程，Snowglass 不需要以这个规模重做；
- GGUF 的 `gguf.Graph` 是推断图，适合人查看，不适合当作算法分析的精确计算图；
- 浏览器/Python 包的整文件载入模型对超大权重不节省内存；Snowglass 若接 GGUF/大 safetensors，应明确按需读取而不是追求 Netron 的浏览器载入方式；
- Netron `safetensors.Reader` 的头部校验只是一个快速识别判断，不是完整文件损坏诊断；Snowglass 若负责切片，应有更严格的长度/偏移/覆盖检查。

---

## 3. Hugging Face Transformers 源码实现模式

### 3.1 目录布局和模型身份

Transformers 当前 main 的 `src/transformers/` 是 Python 包。每种架构主要在 `src/transformers/models/<module>/`：

- `configuration_<model>.py`：如 `LlamaConfig`；
- `modeling_<model>.py`：如 `LlamaPreTrainedModel`, `LlamaModel`, `LlamaForCausalLM`；
- 可能还有 tokenizer、processor、feature extractor、image processor 文件。

`LlamaConfig` 关键点：

```python
class LlamaConfig(PreTrainedConfig):
    model_type = "llama"
    vocab_size: int = 32000
    hidden_size: int = 4096
    ...
    num_hidden_layers: int = 32
    num_attention_heads: int = 32
    num_key_value_heads: int | None = None
    ...
    def __post_init__(...):
        if self.head_dim is None:
            self.head_dim = self.hidden_size // self.num_attention_heads
        if self.num_key_value_heads is None:
            self.num_key_value_heads = self.num_attention_heads
    def validate_architecture(self):
        if self.hidden_size % self.num_attention_heads != 0:
            raise ValueError(...)
```

这说明架构元数据/config schema 和模型代码是一体的；模型类定义实际的 PyTorch 层：

- `LlamaPreTrainedModel(PreTrainedModel)`：`base_model_prefix = "model"`；
- `LlamaModel`、`LlamaForCausalLM`、 `LlamaForSequenceClassification` 等。

模型的前缀、任务头和参数字段决定了权重加载时需要怎样的 key 规范；因此即使数学上同属 Transformer，权重名的布局也需要映射。

### 3.2 `model_type → Config class` 注册

`src/transformers/models/auto/auto_mappings.py` 文件头：

```python
# This file was automatically generated from existing config files and their `model_type`s. Do NOT edit this file
# manually as any edits will be overwritten by auto-generation of the file. If any change should be done,
# please add the correct `cls.model_type` in your config class and run `python utils/check_auto.py --fix_and_overwrite`.
```

`CONFIG_MAPPING_NAMES = OrderedDict([...])` 是扫描 Config 类生成的 `model_type -> ConfigClass 名` 字典，例如：

```python
("deepseek_v3", "DeepseekV3Config"),
("llama", "LlamaConfig"),
("qwen3_5", "Qwen3_5Config"),
("qwen3_5_text", "Qwen3_5TextConfig"),
("qwen3_5_moe", "Qwen3_5MoeConfig"),
```

`configuration_auto.py`：

- 导入 `CONFIG_MAPPING_NAMES` 和 `SPECIAL_MODEL_TYPE_TO_MODULE_NAME`；
- 对少数不能自动推导的模型手工 `CONFIG_MAPPING_NAMES.update(...)`（例如 `EvollaModel`, `mimi_encoder`）；
- `model_type_to_module_name(key)` 把 model_type 映射到 `transformers.models.<module>` 目录名；特例按 `SPECIAL_MODEL_TYPE_TO_MODULE_NAME`；
- `_LazyConfigMapping`：
  - 内部保留 `_mapping` 和用于用户注册的 `_extra_content`；
  - `__getitem__(key)` 才 `importlib.import_module(f".{module_name}", "transformers.models")`，然后 `getattr(module, value)`；如果模块里没有，再去 `transformers` 顶层查找；
  - `register(key, config_class, exist_ok=False)` 写入 `_extra_content`，若 key 已在基础映射中且 `exist_ok=False` 直接报错；
- `CONFIG_MAPPING = _LazyConfigMapping(CONFIG_MAPPING_NAMES)`；
- `AutoConfig.for_model(model_type, ...)` 查表并实例化，未知就报错并列出所有可识别 model_type；
- `AutoConfig.from_pretrained(path, **kwargs)`：
  - `kwargs["_from_auto"] = True`，保留 `pretrained_model_name_or_path`；
  - `resolve_revision` 固定本次加载的 revision；
  - `PreTrainedConfig.get_config_dict(...)` 得到 `config_dict`；
  - `has_remote_code = "auto_map" in config_dict and "AutoConfig" in config_dict["auto_map"]`
  - `has_local_code = "model_type" in config_dict and config_dict["model_type"] in CONFIG_MAPPING`
  - `explicit_local_code = has_local_code and not CONFIG_MAPPING[...]...__module__.startswith("transformers.")`
  - 若 remote code 且 `trust_remote_code` 允许且无显式本地类：`get_class_from_dynamic_module(class_ref, path, code_revision=...)`；
  - 否则若 `model_type` 存在：
    - 特例：`config_dict["model_type"] == "mistral" and "layer_types" in config_dict` 时改为 `ministral`；
    - `CONFIG_MAPPING[config_dict["model_type"]]` 加载 Config 类；
    - `config_class.from_dict(config_dict, **unused_kwargs)`；
  - 若 `model_type` 不存在：实际当前源码末尾直接抛 `Unrecognized model ... Should have a model_type key`（虽然 docstring 还写到按路径 pattern 匹配，但当前实现代码并不含该兜底）。

### 3.3 `Config class → Model/Task class` 注册

`modeling_auto.py` 有多张按任务拆分的映射表，例如：

- `MODEL_MAPPING_NAMES`（基础模型）：`("llama", "LlamaModel")`、`("qwen3_5_text", "Qwen3_5TextModel")`；
- `MODEL_FOR_CAUSAL_LM_MAPPING_NAMES`：`("llama", "LlamaForCausalLM")`、`("qwen3_5_text", "Qwen3_5ForCausalLM")`；
- `MODEL_FOR_IMAGE_TEXT_TO_TEXT_MAPPING_NAMES`：`("qwen3_5", "Qwen3_5ForConditionalGeneration")` 等。

组合成：

```python
MODEL_MAPPING = _LazyAutoMapping(CONFIG_MAPPING_NAMES, MODEL_MAPPING_NAMES)
MODEL_FOR_CAUSAL_LM_MAPPING = _LazyAutoMapping(
    CONFIG_MAPPING_NAMES, MODEL_FOR_CAUSAL_LM_MAPPING_NAMES
)
```

`_LazyAutoMapping`（`models/auto/auto_factory.py`）：

- `self._config_mapping = config_mapping`（model_type → Config 名称）；
- `self._reverse_config_mapping = {v: k for k, v in config_mapping.items()}`；
- `self._model_mapping = model_mapping`（model_type → 模型类名或元组）；
- `_modules` 缓存已经导入的 model 模块；
- `__getitem__(key)` 的 `key` 是 Config 类：
  - 先 `model_type = self._reverse_config_mapping[key.__name__]`；
  - 然后 `_load_attr_from_module(model_type, model_name)`：按 `model_type_to_module_name(model_type)` 导入模块并 `getattr` 模型类；
  - 如果该 Config 类映射到多个 model_type，就遍历 `self._config_mapping` 中 `v == key.__name__` 的所有项，在 `_model_mapping` 查找；
- `register(config_class_or_key)` 写 `_extra_content`，原生 `transformers.*` 模块的 Config 不会覆盖已有映射；远程代码可能注册自定义类但有限制。

`_BaseAutoModelClass.from_config(config, ...)` 与 `from_pretrained(...)` 的模型类选择：

- `has_remote_code = hasattr(config, "auto_map") and cls.__name__ in config.auto_map`；
- `has_local_code = type(config) in cls._model_mapping`；
- 远程代码/信任时 `get_class_from_dynamic_module(...)`；
- 否则 `_get_model_class(config, cls._model_mapping)`：

```python
def _get_model_class(config, model_mapping):
    supported_models = model_mapping[type(config)]
    if not isinstance(supported_models, (list, tuple)):
        return supported_models
    name_to_model = {model.__name__: model for model in supported_models}
    architectures = getattr(config, "architectures", [])
    for arch in architectures:
        if arch in name_to_model:
            return name_to_model[arch]
    return supported_models[0]
```

也就是说：

- 一个 `Config` 可以对应多个候选 `Model` 类（如 base model / ForCausalLM / ForConditionalGeneration）；
- `architectures` 字段按名字选具体类，否则使用 tuple 的第一个默认值。

`auto_class_update()` 用 `copy_func` 把 `_BaseAutoModelClass.from_config` 和 `from_pretrained` 复制到具体的 `AutoModel*` 类上，并修改其 docstring 里列出的合法映射；类行为本身由 `cls._model_mapping` 决定。

### 3.4 远程代码

`AutoConfig.from_pretrained` / `_BaseAutoModelClass.from_pretrained` 都处理配置中的 `auto_map`：

```python
class_ref = config.auto_map[cls.__name__]  # 例如 "AutoModelForCausalLM"
trust_remote_code = resolve_trust_remote_code(
    trust_remote_code, pretrained_model_name_or_path,
    has_local_code, has_remote_code, upstream_repo=upstream_repo
)
if has_remote_code and trust_remote_code and not explicit_local_code:
    model_class = get_class_from_dynamic_module(class_ref, pretrained_model_name_or_path, ...)
    if not has_local_code:
        cls.register(config.__class__, model_class, exist_ok=True)
    ...
    return model_class.from_pretrained(...)
```

`trust_remote_code` 默认关闭；文档明确其含义是“允许加载 Hub 仓库的建模代码，这些代码会执行在本机”。它不是一个纯配置解析开关，而是一套动态模块加载/代码信任机制。对 Snowglass，除非明确设计执行环境，不应打开它。

### 3.5 `PreTrainedModel.from_pretrained` 的完整步骤

当前主线中 `from_pretrained()` 的关键部分：

1. 弹出参数（`load_state_dict` 相关 schema 已在 `src/transformers/modeling_utils.py` 开头有 `LoadStateDictConfig` 等 dataclass）：

   ```python
   state_dict = kwargs.pop("state_dict", None)
   device_map = kwargs.pop("device_map", None)
   max_memory = kwargs.pop("max_memory", None)
   quantization_config = kwargs.pop("quantization_config", None)
   gguf_file = kwargs.pop("gguf_file", None)
   ...
   for name in ["mirror", "_fast_init", "low_cpu_mem_usage", "from_tf", "from_flax", "offload_state_dict"]:
       _ = kwargs.pop(name, None)
   ```

   `low_cpu_mem_usage`、`from_tf`、`from_flax` 等当前被当兼容参数忽略/删除。`dtype`（旧参数 `torch_dtype` 兼容）默认 `"auto"`。

2. `resolve_revision()` 固定 revision，`download_kwargs` 构造 `cache_dir/force_download/local_files_only/token/revision/subfolder`，后续 config、weights、generation config、adapter 都使用同一 revision。

3. 若有 adapter config（PEFT 可用时），`maybe_load_adapters()` 或 `find_adapter_config_file()` 可能把 `pretrained_model_name_or_path` 指向 adapter 的 `base_model_name_or_path`，并重新解析 revision。

4. 加载 Config（如果调用者没有传入 `PreTrainedConfig`）：

   ```python
   config, model_kwargs = config_class.from_pretrained(
       config_path, return_unused_kwargs=True, gguf_file=gguf_file, ...
   )
   ```

5. 量化器选择：

   ```python
   hf_quantizer, config, device_map = get_hf_quantizer(
       config, quantization_config, device_map, weights_only, user_agent, gguf_file=gguf_file
   )
   ```

   - `gguf_file` 存在时必须有 `accelerate`：`if gguf_file is not None and not is_accelerate_available(): raise ValueError("accelerate is required when loading a GGUF file ...")`；
   - `get_hf_quantizer` 把 `gguf_file` 转成 `GgufConfig(gguf_file=...)`，否则按配置里的 `quantization_config` 选择；
   - 量化器在模型构造前后有 `preprocess_model` / `postprocess_model` 等钩子。

6. 查找权重文件：`_get_resolved_checkpoint_files(...)`（详见 3.6）。

7. GGUF 读头：`if gguf_file: hf_quantizer.read_header(checkpoint_files[0])`，在决定 dtype 前先知道 GGUF 文件的浮点类型/架构支持状态。

8. 决定 dtype：`_get_dtype(dtype, checkpoint_files, config, sharded_metadata, state_dict, weights_only, hf_quantizer)`。

9. 创建模型实例：

   ```python
   model_init_context = cls.get_init_context(dtype, is_quantized, _is_ds_init_called, allow_all_kernels, config)
   with ContextManagers(model_init_context):
       model = cls(config, *model_args, **model_kwargs)
       if hf_quantizer is not None:
           hf_quantizer.preprocess_model(model=model, dtype=dtype, device_map=device_map, checkpoint_files=checkpoint_files)
   ```

   当前普通路径中 `get_init_context()` 包含 `local_torch_dtype(dtype, ...)`, `init.no_tie_weights()`, `apply_patches()`, `torch.device("meta")`, `init.meta_device_safe_creation_ops()`；DeepSpeed ZeRO-3 等专用路径不同。

10. 计算权重变换映射：

    ```python
    weight_conversions = get_model_conversion_mapping(model, key_mapping, hf_quantizer)
    ```

11. 构造 `LoadStateDictConfig`，调用：

    ```python
    loading_info, disk_offload_index = cls._load_pretrained_model(model, state_dict, checkpoint_files, load_config)
    loading_info = cls._finalize_model_loading(model, load_config, loading_info)
    ```

12. 若 `device_map` 多设备/磁盘，调用 `accelerate_dispatch(...)`；最后 `model.eval()`；若 `output_loading_info=True` 返回 `(model, loading_info.to_dict())`。

### 3.6 权重文件选择与分片

`_get_resolved_checkpoint_files()` 的参数包括 `pretrained_model_name_or_path`, `variant`, `gguf_file`, `use_safetensors`, `subfolder`, `transformers_explicit_filename`, `download_kwargs` 等。

本地目录分支优先级（按代码顺序）：

1. `transformers_explicit_filename`（来自 `config.transformers_weights`）：
   - 仅接受 `.safetensors` 或 `.safetensors.index.json`（也有 adapter 特殊项）；
   - 用 `os.path.commonpath([absolute_base_dir, absolute_archive_file]) == absolute_base_dir` 拒绝包含 `..` 越出模型目录的路径；
2. `use_safetensors is not False` 且 `model.safetensors` 存在；
3. 否则 `model.safetensors.index.json` 存在 → `is_sharded=True`；
4. 否则若 `use_safetensors` 为假才允许 `pytorch_model.bin`；
5. 否则 `pytorch_model.bin.index.json` → `is_sharded=True`；
6. 否则按 `use_safetensors` 值抛具体 `OSError`。

`variant` 名字由 `_add_variant(weights_name, variant)` 生成（例如 `model.fp16.safetensors`）。

Hub 路径分支：

- 先 `cached_file(..., SAFE_WEIGHTS_NAME)`；
- 若空再 `cached_file(..., SAFE_WEIGHTS_INDEX_NAME)` 并标 `is_sharded`；
- 若 `use_safetensors=True` 而仍找不到，且 revision 为 `main`、非离线、未禁转换、非 remote code、无 subfolder，可尝试 `auto_conversion(pretrained_model_name_or_path, ...)`，让 Hub 把旧 PyTorch bin 转成 safetensors；
- 默认 `use_safetensors=None` 下找不到 safetensors 时可退回 `pytorch_model.bin`；
- 找到 `.bin` 且 Hub 没有对应 safe 文件，也可能在后台线程启动 `auto_conversion`；
- 分片调用 `get_checkpoint_shard_files(...)` 解析 `*.index.json`，返回 `checkpoint_files, sharded_metadata`。

`transformers.utils` 中的常量（本次读到）：

```python
WEIGHTS_NAME = "pytorch_model.bin"
WEIGHTS_INDEX_NAME = "pytorch_model.bin.index.json"
SAFE_WEIGHTS_NAME = "model.safetensors"
SAFE_WEIGHTS_INDEX_NAME = "model.safetensors.index.json"
ADAPTER_SAFE_WEIGHTS_NAME = ...
```

`/api/project/new` 可以借鉴的最小部分是：**把“找哪几个权重文件、是否分片、哪些配套文件必须存在”先独立解析成一个 resolved file manifest；这一层完全不依赖 PyTorch 模型。** 但不能照搬其依赖 `cached_file` / Hub API 的规模。

### 3.7 读取 safetensors、PyTorch bin 的实际方式

`modeling_utils.py` 的 `load_state_dict(checkpoint_file, map_location="cpu", weights_only=True, disable_mmap=None)`：

- `disable_mmap` 为 `None` 时用 `_is_on_hf_mount(checkpoint_path)` 判断；在 HF FUSE 挂载上禁用 mmap。
- `.safetensors`：
  - 若 `disable_mmap` 为真：`with open(path,'rb') as _fh: state_dict = _safe_load_bytes(_fh.read())`（`_safe_load_bytes` 来自 `safetensors.torch.load`）；
  - 否则 `with safe_open(path, framework="pt") as f:`：
    - `for k in f.keys():`
    - `map_location == "meta"`：`_slice = f.get_slice(k); k_dtype = _slice.get_dtype(); state_dict[k] = torch.empty(size=_slice.get_shape(), dtype=dtype, device="meta")`；
    - 其他：`state_dict[k] = f.get_tensor(k).to(map_location)`。
- `.bin` 等非 safetensors：
  - `weights_only=True` 时 `check_torch_load_is_safe()`；
  - `is_zipfile(checkpoint_path)` 时加 `mmap=True`；
  - `torch.load(checkpoint_path, map_location=map_location, weights_only=weights_only, ...)`。

`_load_pretrained_model` 中的分片加载不是每片都整文件转成张量：

```python
if checkpoint_files is not None and checkpoint_files[0].endswith(".safetensors") and state_dict is None:
    merged_state_dict = {}
    for file in checkpoint_files:
        if load_config.disable_mmap or _is_on_hf_mount(file):
            with open(file, "rb") as _fh:
                merged_state_dict.update(_safe_load_bytes(_fh.read()))
            continue
        is_mps = device_map is not None and any((d.type if isinstance(d, torch.device) else d) == "mps" for d in device_map.values())
        if is_mps:
            backend, device = "pread", "mps"
        elif sys.platform == "win32":
            backend, device = "pread", "cpu"
        else:
            backend, device = "mmap", "cpu"
        file_pointer = safe_open(file, framework="pt", device=device, backend=backend)
        all_pointer.add(file_pointer)
        for k in file_pointer.keys():
            merged_state_dict[k] = file_pointer.get_slice(k)  # don't materialize yet
    for k in all_pointer:
        k.__exit__(None, None, None)
```

几个具体点：

- Windows 特意不用 mmap 而用 `safe_open(..., backend="pread", device="cpu")`，源码注释写的是“mmap reserves copy-on-write commit charge for the entire file, exhausting memory for large multi-shard checkpoints”；
- `get_slice(k)` 得到的是可以延后读取的 slice 句柄；真正的值在 3.8 节的 `spawn_materialize` / 类型转换阶段被读取；
- 对 `.bin` 则回退为 `torch.load(...)` 到 `merged_state_dict`，再到 `convert_and_load_state_dict_in_model`；
- 所有 `safe_open` 文件指针在 `finally` 式清理中关闭。

对 Snowglass 的启发是具体的：如果我们在 Windows 上用 `np.memmap` 读大型 safetensors，也必须考虑虚拟内存 commit charge；不是 `np.memmap(mode='r')` 就一定比 `read()` 合适。Snowglass 当前 `SafetensorsTensor.read()` 整读成 float32 的方式对于小模型可用，但不应成为支持大模型的唯一路径。

### 3.8 权重名重命名与算子转换

`src/transformers/core_model_loading.py` 的基类/工具：

- `WeightTransform`：保存 `source_patterns` / `target_patterns`、编译后的正则、`_was_used` 等；
- `WeightRenaming(WeightTransform)`：一对一改 key：
  - `convert(layer_name, ...)` 找已收集的张量，把目标名替换成 `target_patterns[0]`，必要时套用 quantization 操作；
  - `PrefixChange`：加/移除前缀；用 negative lookbehind 避免重复加；
  - `GroupWeightRename`：多个 rename 共享中间名时使用 guard pattern 激活，防止已经转换过的 checkpoint 被再改一次；
  - `LayerPairCollapse`：把 `layers.{2i}`/`layers.{2i+1}` 风格的两块折叠成 Transformer 层。
- `WeightConverter(WeightTransform)`：多对多/形状变换：
  - 构造时要求源/目标模式数量不能同时大于 1，除非某个 op 声明 `supports_many_to_many=True`；
  - `operations` 列表顺序执行，`materialize_tensors()` 取该参数需要的源张量集合；
  - `convert(...)` 清空收集状态，依次 `op.convert(collected_tensors, source_patterns, target_patterns, ...)`；
- `ConversionOps` 具体类：
  - `Chunk(dim)` / `Split(dim, sizes)`：拆分；
  - `Concatenate(dim)`：合并；
  - `MergeModulelist(dim)` / `SplitModulelist(dim, sizes)`：模块列表和堆叠张量互转；
  - `Transpose(dim)`；
  - `PermuteForRope`：RoPE 布局重排（把不同实现的 Q/K 权重布局对齐）；
  - `FuseWeightNorm` / `UnfuseWeightNorm`；
  - `Interleave`；
  - `Conv3dToLinear` / `LinearToConv3d`；
  - 以及其他模型特定的 `Inkling2...`、`ErnieFuseAndSplitTextVisionExperts` 等。
- 典型注释示例：
  ```python
  WeightConverter(
      source_patterns=["qkv"],
      target_patterns=["q", "k", "v"],
      operations=[Chunk(dim=0, chunks=3)],
  )
  ```
  ```python
  WeightConverter(
      source_patterns=["mlp.experts.*.gate_proj.weight", "mlp.experts.*.up_proj.weight"],
      target_patterns="mlp.experts.gate_up_proj",
      operations=[MergeModulelist(dim=0), Concatenate(dim=1)],
  )
  ```

转换映射的注册在 `src/transformers/conversion_mapping.py`：

- `_MODEL_TO_CONVERSION_PATTERN` 把某些模型映射到可复用的转换集合；
  - 例如 `"minimax": "mixtral"`、`"minimax_m2": "mixtral"`；
  - `"deepseek_v2"/"deepseek_v3"/"glm4_moe"/"qwen3_moe"` 等映射到 `"qwen2_moe"`；
  - 这些是“转换模式继承”，不是架构本身等同；
- `_build_checkpoint_conversion_mapping()` 里写了大量规则，如：
  ```python
  WeightRenaming(r"^layers\.", "model.layers."),
  WeightRenaming(r"\.attention_norm\.", ".input_layernorm."),
  WeightRenaming(r"\.attention\.wqkv\.", ".self_attn.qkv_proj."),
  ...
  ```
- `register_checkpoint_conversion_mapping(model_type_or_class_name, mapping, overwrite=False)` 可注册自定义转换；已存在且非 overwrite 会报错；并记录 `USER_REGISTERED_MAPPINGS`；
- `extract_weight_conversions_for_model(model)` 先按实际模型类名（`type(model).__name__`）查转换，再按 `model.config.model_type` 查；类名优先允许 `ForXxx` 级覆盖；
- `get_model_conversion_mapping(model, key_mapping=None, hf_quantizer=None, ...)`：
  - 若用户传入 `key_mapping`，转换为一组 `WeightRenaming`；
  - 对 `model.named_modules()` 中每个 `PreTrainedModel` 子模块，按其类名/`config.model_type` 取转换表，并给它设置 `scope_prefix`；
  - 用 `seen_identifiers` 避免父/子/共享同 model_type 的重复应用；
  - 根部变换全局应用，子模块变换只匹配其前缀路径。

真正的应用流程在 `convert_and_load_state_dict_in_model()`：

1. 初始化 `loading_info`：
   - `missing_keys = set(model.state_dict().keys())`
   - `unexpected_keys = set()`
   - `mismatched_keys = set()`
   - `conversion_errors = {}`
2. 把 `weight_mapping` 分成：
   - `renamings = [entry for entry in weight_mapping if isinstance(entry, WeightRenaming)]`
   - `converters = [entry for entry in weight_mapping if isinstance(entry, WeightConverter)]`
   - `pattern_to_converter = {k: converter for converter in converters for k in converter.source_patterns}`
3. 排序 checkpoint key（`dot_natural_key`），逐个处理：
   - 调 `rename_source_key(original_key, renamings, converters, base_model_prefix, meta_model_state_dict)`；
   - 如果重命名后不在 model state dict 但原始 key 在，再试一次不改名、只补前缀；这处理“已经符合模型键名但缺 `model.` 前缀”的 checkpoint；
   - 如果 `renamed_key in meta_model_state_dict`：
     - 若 `source_pattern` 命中某个 converter：为这个目标键创建 converter 的 deepcopy，从 `pattern_to_converter` 取；
     - 否则创建 `WeightRenaming(original_key, renamed_key)`；
   - 若不在模型 state dict：
     - 若还带 converter source pattern：把该 converter 所有 target 键记入 `unexpected_keys`；
     - 否则直接记入 `unexpected_keys`；
4. 每个待加载参数会：
   - 根据 `device_map` 选设备；
   - 处理 dtype 计划（`dtype_plan`，即 `_get_dtype_plan()` 的 key→dtype）；
   - 处理 `hf_quantizer`：如果模型是预先量化（`pre_quantized`），用 `get_new_dtype(...)`；如 `needs_quantization` 且非 pre-quantized，附上 `get_quantize_ops()`；
   - `Dtensor` 参数附上 `DtensorShardOperation`；某些 `force_cpu` 的转换强制先放 CPU；
   - `spawn_materialize(thread_pool, tensor, param_device, _dtype, sharding_op=sharding_op, tensor_idx=tensor_idx)`：默认在线程池中把源张量转换到目标 dtype/设备并产出 Future；如果 `HF_DEACTIVATE_ASYNC_LOAD`、磁盘 offload 或 on-the-fly 量化，则不用线程池；
   - 把 Future 挂入 `mapping.collected_tensors`。
5. 然后按 `param_name_to_load` 逐个参数：
   - `mapping.convert(first_param_name, model=model, config=model.config, hf_quantizer=hf_quantizer, loading_info=loading_info)`：
     - 对 `WeightRenaming` 取对应张量并改 key；
     - 对 `WeightConverter` 用 `operations` 完成切分/拼接/转置等，产生 `{target_name: param}`；
   - 对每个 `target_name, param`：
     - 从 `device_map` 得目标设备；`force_cpu` 的转换再 `.to(param_device)`；
     - `param_device == 'disk'` 时走 `offload_and_maybe_resave_param(...)`；
     - 否则 `set_param_for_module(model, target_name, param, loading_info, hf_quantizer)`；
   - `del realized_value`，释放中间张量；
   - 捕获 `SkipParameters`；
   - 转换错误经 `log_conversion_errors` 记入 `loading_info.conversion_errors`。
6. 线程池在 `finally` 关闭（`cancel_futures=True`）；标记 `was_used()` 的转换存到 `model._weight_conversions`。

`loading_info` 定义（`modeling_utils.py` 前部）：

- `missing_keys`：初始是模型全部参数 key；成功加载的 key 会从其中删除；最终留下缺失/未加载的参数；
- `unexpected_keys`：checkpoint 有、模型结构不接收/无对应转换的 key；
- `mismatched_keys`：形状/大小不匹配等；
- `conversion_errors`：转换中的错误。

### 3.9 加载后收尾

`_finalize_model_loading(model, load_config, loading_info)`：

1. `model.mark_tied_weights_as_initialized(loading_info)`：标记 shared/tied weights，避免重复初始化；
2. `_move_missing_keys_from_meta_to_device(loading_info.missing_and_mismatched(), ...)`：把缺失/不匹配的参数从 `meta` 移到预期设备；
3. `_initialize_missing_keys(load_config.is_quantized)`：按初始化器补上缺失权重；
4. `model.tie_weights(missing_keys=loading_info.missing_keys, recompute_mapping=False)`：共享参数/embedding-lm head tie；
5. `_adjust_missing_and_unexpected_keys(loading_info)`；
6. `log_state_dict_report(...)`：把 missing/unexpected/mismatched 等报告给日志；
7. 最后返回加载信息。

配套于 `from_pretrained` 的 `_get_dtype` 与 `get_init_context`：

- `_get_dtype` 会读取 checkpoint 文件中的 dtype（safetensors 的 dtype 元信息、`model.safetensors.index.json`、`.bin` 的类型、量化器 `dtype`）并据此决定模型 dtype；
- `get_init_context` 在普通情形强制 `torch.device("meta")`；在 DeepSpeed ZeRO-3、已量化等情况下使用相应环境；这替代了过去 `low_cpu_mem_usage` 的效用。

### 3.10 量化器与 GGUF

`src/transformers/quantizers/auto.py`：

```python
AUTO_QUANTIZER_MAPPING = {
    "awq": AwqQuantizer,
    "bitsandbytes_4bit": Bnb4BitHfQuantizer,
    "bitsandbytes_8bit": Bnb8BitHfQuantizer,
    "gptq": GptqHfQuantizer,
    ...
    "torchao": TorchAoHfQuantizer,
    "fp8": FineGrainedFP8HfQuantizer,
    "gguf": GgufHfQuantizer,
    "nvfp4": NVFP4HfQuantizer,
    ...
}
AUTO_QUANTIZATION_CONFIG_MAPPING = {
    "gguf": GgufConfig,
    ...
}
```

`get_hf_quantizer()`：

- 若 `gguf_file is not None`：
  - 若没有显式 `quantization_config`，设为 `GgufConfig(gguf_file=gguf_file)`；
  - 若已是 `GgufConfig`，补 `.gguf_file = gguf_file`；
  - `gguf_file` 与其它 quantizer 组合会报错（`You cannot combine Quantization and loading a model from a GGUF file`）；
- 否则 `AutoHfQuantizer.from_config(config.quantization_config, ...)` 按 `quant_method` 找 `AUTO_QUANTIZER_MAPPING`；
- 调 `validate_environment`，再 `update_device_map` / `update_attn_implementation`。

`quantizer_gguf.py`：

- 文件开头 docstring：`Keeping GGUF weights in their blocks instead of unpacking them at load time.`
- 关键属性：`self.pre_quantized = True`、`header`、`supported`、`mapping`、`quantized`、`packed_modules`、`input_permutations`、`dtype`；
- `read_header(gguf_file)`：
  - `metadata, _ = read_gguf_metadata(gguf_file)`；
  - `self.supported = is_gguf_arch_supported(metadata["general.architecture"])`；
  - `self.header = GgufHeader.from_file(gguf_file)`；
  - `self.validate_environment()`。
- `validate_environment()`：
  - 不支持架构直接返回；
  - `dequantize=True` 直接返回；
  - 若 header 没有量化权重，自动置 `dequantize=True`；
  - `get_gguf_kernel()` 找不到 kernel 则 `dequantize=True`，记录“Dequantizing the whole model...”（会占用数倍内存、更慢）。
- `update_dtype()`：supported + 没有显式 dtype 时倾向使用 `GgufHeader.dtype`（该文件浮点类型）；若保留量化块同时 dtype 不是 float32 会警告 kernel 计算在 float32 上。
- `get_state_dict(checkpoint_file, model)`：
  - supported：返回 `load_gguf_state_dict(self.header)`（`LazyGgufTensor` 视图）；
  - 不支持：导入 `..modeling_gguf_pytorch_utils.load_gguf_checkpoint(checkpoint_file, return_tensors=True, model_to_load=model, torch_dtype=self.dtype)` 走 legacy loader。
- `_process_model_before_weight_loading(model)`：
  - `mapping = get_gguf_conversion_mapping(self.header.architecture, model.config)`；
  - `quantized, packable, input_permutations = get_gguf_plan(self.header, self.mapping)`；
  - 若 `dequantize` 则返回；
  - 否则 `packed_modules = replace_with_gguf_modules(model, packable, self.kernel, self.dtype)`（用 `GgufLinear` 等占位打包层代替原 Linear，但不先解包权重）。
- `_process_model_after_weight_loading(model)`：
  - 把 `input_permutations` 移到模块权重 device；
  - `kernelize_ggml_layers(model)`；
  - 若没有指定 attention implementation，尝试 `GGML_ATTN = "ggml-org/ggml-attn"`；失败警告并保持现有实现；
  - 清空 `model._weight_conversions`（GGUF 有自己 mapping）。
- `update_weight_conversions(weight_conversions, model)`：
  - supported 时丢弃模型自带的 safetensors 转换（`needs_unpacking = {name: t for name, t in self.quantized.items() if name not in self.packed_modules}`），返回 `add_gguf_load_ops(self.mapping, needs_unpacking, self.header, self.dtype)`；
  - 即 GGUF 的权重变换映射替换模型默认变换，包含对需要解包参数的操作。
- `param_needs_quantization` 返回 `False`（GGUF 已在文件里量化）；
- `is_trainable=False`、`is_serializable=False` 等，明确它是推理加载路径。

`src/transformers/integrations/gguf/reader.py`：

- 只对 GGUF v2/v3 支持：`_GGUF_VERSIONS = (2, 3)`；v1 不再处理；
- `GgufHeader.from_file(gguf_path)`：
  - `np.memmap(..., dtype=np.uint8)` 打开文件；
  - `_read_metadata` 验证前 4 字节 `GGUF`，解 `version, tensor_count, metadata_count`，遍历 metadata 的 u8/i8/bool/u16/i16/u32/i32/f32/u64/i64/f64/string/array；必须存在 `general.architecture` 和 `general.alignment`（默认 32）；
  - `_read_tensor_table` 解 name、dim_count、dims、ggml_type、offset；`shape = tuple(reversed(dims))`（ggml fastest-moving first → torch order）；
  - `GgufHeader` 存 `path`, `architecture`, `tensors: tuple[TensorInfo(name, shape, ggml_type, offset, nbytes)]`, `data_start`；
  - `_byte_count` 用 GGML_BLOCK 映射算 block 类型字节数；不支持的类型抛错并列出当前支持类型；
  - `GgufHeader.dtype` 若全是普通 float 则按 BF16 > F16 > FP32 选择，否则 `None`；
  - `has_quantized_weights` 判断是否有 tensor type 在 `GGML_BLOCK`；
- `load_gguf_state_dict(header)`：
  - 对每个 `TensorInfo`，用 `blob[start:start+nbytes]` 得到只读 memmap view；
  - 如果 ggml_type 不在 `_TORCH_DTYPE` 中（即量化块），把 shape 最后一维改为 `shape[-1] // block_elements * block_bytes`，保留 `ggml_type`；
  - 返回 `LazyGgufTensor(data, ggml_type, shape)` 的 dict；
- `LazyGgufTensor.__getitem__`：
  - `raw = torch.from_numpy(np.copy(self.data))`；
  - 若 ggml_type 是 F32/F16/BF16，`raw.view(_TORCH_DTYPE[self.ggml_type]).reshape(shape)`；
  - 其它保持 `raw.reshape(shape)`（量化块等待 kernel/转换处理）；
  - 注释强调 norm 在文件里存为 `w + 1`，所以不要提前 cast 成目标 dtype，以免在 1.0 附近损失精度；`Cast` 是转换链最后一步。

`integrations/gguf/utils.py` 无法取得（403），所以 `is_gguf_arch_supported` 具体支持名单、`get_gguf_conversion_mapping` 细节、`replace_with_gguf_modules` 细节未在本笔记中展开。可以确定的是：**Transformers 当前的 GGUF 支持并不是简单地“把 GGUF 全部解压成普通张量再加载”**，而是区分：
1. 是否支持该架构；
2. 是否能保留 packed 块并使用 GGUF kernel；
3. 若无 kernel / 要求 dequantize，则退回全模型反量化；
4. 不支持架构则走 legacy `load_gguf_checkpoint`。

这条路径与 Netron 对 GGUF 的“只读结构/不解码量化块”的定位不同：Transformers 真正要跑模型，所以必须执行 kernel 或在需要时反量化。

### 3.11 其他量化方式与 `HfQuantizer` 约定

`HfQuantizer`（`quantizers/base.py` 基类，具体文件名可按包内结构核对）为不同量化器提供统一接入点。从 `GgufHfQuantizer` 和 `auto.py` 可见的约定包括：

- `validate_environment(...)`：检查依赖/硬件/内核是否可用；
- `update_device_map(...)`：决定模型权重落哪个设备；
- `preprocess_model(model, dtype, device_map, checkpoint_files)`：模型实例化后但加载权重前，替换量化模块、记录 packed modules；
- `get_state_dict(checkpoint_file, model)`：从量化文件得到张量字典/lazy handle；
- `get_quantize_ops()` / `get_new_dtype(...)`：加载时按需做量化和 dtype 变换；
- `postprocess_model(model)`：加载后清理/补充；
- `is_trainable`、`is_serializable` 声明边界。

这让 `from_pretrained` 主流程对大多数量化方法保持相同的外层步骤，把差异集中到具体 Quantizer 类里。

---

## 4. 两个库的对比和 Snowglass 的可用结论

### 4.1 关键维度对照

| 维度 | Netron | Hugging Face Transformers |
|---|---|---|
| 产品目标 | 查看多种模型的结构/图/元数据/部分张量值 | 加载并运行真实模型（以 PyTorch 主路径为主） |
| 格式分发 | 注册表 + 后缀/内容候选 + 每个解析器的 `match()`/`open()` | 不负责通用文件格式猜测，按训练库约定找 `config.json`、权重文件类型 |
| 架构识别 | 有图格式由文件本身定义；GGUF 读 `general.architecture` 并查 `source/gguf-metadata.json`；safetensors 仅按名字前缀分组；ONNX 按图 | `model_type`/Config 类注册表 + 任务特定 Model 映射 + `architectures` 选具体类；PyTorch 模型类直接定义层和参数结构 |
| 模型包/容错 | ZIP/TAR/GZIP 容器解包；归档内多模型显式报错；辅助文件通过 `Context.fetch()` | `resolve_revision` 固定 revision；`_get_resolved_checkpoint_files` 解析本地/Hub 文件、safetensors 优先、分片 index；`maybe_load_adapters` 处理 PEFT adapter 指向 base model |
| 权重读取 | safetensors/ONNX 等按 header/字段找字节区间；GGUF 量化块不解码；`base.Tensor` 按 dtype 懒解码；Node FileStream 可按块读取；浏览器整体载入 | `safe_open(...).get_slice(k)` 延迟读取、Windows/MPS 用 pread、其他用 mmap；`torch.load(weights_only=...)` 读 `.bin`；meta 设备构造模型后填张量 |
| 权重名/布局适配 | 每个解析器自己读格式；GGUF schema `tensors` 别名；统一图节点；不做 PyTorch 参数式重映射 | `WeightRenaming` + `WeightConverter` + `Chunk/Concatenate/Transpose/PermuteForRope/...`；按模型类名/module type 查找、submodule scope；结果写回模型并产出 `loading_info` |
| 量化 | GGUF 识别 0–41 的 ggml 类型/块大小，量化值 `values` 返回 null；只显示量化属性 | `AUTO_QUANTIZER_MAPPING` 管理 AWQ/GPTQ/BNB/FP8/GGUF 等；`GgufHfQuantizer` 优先保留块并使用 kernel，否则 dequantize；`GgufHeader/LazyGgufTensor` 惰性 |
| 安全边界 | 不用本机 Python `pickle`/`torch.load`，而是自带 JS Python 模拟层；仍是大工程；直接打开未知 pickle 文件不应理解为无风险 | `torch.load(...weights_only=True)` + 安全加载检查；`trust_remote_code` 默认关闭，开启会执行仓库代码 |
| 可复用性 | 格式适配、容器/辅助文件解析、统一结构、缺失值诚实标示 | 声明式配置/架构注册、文件集解析、惰性切片、权重名/形状转换、missing/unexpected 报告 |
| 主要不可照搬成本 | 手写 Python/Torch runtime、浏览器整文件加载、GGUF 推断图不等同真实计算图 | 完整 PyTorch runtime/模型实例化、Python model classes、部分 Hub 自动转换/远程代码生态 |

### 4.2 对 Snowglass 的参考方向

以下是**调研后的待讨论建议**，不是已批准设计：

1. **把导入明确分成几个可独立失败/报告的概念层：**
   - **模型包/文件集层**：给出源位置、revision/commit 或本地路径标识、期望文件、已找到/缺失文件、大小/哈希（可选）、格式；
   - **格式读取层**：GGUF / safetensors / 未来其他格式；只负责读 metadata、tensor table/header、offset、dtype/量化类型、分片引用；
   - **值解码层**：dtype/量化解码能力；把“有 shape”与“有实际值”分开；
   - **架构语义层**：`model_type` / `arch` → 配置/架构表；输入张量角色、层、头、专家、模态塔；降级或未识别要显式报告；
   - **三维/布局层**：把语义块或原始张量映射到编辑器；与读文件和架构解释解耦；
   - **报告层**：输入是什么、哪些值可读、哪些只元数据、哪些块被归类/未归类，why。
   
   这样做的直接好处是解决既有导入问题：多模型、分片缺失、空目录、配置缺失、格式冲突会在对应层产生明确状态，而不是到最后变成“好像导入了但内容不对”。

2. **把当前本地实现里已经存在的分工正式化，而不是重写。**
   - `scripts/safetensors_source.py` 是 safetensors header/值读取适配器；`scripts/build_topology_gguf.py` 的 `open_tensors()` 已做格式分派，`ARCH_SPECS`/`VISION_SPECS` 已经是语义表；
   - `scripts/slice1.py` 的 tensor source 分派也已在；
   - 缺口主要是外围：工程创建/下载/文件集/报告/多模型边界和既有规范中过时的 `gguf_only` 声明。可以绕这套已分层的代码收口，不必先引入完整 Transformers 或净室重写。

3. **借鉴 Transformers 的文件发现顺序，但去掉 Hub/重型模型构造依赖。**
   - 先解析“候选文件集”：本地目录/仓库文件列表 → 识别 `config.json`、权重文件、索引、分片；
   - safetensors index 解析成明确的 `weight_map: tensor_name → shard_file`；
   - 校验所有被索引的 shard 存在且路径在允许根目录内；
   - 记录 revision/文件指纹；这一步可以输出 humans-readable manifest，不依赖 torch；
   - 对多个可变体/多个 safetensors 文件集，先让用户选定，不能由“字段是否留空”隐藏决定。

4. **借鉴 Transformers 的惰性张量句柄思想。**
   - 引入 `TensorHandle`（path/shard、offset、byte length、dtype/ggml_type、shape、decoded/quantized 状态）；
   - `read_slice(rows or byte ranges)` 与 `read_full()` 分开；读取能力/内存估算可报告；
   - 对大文件避免默认 float32 全量化；Windows 避免无必要的整文件 mmap commit 风险；
   - 不把量化 GGUF 块标成“已得到 float 权重”，与 Netron 的边界一致。

5. **借鉴 `WeightRenaming` / `WeightConverter` 的“纯数据规范化”思路，但要限定 Snowglass 自己需要的算子。**
   - Snowglass 目前用 `ROLE_ALIASES` 和 `ARCH_SPECS` 已经可处理常见 HF/GGUF 命名；
   - 若将来支持更多 GQA/MLA/MoE 架构，可以显式声明少量转换：`rename`、`chunk`、`concat`、`transpose`、`permute_rope` 等；
   - 保留原始张量名、来源文件、原始 dtype/量化类型；转换只用于语义/布局需要时；转换失败要进报告，不能悄悄丢张量；
   - 不建议照搬 3000 多行 `conversion_mapping.py` 的完整表和几十种特化算子，按需增加即可。

6. **借鉴 `loading_info` 报告思路。**
   - 导入报告至少要区分：发现但未归类、归类但缺值、无法解码、不支持的量化/dtype、缺失 shard、配置声明与张量不一致、未知架构/降级分组、只读结构无值等；
   - `SafetensorsSet` 在缺 config 时的“可打开但按名字分组”可以保留，但不要让入口把“缺 arch”一律当成“不可导入”；应把“未识别架构”与“文件/解析失败”分开。

7. **不从两个库照搬的部分。**
   - 不把 Netron 的 `source/python.js`/`pytorch.js` 里的 Python 模拟执行层搬进 Snowglass；
   - 不默认启用 Transformers 的远程代码执行/完整 Torch 模型构造；
   - 不把 GGUF 的 `gguf.Graph` 视为真实计算图；Snowglass 做三维形态时，应明确哪些结构是从名称推断的、哪些是格式自带的；
   - 不为了“兼容更多格式”牺牲文件/架构/权重的分层边界。

### 4.3 尚未确认或需要进一步查的事项

本节是建议后续讨论时补充，而不是已经决定的任务：

- `src/transformers/integrations/gguf/utils.py` 未成功取得，Transformers 当前支持 GGUF 的具体架构集合、GGUF 权重名到 Transformers 权重的完整映射/op 尚未逐项核实；
- 本笔记没有核对 Netron `source/python.js` 的完整实现，只确认它被 PyTorch/pickle 读取路径使用、存在 `python.Execution` 与 `pytorch.Execution` 的继承与类型注册；其沙箱/安全强度未评估；
- 本笔记没有对现有 Snowglass 工程做回归测试；`tests/check_models.py`、`scripts/check_slices.py` 等的历史结果不等于当前导入链路的验证结果；
- 如果要把上述参考转成具体重构计划，需要先讨论：
  - Snowglass 导入只做“只读结构/元数据”，还是需要读取所有支持格式的真实张量用于切片；
  - 第一优先支持的格式/文件集范围；
  - 是否接受用户明确的文件集选择/来源固定/revision 固定；
  - 报告粒度和“无法识别但可平铺查看”的允许边界。

---

## 5. 源码位置速查

以下为本次直接读取并依据的外部源码位置（均为官方仓库内路径；具体行号会随版本移动，因此以符号为准）：

Netron（`lutzroeder/netron` `main`，`package.json` 9.4.1）：

- `package.json`：版本、入口。
- `source/view.js`：`view.ModelFactoryService`（`register`, `_filter`, `_openContext`, `_openEntries`, `_openSignature`, `accept`, `import`）、`view.Context`、`view.Container`、`view.TensorView`、`view.Metadata`。
- `source/base.js`：`base.BinaryStream`、`base.BinaryReader`、`base.BufferReader`、`base.Tensor`、DataView 的 float16/bfloat16/float8 等扩展。
- `source/node.js`：`node.FileStream`。
- `source/browser.js`：`browser.Host`、`_fetch`、`_openModel`。
- `source/server.py`、`source/__init__.py`：Python 本地服务器、meta 注入、`_ContentProvider`。
- `source/safetensors.js`：`safetensors.ModelFactory`、`Reader`、`Model`、`Module`、`Node`、`Value`、`TensorType`、`Tensor`。
- `source/gguf.js`：`gguf.ModelFactory`、`Model`、`Graph`、`Context`、`Reader`、`BinaryReader`、`Tensor`、`QuantizationType`、`Type`。
- `source/gguf-metadata.json`：GGUF 架构 schema（`graph.input/blocks/output` 等）。
- `source/transformers.js`：Transformers JSON 配置/Token等匹配与展示，`filter()` 优先级。
- `source/onnx.js`、`source/onnx-proto.js`、`source/onnx-schema.js`：ONNX proto/ORT/JSON/Text Reader、Tensor。
- `source/pytorch.js`、`source/python.js`、`source/pickle.js`：PyTorch 多容器 Reader、`python.Execution`、`pytorch.Execution` 类型注册、Tensor。
- `source/zip.js`、`source/tar.js`：归档支持。

Transformers（`huggingface/transformers` `main`，`__version__ = 5.28.0.dev0`）：

- `src/transformers/models/llama/configuration_llama.py`：`LlamaConfig.model_type = "llama"`、字段、校验。
- `src/transformers/models/llama/modeling_llama.py`：`LlamaPreTrainedModel`、`LlamaModel`、`LlamaForCausalLM` 等。
- `src/transformers/models/auto/auto_mappings.py`：自动生成的 `CONFIG_MAPPING_NAMES`、`SPECIAL_MODEL_TYPE_TO_MODULE_NAME`。
- `src/transformers/models/auto/configuration_auto.py`：`_LazyConfigMapping`、`CONFIG_MAPPING`、`AutoConfig`。
- `src/transformers/models/auto/modeling_auto.py`：`MODEL_MAPPING_NAMES`、`MODEL_FOR_CAUSAL_LM_MAPPING_NAMES`、`_LazyAutoMapping` 实例。
- `src/transformers/models/auto/auto_factory.py`：`_BaseAutoModelClass`、`_get_model_class`、`_LazyAutoMapping`、`auto_class_update`。
- `src/transformers/modeling_utils.py`：`LoadStateDictConfig`、`load_state_dict`、`PreTrainedModel.from_pretrained`、`_get_resolved_checkpoint_files`、`_load_pretrained_model`、`_finalize_model_loading`、`get_init_context`。
- `src/transformers/core_model_loading.py`：`WeightTransform`、`WeightRenaming`、`WeightConverter`、`ConversionOps`、`Chunk/Split/Concatenate/Transpose/PermuteForRope/...`、`convert_and_load_state_dict_in_model`。
- `src/transformers/conversion_mapping.py`：`get_model_conversion_mapping`、`extract_weight_conversions_for_model`、`register_checkpoint_conversion_mapping`、`_MODEL_TO_CONVERSION_PATTERN`、`_build_checkpoint_conversion_mapping`。
- `src/transformers/utils/__init__.py`：`WEIGHTS_NAME`、`WEIGHTS_INDEX_NAME`、`SAFE_WEIGHTS_NAME`、`SAFE_WEIGHTS_INDEX_NAME` 等常量。
- `src/transformers/quantizers/auto.py`：`AUTO_QUANTIZER_MAPPING`、`AUTO_QUANTIZATION_CONFIG_MAPPING`、`get_hf_quantizer`。
- `src/transformers/quantizers/quantizer_gguf.py`：`GgufHfQuantizer`。
- `src/transformers/integrations/gguf/reader.py`：`GgufHeader`、`read_gguf_metadata`、`load_gguf_state_dict`、`LazyGgufTensor`。
- `src/transformers/integrations/gguf/utils.py`：本次未取得（403），其 `is_gguf_arch_supported`、`get_gguf_conversion_mapping` 等未展开核实。

---

## 6. 小结

Netron 提供的是**“广格式静态查看器”**的实现参考：后缀/内容候选注册、解析器自检、归档与辅助文件上下文、统一模型对象、按需读取和明确的格式边界。它的 GGUF 量化权重、safetensors 数值解码、Transformers config 展示各有不同的保真度，不能把它们看作同一程度的“支持”。

Transformers 提供的是**“配置注册 + 文件集解析 + 权重重命名/转换 + 惰性加载 + 量化钩子 + 加载报告”**的实现参考：强在真实模型加载和参数对应关系，但成本和依赖也来自这套完整的 PyTorch/模型执行体系。

Snowglass 不需要在这两种路线中选择一个照搬。更贴合当前代码的方向是：继续保留已有的 GGUF/safetensors 适配器与 `ARCH_SPECS` 架构表，把外围收拢成一条显式、可检查的导入流程；从 Netron 借**格式/容器/保真度边界**，从 Transformers 借**文件集解析、惰性权重与声明式转换/报告**。两者对“有结构不等于有值、有文件不等于架构正确、能打开不等于能切片”的分别处理，正是当前导入流程最需要补上的部分。
