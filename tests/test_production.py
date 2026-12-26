# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0", "threadpoolctl>=3,<4", "psutil>=6,<8", "lib3mf==2.5.0", "cadquery-ocp-novtk==8.0.1.1.0", "playwright>=1.50,<2"]
# ///
"""完整生产链路的小数据验收：二级版本缓存、独立实体、纯点 PLY 与真实页面解析。

仅使用临时工程与合成灰度，不读取真实权重、不覆盖已有用户缓存。
"""
import base64
import copy
import hashlib
import json
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import production_geometry as g
import secondary_cache as cache
import gray_eval
import export_formats as formats
from production_jobs import ProductionJobs
import projects
import serve_editor as web


def run_server(project):
    state=web.ProjectState();state.project=project;state.production.export_root=project.dir/'exports'
    jobs=web.Jobs(project.dir/'job-store');downloads=web.Downloads(project.dir)
    def handler(*args,**kwargs):
        return web.Handler(*args,bundle=web.BUNDLE,jobs=jobs,port=server.server_port,state=state,downloads=downloads,**kwargs)
    server=web.ThreadingHTTPServer(('127.0.0.1',0),handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    return server,thread,state,jobs.token


def request(base,path,body=None,token=None):
    headers={'Content-Type':'application/json','X-Snowglass-Token':token or ''} if body is not None else {}
    req=Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    with urlopen(req,timeout=10) as r:return r.read()


def compact(source):
    source=copy.deepcopy(source);all_gray=b''
    for part in source['parts']:
        raw=g.gray_bytes(*g.decode_gray(part));all_gray+=raw
        part['gray_sha256']=hashlib.sha256(raw).hexdigest();part.pop('gray64');part.pop('mask')
    source['gray_sha256']=hashlib.sha256(all_gray).hexdigest()
    return source


def fixture_source(sha='test-topo'):
    geometry={'size_abc_mm':[.02,.04,.06],'orientation_xyzw':[0,0,0,1],
              'centers_matrix_mm':np.eye(4).flatten(order='F').tolist()}
    gray=np.array([0,.123456789,.5,1],dtype='<f8')
    return {'id':'A','owner':'A','kind':'weight','topology_sha256':sha,'ijk':[2,2,2],
            'geometry':geometry,'parts':[{'name':'main','tensor':'text:a.weight','grid':[2,1,2],
            'region':{'min':[-.5,-.5,-.5],'size':[1,1,1]},'gray64':base64.b64encode(gray.tobytes()).decode(),
            'mask':base64.b64encode(bytes([1,1,1,1])).decode(),'data_sha256':'test-data','channel':'full'}]}


def fixture_box(sha='test-topo'):
    s=fixture_source(sha);s.update({'id':'A:frame:0','kind':'box','gray':.5,'shape_key':'frame:.02',
      'matrix':np.diag([.02,.04,.02,1]).flatten(order='F').tolist()});s.pop('parts')
    s['geometry']['size_abc_mm']=[.02,.02,.02];return s


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        (self.root/'topology.json').write_text('{"blocks":[{"id":"A"}]}',encoding='utf-8')
        self.sha=cache.sha(self.root/'topology.json');self.source=fixture_source(self.sha)
        self.project=SimpleNamespace(dir=self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_cache_roundtrip_and_abc_reuses_without_mutation(self):
        cache.write_source(self.root,self.source)
        header,path=cache.resolve(self.root,self.source);original=path.read_bytes()
        meshes=list(g.occupied_meshes(self.source,header,path))
        self.assertEqual(len(meshes),header['subcells_on'])
        changed=copy.deepcopy(self.source);changed['geometry']['size_abc_mm']=[.03,.05,.08]
        self.assertEqual(g.content_identity(changed),g.content_identity(self.source))
        self.assertTrue(cache.write_source(self.root,changed)['reused'])
        self.assertEqual(path.read_bytes(),original)
        vertices=list(g.occupied_meshes(changed,header,path))[0][1]
        np.testing.assert_allclose(vertices.max(axis=0)-vertices.min(axis=0),[.015,.025,.04])

    def test_binary_cache_uses_same_positions_without_replacing_radial(self):
        cache.write_source(self.root,self.source);radial_signature=g.content_identity(self.source)
        radial_header,radial_path=cache.resolve(self.root,self.source)
        binary=copy.deepcopy(self.source);binary['encoding']='binary'
        cache.write_source(self.root,binary);binary_header,binary_path=cache.resolve(self.root,binary)
        self.assertNotEqual(radial_signature,g.content_identity(binary))
        self.assertNotEqual(radial_path,binary_path)
        self.assertEqual(binary_header['encoding'],'binary')
        self.assertEqual(len(list(g.occupied_points(binary,binary_header,binary_path))),binary_header['subcells_on'])
        self.assertEqual(cache.explicit_entry(self.root,'A',radial_signature,self.sha)['encoding'],'radial')
        self.assertEqual(cache.explicit_entry(self.root,'A',g.content_identity(binary),self.sha,'binary')['encoding'],'binary')
        listed=cache.listing(self.root)['sources']
        self.assertEqual([(e['encoding'],e['id']) for e in listed],[('binary','A'),('radial','A')])

    def test_solid_cache_scales_cells_and_reuses_abc_and_ijk(self):
        source=copy.deepcopy(self.source);source['encoding']='solid'
        cache.write_source(self.root,source);header,path=cache.resolve(self.root,source)
        self.assertEqual(header['schema'],'snowglass.slice2-solid.v1')
        self.assertEqual(header['bytes'],4)
        self.assertEqual(header['solids_on'],3)
        meshes=list(g.solid_meshes(source,header,path))
        self.assertEqual(len(meshes),3)
        expected=[31/255,128/255,1.0]
        for (_,vertices,_,scale),ratio in zip(meshes,expected):
            self.assertEqual(scale,ratio)
            np.testing.assert_allclose(vertices.max(axis=0)-vertices.min(axis=0),np.array([.02,.04,.06])*ratio)
        changed=copy.deepcopy(source);changed['ijk']=[9,9,9];changed['geometry']['size_abc_mm']=[.03,.05,.08]
        self.assertEqual(g.content_identity(changed),g.content_identity(source))
        self.assertTrue(cache.write_source(self.root,changed)['reused'])
        np.testing.assert_allclose(list(g.solid_meshes(changed,header,path))[-1][1].max(axis=0)-list(g.solid_meshes(changed,header,path))[-1][1].min(axis=0),[.03,.05,.08])
        with self.assertRaises(ValueError):cache.write_source(self.root,{**fixture_box(self.sha),'encoding':'solid'})

    def test_solid_glyph_size_cells_and_obj_layout(self):
        source=fixture_box(self.sha);source.update({'id':'label-1','kind':'glyph','encoding':'solid','gray':.5,'shape_key':'O',
          'vertices':g.CORNERS.tolist(),'faces':[list(f) for f in g.TRIANGLES],
          'contours':[[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]],[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]],
          'matrix':np.diag([.08,.08,.02,1]).flatten(order='F').tolist()})
        cache.write_source(self.root,source);header,path=cache.resolve(self.root,source)
        self.assertEqual(header['schema'],'snowglass.slice2-solid.v1')
        self.assertEqual(header['pieces'][0]['grid'],[4,4,1])
        self.assertEqual(header['cells'],16);self.assertEqual(header['solids_on'],12)
        meshes=list(g.solid_meshes(source,header,path));self.assertEqual(len(meshes),12)
        self.assertTrue(all(scale==128/255 for *_,scale in meshes))
        for _,vertices,_,_ in meshes:
            np.testing.assert_allclose(vertices.max(axis=0)-vertices.min(axis=0),np.array([.02,.02,.02])*128/255)
        jobs=ProductionJobs(export_root=self.root/'exports')
        ident=jobs.prepare(self.project,{'action':'export','format':'obj','topology_sha256':self.sha,'source_ids':['label-1'],'document':{},'sources':[source]})['id']
        self.assertEqual(jobs.plan(ident)['solids'],12);jobs.run(jobs.jobs[ident]);status=jobs.status(ident);self.assertEqual(status['state'],'complete',status)
        target=Path(status['result']['directory']);manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
        span=manifest['source_spans'][0];self.assertEqual(span['kind'],'glyph');self.assertEqual(span['piece_layout'],header['pieces'])
        with zipfile.ZipFile(target/'delivery.zip') as package:self.assertIn(span['scales'],package.namelist())

    def test_full_gray_glyph_exports_outline_without_cell_cache(self):
        source=fixture_box(self.sha);source.update({'id':'label-1','kind':'glyph','encoding':'solid','gray':1,'shape_key':'O',
          'vertices':g.CORNERS.tolist()+[[0,0,0],[1,0,0],[2,0,0]],'faces':[list(f) for f in g.TRIANGLES]+[[8,9,10]],
          'contours':[[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]],[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]],
          'matrix':np.diag([.08,.08,.02,1]).flatten(order='F').tolist()})
        jobs=ProductionJobs(export_root=self.root/'exports')
        ident=jobs.prepare(self.project,{'action':'export','format':'obj','topology_sha256':self.sha,'source_ids':['label-1'],'document':{},'sources':[source]})['id']
        # 不创建任何 l2-solid 文字缓存，满灰度也必须能直接按轮廓导出。
        estimate=jobs.plan(ident)
        self.assertEqual(estimate['solids'],1);self.assertEqual(estimate['direct_glyphs'],1)
        jobs.run(jobs.jobs[ident]);status=jobs.status(ident);self.assertEqual(status['state'],'complete',status)
        target=Path(status['result']['directory']);manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['geometry_policy'],'glyph-outline+scaled-cell-solids')
        span=manifest['source_spans'][0]
        self.assertEqual(span['representation'],'glyph-outline-extruded');self.assertNotIn('scales',span)
        lines=(target/manifest['file']).read_text(encoding='utf-8').splitlines()
        self.assertEqual(sum(line.startswith('o ') for line in lines),1)
        self.assertEqual(sum(line.startswith('f ') for line in lines),12)
        with zipfile.ZipFile(target/'delivery.zip') as package:
            self.assertFalse(any(name.startswith('scales/') for name in package.namelist()))
        # 共线点构成的零面积面不进入 STL；其余12个面原样保留，法线可计算。
        stl=self.root/'outline.stl'
        self.assertEqual(formats.write_stl(stl,geom.level1_meshes(source),lambda n:None),1)
        self.assertEqual(stl.stat().st_size,84+12*50)

    def test_full_gray_glyph_outline_cache_slice_and_http_match(self):
        source=fixture_box(self.sha);source.update({'id':'label-1','kind':'glyph','encoding':'solid','gray':1,'shape_key':'O',
          'vertices':g.CORNERS.tolist(),'faces':[list(f) for f in g.TRIANGLES],
          'contours':[[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]],[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]],
          'matrix':np.diag([.08,.08,.02,1]).flatten(order='F').tolist()})
        jobs=ProductionJobs(export_root=self.root/'exports')
        ident=jobs.prepare(self.project,{'action':'slice2','format':None,'topology_sha256':self.sha,'source_ids':['label-1'],'document':{},'sources':[source]})['id']
        jobs.plan(ident);jobs.run(jobs.jobs[ident]);status=jobs.status(ident)
        self.assertEqual(status['state'],'complete',status)
        self.assertEqual(status['result']['versions'][0]['representation'],'glyph-outline-extruded')
        self.assertTrue(cache.write_direct_glyph(self.root,source)['reused'])
        entry=cache.matching_entry(self.root,source)
        self.assertEqual(entry['header']['schema'],'snowglass.glyph-outline.v1');self.assertEqual(entry['on'],1)
        listed=cache.listing(self.root)['sources']
        self.assertEqual(len(listed),1);self.assertEqual(listed[0]['header']['representation'],'glyph-outline-extruded')
        self.assertFalse((self.root/'blocks/l2-solid').exists())
        mesh=json.loads((self.root/entry['bin_url'].removeprefix('/p/')).read_text(encoding='utf-8'))
        self.assertEqual(len(mesh['vertices']),8);self.assertEqual(len(mesh['faces']),12)
        explicit=cache.explicit_entry(self.root,'label-1',entry['source_signature'],self.sha,'solid','glyph-outline-extruded')
        self.assertEqual(explicit['header']['bin_sha256'],entry['header']['bin_sha256'])
        project=projects.Project(self.root);project.save();server,thread,state,token=run_server(project);base='http://127.0.0.1:'+str(server.server_port)
        try:
            found=json.loads(request(base,'/api/production/match',{**source,'project_dir':str(self.root)},token))['entry']
            self.assertEqual(found['header']['representation'],'glyph-outline-extruded')
            raw=request(base,found['bin_url']);self.assertEqual(hashlib.sha256(raw).hexdigest(),found['header']['bin_sha256'])
            self.assertEqual(json.loads(raw)['faces'],mesh['faces'])
        finally:
            server.shutdown();server.server_close();thread.join(timeout=3)

    def test_solid_obj_export_and_ply_rejection(self):
        source=copy.deepcopy(self.source);source['encoding']='solid'
        jobs=ProductionJobs(export_root=self.root/'exports')
        rejected=jobs.prepare(self.project,{'action':'export','format':'ply','topology_sha256':self.sha,'source_ids':['A'],'document':{},'sources':[source]})['id']
        cache.write_source(self.root,source)
        with self.assertRaisesRegex(ValueError,'纯点 PLY'):jobs.plan(rejected)
        ident=jobs.prepare(self.project,{'action':'export','format':'obj','obj_group':'solid','topology_sha256':self.sha,'source_ids':['A'],'document':{},'sources':[source]})['id']
        self.assertEqual(jobs.plan(ident)['solids'],3)
        jobs.run(jobs.jobs[ident]);status=jobs.status(ident);self.assertEqual(status['state'],'complete',status)
        target=Path(status['result']['directory'])
        manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['geometry_policy'],'scaled-cell-solids')
        self.assertEqual(manifest['source_spans'][0]['encoding'],'solid')
        with zipfile.ZipFile(target/'delivery.zip') as package:
            self.assertIn(manifest['source_spans'][0]['scales'],package.namelist())
        lines=(target/manifest['file']).read_text(encoding='utf-8').splitlines()
        self.assertEqual(sum(line.startswith('o ') for line in lines),3)
        self.assertEqual(sum(line.startswith('f ') for line in lines),36)

    def test_solid_ellipsoid_closed_envelope_and_shape_reuse(self):
        box=copy.deepcopy(self.source);box['encoding']='solid';cache.write_source(self.root,box)
        ellipsoid=copy.deepcopy(box);ellipsoid.update(solid_shape='ellipsoid',solid_segments=8)
        self.assertEqual(g.content_identity(ellipsoid),g.content_identity(box))
        self.assertTrue(cache.write_source(self.root,ellipsoid)['reused'])
        header,path=cache.resolve(self.root,ellipsoid);meshes=list(g.solid_meshes(ellipsoid,header,path))
        self.assertEqual(len(meshes),3);self.assertEqual(g.solid_triangles(ellipsoid),48)
        _,vertices,faces,_=meshes[-1]
        np.testing.assert_allclose(vertices.max(axis=0)-vertices.min(axis=0),[.02,.04,.06],atol=1e-12)
        self.assertEqual(len(faces),48)
        edges={}
        volume=0.0
        for face in faces:
            triangle=vertices[list(face)];volume+=np.dot(triangle[0],np.cross(triangle[1],triangle[2]))/6
            self.assertGreater(np.linalg.norm(np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0])),0)
            for a,b in zip(face,(*face[1:],face[0])):
                key=tuple(sorted((a,b)));count,direction=edges.get(key,(0,0));edges[key]=(count+1,direction+(1 if (a,b)==key else -1))
        self.assertTrue(all(count==2 and direction==0 for count,direction in edges.values()))
        self.assertGreater(volume,0)
        obj=self.root/'ellipsoid.obj';stl=self.root/'ellipsoid.stl'
        self.assertEqual(formats.write_obj(obj,iter(meshes),lambda n:None),3)
        self.assertEqual(formats.write_stl(stl,iter(meshes),lambda n:None),3)
        self.assertEqual(sum(line.startswith('f ') for line in obj.read_text().splitlines()),3*48)
        self.assertEqual(stl.stat().st_size,84+3*48*50)
        jobs=ProductionJobs(export_root=self.root/'exports')
        ident=jobs.prepare(self.project,{'action':'export','format':'stl','topology_sha256':self.sha,'source_ids':['A'],'document':{},'sources':[ellipsoid]})['id']
        estimate=jobs.plan(ident)
        self.assertEqual(estimate['triangles_per_solid'],48)
        self.assertEqual(estimate['bytes'],stl.stat().st_size)

    def test_ijk_and_gray_versions_do_not_overwrite(self):
        cache.write_source(self.root,self.source);h,old=cache.resolve(self.root,self.source);original=old.read_bytes()
        changed=copy.deepcopy(self.source);changed['ijk']=[3,2,2]
        with self.assertRaises(ValueError):cache.resolve(self.root,changed)
        cache.write_source(self.root,changed);_,new=cache.resolve(self.root,changed)
        self.assertNotEqual(old,new);self.assertEqual(old.read_bytes(),original)
        changed['parts'][0]['gray64']=base64.b64encode(np.array([1,1,1,1],'<f8').tobytes()).decode()
        with self.assertRaises(ValueError):cache.resolve(self.root,changed)

    def test_structural_slice_and_zero_preservation(self):
        source=fixture_box(self.sha);cache.write_source(self.root,source);h,path=cache.resolve(self.root,source)
        self.assertEqual(h['cells'],2);self.assertEqual(h['subcells_on'],8)
        self.assertEqual(len(list(g.occupied_meshes(source,h,path))),8)
        zero=copy.deepcopy(source);zero['gray']=0;cache.write_source(self.root,zero)
        h,p=cache.resolve(self.root,zero);self.assertEqual(h['subcells_on'],0)
        self.assertEqual(len(list(g.occupied_meshes(zero,h,p))),0)

    def test_glyph_hole_is_not_filled(self):
        source=fixture_box(self.sha);source.update({'id':'label-1','kind':'glyph','gray':1,'shape_key':'O',
          'vertices':g.CORNERS.tolist(),'faces':[list(f) for f in g.TRIANGLES],
          'contours':[[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]],[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]],
          'matrix':np.diag([.08,.08,.02,1]).flatten(order='F').tolist()})
        cache.write_source(self.root,source);h,p=cache.resolve(self.root,source)
        self.assertEqual(h['cells'],16)
        self.assertEqual(h['subcells_on'],12*8)

    def test_3mf_keeps_continuous_gray_and_sdk_reads(self):
        target=self.root/'model.3mf';formats.write_3mf(target,g.level1_meshes(self.source),lambda n:None)
        with zipfile.ZipFile(target) as z:
            self.assertEqual(z.testzip(),None);root=ET.fromstring(z.read('3D/3dmodel.model'))
        constants=root.findall('.//{'+formats.IMPLICIT+'}constant')
        self.assertEqual([float(c.attrib['value']) for c in constants],[0,.123456789,.5,1])
        self.assertEqual(root.attrib['requiredextensions'],'v i')
        self.assertEqual(len(root.findall('.//{'+formats.VOLUME+'}property')),4)
        import lib3mf
        wrapper=lib3mf.get_wrapper();model=wrapper.CreateModel();reader=model.QueryReader('3mf');reader.ReadFromFile(str(target))
        meshes=model.GetMeshObjects();self.assertEqual(meshes.Count(),4)
        while meshes.MoveNext():self.assertEqual(meshes.GetCurrentMeshObject().GetVolumeData().GetPropertyCount(),1)

    def occupied(self):
        cache.write_source(self.root,self.source);header,path=cache.resolve(self.root,self.source)
        return lambda:g.occupied_meshes(self.source,header,path),header['subcells_on']

    def test_obj_and_stl_same_subcells_not_fused(self):
        meshes,count=self.occupied();obj=self.root/'model.obj';grouped=self.root/'grouped.obj';stl=self.root/'model.stl'
        self.assertEqual(formats.write_obj(obj,meshes(),lambda n:None),count)
        self.assertEqual(formats.write_obj(grouped,((*item,self.source['id']) for item in meshes()),lambda n:None,group='source'),count)
        self.assertEqual(formats.write_stl(stl,meshes(),lambda n:None),count)
        lines=obj.read_text().splitlines();self.assertEqual(sum(l.startswith('o ') for l in lines),count)
        self.assertEqual(sum(l.startswith('f ') for l in lines),count*12)
        grouped_lines=grouped.read_text().splitlines();self.assertEqual(sum(l.startswith('o ') for l in grouped_lines),1)
        self.assertEqual(sum(l.startswith('f ') for l in grouped_lines),count*12)
        self.assertEqual([l for l in lines if l.startswith(('v ','f '))],[l for l in grouped_lines if l.startswith(('v ','f '))])
        self.assertEqual(stl.stat().st_size,84+600*count)
        triangles=np.frombuffer(stl.read_bytes()[84:],dtype=np.dtype([('normal','<f4',(3,)),('v','<f4',(3,3)),('a','<u2')]))['v']
        vertices=np.array([[float(n) for n in l.split()[1:]] for l in lines if l.startswith('v ')])
        np.testing.assert_allclose(triangles.reshape(-1,3).min(axis=0),vertices.min(axis=0),atol=1e-7)
        np.testing.assert_allclose(triangles.reshape(-1,3).max(axis=0),vertices.max(axis=0),atol=1e-7)

    def test_ply_is_pure_xyz_and_matches_occupancy_without_cache_mutation(self):
        cache.write_source(self.root,self.source);header,path=cache.resolve(self.root,self.source)
        before=path.read_bytes();target=self.root/'model.ply'
        points=lambda:g.occupied_points(self.source,header,path)
        self.assertEqual(formats.write_ply(target,points(),lambda n:None),13)
        lines=target.read_text(encoding='ascii').splitlines();end=lines.index('end_header')
        header_text=lines[:end]
        self.assertIn('comment units mm',header_text)
        self.assertIn('comment axis right-handed Z-up',header_text)
        self.assertEqual(next(x for x in header_text if x.startswith('element vertex ')).split()[-1].strip(),'13')
        self.assertFalse(any(x.startswith('element face ') for x in header_text))
        actual=np.array([[float(v) for v in line.split()] for line in lines[end+1:]])
        # 第一个占用来自灰度非零的第一个 cell 的径向序列首格，坐标可独立手算。
        np.testing.assert_allclose(actual[0],[-.255,-.01,.235],rtol=0,atol=1e-12)
        meshes=list(g.occupied_meshes(self.source,header,path))
        np.testing.assert_allclose(actual,np.array([v.mean(axis=0) for _,v,_,_ in meshes]),rtol=0,atol=1e-12)
        self.assertEqual(path.read_bytes(),before)
        with self.assertRaises(ValueError):
            zero=copy.deepcopy(self.source);zero['parts'][0]['gray64']=base64.b64encode(np.zeros(4,'<f8').tobytes()).decode()
            cache.write_source(self.root,zero);h,p=cache.resolve(self.root,zero)
            formats.write_ply(self.root/'empty.ply',g.occupied_points(zero,h,p),lambda n:None)

    def test_step_reader_recognizes_independent_closed_solids(self):
        meshes,count=self.occupied();target=self.root/'model.step';formats.write_step(target,meshes(),lambda n:None)
        from OCP.STEPControl import STEPControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_SOLID
        from OCP.BRepCheck import BRepCheck_Analyzer
        reader=STEPControl_Reader();self.assertEqual(reader.ReadFile(str(target)),IFSelect_RetDone)
        reader.TransferRoots();shape=reader.OneShape();explorer=TopExp_Explorer(shape,TopAbs_SOLID);solids=0
        while explorer.More():
            self.assertTrue(BRepCheck_Analyzer(explorer.Current()).IsValid());solids+=1;explorer.Next()
        self.assertEqual(solids,count)

    def prepared(self,action='slice2',format_=None):
        jobs=ProductionJobs(export_root=self.root/'exports');ident=jobs.prepare(self.project,{'action':action,'format':format_,'topology_sha256':self.sha,'source_ids':['A'],'document':{},'scope':'selected'})['id']
        jobs.upload(ident,self.source);return jobs,ident

    def test_prepare_freezes_all_sources_in_single_request(self):
        # 对齐一级：一次请求冻结全部内容源；非法源跳过并报告（不劫持批量），全坏才拒绝。
        box=fixture_box(self.sha)
        jobs=ProductionJobs(export_root=self.root/'exports')
        ident=jobs.prepare(self.project,{'action':'slice2','format':None,'topology_sha256':self.sha,
            'source_ids':['A','A:frame:0'],'document':{},'scope':'selected','sources':[self.source,box]})['id']
        status=jobs.status(ident)
        self.assertEqual((status['completed'],status['total']),(2,2))
        estimate=jobs.plan(ident)
        self.assertEqual(estimate['sources'],2)
        self.assertEqual(estimate['missing_count'],0)
        # 非法源被跳过并逐源报告；合法源照常冻结成任务。
        jobs2=ProductionJobs(export_root=self.root/'exports')
        bad=dict(box);bad['id']='B';bad['ijk']='不是列表'
        ident2=jobs2.prepare(self.project,{'action':'slice2','format':None,'topology_sha256':self.sha,
            'source_ids':['A','A:frame:0','B'],'document':{},'scope':'selected','sources':[self.source,box,bad]})['id']
        status2=jobs2.status(ident2)
        self.assertEqual(status2['total'],2)
        self.assertEqual(len(status2['rejected']),1)
        self.assertIn('B',status2['rejected'][0]['id'])
        # 全部源非法才整体拒绝，不建半成品任务。
        before=set((self.root/'cache/production').iterdir())
        with self.assertRaises(ValueError):
            jobs2.prepare(self.project,{'action':'slice2','format':None,'topology_sha256':self.sha,
                'source_ids':['B','C'],'document':{},'scope':'selected','sources':[bad]})
        self.assertEqual(set((self.root/'cache/production').iterdir()),before)

    def test_export_requires_l2_and_never_slices(self):
        jobs,id_=self.prepared('export','stl')
        with self.assertRaises(ValueError):jobs.plan(id_)
        cache.write_source(self.root,self.source);jobs.plan(id_)
        before={str(p):cache.sha(p) for p in (self.root/'blocks').rglob('*') if p.is_file()}
        with patch.object(cache,'write_source',side_effect=AssertionError('导出不得切片')):
            jobs.run(jobs.jobs[id_])
        status=jobs.status(id_);self.assertEqual(status['state'],'complete',status)
        after={str(p):cache.sha(p) for p in (self.root/'blocks').rglob('*') if p.is_file()};self.assertEqual(before,after)
        target=Path(status['result']['directory']);self.assertTrue((target/'complete.json').exists())
        with zipfile.ZipFile(target/'delivery.zip') as package:
            manifest=json.loads(package.read('manifest.json'));bit=manifest['source_spans'][0]['bits']
            self.assertEqual(set(package.namelist()),{manifest['file'],'manifest.json','layout.json',bit})
            self.assertEqual(hashlib.sha256(package.read(bit)).hexdigest(),manifest['source_spans'][0]['bin_sha256'])

    def test_cancel_and_recovery_do_not_autorun(self):
        jobs,id_=self.prepared();jobs.plan(id_);jobs.cancel(id_)
        self.assertEqual(jobs.status(id_)['state'],'cancelled')
        recovered=ProductionJobs(export_root=self.root/'exports');recovered.recover(self.project);self.assertEqual(recovered.status(id_)['state'],'cancelled')
        self.assertFalse((self.root/'blocks').exists())

    def test_pre_v3_files_are_ignored_entirely(self):
        # 2026-12-02 重写拍板：存量 v1/v2 产物一律不认；根目录旧文件不影响匹配与盘点。
        legacy_dir=self.root/'blocks';legacy_dir.mkdir()
        (legacy_dir/'A.l2.json').write_text('{"schema":"snowglass.slice2.v1"}',encoding='utf-8')
        self.assertIsNone(cache.matching_entry(self.root,compact(self.source)))
        self.assertEqual(cache.listing(self.root)['sources'],[])
        cache.write_source(self.root,self.source)
        listed=cache.listing(self.root)['sources'];self.assertEqual([s['id'] for s in listed],['A'])
        self.assertTrue(all(s['header']['schema']=='snowglass.slice2.v3' for s in listed))

    def test_copy_preserves_l2_but_not_export_links(self):
        project=projects.Project(self.root);project.doc={'exports':[{'id':'old'}]};project.save()
        cache.write_source(self.root,self.source)
        with patch.object(projects,'PROJECTS',self.root/'copies'):
            copy_=projects.save_as(project,'copy',None)
        original=cache.resolve(self.root,self.source)[1];copied=cache.resolve(copy_.dir,self.source)[1]
        self.assertNotEqual(original,copied);self.assertEqual(original.read_bytes(),copied.read_bytes());self.assertNotIn('exports',copy_.doc)

    def test_http_uses_compact_match_and_serves_completed_artifacts(self):
        project=projects.Project(self.root);project.save()
        server,thread,state,token=run_server(project);base='http://127.0.0.1:'+str(server.server_port)
        def call(path,data=None):return json.loads(request(base,path,data,token))
        try:
            source=compact(self.source)
            with self.assertRaises(HTTPError) as failure:request(base,'/api/production/match',{**source,'project_dir':str(self.root)})
            self.assertEqual(failure.exception.code,403)
            self.assertFalse(call('/api/production/match',{**source,'project_dir':str(self.root)})['matched'])
            cache.write_source(self.root,self.source)
            found=call('/api/production/match',{**source,'project_dir':str(self.root)})['entry']
            self.assertEqual(hashlib.sha256(request(base,found['bin_url'])).hexdigest(),found['header']['bin_sha256'])
            prepared=call('/api/production/prepare',{'action':'export','format':'obj','topology_sha256':self.sha,
                'source_ids':['A'],'project_dir':str(self.root)})
            path='/api/production/jobs/'+prepared['id'];call(path+'/source',source);call(path+'/plan',{});call(path+'/start',{})
            for _ in range(100):
                final=call(path+'/status')
                if final['state'] not in ('queued','running'):break
                time.sleep(.05)
            self.assertEqual(final['state'],'complete',final)
            self.assertTrue(request(base,final['result']['download_url']).startswith(b'PK'))
            self.assertEqual(call('/api/production/capabilities')['latest_export']['download_url'],final['result']['download_url'])
            self.assertEqual(call('/api/production/capabilities')['formats']['ply'],2)
        finally:server.shutdown();server.server_close();thread.join(3)

    def test_main_editor_three_views_and_export_pipeline(self):
        from playwright.sync_api import sync_playwright
        project=projects.Project(self.root);project.save()
        ref={'file':'text','gguf':'a.weight','shape':[2,2],'qtype':'F32'}
        block={'id':'embed','label':'Synthetic','params':4,'tensors':[ref]}
        topo={'model':{'name':'synthetic','architecture':'synthetic','n_layers':0,'vision_layers':0},'blocks':[block]}
        def write(path,value):path.write_text(json.dumps(value),encoding='utf-8')
        write(self.root/'topology.json',topo);topology=cache.sha(self.root/'topology.json')
        (self.root/'tensors').mkdir()
        write(self.root/'manifest.json',{'blocks':[block],'tensors':[{'key':'text:a.weight','data_file':'a.json',
          'url':'/p/tensors/a.json','data_sha256':'test-gray','sourceConvention':'gguf','extraDiagnostics':False,'channel_status':{'full':'ready'}}]})
        write(self.root/'provenance.json',{'topology_sha256':topology,'manifest_sha256':'synthetic','bundle':'synthetic'})
        write(self.root/'tensors/a.json',{'key':'text:a.weight','name':'a.weight','packed_sha256':'synthetic',
          'parts':[{'name':'main','grid':[2,1,2],'counts':[1,1,1,1],'full':[0,.25,.5,1]}],
          'windows':{'full':{'low':0,'high':1}},'reference_white':1,'spectral':{'method':'direct'}})
        server,thread,state,token=run_server(project);base='http://127.0.0.1:'+str(server.server_port)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True);context=browser.new_context(accept_downloads=True)
                page=context.new_page();page.set_default_timeout(20000);errors=[];writes=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('request',lambda req:writes.append(req.url) if req.method=='POST' else None)
                page.goto(base,wait_until='domcontentloaded');page.wait_for_function('window.uxEditor?.production.online')
                page.evaluate('''() => {const u=uxEditor,m=u.model;u.select(['embed']);
                  for(const [k,v] of [['cellA',.5],['cellB',.4],['cellC',.3],['subI',1],['subJ',2],['subK',2]])m.set('global',k,v);
                  m.set('embed','frameGray',.5);m.set('embed','shellGray',.25);
                  m.createLabels(m.planLabels('embed'));}''')
                def click(selector): page.eval_on_selector(selector,'e=>e.click()')
                def confirm():page.wait_for_selector('#confirm-dialog[open]');page.evaluate("()=>window.__dlg=document.getElementById('confirm-body').textContent");click('#confirm-ok')
                def export(format_):
                    click('#export');page.locator('#export-format').select_option(format_);click('#export-start')
                    # 导出两道确认：先轻确认（任何上传之前），预估体量后终确认。
                    confirm();confirm()
                    page.wait_for_function('!uxEditor.production.busy')
                    link=page.locator('#production-download')
                    dlg=page.evaluate("async()=>{const d=document.getElementById('confirm-dialog');const j=uxEditor.production.job;const s=j?await (await fetch('/api/production/jobs/'+j+'/status')).json():null;return (d&&d.open?'DIALOG:'+d.textContent:'')+' | state:'+(s&&s.state)+' '+(s&&s.stage)+' '+(s&&s.error)+' | result:'+JSON.stringify(s&&s.result)}")
                    self.assertTrue(link.is_visible(),page.locator('#status').inner_text()+' | '+str(page.evaluate('window.__dlg'))+' | '+dlg+' | ERR:'+repr(errors)[:300])
                    href=link.get_attribute('href')
                    return request(base,href)
                mf=export('3mf');self.assertTrue(mf.startswith(b'PK'));self.assertFalse((self.root/'blocks').exists())
                # 软上限：先到1点并拒绝继续，再手调到2点并确认越过；两处都应走同一资源门。
                page.evaluate('() => uxEditor.secondary.setDetailLimit(1)')
                click('#slice-2');confirm();page.wait_for_function("document.getElementById('confirm-title').textContent==='二级显示达到资源上限' && document.getElementById('confirm-dialog').open")
                page.locator('#confirm-dialog button[value="cancel"]').click()
                page.wait_for_function('uxEditor.secondary.status().budget && !uxEditor.secondary.status().limitDialog')
                self.assertEqual(page.evaluate('() => uxEditor.secondary.status().detailLimit'),1)
                page.evaluate('() => uxEditor.secondary.setDetailLimit(2)')
                page.wait_for_function("document.getElementById('confirm-title').textContent==='二级显示达到资源上限' && document.getElementById('confirm-dialog').open")
                page.locator('#confirm-ok').click()
                page.wait_for_function("uxEditor.viewMode==='preview2' && !uxEditor.previewStatus.load.loading && uxEditor.secondary.status().built>0")
                self.assertEqual(page.locator('#preview-detail option').count(),3)
                self.assertEqual(page.evaluate('() => uxEditor.secondary.setMode("always")'),'always')
                page.evaluate('() => {uxEditor.secondary.motionStart("test");uxEditor.scene.render();}')
                self.assertGreater(page.evaluate('() => uxEditor.scene.renderedSnow'),0)
                page.evaluate('() => uxEditor.secondary.motionEnd("test")');page.wait_for_function('!uxEditor.previewStatus.interacting')
                page.evaluate('() => uxEditor.secondary.setMode("settle")')
                kinds=page.evaluate('() => [...new Set([...uxEditor.secondary.sources.values()].map(s=>s.source.kind))]')
                self.assertEqual(set(kinds),{'weight','box','glyph'})
                preview=page.evaluate('() => uxEditor.secondary.status().occupied');self.assertGreater(preview,0)
                point_state=page.evaluate('''() => {const rows=[...uxEditor.secondary.records.values()],chunks=rows.flatMap(r=>r.chunks);
                  return {chunks:chunks.length,allPoints:chunks.every(p=>p.isPoints&&!p.isInstancedMesh),
                    attenuated:chunks.every(p=>p.material.sizeAttenuation&&p.material.depthTest&&p.material.depthWrite),
                    glyphs:rows.filter(r=>r.source.kind==='glyph').reduce((n,r)=>n+r.count,0),
                    rendered:uxEditor.scene.renderedSnow,allocated:uxEditor.secondary.status().allocated};}''')
                self.assertGreater(point_state['chunks'],0);self.assertTrue(point_state['allPoints']);self.assertTrue(point_state['attenuated'])
                self.assertGreater(point_state['glyphs'],0);self.assertGreater(point_state['rendered'],0)
                self.assertEqual(point_state['allocated'],point_state['rendered'])
                page.evaluate('''() => uxEditor.scene.renderer.domElement.dispatchEvent(new Event('webglcontextlost',{cancelable:true}))''')
                self.assertIn('渲染中断',page.locator('#preview-render-text').inner_text())
                page.evaluate('''() => uxEditor.scene.renderer.domElement.dispatchEvent(new Event('webglcontextrestored'))''')
                self.assertIsNone(page.evaluate('() => uxEditor.secondary.status().failure'))
                page.evaluate('() => uxEditor.secondary.setDetailLimit(1000000)')
                page.screenshot(path=str(ROOT/'.tmp_shots'/'secondary_points.png'))
                page.evaluate('() => uxEditor.secondary.pause(true)')
                self.assertEqual(page.evaluate('() => uxEditor.scene.renderedSnow'),0)
                page.evaluate('() => uxEditor.secondary.pause(false)')
                page.wait_for_function('uxEditor.scene.renderedSnow>0')
                page.locator('#preview-detail').select_option('overview');self.assertEqual(page.evaluate('() => uxEditor.scene.renderedSnow'),0)
                click('#save-project');page.wait_for_function("document.getElementById('status').textContent.startsWith('已保存')")
                page.reload(wait_until='domcontentloaded');page.wait_for_function("window.uxEditor?.viewMode==='preview2' && !uxEditor.previewStatus.load.loading && uxEditor.secondary.status().occupied>0")
                self.assertEqual(page.evaluate('() => uxEditor.secondary.status().occupied'),preview)
                self.assertEqual(page.locator('#preview-detail').input_value(),'overview')
                page.locator('#slice-scope').select_option('work')
                package=zipfile.ZipFile(__import__('io').BytesIO(export('ply')))
                manifest=json.loads(package.read('manifest.json'))
                self.assertEqual(manifest['scope'],'work')
                self.assertEqual(manifest['geometry_policy'],'point-centers-no-faces')
                self.assertGreater(manifest['points'],0);self.assertEqual(manifest['solids'],manifest['points'])
                ply=package.read(manifest['file']).decode('ascii').splitlines()
                self.assertFalse(any(line.startswith('element face ') for line in ply))
                page.locator('#slice-scope').select_option('work')
                for format_ in ('obj','stl','step'):self.assertTrue(export(format_).startswith(b'PK'))
                self.assertFalse(any('/api/slice1/start' in u for u in writes));self.assertEqual(errors,[])
                browser.close()
        finally:
            ident=state.production.active()
            if ident:
                state.production.cancel(ident)
                for _ in range(100):
                    if not state.production.active():break
                    time.sleep(.02)
            server.shutdown();server.server_close();thread.join(3)

    def test_recipe_stats_resolve_from_slice1_store(self):
        # 回归：一级统计只存在于任务发布目录（/api/slice1/files/ 定位）时，
        # 匹配入口必须与生产任务一样传入 slice1.STORE，否则报「未配置切片产物目录」。
        store=self.root/'store';artifact=store/'artifacts'/'sig'/'run';artifact.mkdir(parents=True)
        (artifact/'result.json').write_text(json.dumps({'key':'text:x','parts':[{'name':'main'}]}),encoding='utf-8')
        files=gray_eval._Files(self.root,store)
        value=files.read({'url':'/api/slice1/files/artifacts/sig/run/result.json'},'text:x')
        self.assertEqual(value['key'],'text:x')
        files=gray_eval._Files(self.root)
        with self.assertRaises(ValueError):
            files.read({'url':'/api/slice1/files/artifacts/sig/run/result.json'},'text:x')

    def test_sources_reject_path_traversal_and_invalid_data(self):
        jobs,id_=self.prepared();source=copy.deepcopy(self.source);source['id']='../../other'
        with self.assertRaises(ValueError):jobs.upload(id_,source)
        source=copy.deepcopy(self.source);source['parts'][0]['gray64']='bad'
        with self.assertRaises(ValueError):g.validate_source(source)


if __name__=='__main__':
    unittest.main(verbosity=2)
