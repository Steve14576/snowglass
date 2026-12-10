"""二级结果版本缓存：bit 与头文件配对发布，旧结果只读，不因导出重切。

2026-12-02 重写后的唯一格式：snowglass.slice2.v3。产物只存在于
blocks/l2/<id 哈希>/<内容签名>/ 下，由 index.json 指向已发布版本；
不存在 legacy 识别分支，工程根 blocks/*.l2.json 一律不参与匹配。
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
BIT_ORDER='xyz-lexicographic-z-fast-msb-first'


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


def file_urls(project,header_path,header):
    h=Path(header_path);b=h.parent/header['bin_file']
    return {'header_url':'/p/'+h.relative_to(project).as_posix(),
            'bin_url':'/p/'+b.relative_to(project).as_posix()}


def entry_at(project,path):
    """读取并完整校验一个二级头文件；任何一层不合格都返回 None，不抛错。"""
    project=Path(project).resolve();path=Path(path).resolve()
    if not path.is_relative_to(project/'blocks/l2'):
        return None
    try:
        h=read(path)
        if h.get('schema')!=SCHEMA:
            return None
        b=path.parent/h['bin_file']
        if b.parent!=path.parent or not b.resolve().is_relative_to(project/'blocks/l2') or not b.is_file() or b.stat().st_size!=h['bytes']:
            return None
        ijk=h['ijk']
        if h.get('bit_order')!=BIT_ORDER or not slice2.valid_ijk(ijk) or not geom.valid_sha(h.get('bin_sha256')):
            return None
        stride=(math.prod(ijk)+7)//8;offset=cells=0
        for p in h['pieces']:
            grid=p['grid']
            if len(grid)!=3 or any(type(n) is not int or n<1 for n in grid) or p['cells']!=math.prod(grid) or p['offset']!=offset or p['bytes']!=p['cells']*stride:
                return None
            offset+=p['bytes'];cells+=p['cells']
        if offset!=h['bytes'] or cells!=h['cells'] or not 0<=h['subcells_on']<=cells*math.prod(ijk):
            return None
        return {'id':h['id'],'owner':h['owner'],'kind':h['kind'],
                'source_signature':h['source_signature'],'ijk':ijk,'cells':cells,
                'on':h['subcells_on'],'bytes':offset,'header':h,**file_urls(project,path,h)}
    except (OSError,ValueError,KeyError,TypeError):
        return None


def listing(project):
    """盘点工程内全部已发布二级版本；只认 index 指向的完成版本。"""
    project=Path(project);root=project/'blocks/l2';entries={}
    index=root/'index.json'
    if index.is_file():
        for ident,rel in read(index).get('sources',{}).items():
            path=(root/rel).resolve()
            if not path.is_relative_to(root.resolve()):continue
            entry=entry_at(project,path)
            if entry and entry['id']==ident:entries[ident]=entry
    return {'sources':list(entries.values())}


def version_path(project,ident,signature):
    # v3 产物在 blocks/l2/v3/ 下：旧 v2 版本目录与 v3 同签名时同路径，必须物理隔离，
    # 否则存量 v2 头文件会触发「已有完成版本损坏，不覆盖」。旧目录原样保留、永不匹配。
    key=hashlib.sha256(ident.encode()).hexdigest()[:24]
    return Path(project)/'blocks/l2'/'v3'/key/signature/'result.l2.json'


def matches(source,entry,signature=None):
    """内容身份匹配：id/kind/拓扑/ijk 与内容签名必须逐项一致。"""
    h=entry['header']
    return (entry['id']==source['id'] and entry['kind']==source['kind']
            and h['topology_sha256']==source['topology_sha256'] and entry['ijk']==source['ijk']
            and h['source_signature']==(signature or geom.content_identity(source)))


def explicit_entry(project, ident, signature, topology):
    """按身份而非任意路径回读固定版本；不依赖最新发布索引。"""
    if not isinstance(ident, str) or not 0 < len(ident) <= 200 or not geom.valid_sha(signature):
        raise ValueError('二级版本身份无效')
    entry = entry_at(project, version_path(project, ident, signature))
    if not entry or entry['id'] != ident or entry['source_signature'] != signature or entry['header']['topology_sha256'] != topology:
        raise ValueError('指定二级版本不存在或拓扑不匹配')
    return entry


def matching_entry(project,source):
    signature=geom.content_identity(source)
    entry=entry_at(project,version_path(project,source['id'],signature))
    if entry and matches(source,entry,signature):
        return entry
    return None


def resolve(project,source,verify=True):
    entry=matching_entry(project,source)
    if not entry:raise ValueError(source['id']+'：缺少匹配二级缓存，请先二级切片；导出不会重切')
    path=Path(project)/entry['bin_url'].removeprefix('/p/')
    if verify and sha(path)!=entry['header']['bin_sha256']:raise ValueError(source['id']+'：二级缓存校验失败')
    return entry['header'],path


def publish_version(project,ident,header_path):
    index_path=project/'blocks/l2/index.json';index=read(index_path) if index_path.exists() else {'sources':{}}
    rel=header_path.relative_to(index_path.parent).as_posix()
    if index['sources'].get(ident)!=rel:
        index['sources'][ident]=rel;atomic(index_path,index)


def write_source(project,source,tick=lambda *a:None):
    """求值后的完整源 → 版本化二级产物；命中且校验通过则复用，不覆盖。"""
    geom.validate_source(source,require_gray=False);project=Path(project).resolve()
    signature=geom.content_identity(source)
    header_path=version_path(project,source['id'],signature)
    entry=matching_entry(project,source)
    if entry:
        path=project/entry['bin_url'].removeprefix('/p/')
        if sha(path)==entry['header']['bin_sha256']:
            return {'id':source['id'],'reused':True,'on':entry['on']}
    if source['kind']=='weight' and not all('gray64' in p for p in source['parts']):
        raise ValueError('二级缓存未命中且未提供灰度；请完整重切：'+source['id'])
    root=header_path.parent;root.mkdir(parents=True,exist_ok=True)
    binary=root/('occupancy-'+secrets.token_hex(6)+'.bin');temp=binary.with_suffix('.part')
    if header_path.exists():
        raise ValueError('已有完成二级版本损坏，不覆盖：'+source['id'])
    ijk=source['ijk'];on=0;cells=0;pieces=[];offset=0;hash_=hashlib.sha256()
    with temp.open('wb') as f:
        if source['kind']=='weight':
            for p in source['parts']:
                g=np.frombuffer(geom.gray_bytes(*geom.decode_gray(p)),dtype=np.uint8).astype(np.float64)/255
                part_on=0;start=offset
                for first in range(0,len(g),4096):
                    tick('二级离散化',first,len(g));data,count=slice2.pack(g[first:first+4096],ijk)
                    f.write(data);hash_.update(data);on+=count;part_on+=count;offset+=len(data)
                pieces.append({k:p[k] for k in ('name','tensor','grid','region','data_sha256','channel')})
                pieces[-1].update({'cells':len(g),'offset':start,'bytes':offset-start,'on':part_on});cells+=len(g)
        else:
            part=None
            for p,g,indices in geom.sample_structure(source,tick):
                part=p;data,count=slice2.pack(g,ijk);f.write(data);hash_.update(data)
                on+=count;offset+=len(data);cells+=len(g)
            if part is None:raise ValueError('实体没有采样位置')
            pieces=[{**part,'cells':cells,'offset':0,'bytes':offset,'on':on}]
    binary_data_sha=hash_.hexdigest()
    if binary.exists():raise FileExistsError('不覆盖已有二级版本')
    temp.replace(binary)
    h={'schema':SCHEMA,'id':source['id'],'owner':source['owner'],'kind':source['kind'],
       'source_signature':signature,'topology_sha256':source['topology_sha256'],
       'ijk':ijk,'bit_order':BIT_ORDER,'bin_file':binary.name,
       'pieces':pieces,'cells':cells,'subcells_on':on,'bytes':offset,'bin_sha256':binary_data_sha,
       'geometry_at_slice':source['geometry'],'matrix_at_slice':source.get('matrix'),
       'geometry_binding':'current-project-node','sampling':'structural-grid-centers-inside-v1' if source['kind']!='weight' else 'existing-gray-uint8-radial-v1'}
    atomic(header_path,h)
    publish_version(project,source['id'],header_path)
    return {'id':source['id'],'reused':False,'on':h['subcells_on']}
