"""二级切片与导出后台任务。输入分源上传；任务冻结输入、可取消，完成文件不覆盖。

切片与导出分派不同处理器：导出绝不调用二级采样。文件只存在对应工程目录。
"""
from __future__ import annotations
import hashlib
import json
import re
import secrets
import shutil
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
import production_geometry as geom
import secondary_cache as cache
import export_formats
import gray_eval
import projects as project_store
import slice_schemes as schemes


class Cancelled(Exception):
    pass


class ProductionJobs:
    def __init__(self, record=lambda *a:None, export_root=None):
        self.jobs={};self.lock=threading.RLock();self.record=record
        self.export_root=Path(export_root) if export_root is not None else project_store.EXPORTS

    def active(self,project=None):
        with self.lock:
            return next((j['id'] for j in self.jobs.values() if j['state'] in ('running','queued') and (project is None or j['project_dir']==str(project.dir))),None)

    def latest_export(self,project):
        with self.lock:
            for row in reversed(project.doc.get('exports',[])):
                ident=row.get('id','')
                if isinstance(ident,str) and re.fullmatch(r'task-[0-9]{8}-[0-9]{6}-[a-f0-9]{8}',ident):
                    root=project_store.export_dir(project,ident,self.export_root)
                    if (root/'complete.json').is_file() and (root/'delivery.zip').is_file():
                        return {'download_url':f'/p/export/{ident}/delivery.zip'}
        return None

    def recover(self,project):
        # 服务重启后只恢复状态，不自行续跑；新的二级任务会校验并复用已完成源。
        with self.lock:
            for path in (project.dir / 'cache/production').glob('task-*/request.json'):
                try:
                    saved=cache.read(path)
                    if saved['id'] in self.jobs:continue
                    status=cache.read(path.parent/'status.json')
                    saved.update({k:v for k,v in status.items() if k not in ('elapsed_seconds','scheme_target')})
                    saved.update({'project_dir':str(project.dir),'directory':str(path.parent),'started_at':time.time(),'cancel':False})
                    if saved['state'] in ('queued','running'):
                        saved['state']='interrupted';saved['stage']='服务已重启；未完成任务不自动续跑，完成缓存保留'
                    self.jobs[saved['id']]=saved
                except (OSError,ValueError,KeyError):continue

    def prepare(self,project,request):
        action=request.get('action');format_=request.get('format')
        if action not in ('slice2','export') or (action=='export' and format_ not in export_formats.WRITERS):raise ValueError('任务动作或导出格式无效')
        obj_group=request.get('obj_group','source') if format_=='obj' else None
        if format_=='obj' and obj_group not in ('source','solid'):raise ValueError('OBJ对象分组无效')
        if cache.sha(project.dir/'topology.json')!=request.get('topology_sha256'):raise ValueError('当前工程拓扑与页面不匹配')
        ids=request.get('source_ids')
        if not isinstance(ids,list) or not ids or len(ids)>20000 or any(not isinstance(x,str) or len(x)>200 for x in ids) or len(set(ids))!=len(ids):raise ValueError('生产内容清单无效或重复')
        # 单请求冻结：前端随 prepare 直接携带全部内容源（对齐一级的一次请求冻结）。
        # 逐源校验：非法源跳过并报告，不劫持整个批量（合法源照常冻结）；
        # 只有全部源都非法才拒绝建任务。
        sources=request.get('sources')
        rejected=[]
        if sources is not None:
            if not isinstance(sources,list) or not sources:
                raise ValueError('内容源清单无效')
            seen=set();valid=[]
            for s in sources:
                try:
                    geom.validate_source(s,require_gray=False)
                    if not isinstance(s.get('id'),str) or s['id'] not in ids or s['id'] in seen or s['topology_sha256']!=request['topology_sha256']:
                        raise ValueError('生产内容身份与任务不匹配')
                    seen.add(s['id']);valid.append(s)
                except ValueError as e:
                    rejected.append({'id':s.get('id') if isinstance(s,dict) else '未知','error':str(e)})
            if rejected and not valid:
                raise ValueError('全部内容源无效，首个：'+rejected[0]['id']+'：'+rejected[0]['error'])
            if rejected:
                ids=[i for i in ids if i in seen]
                sources=valid
        document=request.get('document') or {}
        if not isinstance(document,dict):raise ValueError('工程快照须为对象')
        document={key:value for key,value in document.items() if key!='project_dir'}
        import slice1
        target=schemes.freeze(project,request.get('scheme_target'),slice1.STORE,2) if action=='slice2' else None
        ident='task-'+datetime.now().strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(4)
        directory=project.dir/'cache/production'/ident;directory.mkdir(parents=True,exist_ok=False)
        job={'id':ident,'action':action,'format':format_,'state':'uploading','stage':'准备输入','completed':0,'total':len(ids),'reused':0,
             'source_ids':ids,'project_dir':str(project.dir),'topology_sha256':request['topology_sha256'],
             'document':document,'warnings':request.get('warnings',{}),'scope':request.get('scope','work'),'created_at':datetime.now().isoformat(),
             'directory':str(directory),'cancel':False,'started_at':time.time(),'scheme_target':target,'obj_group':obj_group}
        with self.lock:self.jobs[ident]=job
        if rejected:job['rejected']=rejected
        if sources is not None:
            for s in sources:
                cache.atomic(self.source_file(job,s['id']),s)
            job['completed']=len(sources)
        cache.atomic(directory/'request.json',{k:v for k,v in job.items() if k not in ('directory','started_at')});self.publish(job)
        return self.status(ident)

    def require_project(self,ident,project):
        with self.lock:
            if project is None or self.job(ident)['project_dir']!=str(project.dir):
                raise FileNotFoundError('当前工程没有该生产任务')

    def job(self,ident):
        if ident not in self.jobs or not re.fullmatch(r'task-[0-9-]+[0-9a-f]{8}',ident):raise FileNotFoundError('任务不存在')
        return self.jobs[ident]

    def status(self,ident):
        with self.lock:
            j=self.job(ident)
            return {k:j[k] for k in ('id','action','format','state','stage','completed','total','reused','failed','scope','rejected') if k in j} | {
                'elapsed_seconds':round(time.time()-j['started_at'],1),'error':j.get('error'),
                'result':j.get('result'),'estimate':j.get('estimate'),
                                'scheme_target':{k:j['scheme_target'][k] for k in ('id','mode','level','name')} if j.get('scheme_target') else None}

    def publish(self,j):
        cache.atomic(Path(j['directory'])/'status.json',self.status(j['id']))

    def source_file(self,j,id_):
        return Path(j['directory'])/(hashlib.sha256(id_.encode()).hexdigest()+'.source.json')

    def upload(self,ident,source):
        with self.lock:
            j=self.job(ident)
            if j['state']!='uploading':raise ValueError('任务输入已冻结')
            geom.validate_source(source,require_gray=False)
            if source['id'] not in j['source_ids'] or source['topology_sha256']!=j['topology_sha256']:raise ValueError('生产内容身份与任务不匹配')
            path=self.source_file(j,source['id'])
            if path.exists():raise ValueError('不重复覆盖已上传输入')
            cache.atomic(path,source)
            j['completed']+=1;self.publish(j)
        return {'id':ident,'uploaded':j['completed']}

    def sources(self,j,ids=None):
        # 权重配方在这里按一级统计求灰度；结构源与已带灰度的源原样交出。
        import slice1
        files=gray_eval._Files(j['project_dir'],slice1.STORE)
        for id_ in (ids if ids is not None else j['source_ids']):
            path=self.source_file(j,id_)
            if not path.is_file():raise ValueError('缺少输入 '+id_)
            yield gray_eval.materialize(j['project_dir'],cache.read(path),files)

    def plan(self,ident):
        with self.lock:
            j=self.job(ident)
            if j['state']!='uploading':raise ValueError('任务已开始')
            project=Path(j['project_dir']);count=0;missing=[]
            if j['action']=='slice2':
                # 二级的计划只核对输入；个别源提交失败时跳过它们，后台任务会把缺席记为失败源，重切补齐。
                absent=[i for i in j['source_ids'] if not self.source_file(j,i).is_file()]
                estimate={'sources':len(j['source_ids'])-len(absent),'solids':0,'bytes':0,'exact_bytes':False,'geometry':'independent-solids-no-fusion',
                          'missing':absent[:8],'missing_count':len(absent),
                          'note':'二级在后台逐源求灰度并落盘；中断后已完成源保留。'+(f'本轮缺席 {len(absent)} 个源（重切补齐）。' if absent else '')}
                j['estimate']=estimate;self.publish(j);return estimate
            modes=set();triangles_per_solid=12;triangles=0;extra_bytes=0;direct=0
            for s in self.sources(j):
                if j['action']=='export' and j['format']!='3mf':
                    try:
                        mode=geom.encoding(s);modes.add(mode)
                        if j['format']=='ply' and mode=='solid':
                            raise ValueError('实心 cell 的数值在尺寸里，纯点 PLY 会丢失尺寸；请选 OBJ/STL/STEP')
                        if geom.direct_glyph(s):
                            # 满灰度文字直接消费已经冻结的轮廓挤出网格，不要求存在 cell 采样缓存。
                            count+=1;direct+=1;faces=len(geom.clean_glyph_faces(s['vertices'],s['faces']));triangles+=faces
                            if j['format']=='obj':
                                extra_bytes+=max(1400,64*len(s['vertices'])+32*faces+64)-1400
                            elif j['format']=='step':
                                extra_bytes+=max(2600,64*len(s['vertices'])+512*faces+128)-2600
                            continue
                        if mode=='solid':triangles_per_solid=geom.solid_triangles(s)
                        h,_=cache.resolve(project,s);count+=h['subcells_on']
                        triangles+=h['subcells_on']*(triangles_per_solid if mode=='solid' else 12)
                    except ValueError as e:missing.append(str(e))
                elif s['kind']=='weight':
                    count+=sum(int(geom.decode_gray(p)[1].sum()) for p in s['parts'])
                else:count+=1
            if missing:raise ValueError('\n'.join(missing[:8]))
            if j['action']=='export' and not count:raise ValueError('没有可导出的实体')
            if j['format']=='stl' and triangles>0xffffffff:raise ValueError('全量超过单个STL格式上限，请缩小范围')
            # OBJ/STEP/3MF/PLY文本估算是量级；STL按实际三角面数精确计算。
            per=50 if j['format']=='stl' else {'obj':1400,'step':2600,'3mf':2000,'ply':80}.get(j['format'],0)
            estimated_bytes=84+triangles*50 if j['format']=='stl' else 84+count*per+extra_bytes
            policy='point-centers-no-faces' if j['format']=='ply' else (
                'glyph-outline+scaled-cell-solids' if direct and modes=={'solid'} else
                'scaled-cell-solids' if modes=={'solid'} else 'independent-solids-no-fusion')
            estimate={'sources':len(j['source_ids']),'solids':count,'bytes':estimated_bytes,
                      'exact_bytes':j['format']=='stl','geometry':policy,'triangles_per_solid':triangles_per_solid,
                      'direct_glyphs':direct,'obj_group':j.get('obj_group') if j['format']=='obj' else None,
                      'note':'满灰度文字按轮廓直出；其余文本估算同为量级。不保证下游CAM接受或一实体一爆点'}
            if j['action']=='export':
                estimate['free_bytes']=shutil.disk_usage(Path(self.export_root.anchor)).free
                if j['format']=='stl' and estimate['bytes']>estimate['free_bytes']:
                    raise ValueError('可用磁盘空间不足以写入 STL 原文件；请选择更小范围或释放空间')
            j['estimate']=estimate;self.publish(j);return estimate

    def start(self,ident):
        with self.lock:
            if self.active():raise RuntimeError('已有生产任务在运行')
            j=self.job(ident)
            if j['state']!='uploading' or not j.get('estimate'):raise ValueError('先上传全部输入并核验预估')
            j['state']='queued';j['completed']=0;self.publish(j)
            threading.Thread(target=self.run,args=(j,),daemon=True).start()
        return self.status(ident)

    def cancel(self,ident):
        with self.lock:
            j=self.job(ident);j['cancel']=True
            if j['state']=='uploading':j['state']='cancelled';self.publish(j)
        return {'id':ident,'state':'cancelling'}

    def run(self,j):
        project=Path(j['project_dir']);last=0
        def tick(stage,*counts):
            nonlocal last
            if j['cancel']:raise Cancelled()
            j['stage']=stage
            if time.monotonic()-last>.5:self.publish(j);last=time.monotonic()
        try:
            j['state']='running';self.publish(j)
            if j['action']=='slice2':
                reused=0;failures=list(j.get('rejected',[]));versions=[]
                for id_ in j['source_ids']:
                    tick('二级切片：'+id_)
                    # 单源失败只记录不中断：已完成源已经落盘，其余源继续。
                    try:
                        s=next(self.sources(j,[id_]))
                        result=cache.write_direct_glyph(project,s) if geom.direct_glyph(s) else cache.write_source(project,s,tick)
                        reused+=int(result['reused'])
                        versions.append(schemes.reference(cache.matching_entry(project,s),s))
                    except Cancelled:raise
                    except Exception as e:failures.append({'id':id_,'error':str(e)})
                    j['reused']=reused;j['completed']+=1;j['failed']=len(failures);self.publish(j)
                if not versions:
                    raise ValueError('全部源失败，首个：'+failures[0]['id']+'：'+failures[0]['error'])
                j['result']={'sources':len(versions),'reused':reused,'failures':failures,'cache':'blocks/l2','versions':versions}
            else:
                target=project_store.export_dir(project,j['id'],self.export_root);target.mkdir(parents=True,exist_ok=False)
                format_=j['format'];stem='snowglass_'+j['id'].removeprefix('task-')
                path=target/(stem+'.'+format_);work=path.with_suffix('.'+format_+'.part')
                spans=[];packed_files=[];serial=0
                def meshes():
                    nonlocal serial
                    for s in self.sources(j):
                        tick('导出：'+s['id']);first=serial
                        if format_=='3mf':
                            items=geom.level1_meshes(s)
                            detail={'gray_encoding':geom.GRAY_ENCODING,'parts':[{k:p.get(k) for k in ('tensor','name','grid','region','data_sha256','channel')} for p in s.get('parts',[])]}
                        elif format_=='ply':
                            h,b=cache.resolve(project,s);items=geom.occupied_points(s,h,b,tick)
                            member=f'occupancy/{len(spans):06d}.bin';packed_files.append((b,member))
                            detail={'encoding':geom.encoding(s),'occupancy_signature':geom.content_identity(s),'bits':member,'bin_sha256':h['bin_sha256'],
                                    'bit_order':'xyz-lexicographic-z-fast-msb-first',
                                    'piece_layout':[{**p,'region':s['parts'][i]['region']} for i,p in enumerate(h['pieces'])] if s['kind']=='weight' else h['pieces']}
                        elif geom.direct_glyph(s):
                            items=geom.level1_meshes(s)
                            detail={'encoding':'solid','representation':'glyph-outline-extruded',
                                    'vertex_count':len(s['vertices']),'face_count':len(geom.clean_glyph_faces(s['vertices'],s['faces'])),
                                    'shape_key':s['shape_key']}
                        elif geom.encoding(s)=='solid':
                            h,b=cache.resolve(project,s);items=geom.solid_meshes(s,h,b,tick)
                            member=f'scales/{len(spans):06d}.bin';packed_files.append((b,member))
                            detail={'encoding':'solid','solid_signature':geom.content_identity(s),'scales':member,'bin_sha256':h['bin_sha256'],
                                    'size_encoding':h['size_encoding'],'size_rule':h['size_rule'],'solid_shape':s.get('solid_shape','box'),'solid_segments':s.get('solid_segments',16),
                                    'piece_layout':[{**p,'region':s['parts'][i]['region']} for i,p in enumerate(h['pieces'])] if s['kind']=='weight' else h['pieces']}
                        else:
                            h,b=cache.resolve(project,s);items=geom.occupied_meshes(s,h,b,tick)
                            member=f'occupancy/{len(spans):06d}.bin';packed_files.append((b,member))
                            detail={'encoding':geom.encoding(s),'occupancy_signature':geom.content_identity(s),'bits':member,'bin_sha256':h['bin_sha256'],
                                    'bit_order':'xyz-lexicographic-z-fast-msb-first',
                                    'piece_layout':[{**p,'region':s['parts'][i]['region']} for i,p in enumerate(h['pieces'])] if s['kind']=='weight' else h['pieces']}
                        for item in items:
                            if serial%512==0:tick('写入点云' if format_=='ply' else '写入独立实体')
                            serial+=1;yield (*item,s['id']) if format_=='obj' else item
                        spans.append({'id':s['id'],'kind':s['kind'],'first':first,'count':serial-first,
                                      'geometry':s['geometry'],'matrix':s.get('matrix'),'ijk':s['ijk'],'encoding':geom.encoding(s),
                                      **detail})
                        j['completed']+=1;self.publish(j)
                if format_=='obj':
                    count=export_formats.write_obj(work,meshes(),lambda n:tick('写入几何：'+str(n)),j.get('obj_group','source'))
                else:
                    count=export_formats.WRITERS[format_](work,meshes(),lambda n:tick('写入几何：'+str(n)))
                tick('校验与打包')
                if not count or count!=j['estimate']['solids']:
                    raise ValueError('导出实体数与预估不一致；不发布不完整文件')
                work.replace(path)
                point_cloud=format_=='ply'
                manifest={'kind':'snowglass.export.v1','format':format_,'level':1 if format_=='3mf' else 2,'unit':'mm',
                    'coordinate_system':'right-handed Z-up','solids':count,'points':count if point_cloud else 0,
                                        'obj_group':j.get('obj_group') if format_=='obj' else None,
                    'geometry_policy':'point-centers-no-faces' if point_cloud else (
                                            'glyph-outline+scaled-cell-solids' if any(s.get('representation')=='glyph-outline-extruded' for s in spans) and all(s['encoding']=='solid' for s in spans) else
                                            'scaled-cell-solids' if spans and all(s['encoding']=='solid' for s in spans) else 'independent-solids-no-fusion'),'source_spans':spans,
                    'topology_sha256':j['topology_sha256'],'scope':j['scope'],'created_at':j['created_at'],
                    'file':path.name,'bytes':path.stat().st_size,'sha256':cache.sha(path),
                    'disclaimer':'PLY为未验收的纯XYZ点云，无面、无实体；实心cell以尺寸比例表达数值，不是标准CAM灰度字段；3MF需支持Volumetric/Implicit及sg:gray；不保证下游CAM接受或一实体一爆点。',
                    'structural_sampling':('glyph-outline-extrusion; other sources keep existing sampling' if any(s.get('representation')=='glyph-outline-extruded' for s in spans) else 'cell-grid-center-inside; boundary voxel approximation') if format_!='3mf' else None,
                    'cam_estimate':None,
                    'estimate':j['estimate'],'warnings_at_export':j.get('warnings',{})}
                cache.atomic(target/'manifest.json',manifest)
                cache.atomic(target/'layout.json',{'document':j['document'],'sources':spans})
                package=target/'delivery.zip';partial=package.with_suffix('.part')
                members=[(file,file.name) for file in (path,target/'manifest.json',target/'layout.json')]+packed_files
                compression=zipfile.ZIP_STORED if format_=='3mf' else zipfile.ZIP_DEFLATED
                with zipfile.ZipFile(partial,'x',compression,allowZip64=True) as zip_:
                    for file,member in members:
                        with file.open('rb') as raw,zip_.open(member,'w',force_zip64=True) as output:
                            for chunk in iter(lambda:raw.read(1024*1024),b''):
                                tick('打包：'+member);output.write(chunk)
                tick('发布导出');partial.replace(package)
                cache.atomic(target/'complete.json',{'kind':'snowglass.export-complete.v1','manifest_sha256':cache.sha(target/'manifest.json')})
                j['result']={'directory':str(target),'download_url':'/p/export/'+j['id']+'/delivery.zip',
                             'file_url':'/p/export/'+j['id']+'/'+path.name,'solids':count,
                             'points':count if point_cloud else 0,'bytes':path.stat().st_size}
            # 终态对齐一级：有失败源就是 partial；导出不会带失败清单，必为 complete。
            partial_state = isinstance(j.get('result'),dict) and bool(j['result'].get('failures'))
            j['state']='partial' if partial_state else 'complete'
            j['stage']='完成' if not partial_state else '部分完成；失败源重切补齐';self.record(j);self.publish(j)
        except Cancelled:
            j['state']='cancelled';j['stage']='已取消；完成二级源缓存保留，未完成导出不交付';self.publish(j)
        except Exception as e:
            j['state']='failed';j['error']=str(e);j['stage']='失败';self.publish(j)
