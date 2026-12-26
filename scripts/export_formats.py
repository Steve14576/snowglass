"""公开格式的流式导出器。显化内聚到格式，几何算法共用 production_geometry。

3MF：一级几何＋连续体积灰度。OBJ/STL/STEP：已有二级占用的独立封闭实体。
PLY：同一二级占用的纯 XYZ 中心点，无面、无实体；全部格式都不隐式重切。
"""
from __future__ import annotations
import struct
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape
import numpy as np
import production_geometry as geometry

CORE='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
VOLUME='http://schemas.3mf.io/3dmanufacturing/volumetric/2022/01'
IMPLICIT='http://schemas.3mf.io/3dmanufacturing/implicit/2023/12'
GRAY_NS='https://snowglass.org/3mf/gray/1'


def numbers(values):
    return ' '.join(format(float(v),'.17g') for v in values)


def write_obj(path,meshes,tick,group='solid'):
    """group=source 只合并 OBJ 对象声明；顶点、面和独立闭合壳全部保留。"""
    if group not in ('source','solid'):raise ValueError('OBJ对象分组无效')
    count=0;vertex_base=1;current=None
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:
        f.write('# snowglass; units=mm; independent closed meshes; no fusion; object-group='+group+'\n')
        for item in meshes:
            ident,vertices,faces,gray=item[:4];owner=item[4] if len(item)>4 else ident
            if count%1024==0:tick(count)
            name=owner if group=='source' else ident
            if group=='solid' or name!=current:f.write('o '+name.replace(' ','_')+'\n');current=name
            f.writelines('v '+numbers(v)+'\n' for v in vertices)
            f.writelines('f '+' '.join(str(vertex_base+int(i)) for i in face)+'\n' for face in faces)
            vertex_base+=len(vertices);count+=1
    return count


def write_stl(path,meshes,tick):
    solids=0;facets=0
    with Path(path).open('xb') as f:
        f.write(b'snowglass independent secondary cells; mm'.ljust(80,b'\0'));f.write(struct.pack('<I',0))
        for ident,vertices,faces,gray in meshes:
            if solids%1024==0:tick(solids)
            for face in faces:
                triangle=vertices[list(face)];normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0]);length=np.linalg.norm(normal)
                if length==0:raise ValueError('退化三角面，停止导出')
                normal/=length;f.write(struct.pack('<12fH',*normal,*triangle.ravel(),0));facets+=1
                if facets>0xffffffff:raise ValueError('STL三角面数超出32位格式上限，请缩小导出范围')
            solids+=1
        f.seek(80);f.write(struct.pack('<I',facets))
    return solids


def step_number(value):
    mantissa, marker, exponent = format(float(value), '.17g').upper().partition('E')
    if '.' not in mantissa:
        mantissa += '.'
    return mantissa + marker + exponent


