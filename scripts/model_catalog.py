"""只读张量目录和架构命名视图；值能力不等同于文件完整性或图保真度。"""
from __future__ import annotations

import re
from collections import Counter
from types import SimpleNamespace

import model_package as package
from safetensors_source import SafetensorsSet, DTYPES

ARCH_ALIASES = {"qwen3_5": "qwen35", "qwen3_5_text": "qwen35",
                "Qwen3_5ForConditionalGeneration": "qwen35", "Qwen3_5ForCausalLM": "qwen35"}


def canonical_arch(raw):
    return ARCH_ALIASES.get(raw, raw)


def gguf_catalog(resolved, role):
    import numpy as np
    from gguf import GGUFReader, GGML_QUANT_SIZES, GGMLQuantizationType
    from gguf.quants import dequantize

    path = resolved['files'][0]
    with path.open('rb') as stream:
        if stream.read(4) != b'GGUF':
            raise ValueError('不是 GGUF 文件（magic 不匹配）')
        version = int.from_bytes(stream.read(4), 'little')
        if version not in (2, 3):
            raise ValueError(f'暂不支持 GGUF 版本 {version}')
    if re.search(r'-\d{5}-of-\d{5}\.gguf$', path.name, re.I):
        raise ValueError('首版暂不支持分片 GGUF；不能当多个独立模型合并')
    reader = GGUFReader(str(path), 'r')
    meta = {}
    for key in ('general.architecture', 'general.name', 'split.count'):
        field = reader.fields.get(key)
        if field is not None:
            if key == 'split.count':
                meta[key] = int(field.parts[field.data[0]].ravel()[0])
            else:
                meta[key] = bytes(field.parts[field.data[0]]).decode('utf-8', 'strict')
    arch = meta.get('general.architecture')
    field = reader.fields.get(f'{arch}.block_count') if arch else None
    if field is not None:
        meta['block_count'] = int(field.parts[field.data[0]].ravel()[0])
    if meta.get('split.count', 1) > 1:
        raise ValueError('检测到分片 GGUF，首版暂不支持')
    items, capabilities = {}, {}
    for tensor in reader.tensors:
        if tensor.name in items:
            raise ValueError(f'GGUF 张量重名：{tensor.name}')
        kind = tensor.tensor_type
        if kind.name not in capabilities:
            try:
                block, size = GGML_QUANT_SIZES[kind]
                # 仅用一块零字节验证解码实现存在，不读取真实权重。
                dequantize(np.zeros(size, dtype=np.uint8), GGMLQuantizationType(kind))
                capabilities[kind.name] = True
            except (KeyError, ValueError, NotImplementedError, TypeError):
                capabilities[kind.name] = False
        shape = [int(d) for d in reversed(tensor.shape)]
        items[tensor.name] = {'shape': shape, 'qtype': kind.name, 'n_elements': int(tensor.n_elements),
                              'offset': int(tensor.data_offset), 'bytes': int(tensor.n_bytes)}
    if not items:
        raise ValueError('GGUF 没有权重张量')
    end = 0
    for name, item in sorted(items.items(), key=lambda pair: pair[1]['offset']):
        if item['offset'] < end or item['offset'] + item['bytes'] > path.stat().st_size:
            raise ValueError(f'GGUF 张量数据重叠或截断：{name}')
        end = item['offset'] + item['bytes']
    return SimpleNamespace(path=path, source=role, kind='gguf', items=items,
                           arch=meta.get('general.architecture'), meta=meta, capabilities=capabilities)


def catalog(resolved, role):
    if resolved['format'] == 'gguf':
        return gguf_catalog(resolved, role)
    result = SafetensorsSet(resolved['root'], role, resolved['selection'])
    result.capabilities = {info['qtype']: info['qtype'] in DTYPES or info['qtype'] == 'BF16'
                           for info in result.items.values()}
    return result


