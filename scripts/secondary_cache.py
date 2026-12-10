"""二级结果版本缓存：径向/二进制 bit 与实心尺寸字节分族发布，旧结果只读。

- radial/binary：snowglass.slice2.v3，位于 blocks/l2/；
- solid：snowglass.slice2-solid.v1，位于 blocks/l2-solid/。

内容签名同时决定编码语义；索引只指向完成版本，导出不会重切。
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import secrets
import time
from functools import lru_cache
from pathlib import Path
import numpy as np
import production_geometry as geom
import slice2

SCHEMA='snowglass.slice2.v3'
SOLID_SCHEMA='snowglass.slice2-solid.v1'
BIT_ORDER='xyz-lexicographic-z-fast-msb-first'
SIZE_ENCODING='uint8-scale-0-255'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def atomic(path,value):
    # 状态/索引文件被高频重写，是实时扫描瞬时锁的高发目标；
    # 与 slice1.atomic_json 同款防御：replace 被拒时短退避重试，不让整个任务死于一次锁。
    path=Path(path);temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    for attempt in range(8):
        try:
            os.replace(temp,path);return
        except PermissionError:
            if attempt==7:raise
            time.sleep(.05*(attempt+1))


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


@lru_cache(maxsize=16)
def fill_order(ijk):
    return slice2.fill_order(*ijk)


def root(project, encoding):
    return Path(project) / 'blocks' / ('l2-solid' if encoding == 'solid' else 'l2')


def file_urls(project,header_path,header):
    h=Path(header_path);b=h.parent/header['bin_file']
    return {'header_url':'/p/'+h.relative_to(project).as_posix(),
            'bin_url':'/p/'+b.relative_to(project).as_posix()}


def entry_at(project,path,encoding=None):
    """读取并完整校验一个二级头文件；任何一层不合格都返回 None，不抛错。"""
    project=Path(project).resolve();path=Path(path).resolve()
    try:
        h=read(path);mode=h.get('encoding','radial')
        if mode not in geom.ENCODINGS or (encoding is not None and mode!=encoding):
            return None
        base=root(project,mode).resolve()
        if not path.is_relative_to(base):
            return None
        b=path.parent/h['bin_file']
        if b.parent!=path.parent or not b.resolve().is_relative_to(base) or not b.is_file() or b.stat().st_size!=h['bytes']:
            return None
        if not geom.valid_sha(h.get('bin_sha256')):
            return None
        if mode=='solid':
            if h.get('schema')!=SOLID_SCHEMA or h.get('size_encoding')!=SIZE_ENCODING:
                return None
            stride=1;ijk=[1,1,1];on=h['solids_on'];capacity=h['cells']
        else:
            ijk=h['ijk']
            if h.get('schema')!=SCHEMA or h.get('bit_order')!=BIT_ORDER or not slice2.valid_ijk(ijk):
                return None
            stride=(math.prod(ijk)+7)//8;on=h['subcells_on'];capacity=h['cells']*math.prod(ijk)
        offset=cells=0
        for p in h['pieces']:
            grid=p['grid']
            if len(grid)!=3 or any(type(n) is not int or n<1 for n in grid) or p['cells']!=math.prod(grid) or p['offset']!=offset or p['bytes']!=p['cells']*stride:
                return None
            offset+=p['bytes'];cells+=p['cells']
        if offset!=h['bytes'] or cells!=h['cells'] or not 0<=on<=capacity:
            return None
        return {'id':h['id'],'owner':h['owner'],'kind':h['kind'],'encoding':mode,
                'source_signature':h['source_signature'],'ijk':ijk,'cells':cells,
                'on':on,'bytes':offset,'header':h,**file_urls(project,path,h)}
    except (OSError,ValueError,KeyError,TypeError):
        return None


def listing(project):
    """盘点两族全部已发布版本；同一内容源可各有一个径向/二进制与实心落点。"""
    entries={}
    for mode in geom.ENCODINGS:
        base=root(project,mode);index=base/'index.json'
        if not index.is_file():continue
        for key,rel in read(index).get('sources',{}).items():
            path=(base/rel).resolve()
            if not path.is_relative_to(base.resolve()):continue
            entry=entry_at(project,path,mode)
            ident=key.split(':',1)[1] if key.startswith(mode+':') else key
            if entry and entry['id']==ident:entries[(entry['encoding'],entry['id'])]=entry
    values=sorted(entries.values(),key=lambda e:(e['id'],e['encoding']))
    return {'sources':values}


def version_path(project,ident,signature,encoding='radial'):
    # v3 与旧 v2 物理隔离；实心另有根目录，绝不与占用位共用路径。
    key=hashlib.sha256(ident.encode()).hexdigest()[:24]
    version='v1' if encoding=='solid' else 'v3'
    return root(project,encoding)/version/key/signature/'result.l2.json'


def matches(source,entry,signature=None):
    """内容身份匹配：id/kind/编码/拓扑/ijk 与内容签名逐项一致。"""
    h=entry['header'];mode=geom.encoding(source)
    return (entry['id']==source['id'] and entry['kind']==source['kind']
            and entry['encoding']==mode and h['topology_sha256']==source['topology_sha256']
            and (mode=='solid' or entry['ijk']==source['ijk'])
            and h['source_signature']==(signature or geom.content_identity(source)))


def explicit_entry(project, ident, signature, topology, encoding='radial'):
    """按身份而非任意路径回读固定版本；不依赖最新发布索引。"""
    if not isinstance(ident, str) or not 0 < len(ident) <= 200 or not geom.valid_sha(signature) or encoding not in geom.ENCODINGS:
        raise ValueError('二级版本身份无效')
    entry = entry_at(project, version_path(project, ident, signature, encoding), encoding)
    if not entry or entry['id'] != ident or entry['source_signature'] != signature or entry['header']['topology_sha256'] != topology:
        raise ValueError('指定二级版本不存在或拓扑不匹配')
    return entry


def matching_entry(project,source):
    signature=geom.content_identity(source);mode=geom.encoding(source)
    entry=entry_at(project,version_path(project,source['id'],signature,mode),mode)
    if entry and matches(source,entry,signature):
        return entry
    return None


def resolve(project,source,verify=True):
    entry=matching_entry(project,source)
    if not entry:raise ValueError(source['id']+'：缺少匹配二级缓存，请先二级切片；导出不会重切')
    path=Path(project)/entry['bin_url'].removeprefix('/p/')
    if verify and sha(path)!=entry['header']['bin_sha256']:raise ValueError(source['id']+'：二级缓存校验失败')
    return entry['header'],path


def publish_version(project,ident,header_path,encoding='radial'):
    index_path=root(project,encoding)/'index.json';index=read(index_path) if index_path.exists() else {'sources':{}}
    rel=header_path.relative_to(index_path.parent).as_posix();key=encoding+':'+ident
    if index['sources'].get(key)!=rel:
        index['sources'][key]=rel;atomic(index_path,index)


def write_source(project,source,tick=lambda *a:None):
    """求值后的完整源 → 对应编码的版本化产物；命中且校验通过则复用。"""
    geom.validate_source(source,require_gray=False);project=Path(project).resolve();mode=geom.encoding(source)
    signature=geom.content_identity(source)
    header_path=version_path(project,source['id'],signature,mode)
    entry=matching_entry(project,source)
    if entry:
        path=project/entry['bin_url'].removeprefix('/p/')
        if sha(path)==entry['header']['bin_sha256']:
            return {'id':source['id'],'reused':True,'on':entry['on']}
    if source['kind']=='weight' and not all('gray64' in p for p in source['parts']):
        raise ValueError('二级缓存未命中且未提供灰度；请完整重切：'+source['id'])
    folder=header_path.parent;folder.mkdir(parents=True,exist_ok=True)
    binary=folder/(('scales-' if mode=='solid' else 'occupancy-')+secrets.token_hex(6)+'.bin');temp=binary.with_suffix('.part')
    if header_path.exists():
        raise ValueError('已有完成二级版本损坏，不覆盖：'+source['id'])
    ijk=source['ijk'];on=0;cells=0;pieces=[];offset=0;hash_=hashlib.sha256()
    def pack(values):
        if mode=='solid':return slice2.pack_solid(values)
        if mode=='binary':return slice2.pack_binary(values,ijk)
        return slice2.pack(values,ijk)
    with temp.open('wb') as f:
        if source['kind']=='weight':
            for p in source['parts']:
                g=np.frombuffer(geom.gray_bytes(*geom.decode_gray(p)),dtype=np.uint8).astype(np.float64)/255
                part_on=0;start=offset
                for first in range(0,len(g),4096):
                    tick('实心尺寸量化' if mode=='solid' else '二级离散化',first,len(g));data,count=pack(g[first:first+4096])
                    f.write(data);hash_.update(data);on+=count;part_on+=count;offset+=len(data)
                pieces.append({k:p[k] for k in ('name','tensor','grid','region','data_sha256','channel')})
                pieces[-1].update({'cells':len(g),'offset':start,'bytes':offset-start,'on':part_on});cells+=len(g)
        else:
            part=None
            for p,g,indices in geom.sample_structure(source,tick):
                part=p;data,count=pack(g);f.write(data);hash_.update(data)
                on+=count;offset+=len(data);cells+=len(g)
            if part is None:raise ValueError('实体没有采样位置')
            pieces=[{**part,'cells':cells,'offset':0,'bytes':offset,'on':on}]
    binary_data_sha=hash_.hexdigest()
    if binary.exists():raise FileExistsError('不覆盖已有二级版本')
    temp.replace(binary)
    h={'schema':SOLID_SCHEMA if mode=='solid' else SCHEMA,'encoding':mode,
       'id':source['id'],'owner':source['owner'],'kind':source['kind'],
       'source_signature':signature,'topology_sha256':source['topology_sha256'],
       'bin_file':binary.name,'pieces':pieces,'cells':cells,'subcells_on':on,
       'bytes':offset,'bin_sha256':binary_data_sha,
       'geometry_at_slice':source['geometry'],'matrix_at_slice':source.get('matrix'),
       'geometry_binding':'current-project-node'}
    if mode=='solid':
        h.update(solids_on=on,size_encoding=SIZE_ENCODING,size_rule='abc*uint8/255',sampling='existing-gray-uint8-solid-scale-v1',
                 solid_shape_at_slice=source.get('solid_shape','box'),solid_segments_at_slice=source.get('solid_segments',16))
    else:
        h.update(ijk=ijk,bit_order=BIT_ORDER,
                 sampling='structural-grid-centers-inside-v1' if source['kind']!='weight' else 'existing-gray-uint8-'+mode+'-v1')
    atomic(header_path,h)
    publish_version(project,source['id'],header_path,mode)
    return {'id':source['id'],'reused':False,'on':on}