def write_step(path,meshes,tick):
    """ISO 10303-21 / AP214：每个输入网格独立 FACETED_BREP，不伪装改后缀。"""
    count=0;entity=20
    with tempfile.TemporaryFile(mode='w+t',encoding='ascii') as refs,Path(path).open('x',encoding='ascii',newline='\n') as f:
        f.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('snowglass independent subcells; mm'),'2;1');\nFILE_NAME('snowglass.step','',('snowglass'),('snowglass'),'snowglass','snowglass','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n")
        f.write("#1=APPLICATION_CONTEXT('automotive design');\n#2=APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#1);\n#3=PRODUCT_CONTEXT('',#1,'mechanical');\n#4=PRODUCT('snowglass','snowglass','',(#3));\n#5=PRODUCT_DEFINITION_FORMATION('','',#4);\n#6=PRODUCT_DEFINITION_CONTEXT('part definition',#1,'design');\n#7=PRODUCT_DEFINITION('design','',#5,#6);\n#8=PRODUCT_DEFINITION_SHAPE('','',#7);\n")
        f.write("#10=(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.));\n#11=(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.));\n#12=(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT());\n#13=UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-9),#10,'distance_accuracy_value','');\n#14=(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#13)) GLOBAL_UNIT_ASSIGNED_CONTEXT((#10,#11,#12)) REPRESENTATION_CONTEXT('',''));\n")
        def add(text):
            nonlocal entity
            n=entity;entity+=1;f.write(f'#{n}={text};\n');return n
        for ident,vertices,faces,gray in meshes:
            if count%512==0:tick(count)
            points=[add("CARTESIAN_POINT('',("+','.join(step_number(x) for x in v)+"))") for v in vertices]
            bounds=[]
            # 共面两三角面合成面仅发生在同一个subcell内部，不跨实体融合。
            polygons=geometry.QUADS if len(vertices)==8 and tuple(map(tuple,faces))==geometry.TRIANGLES else faces
            for face in polygons:
                loop=add("POLY_LOOP('',("+','.join('#'+str(points[int(i)]) for i in face)+"))")
                bound=add(f"FACE_OUTER_BOUND('',#{loop},.T.)")
                a,b,c=vertices[list(face[:3])]
                tangent=b-a;tangent/=np.linalg.norm(tangent)
                normal=np.cross(tangent,c-a);normal/=np.linalg.norm(normal)
                axis=add("DIRECTION('',("+','.join(step_number(x) for x in normal)+"))")
                ref=add("DIRECTION('',("+','.join(step_number(x) for x in tangent)+"))")
                placement=add(f"AXIS2_PLACEMENT_3D('',#{points[int(face[0])]},#{axis},#{ref})")
                plane=add(f"PLANE('',#{placement})")
                bounds.append(add(f"FACE_SURFACE('',(#{bound}),#{plane},.T.)"))
            shell=add("CLOSED_SHELL('',("+','.join('#'+str(i) for i in bounds)+"))")
            name=ident.encode('ascii','backslashreplace').decode().replace("'","''")
            solid=add(f"FACETED_BREP('{name}',#{shell})")
            refs.write((', ' if count else '')+'#'+str(solid));count+=1
        if not count:raise ValueError('没有占用实体，不生成空STEP')
        representation=entity;entity+=1
        f.write(f"#{representation}=FACETED_BREP_SHAPE_REPRESENTATION('',(")
        refs.seek(0)
        for chunk in iter(lambda:refs.read(65536),''):f.write(chunk)
        f.write(f"),#14);\n#{entity}=SHAPE_DEFINITION_REPRESENTATION(#8,#{representation});\nENDSEC;\nEND-ISO-10303-21;\n")
    return count


def write_ply(path,points,tick):
    """ASCII 纯点 PLY；固定宽度点数栏在流式写完后回填，不暂存整份点云。"""
    count=0
    with Path(path).open('x',encoding='ascii',newline='\n') as f:
        f.write('ply\nformat ascii 1.0\ncomment units mm\ncomment axis right-handed Z-up\n')
        offset=f.tell();f.write('element vertex '+' '*20+'\nproperty float x\nproperty float y\nproperty float z\nend_header\n')
        for ident,point in points:
            if count%4096==0:tick(count)
            f.write(numbers(point)+'\n');count+=1
        if not count:raise ValueError('没有占用点，不生成空PLY')
        f.seek(offset);f.write('element vertex '+str(count).ljust(20))
    return count


def write_3mf(path,meshes,tick):
    """OPC包，Volumetric＋Implicit常量函数保存每实体完整双精度灰度。"""
    count=0
    with tempfile.TemporaryFile(mode='w+t',encoding='utf-8') as build,zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,allowZip64=True) as package:
        package.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        package.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        with package.open('3D/3dmodel.model','w',force_zip64=True) as stream:
            def xml(s):stream.write(s.encode('utf-8'))
            xml(f'<?xml version="1.0" encoding="UTF-8"?><model xmlns="{CORE}" xmlns:v="{VOLUME}" xmlns:i="{IMPLICIT}" xmlns:sg="{GRAY_NS}" unit="millimeter" xml:lang="en-US" requiredextensions="v i"><metadata name="Title">snowglass level1 grayscale solids</metadata><resources>')
            for ident,vertices,faces,gray in meshes:
                if count%512==0:tick(count)
                fid,vid,oid=count*3+1,count*3+2,count*3+3
                xml(f'<i:implicitfunction id="{fid}"><i:in/><i:constant identifier="g" value="{gray:.17g}"><i:out><i:scalar identifier="value"/></i:out></i:constant><i:out><i:scalarref identifier="gray" ref="g.value"/></i:out></i:implicitfunction><v:volumedata id="{vid}"><v:property name="sg:gray" functionid="{fid}" channel="gray" required="true"/></v:volumedata>')
                xml(f'<object id="{oid}" type="model" name="{escape(ident,{chr(34):"&quot;"})}"><mesh v:volumeid="{vid}"><vertices>')
                for x,y,z in vertices:xml(f'<vertex x="{x:.17g}" y="{y:.17g}" z="{z:.17g}"/>')
                xml('</vertices><triangles>')
                for a,b,c in faces:xml(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
                xml('</triangles></mesh></object>');build.write(f'<item objectid="{oid}"/>');count+=1
            xml('</resources><build>');build.seek(0)
            for chunk in iter(lambda:build.read(65536),''):xml(chunk)
            xml('</build></model>')
    if not count:raise ValueError('没有一级实体，不生成空3MF')
    return count


WRITERS={'3mf':write_3mf,'ply':write_ply,'obj':write_obj,'stl':write_stl,'step':write_step}
