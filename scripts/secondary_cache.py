"""二级结果版本缓存：bit 与头文件配对发布，旧结果只读，不因导出重切。

新产物按源内容签名保存，index 仅指向完成版本；兼容已有 blocks/*.l2.*。
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import secrets
from functools import lru_cache
from pathlib import Path
import numpy as np
import production_geometry as geom
import slice2

SCHEMA='snowglass.slice2.v2'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def atomic(path,value):
    path=Path(path);temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    os.replace(temp,path)


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


@lru_cache(maxsize=16)
def fill_order(ijk):
    return slice2.fill_order(*ijk)


def pack(gray,ijk):
    """以有界缓冲打包，不分配 cell数×子格数 的全量矩阵。"""
    n=math.prod(ijk);stride=(n+7)//8;counts=np.rint(np.clip(gray,0,1)*n).astype(np.int64)
    output=np.empty((len(gray),stride),dtype=np.uint8);order=fill_order(tuple(ijk))
    for count in np.unique(counts):
        bits=np.zeros(n,dtype=np.uint8);bits[order[:count]]=1
        output[counts==count]=np.packbits(bits)
    return output.tobytes(),int(counts.sum())


def file_urls(project,header_path,header):
    h=Path(header_path);b=h.parent/header['bin_file'] if 'bin_file' in header else h.with_suffix('.bin')
    return {'header_url':'/p/'+h.relative_to(project).as_posix(),
            'bin_url':'/p/'+b.relative_to(project).as_posix()}


def entry_at(project,path):
    project=Path(project).resolve();path=Path(path).resolve()
    if not path.is_relative_to(project/'blocks'):
        return None
    try:
        h=read(path);legacy=h.get('schema')=='snowglass.slice2.v1'
        if not legacy and h.get('schema')!=SCHEMA:
            return None
        ident=h['block'] if legacy else h['id']
        b=path.with_suffix('.bin') if legacy else path.parent/h['bin_file']
        if b.parent!=path.parent or not b.resolve().is_relative_to(project/'blocks') or not b.is_file() or b.stat().st_size!=h['bytes']:
            return None
        ijk=h.get('ijk',h.get('sub'))
        if h.get('bit_order','xyz-lexicographic-z-fast-msb-first')!='xyz-lexicographic-z-fast-msb-first' or not isinstance(ijk,list) or len(ijk)!=3 or any(type(n) is not int or not 1<=n<=64 for n in ijk) or not geom.valid_sha(h.get('bin_sha256')):
            return None
        stride=(math.prod(ijk)+7)//8;offset=cells=0
        for p in h['pieces']:
            grid=p['grid']
            if len(grid)!=3 or any(type(n) is not int or n<1 for n in grid) or p['cells']!=math.prod(grid) or p['offset']!=offset or p['bytes']!=p['cells']*stride:
                return None
            offset+=p['bytes'];cells+=p['cells']
        if offset!=h['bytes'] or cells!=h['cells'] or not 0<=h['subcells_on']<=cells*math.prod(ijk):
            return None
        return {'id':ident,'owner':ident if legacy else h['owner'],'kind':'weight' if legacy else h['kind'],
                'legacy':legacy,'source_signature':h.get('source_signature'),'ijk':ijk,'cells':cells,
                'on':h['subcells_on'],'bytes':offset,'header':h,**file_urls(project,path,h)}
    except (OSError,ValueError,KeyError,TypeError):
        return None


def listing(project):
    project=Path(project);root=project/'blocks/l2';entries={}
    for path in sorted((project/'blocks').glob('*.l2.json')):
        entry=entry_at(project,path)
        if entry:entries[entry['id']]=entry
    index=root/'index.json'
    if index.is_file():
        for ident,rel in read(index).get('sources',{}).items():
            path=(root/rel).resolve()
            if not path.is_relative_to(root.resolve()):continue
            entry=entry_at(project,path)
            if entry and entry['id']==ident:entries[ident]=entry
    return {'sources':list(entries.values())}


def version_path(project,ident,signature):
    key=hashlib.sha256(ident.encode()).hexdigest()[:24]
    return Path(project)/'blocks/l2'/key/signature/'result.l2.json'


def matching_entry(project,source):
    signature=geom.content_identity(source)
    entry=entry_at(project,version_path(project,source['id'],signature))
    if entry and matches(source,entry,signature):
        return entry
    if source['kind']=='weight':
        entry=entry_at(project,Path(project)/'blocks'/(source['id']+'.l2.json'))
        if entry and matches(source,entry,signature):
            return entry
    return None


def matches(source,entry,signature=None):
    h=entry['header']
    if entry['id']!=source['id'] or entry['kind']!=source['kind'] or h['topology_sha256']!=source['topology_sha256'] or entry['ijk']!=source['ijk']:return False
    if not entry['legacy']:return h['source_signature']==(signature or geom.content_identity(source))
    if source['kind']!='weight' or len(h['pieces'])!=len(source['parts']):return False
    gray=hashlib.sha256()
    for old,new in zip(h['pieces'],source['parts']):
        if 'gray64' in new:gray.update(geom.gray_bytes(*geom.decode_gray(new)))
        if old['grid']!=new['grid'] or old['tensor']!=new['tensor'] or old['name']!=new['name']:return False
        if old.get('region') is not None and old['region']!=new['region']:return False
        for key in ('data_sha256','channel'):
            if old.get(key) is not None and old[key]!=new.get(key):return False
    return h['gray_sha256']==(gray.hexdigest() if 'gray64' in source['parts'][0] else source['gray_sha256'])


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
    geom.validate_source(source,require_gray=False);project=Path(project).resolve()
    signature=geom.content_identity(source)
    header_path=version_path(project,source['id'],signature)
    entry=matching_entry(project,source)
    if entry:
        path=project/entry['bin_url'].removeprefix('/p/')
        if sha(path)==entry['header']['bin_sha256']:
            if not entry['legacy']:publish_version(project,source['id'],header_path)
            return {'id':source['id'],'reused':True,'on':entry['on']}
    if source['kind']=='weight' and not all('gray64' in p for p in source['parts']):
        raise ValueError('二级缓存未命中且未提供灰度；请完整重切：'+source['id'])
    root=header_path.parent;root.mkdir(parents=True,exist_ok=True)
    binary=root/('occupancy-'+secrets.token_hex(6)+'.bin');temp=binary.with_suffix('.part')
    if header_path.exists():
        raise ValueError('已有完成二级版本损坏，不覆盖：'+source['id'])
    else:
        ijk=source['ijk'];on=0;cells=0;pieces=[];offset=0;hash_=hashlib.sha256()
        with temp.open('wb') as f:
            if source['kind']=='weight':
                for p in source['parts']:
                    g=np.frombuffer(geom.gray_bytes(*geom.decode_gray(p)),dtype=np.uint8).astype(np.float64)/255
                    part_on=0;start=offset
                    for first in range(0,len(g),4096):
                        tick('二级离散化',first,len(g));data,count=pack(g[first:first+4096],ijk)
                        f.write(data);hash_.update(data);on+=count;part_on+=count;offset+=len(data)
                    pieces.append({k:p[k] for k in ('name','tensor','grid','region','data_sha256','channel')})
                    pieces[-1].update({'cells':len(g),'offset':start,'bytes':offset-start,'on':part_on});cells+=len(g)
            else:
                part=None
                for p,g,indices in geom.sample_structure(source,tick):
                    part=p;data,count=pack(g,ijk);f.write(data);hash_.update(data)
                    on+=count;offset+=len(data);cells+=len(g)
                if part is None:raise ValueError('实体没有采样位置')
                pieces=[{**part,'cells':cells,'offset':0,'bytes':offset,'on':on}]
        binary_data_sha=hash_.hexdigest()
        if binary.exists():raise FileExistsError('不覆盖已有二级版本')
        temp.replace(binary)
        h={'schema':SCHEMA,'id':source['id'],'owner':source['owner'],'kind':source['kind'],
           'source_signature':signature,'topology_sha256':source['topology_sha256'],
           'ijk':ijk,'bit_order':'xyz-lexicographic-z-fast-msb-first','bin_file':binary.name,
           'pieces':pieces,'cells':cells,'subcells_on':on,'bytes':offset,'bin_sha256':binary_data_sha,
           'geometry_at_slice':source['geometry'],'matrix_at_slice':source.get('matrix'),
           'geometry_binding':'current-project-node','sampling':'structural-grid-centers-inside-v1' if source['kind']!='weight' else 'existing-gray-uint8-radial-v1'}
        atomic(header_path,h)
    publish_version(project,source['id'],header_path)
    return {'id':source['id'],'reused':False,'on':h['subcells_on']}
