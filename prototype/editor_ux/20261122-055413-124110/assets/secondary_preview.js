/* 二级预览读取bit缓存或轮廓网格；显示预算不改变实际结果与导出。 */
(() => {
  'use strict';
  const LIMITS={batchCells:4096,batchMs:6,detailCells:1000000,loadedBytes:64*1024*1024,overviewPoints:128000};
  class Reader {
    constructor(slicing,projectDirectory){this.slicing=slicing;this.projectDirectory=projectDirectory;this.cache=new Map();this.bytes=0;}
    async catalogue(signal,encoding='radial'){
      const response=await fetch('/api/production/sources',{cache:'no-store',signal});const value=await response.json();
      if(!response.ok)throw Error(value.error||'未能读取二级缓存清单');return new Map(value.sources.filter(s=>(s.encoding||'radial')===encoding).map(s=>[s.id,s.bytes]));
    }
    async read(source,signal,explicit=false){
      const response=await fetch(explicit?'/api/production/version':'/api/production/match',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-Snowglass-Token':this.slicing.token},body:JSON.stringify({...source,project_dir:this.projectDirectory()}),signal});
      const matched=await response.json();if(!response.ok||!matched.matched)throw Error(matched.error||source.id+'：没有匹配二级结果，请二级切片');
      const entry=matched.entry,key=entry.header.bin_sha256;
      if(entry.bytes>LIMITS.loadedBytes)throw Error('此源超过二级显示读取上限；缓存未删，导出仍按完整结果');
      if(!this.cache.has(key)){
        const r=await fetch(entry.bin_url,{cache:'no-store',signal});if(!r.ok)throw Error('二级文件载入失败 HTTP '+r.status);
        const raw=new Uint8Array(await r.arrayBuffer());if(raw.byteLength!==entry.bytes)throw Error('二级文件长度错误');
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),v=>v.toString(16).padStart(2,'0')).join('');if(hash!==key)throw Error('二级文件校验失败');
        while(this.bytes+raw.length>LIMITS.loadedBytes&&this.cache.size){const [old,bytes]=this.cache.entries().next().value;this.cache.delete(old);this.bytes-=bytes.length;}
        this.cache.set(key,raw);this.bytes+=raw.length;
      }
      const current={...source,parts:source.parts?.map(({gray64,mask,...p})=>p)};
      if(entry.header.representation==='glyph-outline-extruded'){
        const outline=JSON.parse(new TextDecoder().decode(this.cache.get(key)));
        if(!Array.isArray(outline.vertices)||!Array.isArray(outline.faces)||!outline.vertices.length||!outline.faces.length)throw Error('文字轮廓网格无效');
        return {source:current,entry,bytes:this.cache.get(key),outline};
      }
      return {source:current,entry,bytes:this.cache.get(key)};
    }
  }
  class Preview {
    constructor(scene,changed=()=>{},onLimit=async()=>false){this.scene=scene;this.changed=changed;this.onLimit=onLimit;this.records=new Map();this.sources=new Map();this.enabled=false;this.loading=false;this.mode='settle';this.interacting=false;this.paused=false;this.frame=null;this.displayFrame=null;this.allocated=0;this.points=0;this.budget=false;this.samples=128;this.motion=new Set();this.timer=null;this.order=new Map();this.limitDialog=false;this.approvedLimit=0;this.failure=null;
      const saved=Number(localStorage.getItem('snowglass.secondary.detailLimit'));if(Number.isSafeInteger(saved)&&saved>0)LIMITS.detailCells=saved;
      scene.renderer.domElement.addEventListener('webglcontextlost',e=>{if(!this.enabled)return;e.preventDefault();this.failure='WebGL 渲染中断；缓存与导出保留，可退回概览或等待恢复';this.budget=true;if(this.frame!==null)cancelAnimationFrame(this.frame);this.frame=null;this.notify();});
      scene.renderer.domElement.addEventListener('webglcontextrestored',()=>{if(!this.enabled)return;this.failure=null;this.budget=false;this.schedule();this.notify();});
      this.overview=new THREE.Group();scene.snow.add(this.overview);
      scene.orbit.addEventListener('start',()=>this.motionStart('orbit'));scene.orbit.addEventListener('end',()=>this.motionEnd('orbit'));
      scene.gumball.addEventListener('dragging-changed',e=>e.value?this.motionStart('gumball'):this.motionEnd('gumball'));
      scene.renderer.domElement.addEventListener('pointerdown',()=>this.motionStart('pointer'),{capture:true});
      const end=()=>this.motionEnd('pointer');window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
      window.addEventListener('blur',()=>{this.motion.clear();this.motionEnd('pointer');});
    }
    status(){const rows=[...this.records.values()];return {enabled:this.enabled,mode:this.mode,paused:this.paused,interacting:this.interacting,loading:this.loading,budget:this.budget,failure:this.failure,limitDialog:this.limitDialog,detailLimit:LIMITS.detailCells,pieces:rows.length,ready:rows.filter(r=>r.ready).length,built:rows.reduce((n,r)=>n+r.count,0),allocated:this.allocated,overviewPoints:this.points,occupied:[...this.sources.values()].reduce((n,s)=>n+s.entry.on,0),settled:!this.loading&&(this.budget||this.mode==='overview'||rows.every(r=>r.ready)),limits:LIMITS};}
    setDetailLimit(value){const n=Number(value);if(!Number.isSafeInteger(n)||n<1)throw Error('点数上限须为正整数');LIMITS.detailCells=n;localStorage.setItem('snowglass.secondary.detailLimit',String(n));this.approvedLimit=0;this.budget=false;this.schedule();this.scene.render();this.notify();return n;}
    async askLimit(){if(this.limitDialog)return;this.limitDialog=true;this.notify();let approved=false;try{approved=await this.onLimit({...this.status()});}finally{this.limitDialog=false;}
      if(approved&&this.enabled){this.approvedLimit=LIMITS.detailCells;this.budget=false;this.schedule();}this.scene.render();this.notify();}
    notify(){this.changed(this.status());}
    setMode(mode){if(!['overview','settle','always'].includes(mode))throw Error('未知二级显示精度');this.mode=mode;if(mode==='overview'&&this.frame!==null){cancelAnimationFrame(this.frame);this.frame=null;}this.schedule();this.scene.render();this.notify();return this.mode;}
    motionStart(kind){this.motion.add(kind);clearTimeout(this.timer);this.interacting=true;if(this.frame!==null){cancelAnimationFrame(this.frame);this.frame=null;}if(this.enabled){this.scene.render();this.notify();if(this.mode==='always')this.schedule();}}
    motionEnd(kind){this.motion.delete(kind);clearTimeout(this.timer);this.timer=setTimeout(()=>{if(this.motion.size)return;this.interacting=false;if(this.enabled){this.schedule();this.scene.render();this.notify();}},120);}
    pause(value){this.paused=!!value;this.schedule();this.scene.render();this.notify();}
    begin(ids){this.enabled=true;this.loading=true;this.budget=false;this.approvedLimit=0;this.order=new Map(ids.map((id,i)=>[id,i]));this.samples=Math.max(1,Math.min(128,Math.floor(LIMITS.overviewPoints/Math.max(1,ids.length*3))));this.notify();}
    finish(){this.loading=false;this.schedule();this.drawSoon();this.notify();}
    drawSoon(){if(this.displayFrame===null)this.displayFrame=requestAnimationFrame(()=>{this.displayFrame=null;if(this.enabled)this.scene.render();});}
    has(r,index){if(r.solid)return r.bits[index]!==0;const n=r.ijk[0]*r.ijk[1]*r.ijk[2],cell=Math.floor(index/n),sub=index%n;return !!(r.bits[cell*r.stride+(sub>>3)]&(1<<(7-sub%8)));}
    shape(source){const g=source.geometry;
      return {centers:new THREE.Matrix4().fromArray(g.centers_matrix_mm),rotation:new THREE.Quaternion().fromArray(g.orientation_xyzw),size:g.size_abc_mm};
    }
    position(r,index,shape){if(r.solid)return new THREE.Vector3(...UXData.position(r.part,index)).applyMatrix4(shape.centers).toArray();
      const n=r.ijk[0]*r.ijk[1]*r.ijk[2];return UXData.subcellPosition(r.part,Math.floor(index/n),index%n,r.ijk,shape);}
    solidMesh(r,indices){const shape=r.source.solid_shape||'box',segments=r.source.solid_segments||16;
      const geometry=shape==='ellipsoid'?new THREE.SphereGeometry(.5,segments,Math.max(3,Math.floor(segments/2))):new THREE.BoxGeometry(1,1,1);
      const mesh=new THREE.InstancedMesh(geometry,new THREE.MeshBasicMaterial({color:0xffffff}),indices.length);
      indices.forEach((index,i)=>{const scale=r.bits[index]/255,size=r.shape.size.map(v=>v*scale),matrix=new THREE.Matrix4().compose(new THREE.Vector3(...this.position(r,index,r.shape)),r.shape.rotation,new THREE.Vector3(...size));mesh.setMatrixAt(i,matrix);});
      mesh.instanceMatrix.needsUpdate=true;mesh.frustumCulled=false;mesh.userData={sourceId:r.id,secondary:true,displayCount:indices.length};return mesh;}
    outlineTransform(source,entry){const baked=new THREE.Matrix4().fromArray(entry.header.matrix_at_slice||source.matrix),current=new THREE.Matrix4().fromArray(source.matrix);return current.multiply(baked.invert());}
    offer(result){if(!this.enabled)return;this.sources.set(result.source.id,result);const source=result.source,entry=result.entry,ijk=entry.ijk,solid=entry.encoding==='solid';
      if(result.outline){
        const key=source.id+':outline',existing=this.records.get(key),signature=JSON.stringify([entry.header.bin_sha256,entry.header.matrix_at_slice,source.matrix]);
        if(existing?.signature===signature)return;if(existing)this.remove(existing);
        const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(result.outline.vertices.flat(),3));geometry.setIndex(result.outline.faces.flat());geometry.computeVertexNormals();
        const light=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:0xffffff,side:THREE.DoubleSide}));light.frustumCulled=false;light.matrixAutoUpdate=false;light.matrix.copy(this.outlineTransform(source,entry));light.userData={sourceId:source.owner,secondary:true,displayCount:1,representation:'glyph-outline-extruded'};
        const r={key,id:source.owner,source,direct:true,light,chunks:[],ready:true,count:1,overviewCount:1,signature};
        this.overview.add(light);this.points+=1;this.records.set(key,r);this.schedule();this.drawSoon();this.notify();return;
      }
      const shape=this.shape(source);
      entry.header.pieces.forEach((p,i)=>{
        const key=source.id+':'+i,existing=this.records.get(key),r={key,id:source.owner,source,solid,ijk,stride:solid?1:Math.ceil(ijk[0]*ijk[1]*ijk[2]/8),bits:result.bytes.subarray(p.offset,p.offset+p.bytes),part:p.grid&&p.region?p:(source.parts?.[i]||p),shape,n:solid?p.cells:p.cells*ijk[0]*ijk[1]*ijk[2],offset:0,count:0,chunks:[],ready:entry.on===0||p.on===0};
        r.signature=JSON.stringify([entry.header.bin_sha256,r.part,r.source.geometry,r.source.matrix]);if(existing?.signature===r.signature)return;if(existing)this.remove(existing);
        const indices=[],samples=Math.min(this.samples,r.n,LIMITS.overviewPoints-this.points);
        for(let j=0;j<samples;j++){const index=Math.min(r.n-1,Math.floor((j+.5)*r.n/samples));if(this.has(r,index))indices.push(index);}
        // 几乎全空的分区也至少显示一个真实占用位置/实体（如果有），不填模拟内容。
        if(samples&&!indices.length&&!r.ready){const byte=r.bits.findIndex(v=>v!==0);
          if(byte>=0){const index=solid?byte:Math.floor(byte/r.stride)*ijk[0]*ijk[1]*ijk[2]+(byte%r.stride)*8+Math.clz32(r.bits[byte])-24;
            if(index<r.n&&this.has(r,index))indices.push(index);}}
        if(solid)r.light=this.solidMesh(r,indices);
        else{const geometry=new THREE.BufferGeometry(),positions=[];indices.forEach(index=>positions.push(...this.position(r,index,shape)));geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
          r.light=new THREE.Points(geometry,new THREE.PointsMaterial({color:0xffffff,size:Math.min(...shape.size.map((v,a)=>v/ijk[a])),sizeAttenuation:true}));r.light.frustumCulled=false;}
        r.overviewCount=indices.length;this.overview.add(r.light);this.points+=indices.length;this.records.set(key,r);
      });this.schedule();this.drawSoon();this.notify();}
    beforeRender(){if(!this.enabled)return;const s=this.scene,M=s.model,visible=new Map(),scope=s.isolate?new Set(M.leaves(s.observation)):null;let count=0;
      for(const r of this.records.values()){
        if(!visible.has(r.id)){
          const n=M.nodes.get(r.id),inside=!scope?.size||scope.has(r.id)||(n?.type==='label'&&n.data.members.some(id=>scope.has(id)));
          visible.set(r.id,!!n&&inside&&M.active(r.id));
        }
        const on=visible.get(r.id),moving=this.interacting&&this.mode!=='always',detail=on&&(r.chunks.length>0||r.ready)&&!moving&&!this.paused&&this.mode!=='overview';
        r.light.visible=on&&(r.direct||!detail);r.chunks.forEach(m=>m.visible=detail);if(detail)count+=r.count;
      }s.renderedSnow=count;
    }
    schedule(){if(!this.enabled||this.mode==='overview'||(this.interacting&&this.mode!=='always')||this.paused||this.budget||this.frame!==null||![...this.records.values()].some(r=>!r.ready))return;this.frame=requestAnimationFrame(()=>{this.frame=null;this.step();});}
    step(){if(!this.enabled||this.mode==='overview'||(this.interacting&&this.mode!=='always')||this.paused)return;const start=performance.now();let batches=0;
      // 文字、框壳先获得最小可用细节；同组内轮转，权重不再独占全部预算。
      const rank={glyph:0,box:1,weight:2},pending=[...this.records.values()].filter(r=>!r.ready).sort((a,b)=>rank[a.source.kind]-rank[b.source.kind]||(this.order.get(a.id)||0)-(this.order.get(b.id)||0));
      detail:while(batches<4&&performance.now()-start<LIMITS.batchMs){let progressed=false;
        for(const r of pending){if(r.ready||batches>=4||performance.now()-start>=LIMITS.batchMs)continue;
          const from=r.offset,indices=[];let scanned=0;while(r.offset<r.n&&indices.length<LIMITS.batchCells&&scanned<8192){const index=r.offset++;scanned++;if(this.has(r,index))indices.push(index);}r.ready=r.offset>=r.n;batches++;progressed=true;
          if(this.allocated+indices.length>LIMITS.detailCells&&this.approvedLimit<LIMITS.detailCells){this.budget=true;r.offset=from;r.ready=false;this.askLimit();break detail;}
          if(indices.length){let points;
            if(r.solid)points=this.solidMesh(r,indices);
            else{const shape=r.shape,positions=[];indices.forEach(index=>positions.push(...this.position(r,index,shape)));
              const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
              const size=Math.min(...shape.size.map((v,a)=>v/r.ijk[a]));points=new THREE.Points(geometry,new THREE.PointsMaterial({color:0xffffff,size,sizeAttenuation:true,depthTest:true,depthWrite:true}));points.frustumCulled=false;points.userData={sourceId:r.id,secondary:true,displayCount:indices.length};}
            points.visible=false;r.chunks.push(points);this.scene.snow.add(points);this.allocated+=indices.length;r.count+=indices.length;}
        }
        if(!progressed)break;
      }
      this.scene.render();this.notify();this.schedule();}
    remove(r){for(const points of r.chunks){this.scene.snow.remove(points);points.geometry.dispose();points.material.dispose();this.allocated-=points.userData.displayCount||0;}this.overview.remove(r.light);this.points-=r.overviewCount||0;r.light.geometry.dispose();r.light.material.dispose();}
    clear(){this.enabled=false;this.loading=false;this.budget=false;if(this.frame!==null)cancelAnimationFrame(this.frame);this.frame=null;if(this.displayFrame!==null)cancelAnimationFrame(this.displayFrame);this.displayFrame=null;for(const r of this.records.values())this.remove(r);this.records.clear();this.sources.clear();this.notify();}
  }
  window.UXSecondary={Reader,Preview,LIMITS};
})();
