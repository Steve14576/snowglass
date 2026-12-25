"""生产几何共享核心：读取已有灰度／占用，逐个生成独立小实体，不融合。

前端提供布局和字形；Python 不另写排布配方。二级切片可以调用采样，
导出只读取已生成的 bit。a/b/c 是毫米尺寸，i/j/k 是内部数量。
"""
from __future__ import annotations
import base64
import hashlib
import json
import math
from pathlib import Path
import numpy as np
import slice2

RECIPE = 'independent-subcell-v1'
BINARY_RECIPE = 'binary-gray-v1'
SOLID_RECIPE = 'solid-cell-scale-v1'
ENCODINGS = ('radial', 'binary', 'solid')
GRAY_ENCODING = 'float64-le'
CORNERS = np.array([[-.5,-.5,-.5],[.5,-.5,-.5],[.5,.5,-.5],[-.5,.5,-.5],
                    [-.5,-.5,.5],[.5,-.5,.5],[.5,.5,.5],[-.5,.5,.5]])
QUADS = ((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
TRIANGLES = tuple(t for a,b,c,d in QUADS for t in ((a,b,c),(a,c,d)))


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def vector(value, n, positive=False):
    if not isinstance(value, list) or len(value) != n or any(type(v) not in (int,float) or not math.isfinite(v) or (positive and v <= 0) for v in value):
        raise ValueError('几何向量无效')
    return np.asarray(value, dtype=np.float64)


def matrix(value):
    m = vector(value,16).reshape(4,4,order='F')
    if abs(np.linalg.det(m)) < 1e-12 or not np.allclose(m[3],[0,0,0,1],rtol=0,atol=1e-8):
        raise ValueError('几何矩阵不可逆或不是仿射矩阵')
    return m


def rotation(q):
    x,y,z,w = vector(q,4)
    if not np.isclose(np.linalg.norm([x,y,z,w]),1,atol=1e-6,rtol=0):
        raise ValueError('朝向四元数须为单位长度')
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                     [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                     [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])


def transform(points, m):
    return np.asarray(points) @ m[:3,:3].T + m[:3,3]


def box_mesh(center, size, orient):
    return (CORNERS * size) @ orient.T + center, TRIANGLES


def ellipsoid_mesh(center, size, orient, segments):
    """闭合 UV 椭球；满包络为 size，极点使用扇面而非退化环。"""
    if type(segments) is not int or not 4<=segments<=64:
        raise ValueError('椭球细分须为4–64的整数')
    rings=max(3,segments//2)
    local=[[0.0,0.0,.5]]
    for j in range(1,rings):
        phi=math.pi*j/rings
        for i in range(segments):
            theta=2*math.pi*i/segments
            local.append([.5*math.sin(phi)*math.cos(theta),.5*math.sin(phi)*math.sin(theta),.5*math.cos(phi)])
    local.append([0.0,0.0,-.5]);bottom=len(local)-1
    faces=[]
    for i in range(segments):
        j=(i+1)%segments;faces.append((0,1+i,1+j))
    for ring in range(rings-2):
        upper=1+ring*segments;lower=upper+segments
        for i in range(segments):
            j=(i+1)%segments
            faces.extend(((upper+i,lower+i,lower+j),(upper+i,lower+j,upper+j)))
    last=1+(rings-2)*segments
    for i in range(segments):
        j=(i+1)%segments;faces.append((bottom,last+j,last+i))
    vertices=np.asarray(local,dtype=np.float64)
    volume=sum(np.dot(vertices[a],np.cross(vertices[b],vertices[c]))/6 for a,b,c in faces)
    if volume<0:faces=[tuple(reversed(face)) for face in faces]
    return (vertices*size)@orient.T+center, tuple(faces)


def solid_triangles(source):
    if source.get('solid_shape','box')=='box':return 12
    segments=source.get('solid_segments',16);rings=max(3,segments//2)
    return 2*segments*(rings-1)


def decode_gray(part):
    grid = part['grid']
    if len(grid)!=3 or any(type(v) is not int or v < 1 for v in grid):
        raise ValueError('分区格数无效')
    n = math.prod(grid)
    if n > 65536:
        raise ValueError('一级分区超过现有65536格限制')
    raw = base64.b64decode(part['gray64'], validate=True)
    if len(raw)!=n*8:
        raise ValueError('灰度长度与格数不一致')
    gray = np.frombuffer(raw,dtype='<f8')
    if not np.isfinite(gray).all() or (gray<0).any() or (gray>1).any():
        raise ValueError('灰度须为0–1有限值')
    mask = base64.b64decode(part['mask'],validate=True)
    if len(mask)!=n or not np.isin(np.frombuffer(mask, dtype=np.uint8), (0, 1)).all():
        raise ValueError('显式筛选长度或数值无效')
    return gray, np.frombuffer(mask,dtype=np.uint8)


def gray_bytes(gray, mask):
    scaled = np.where(mask, gray, 0.0) * 255
    whole = np.floor(scaled)
    return (whole + ((scaled-whole)>=.5)).astype(np.uint8).tobytes()


def encoding(source):
    value = source.get('encoding', 'radial')
    if value not in ENCODINGS:
        raise ValueError('未知二级编码')
    return value


def direct_glyph(source):
    """满灰度文字直接复用轮廓挤出网格；其他灰度仍走 cell 尺寸采样。"""
    return source.get('kind') == 'glyph' and encoding(source) == 'solid' and source.get('gray') == 1


def validate_source(source, *, require_gray=True):
    if not isinstance(source,dict) or source.get('kind') not in ('weight','box','glyph') or not isinstance(source.get('id'),str) or not 1<=len(source['id'])<=200 or any(ord(c)<32 or c in '/\\' for c in source['id']):
        raise ValueError('生产内容身份无效')
    mode = encoding(source)
    if mode == 'solid' and source.get('kind') == 'box':
        raise ValueError('实心 cell 模式不包含框和包络壳；需要这些结构时请使用径向或二进制模式')
    if mode == 'solid':
        if source.get('solid_shape','box') not in ('box','ellipsoid'):
            raise ValueError('实心实体形状无效')
        if type(source.get('solid_segments',16)) is not int or not 4<=source.get('solid_segments',16)<=64:
            raise ValueError('椭球细分须为4–64的整数')
    if not isinstance(source.get('owner'),str) or not source['owner'] or not isinstance(source.get('topology_sha256'),str):
        raise ValueError('生产源归属或拓扑缺失')
    geometry=source['geometry']
    vector(geometry['size_abc_mm'],3,True)
    rotation(geometry['orientation_xyzw']);matrix(geometry['centers_matrix_mm'])
    ijk=source['ijk']
    if mode != 'solid' and not slice2.valid_ijk(ijk):
        raise ValueError('i/j/k 须为1–%d整数' % slice2.IJK_LIMIT)
    if source['kind']=='weight':
        if 'recipe' in source:
            # 配方形态：灰度由服务端 gray_eval 按一级统计计算，这里只校验配方。
            import gray_eval
            gray_eval.validate_recipe(source['recipe'])
            return source
        if not isinstance(source.get('parts'),list) or not source['parts']:
            raise ValueError('权重缺一级灰度')
        seen=set()
        for p in source['parts']:
            identity=(p['tensor'],p['name'])
            if any(not isinstance(s,str) for s in identity) or identity in seen:
                raise ValueError('一级分区身份无效或重复')
            seen.add(identity)
            grid=p['grid']
            if not isinstance(grid,list) or len(grid)!=3 or any(type(n) is not int or not 1<=n<=64 for n in grid) or math.prod(grid)>65536:
                raise ValueError('一级分区格数无效')
            if require_gray or 'gray64' in p:
                decode_gray(p)
            elif not valid_sha(p.get('gray_sha256')) or not valid_sha(source.get('gray_sha256')):
                raise ValueError('二级灰度指纹缺失或无效')
            vector(p['region']['min'],3);vector(p['region']['size'],3,True)
    else:
        g=source['gray']
        if type(g) not in (int,float) or not math.isfinite(g) or not 0<=g<=1:
            raise ValueError('实体灰度无效')
        matrix(source['matrix'])
        if not isinstance(source['shape_key'],str):
            raise ValueError('实体形状身份无效')
        if source['kind']=='glyph':
            vertices=np.asarray(source['vertices']);faces=np.asarray(source['faces'])
            if vertices.ndim!=2 or vertices.shape[1]!=3 or not len(vertices) or not np.isfinite(vertices).all() or faces.ndim!=2 or faces.shape[1]!=3 or not len(faces) or not np.issubdtype(faces.dtype,np.integer) or faces.min()<0 or faces.max()>=len(vertices):
                raise ValueError('字形三角网格无效')
            for contour in source['contours']:
                ring=np.asarray(contour)
                if ring.ndim!=2 or ring.shape[1]!=2 or len(ring)<3 or not np.isfinite(ring).all():
                    raise ValueError('字形轮廓无效')
    return source


def valid_sha(value):
    return isinstance(value,str) and len(value)==64 and all(c in '0123456789abcdef' for c in value)


def content_identity(source):
    """占用签名不含位置、朝向或 abc；结构形状和灰度改变则需重切。"""
    if source['kind']=='weight':
        parts=[]
        for p in source['parts']:
            sha=hashlib.sha256(gray_bytes(*decode_gray(p))).hexdigest() if 'gray64' in p else p['gray_sha256']
            parts.append({'tensor':p['tensor'],'name':p['name'],'grid':p['grid'],'region':p['region'],
                          'gray_sha256':sha,
                          'data_sha256':p.get('data_sha256'),'channel':p.get('channel')})
        payload={'parts':parts}
    else:
        payload={k:source[k] for k in ('gray','shape_key')}
        if source['kind']=='glyph':payload['contours']=source['contours']
    mode = encoding(source)
    recipe = {'radial': RECIPE, 'binary': BINARY_RECIPE, 'solid': SOLID_RECIPE}[mode]
    identity = {'recipe':recipe,'id':source['id'],'kind':source['kind'],
                'topology_sha256':source['topology_sha256'],**payload}
    if mode != 'solid':
        identity['ijk'] = source['ijk']
    return digest(identity)


def cell_centers(part, indices):
    grid=np.asarray(part['grid']);indices=np.asarray(indices)
    xyz=np.column_stack((indices//(grid[1]*grid[2]),indices//grid[2]%grid[1],indices%grid[2]))
    return np.asarray(part['region']['min'])+(xyz+.5)*np.asarray(part['region']['size'])/grid


def current_geometry(source):
    if source['kind']=='weight':
        g=source['geometry'];return matrix(g['centers_matrix_mm']), rotation(g['orientation_xyzw']), vector(g['size_abc_mm'],3,True)
    # 结构采样位置在对象局部坐标，后续用当前对象矩阵；abc 不改变已生成格数。
    return matrix(source['matrix']), rotation(source['geometry']['orientation_xyzw']), vector(source['geometry']['size_abc_mm'],3,True)


def clean_glyph_faces(vertices,faces):
    """去除共线点产生的零面积端盖面；保留全部非零小面。"""
    v=np.asarray(vertices,dtype=float);f=np.asarray(faces,dtype=int)
    triangles=v[f]
    keep=np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]),axis=1)>0
    return [tuple(face) for face in f[keep].tolist()]


def level1_meshes(source):
    """3MF 直接消费一级连续灰度，不调用二级离散化。"""
    if source['kind']!='weight':
        m=matrix(source['matrix'])
        vertices,faces=(CORNERS,TRIANGLES) if source['kind']=='box' else (source['vertices'],source['faces'])
        if source['kind']=='glyph':
            faces=clean_glyph_faces(vertices,faces)
            if not faces:raise ValueError('文字轮廓没有非零面积三角面')
        # 负行列式时翻面，保持封闭实体朝外。
        faces=[tuple(reversed(f)) for f in faces] if np.linalg.det(m)<0 else faces
        yield source['id'],transform(vertices,m),faces,float(source['gray']);return
    centers,orient,size=current_geometry(source)
    for part_index,p in enumerate(source['parts']):
        gray,mask=decode_gray(p)
        for i in np.flatnonzero(mask):
            pos=transform(cell_centers(p,[i]),centers)[0]
            vertices,faces=box_mesh(pos,size,orient)
            yield f'{source["id"]}:{part_index}:{int(i)}',vertices,faces,float(gray[i])


def sample_structure(source, tick=lambda *a:None):
    """框壳/字形切片：局部采样格中心判内。体素化误差显式记录，不是CAM仿真。"""
    m=matrix(source['matrix']);size=vector(source['geometry']['size_abc_mm'],3,True)
    vertices=CORNERS if source['kind']=='box' else np.asarray(source['vertices'])
    low,high=vertices.min(axis=0),vertices.max(axis=0)
    extent=high-low;lengths=np.linalg.norm(m[:3,:3],axis=0)*extent
    lengths_per_cell=lengths/size
    if not np.isfinite(lengths_per_cell).all() or any(n>100_000_000 for n in lengths_per_cell):
        raise ValueError('单个结构件采样超过当前100M个cell的运行保护上限')
    grid=np.maximum(1,np.ceil(lengths_per_cell)).astype(int)
    if math.prod(map(int,grid))>100_000_000:
        raise ValueError('单个结构件采样超过当前100M个cell的运行保护上限；请加大结构件采样尺寸')
    part={'name':'solid','tensor':source['id'],'grid':list(map(int,grid)),
          'region':{'min':low.tolist(),'size':extent.tolist()}}
    n=math.prod(part['grid'])
    for first in range(0,n,4096):
        indices=np.arange(first,min(first+4096,n));points=cell_centers(part,indices)
        keep=np.ones(len(indices),dtype=bool)
        if source['kind']=='glyph':
            # 字形挤出沿局部Z；用其原始轮廓做2D奇偶判内，洞保留。
            keep[:]=False
            for contour in source['contours']:
                ring=np.asarray(contour);inside=np.zeros(len(points),dtype=bool)
                for a,b in zip(ring,np.roll(ring,-1,axis=0)):
                    crossing=(a[1]>points[:,1])!=(b[1]>points[:,1])
                    if a[1]!=b[1]:inside ^= crossing & (points[:,0] < (b[0]-a[0])*(points[:,1]-a[1])/(b[1]-a[1])+a[0])
                keep ^= inside
        tick('结构采样',first,n)
        yield part, np.where(keep,source['gray'],0), indices


def occupied_points(source, header, path, tick=lambda *a:None):
    """读取已有bit流并还原占用中心；不重算灰度，不创建实体或三角面。"""
    ijk=header.get('ijk',header.get('sub'));n=math.prod(ijk);stride=(n+7)//8
    centers,orient,size=current_geometry(source)
    with Path(path).open('rb') as stream:
        for part_index,p in enumerate(header['pieces']):
            current=source['parts'][part_index] if source['kind']=='weight' else p
            stream.seek(p['offset']);cells=math.prod(p['grid'])
            for first in range(0,cells,256):
                count=min(256,cells-first);raw=stream.read(count*stride)
                if len(raw)!=count*stride:raise ValueError('二级bit文件截断')
                bits=np.unpackbits(np.frombuffer(raw,np.uint8).reshape(count,stride),axis=1)[:,:n]
                rows,indices=np.nonzero(bits)
                positions=transform(cell_centers(current,rows+first),centers)
                xyz=np.column_stack((indices//(ijk[1]*ijk[2]),indices//ijk[2]%ijk[1],indices%ijk[2]))
                offsets=((xyz+.5)/ijk-.5)*size
                positions+=offsets@orient.T
                tick('读取占用',first,cells)
                for row,bit,pos in zip(rows,indices,positions):
                    yield f'{source["id"]}:{part_index}:{int(first+row)}:{int(bit)}',pos


def occupied_meshes(source, header, path, tick=lambda *a:None):
    """径向／二进制几何出口：在共享中心点上包独立封闭长方体，不改变占用。"""
    _,orient,size=current_geometry(source);subsize=size/np.asarray(header.get('ijk',header.get('sub')))
    for ident,pos in occupied_points(source,header,path,tick):
        mesh,faces=box_mesh(pos,subsize,orient)
        yield ident,mesh,faces,1.0


def solid_meshes(source, header, path, tick=lambda *a:None):
    """实心 cell：读取尺寸字节；当前 a/b/c 与位姿只改变几何，不重切。"""
    centers,orient,size=current_geometry(source)
    with Path(path).open('rb') as stream:
        for part_index,p in enumerate(header['pieces']):
            current=source['parts'][part_index] if source['kind']=='weight' else p
            stream.seek(p['offset']);cells=math.prod(p['grid'])
            for first in range(0,cells,4096):
                count=min(4096,cells-first);raw=stream.read(count)
                if len(raw)!=count:raise ValueError('实心 cell 尺寸文件截断')
                scales=np.frombuffer(raw,dtype=np.uint8)
                for local in np.flatnonzero(scales):
                    index=first+int(local);scale=int(scales[local])/255
                    pos=transform(cell_centers(current,[index]),centers)[0]
                    if source.get('solid_shape','box')=='ellipsoid':
                        mesh,faces=ellipsoid_mesh(pos,size*scale,orient,source.get('solid_segments',16))
                    else:
                        mesh,faces=box_mesh(pos,size*scale,orient)
                    yield f'{source["id"]}:{part_index}:{index}',mesh,faces,scale
                tick('读取实心 cell',first,cells)