def vision_name(name):
    """已登记 Qwen 视觉命名；只重命名解释视图，原始参数与 shape 不变。"""
    hit = re.match(r'^(?:model\.)?(?:visual|vision_model)\.(.+)$', name)
    if not hit:
        return name
    tail = hit[1]
    hit = re.match(r'blocks\.(\d+)\.(.+)', tail)
    if hit:
        idx, role = hit.groups()
        for src, dst in [('norm1.', 'ln1.'), ('norm2.', 'ln2.'), ('attn.qkv.', 'attn_qkv.'),
                         ('attn.proj.', 'attn_out.'), ('mlp.linear_fc1.', 'ffn_up.'),
                         ('mlp.linear_fc2.', 'ffn_down.')]:
            if role.startswith(src):
                role = dst + role[len(src):]
                break
        return f'v.blk.{idx}.{role}'
    for src, dst in [('patch_embed.proj.', 'patch_embd.'), ('merger.ln_q.', 'post_ln.'),
                     ('merger.mlp.0.', 'mm.0.'), ('merger.mlp.2.', 'mm.2.')]:
        if tail.startswith(src):
            return 'v.' + dst + tail[len(src):]
    return 'v.' + tail


def text_name(name, arch):
    if arch != 'qwen35':
        return name
    name = re.sub(r'^(?:model\.)?language_model\.', 'model.', name)
    replacements = {'post_attention_layernorm.weight': 'post_attention_norm.weight',
                    'self_attn.q_norm.weight': 'attn_q_norm.weight',
                    'self_attn.k_norm.weight': 'attn_k_norm.weight',
                    'linear_attn.in_proj_qkv.weight': 'attn_qkv.weight',
                    'linear_attn.in_proj_z.weight': 'attn_gate.weight',
                    'linear_attn.in_proj_a.weight': 'ssm_alpha.weight',
                    'linear_attn.in_proj_b.weight': 'ssm_beta.weight',
                    'linear_attn.conv1d.weight': 'ssm_conv1d.weight',
                    'linear_attn.A_log': 'ssm_a', 'linear_attn.dt_bias': 'ssm_dt.bias',
                    'linear_attn.norm.weight': 'ssm_norm.weight',
                    'linear_attn.out_proj.weight': 'ssm_out.weight'}
    hit = re.match(r'^model\.layers\.(\d+)\.(.+)$', name)
    if hit and hit[2] in replacements:
        return f'model.layers.{hit[1]}.{replacements[hit[2]]}'
    return name


def view(base, names, arch, normalize):
    items, originals = {}, {}
    for name in names:
        key = normalize(name)
        if key in items:
            raise ValueError(f'解释视图角色重名：{name} 与 {originals[key]}')
        items[key], originals[key] = base.items[name], name
    return SimpleNamespace(path=base.path, source=base.source, kind=base.kind, meta=base.meta,
                           arch=arch, items=items, originals=originals, base=base)


def views(main, attachment=None):
    arch = canonical_arch(main.arch)
    visual = [n for n in main.items if n.startswith('v.') or
              (arch == 'qwen35' and re.match(r'^(?:model\.)?(?:visual|vision_model)\.', n))]
    if visual and attachment is not None:
        raise ValueError('主权重已包含视觉塔，不能再叠加一个视觉附件')
    visual_names = set(visual)
    text = view(main, [n for n in main.items if n not in visual_names], arch,
                lambda n: text_name(n, arch))
    vision = None
    if visual:
        vision = view(main, visual, 'clip' if arch == 'qwen35' else None,
                      vision_name if arch == 'qwen35' else lambda n: n)
    elif attachment is not None:
        if attachment.arch in ('llama', 'mamba', 'rwkv7', 'bert', 't5', 'mixtral', 'qwen2_moe'):
            raise ValueError('视觉附件栏不能叠加另一个独立文本模型')
        vision = view(attachment, attachment.items, canonical_arch(attachment.arch),
                      vision_name if arch == 'qwen35' else lambda n: n)
    return text, vision


def describe(base, arranged, originals, rule):
    names = list(originals.values())
    counts = Counter(base.items[n]['qtype'] for n in names)
    unreadable = [n for n in names if not base.capabilities.get(base.items[n]['qtype'], False)
                  or base.items[n]['n_elements'] == 0]
    quantized = bool(base.meta.get('quantization_config') or
                     (base.meta.get('text_config') or {}).get('quantization_config') or
                     (base.meta.get('vision_config') or {}).get('quantization_config'))
    if quantized:
        unreadable = names
    return {'format': base.kind, 'raw_architecture': base.arch,
            'rule': rule, 'tensors': len(names), 'arranged': len(arranged),
            'unarranged': [n for n in names if n not in arranged], 'dtypes': dict(counts),
            'unreadable': unreadable, 'quantization_config': quantized,
            'value_status': 'readable' if not unreadable else 'metadata-only' if len(unreadable) == len(names) else 'partial',
            'values_verified': False,
            'note': '只验证读取能力与字节布局；未读取真实数值，未验证数值有限性。'}
