/* 单视口编辑，实体框壳与固定毫米雪花。未计算块只保留结构，不填模拟。 */
(() => {
  'use strict';
  class Scene {
    constructor(element,model,onSelect,onHover,onGesture,onContext){
      const T=THREE;this.model=model;this.element=element;this.onSelect=onSelect;this.onHover=onHover;this.onGesture=onGesture;this.onContext=onContext||(()=>{});this.selected=[];this.selectionCenter='group';this.exposure=1;this.scopeAll=false;this.snowMeshes=new Map();this.isolate=false;this.observation=[];
      this.renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.25));this.renderer.setClearColor(0x000000);element.append(this.renderer.domElement);
      this.initWorldAxes();
      this.scene=new T.Scene();this.camera=new T.PerspectiveCamera(42,1,.001,2000);this.camera.up.set(0,0,1);this.orbit=new T.OrbitControls(this.camera,this.renderer.domElement);this.orbit.addEventListener('change',()=>this.render());
      this.initXYReference();
      this.unit=new T.BoxGeometry(1,1,1);this.frames=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending}),5000);
      this.shells=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide}),2500);
      this.proxy=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial({visible:false}),1000);
            // MoE 专家：块内分隔条。单独一个 mesh，不挤占 frames 的 5000 容量。
            this.dividers=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending}),4000);
            // 定位包络：浅蓝、固定色、纯显示。★不进切片★——它不读任何 result 灰度，
            // 所以切片缓存与数值流程完全不受它影响；它的唯一作用是回答“块在哪”。
            this.outline=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial({color:0xc4eeff,transparent:true,opacity:.16,depthWrite:false,side:T.DoubleSide}),6000);
            this.showOutline=true;
      // r128首帧编译前就分配实例颜色，防止之后仍用不含灰度的白色材质程序。
      this.frames.setColorAt(0,new T.Color(0,0,0));this.shells.setColorAt(0,new T.Color(0,0,0));this.dividers.setColorAt(0,new T.Color(0,0,0));
      [this.frames,this.shells,this.proxy,this.dividers].forEach(m=>{m.count=0;m.frustumCulled=false;this.scene.add(m);});
      this.outline.count=0;this.outline.frustumCulled=false;this.scene.add(this.outline);
      this.highlights=new T.Group();this.ghosts=new T.Group();this.snow=new T.Group();[this.highlights,this.ghosts,this.snow].forEach(g=>this.scene.add(g));this.annotationView=new UXAnnotationView(this);
      this.pivot=new T.Object3D();this.scene.add(this.pivot);this.gumball=new T.TransformControls(this.camera,this.renderer.domElement);this.gumball.setSize(.75);this.scene.add(this.gumball);this.gumball.addEventListener('change',()=>{if(!(this.gumball.dragging&&this.gumball.mode==='rotate'))this.render();});this.mode='translate';
      this.rotationSnap=new UXRotationSnap(this);
      this.gumball.addEventListener('dragging-changed',e=>{this.orbit.enabled=!e.value;if(e.value){model.beginGesture();this.startSelectionCenter=this.selectionCenter;this.startPivot=this.pivot.matrixWorld.clone();this.startLocals=new Map(model.roots(this.selected).flatMap(id=>[id,...model.descendants(id)]).map(id=>[id,model.nodes.get(id).local.slice()]));this.rotationSnap.begin();}
        else{this.rotationSnap.end();model.endGesture();this.syncPivot();this.onGesture(false);}});
      this.gumball.addEventListener('objectChange',()=>{if(!this.startPivot||!this.gumball.dragging)return;this.pivot.updateMatrixWorld();const d=this.pivot.matrixWorld.clone().multiply(this.startPivot.clone().invert());
        if(Math.abs(d.determinant())<1e-12)return;model.updateGesture(()=>{for(const [id,local] of this.startLocals)model.nodes.get(id).local=local.slice();model.delta(this.selected,d,this.mode,this.startSelectionCenter);});this.onGesture(true);});
      this.ray=new T.Raycaster();this.mouse=new T.Vector2();this.blockIds=[];this.boxMode=false;this.down=null;
      const canvas=this.renderer.domElement;
      // 右键拖动始终平移；只有原地松开且落点属于当前选区时才请求对象菜单，绝不右键改选。
      canvas.addEventListener('pointerdown',e=>{if(e.button===2){this.gumball.enabled=false;this.rightDown={x:e.clientX,y:e.clientY,id:this.pick(e)};}},{capture:true});
      canvas.addEventListener('contextmenu',e=>e.preventDefault());
      const restoreGizmo=()=>{this.gumball.enabled=true;};
      window.addEventListener('pointerup',restoreGizmo);window.addEventListener('pointercancel',restoreGizmo);
      canvas.addEventListener('pointerdown',e=>{const command=this.commandSelection();if(e.button!==0||(this.commandTool?.active&&!command))return;this.down={x:e.clientX,y:e.clientY,shift:e.shiftKey,ctrl:e.ctrlKey||e.metaKey};
        const wantBox=this.boxMode||e.shiftKey;
        if(wantBox&&!this.gumball.axis&&!this.gumball.dragging){this.orbit.enabled=false;this.boxStart={x:e.clientX,y:e.clientY};canvas.setPointerCapture(e.pointerId);}});
      canvas.addEventListener('pointermove',e=>{const command=this.commandSelection();if(this.commandTool?.active&&!command)return;if(this.boxStart){this.drawMarquee(this.boxStart,{x:e.clientX,y:e.clientY});return;}
        if(!command&&!this.gumball.dragging)this.onHover(this.pick(e),e);});
      canvas.addEventListener('pointerup',e=>{
        if(e.button===2){const down=this.rightDown;this.rightDown=null;
          if(!this.commandTool?.active&&down&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<4&&down.id&&(this.selected.includes(down.id)||this.model.leaves(this.selected).includes(down.id))&&this.pick(e)===down.id)this.onContext(e,down.id);
          return;
        }
        const command=this.commandSelection();if(this.commandTool?.active&&!command){this.down=null;return;}
        if(this.boxStart){const a=this.boxStart,b={x:e.clientX,y:e.clientY},rect={left:Math.min(a.x,b.x),right:Math.max(a.x,b.x),top:Math.min(a.y,b.y),bottom:Math.max(a.y,b.y)},crossing=b.x<a.x,candidates=[...new Set([...this.blockIds,...this.annotationView.hits.map(m=>m.userData.id)])],ids=command?.id==='show'?command.geometry.hiddenBox(rect,crossing):this.boxSelection(a,b,candidates);
          this.boxStart=null;document.getElementById('marquee').hidden=true;this.orbit.enabled=true;this.onSelect(ids,'replace');return;}
        if(this.down&&Math.hypot(e.clientX-this.down.x,e.clientY-this.down.y)<4&&!this.gumball.axis&&!this.gumball.dragging){
          const id=command?.id==='show'?command.geometry.hiddenPick(e):this.pick(e,!!command,command?id=>command.selectionId(id)!==null:null);
          if(!id){this.onSelect(command?[]:['global'],'replace');}// 普通状态点空白指回全局；命令状态只清空自己的对象集。
          else this.onSelect([id],this.down.ctrl?'toggle':this.down.shift?'toggle':'replace');
        }this.down=null;
      });
      canvas.addEventListener('pointerleave',()=>this.onHover(null));new ResizeObserver(()=>this.resize()).observe(element);this.fit();this.resize();
    }
    clear(group){for(const o of group.children.slice()){group.remove(o);o.traverse(n=>{if(n.geometry&&n.geometry!==this.unit)n.geometry.dispose();if(n.material){if(n.material.map)n.material.map.dispose();n.material.dispose();}});}}
    initXYReference(){
      const T=THREE,half=100,spacing=5,grid=new T.Group();grid.name='世界 XY 参考网格';
      const style=getComputedStyle(this.element),color=(key,fallback)=>{
        const [h,s,l]=style.getPropertyValue(key).trim().split(/\s+/).map(parseFloat);
        return [h,s,l].every(Number.isFinite)?new T.Color().setHSL(h/360,s/100,l/100):fallback;
      };
      // 纯视口辅助层：没有面，不写深度，不加入模型或拾取清单。
      const material={transparent:true,depthWrite:false,blending:T.AdditiveBlending};
      const addLines=(positions,tint,opacity)=>{
        const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
        const lines=new T.LineSegments(geometry,new T.LineBasicMaterial({...material,color:tint,opacity}));
        lines.renderOrder=-10;grid.add(lines);
      };
      const lines=[];
      for(let i=-half;i<=half;i+=spacing){if(i!==0)lines.push(i,-half,0,i,half,0,-half,i,0,half,i,0);}
      addLines(lines,color('--xy-grid',0x728093),.20);
      addLines([-half,0,0,half,0,0],color('--axis-x',0xe58080),.30);
      addLines([0,-half,0,0,half,0],color('--axis-y',0x80cc90),.30);
      const origin=new T.BufferGeometry().setFromPoints([new T.Vector3()]);
      const mark=new T.Points(origin,new T.PointsMaterial({...material,color:color('--ink',0xeeeeee),opacity:.65,size:4,sizeAttenuation:false}));
      mark.renderOrder=-9;grid.add(mark);this.scene.add(grid);
    }
    initWorldAxes(){
      const box=document.createElement('div');box.id='world-axis';box.dataset.frame='world';box.setAttribute('role','img');
      box.setAttribute('aria-label','世界坐标：X正向右、负向左；Y正向后、负向前；Z正向上、负向下。轴图随相机转动，不随对象转动。');
      const title=document.createElement('div');title.className='axis-title';title.textContent='世界坐标 · XYZ';
      this.axisCanvas=document.createElement('canvas');this.axisCanvas.setAttribute('aria-hidden','true');
      const legend=document.createElement('div');legend.className='axis-legend';
      for(const [axis,text] of [['x','X  +右 / -左'],['y','Y  +后 / -前'],['z','Z  +上 / -下']]){
        const row=document.createElement('span');row.className='axis-'+axis;row.textContent=text;legend.append(row);
      }
      box.append(title,this.axisCanvas,legend);this.element.append(box);
    }
    drawWorldAxes(){
      if(!this.axisCanvas)return;
      const T=THREE,q=this.camera.getWorldQuaternion(new T.Quaternion()).invert(),ratio=Math.min(devicePixelRatio||1,2);
      const signature=JSON.stringify([q.toArray(),ratio]);if(this.axisSignature===signature)return;this.axisSignature=signature;
      const c=this.axisCanvas,ctx=c.getContext('2d'),style=getComputedStyle(document.getElementById('world-axis'));
      c.width=Math.round(144*ratio);c.height=Math.round(108*ratio);ctx.setTransform(ratio,0,0,ratio,0,0);
      const color=key=>'hsl('+style.getPropertyValue(key).trim()+')',background=color('--panel');
      const entries=[];
      for(const [axis,vector] of [['X',[1,0,0]],['Y',[0,1,0]],['Z',[0,0,1]]])for(const sign of [-1,1]){
        const v=new T.Vector3(...vector).multiplyScalar(sign).applyQuaternion(q);
        entries.push({axis,sign,label:(sign>0?'+':'-')+axis,x:72+v.x*30,y:54-v.y*30,depth:v.z});
      }
      this.axisProjection=entries;ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='600 12px system-ui';
      for(const e of entries.slice().sort((a,b)=>a.depth-b.depth)){
        const tint=color('--axis-'+e.axis.toLowerCase()),dx=e.x-72,dy=e.y-54,length=Math.hypot(dx,dy);
        ctx.globalAlpha=e.sign>0?1:.65;ctx.strokeStyle=tint;ctx.fillStyle=tint;ctx.lineWidth=e.sign>0?2:1;
        ctx.setLineDash(e.sign>0?[]:[3,3]);ctx.beginPath();ctx.moveTo(72,54);ctx.lineTo(e.x,e.y);ctx.stroke();ctx.setLineDash([]);
        ctx.beginPath();ctx.arc(e.x,e.y,e.sign>0?4:6,0,Math.PI*2);if(e.sign>0)ctx.fill();else ctx.stroke();
        // 接近正视某根轴时，正负端点重合；仅移开文字，不伪造轴的投影方向。
        const tx=length<6?e.x+e.sign*20:e.x+dx/length*14,ty=length<6?e.y+e.sign*10:e.y+dy/length*14;
        ctx.lineWidth=3;ctx.strokeStyle=background;ctx.strokeText(e.label,tx,ty);ctx.fillText(e.label,tx,ty);
      }
      ctx.globalAlpha=1;ctx.fillStyle=color('--ink');ctx.beginPath();ctx.arc(72,54,2,0,Math.PI*2);ctx.fill();
    }
    render(){if(!this.element.clientWidth||!this.element.clientHeight)return;this.renderer.render(this.scene,this.camera);this.drawWorldAxes();this.drawRotationGuide();}
    drawRotationGuide(){
      // PixelLayers 也走这里：辅助层故障不阻断三维视口，但要留下可报告的错误。
      if(this.rotationSnap)try{this.rotationSnap.draw();}catch(e){this.rotationSnapError=e.message;console.error('旋转辅助显示失败',e);this.rotationSnap.canvas.hidden=this.rotationSnap.note.hidden=true;}
    }
    resize(){const w=this.element.clientWidth,h=this.element.clientHeight;if(!w||!h)return;this.renderer.setSize(w,h,false);this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.render();}
    commandSelection(){const c=this.commandTool;return c?.active&&!c.parameter&&c.step().type==='objects'?c:null;}
    setMode(mode){this.mode=mode;if(mode==='off')this.gumball.detach();else this.gumball.setMode(mode);this.syncPivot();}
    select(ids){this.selected=ids;this.syncPivot();}
    syncPivot(){if(this.previewReadOnly||this.commandTool?.active){this.gumball.detach();return;}if(this.gumball.dragging)return;const T=THREE,ids=this.selected.filter(id=>this.model.nodes.has(id)&&this.model.active(id)&&!['project','global','reference','annotationRoot'].includes(this.model.nodes.get(id).type));
      if(!ids.length||this.mode==='off'){this.gumball.detach();return;}const bounds=this.model.bounds(ids);if(bounds.isEmpty()){this.gumball.detach();return;}
      this.pivot.position.copy(bounds.getCenter(new T.Vector3()));
      // 旋转抓手每次从世界正交方向起步；只重设代理手柄，不旋转对象。
      // 移动和缩放单选仍沿用对象朝向，多选保持世界轴。
      if(this.mode!=='rotate'&&ids.length===1){const q=new T.Quaternion();this.model.objectFrame(ids[0]).decompose(new T.Vector3(),q,new T.Vector3());this.pivot.quaternion.copy(q);}
      else this.pivot.quaternion.identity();
      this.pivot.scale.set(1,1,1);this.pivot.updateMatrixWorld();this.gumball.attach(this.pivot);this.gumball.setMode(this.mode);this.render();}
    fit(ids=['work'],front=false){
      // 旋转中心固定为世界原点：转动与缩放都绕它，原点恒在画面正中（SolidWorks 式取景）。距离只决定作品能否完整入镜。
      const box=this.model.bounds(ids);if(box.isEmpty())return;const T=THREE,dir=new T.Vector3(front?0:.3,-1,front?0:.14).normalize();
      const probe=new T.PerspectiveCamera(this.camera.fov,this.camera.aspect,this.camera.near,this.camera.far);
      probe.up.copy(this.camera.up);probe.position.copy(dir);probe.lookAt(0,0,0);probe.updateMatrixWorld(true);
      const view=probe.matrixWorld.clone().invert(),tanY=Math.tan(this.camera.fov*Math.PI/360),tanX=tanY*Math.max(this.camera.aspect,.0001),corner=new T.Vector3();
      let need=0;for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
        corner.set(x,y,z).applyMatrix4(view);need=Math.max(need,corner.z+Math.max(Math.abs(corner.x)/tanX,Math.abs(corner.y)/tanY));
      }
      const distance=Math.max(1+need,.5)*1.06;
      this.orbit.target.set(0,0,0);this.camera.position.copy(dir).multiplyScalar(distance);this.orbit.update();this.render();}
    drawMarquee(a,b){const r=this.element.getBoundingClientRect(),box=document.getElementById('marquee'),crossing=b.x<a.x;box.hidden=false;box.dataset.mode=crossing?'crossing':'window';box.style.left=Math.min(a.x,b.x)-r.left+'px';box.style.top=Math.min(a.y,b.y)-r.top+'px';box.style.width=Math.abs(a.x-b.x)+'px';box.style.height=Math.abs(a.y-b.y)+'px';}
    screenBox(id){const m=this.model.world(id),zs=this.model.nodes.get(id).type==='label'?[0]:[-.5,.5],r=this.renderer.domElement.getBoundingClientRect(),p=new THREE.Vector3();let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
      for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of zs){p.set(x,y,z).applyMatrix4(m).project(this.camera);const sx=r.left+(p.x+1)*r.width/2,sy=r.top+(1-p.y)*r.height/2;left=Math.min(left,sx);right=Math.max(right,sx);top=Math.min(top,sy);bottom=Math.max(bottom,sy);}return {left,right,top,bottom};}
    boxSelection(a,b,ids){const rect={left:Math.min(a.x,b.x),right:Math.max(a.x,b.x),top:Math.min(a.y,b.y),bottom:Math.max(a.y,b.y)},crossing=b.x<a.x;
      return ids.filter(id=>{const p=this.screenBox(id);return crossing?p.right>=rect.left&&p.left<=rect.right&&p.bottom>=rect.top&&p.top<=rect.bottom:p.left>=rect.left&&p.right<=rect.right&&p.top>=rect.top&&p.bottom<=rect.bottom;});}
    screen(id){const p=this.model.bounds([id]).getCenter(new THREE.Vector3()).project(this.camera),r=this.renderer.domElement.getBoundingClientRect();return {x:r.left+(p.x+1)*r.width/2,y:r.top+(1-p.y)*r.height/2};}
    pick(e,forCommand=false,accept=null){const r=this.renderer.domElement.getBoundingClientRect();this.mouse.set((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2);this.scene.updateMatrixWorld();this.ray.setFromCamera(this.mouse,this.camera);
      if(e.altKey&&!forCommand){const h=this.ray.intersectObjects(this.ghostHits||[],false)[0];return h?.object.userData.id||null;}
      if(forCommand){
        const tool=this.commandTool;
        accept||=tool?.active&&!tool.parameter&&tool.step().type==='objects'?id=>tool.selectionId(id)!==null:()=>true;
        // 命令拾取不收毛坯碰撞体；恢复隐藏对象另走显示命令的临时代理。
        const labels=this.ray.intersectObjects([...this.annotationView.meshes.values()].filter(m=>m.userData.enabled&&accept(m.userData.id)),false);
        const blocks=this.ray.intersectObject(this.proxy,false);
        const candidates=labels.map(h=>({id:h.object.userData.id,d:h.distance}));
        candidates.push(...blocks.map(h=>({id:this.blockIds[h.instanceId],d:h.distance})).filter(h=>accept(h.id)));
        candidates.sort((a,b)=>a.d-b.d);return candidates[0]?.id||null;
      }
      const label=this.annotationView.pick(this.ray),hit=this.ray.intersectObject(this.proxy,false)[0];
      const candidates=[label&&{id:label.object.userData.id,d:label.distance},hit&&{id:this.blockIds[hit.instanceId],d:hit.distance}].filter(Boolean).sort((a,b)=>a.d-b.d);return candidates[0]?.id||null;}
    structure(){
      const T=THREE,M=this.model;let fi=0,si=0,pi=0,di=0,oi=0;this.blockIds=[];this.clear(this.highlights);
      const parOf=new Map((M.topo.blocks||[]).map(b=>[b.id,b.parallel||1]));
      const selected=new Set(M.leaves(this.selected)),observed=new Set(M.leaves(this.observation).filter(id=>M.nodes.get(id).type==='block'));
      for(const n of M.nodes.values())if(n.type==='block'&&M.active(n.id)&&(!this.isolate||!observed.size||observed.has(n.id))){
        const m=M.world(n.id),dims=[0,1,2].map(i=>new T.Vector3().setFromMatrixColumn(m,i).length()),[x,y,z]=dims;
        const t=Math.min(M.resolve(n.id,'frameT').value,Math.min(...dims)/2);
        const basis=m.clone().multiply(new T.Matrix4().makeScale(...dims.map(v=>1/v))),col=new T.Color();
        this.proxy.setMatrixAt(pi++,m);this.blockIds.push(n.id);
        const piece=(mesh,idx,c,d,g)=>{mesh.setMatrixAt(idx,basis.clone().multiply(new T.Matrix4().makeTranslation(...c)).multiply(new T.Matrix4().makeScale(...d)));mesh.setColorAt(idx,col.setRGB(g,g,g));};
        const fg=M.resolve(n.id,'frameGray').value;
        // 一级与生产共用框壳矩阵；二级不叠画原灰度实体，只显示已离散化结果。
        if(!this.secondaryView)for(const solid of UXData.structures(M,n.id)){
          const frame=solid.structure==='frame',mesh=frame?this.frames:this.shells,index=frame?fi++:si++;
          mesh.setMatrixAt(index,new T.Matrix4().fromArray(solid.matrix));mesh.setColorAt(index,col.setRGB(solid.gray,solid.gray,solid.gray));
        }
        // 定位包络：6 个薄板围成盒，和“壳”同形态，但固定浅蓝、不读 frameGray；
        // 也不读任何 result——它不进切片，只回答“这个块占多大一块地方”。
        if(this.showOutline){
          const oh=Math.min(.02,Math.min(...dims)/4);
          const raw=(c,d)=>this.outline.setMatrixAt(oi++,basis.clone().multiply(new T.Matrix4().makeTranslation(...c)).multiply(new T.Matrix4().makeScale(...d)));
          for(const yy of [-y/2+oh/2,y/2-oh/2])raw([0,yy,0],[x,oh,z]);
          for(const zz of [-z/2+oh/2,z/2-oh/2])raw([0,0,zz],[x,Math.max(.00001,y-2*oh),oh]);
          for(const xx of [-x/2+oh/2,x/2-oh/2])raw([xx,0,0],[oh,Math.max(.00001,y-2*oh),Math.max(.00001,z-2*oh)]);
        }
        // MoE 专家并行：块内画 N-1 条分隔，看起来是一个块裂成 N 条。
        // 不拆块、不改 bases——它确实只是一个张量，裂开的是 FFN 那一段，
        // 不是 N 根互相独立的塔。
        const par=parOf.get(n.id)||1;
        if(par>1&&!this.secondaryView){
          const dg=Math.min(1,fg*.75);
          for(let k=1;k<par;k++)piece(this.dividers,di++,[-x/2+x*k/par,0,0],
            [Math.max(.0006,t*.7),Math.max(.00001,y-2*t),Math.max(.00001,z-2*t)],dg);
        }
        if(selected.has(n.id)){
          // 黄色双层轮廓＋低透明外扩面：不隐其它对象，也能一眼看出选中。
          for(const [scale,opacity] of [[1,1],[1.028,.5]]){
            const edge=new T.LineSegments(new T.EdgesGeometry(this.unit),new T.LineBasicMaterial({color:0xffd24a,depthTest:false,transparent:true,opacity}));
            edge.matrixAutoUpdate=false;edge.matrix.copy(m).multiply(new T.Matrix4().makeScale(scale,scale,scale));this.highlights.add(edge);
          }
          const glow=new T.Mesh(this.unit,new T.MeshBasicMaterial({color:0xffd24a,transparent:true,opacity:.10,depthWrite:false,side:T.BackSide}));
          glow.matrixAutoUpdate=false;glow.matrix.copy(m).multiply(new T.Matrix4().makeScale(1.045,1.045,1.045));this.highlights.add(glow);
        }
      }
      this.frames.count=fi;this.shells.count=si;this.proxy.count=pi;this.dividers.count=di;this.outline.count=oi;for(const mesh of [this.frames,this.shells,this.proxy,this.dividers,this.outline]){mesh.instanceMatrix.needsUpdate=true;if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;}
      this.clear(this.ghosts);this.ghostHits=[];
      for(const n of M.nodes.values())if(n.type==='ghost'&&M.active(n.id)){
        const d=n.data,inner=UXChecks.inset(M,n.id),world=M.geometryFrame(n.id);
        for(const inset of [false,true]){
          let geo;if(d.shape==='box'){const dims=inset?inner.dims:d.dims;if(dims.some(v=>v<=0))continue;geo=new T.BoxGeometry(...dims);}
          else if(d.shape==='sphere'){const r=inset?inner.radius:d.radius;if(r<=0)continue;geo=new T.SphereGeometry(r,32,20);}
          else{const r=inset?inner.radius:d.radius,h=inset?inner.height:d.height;if(r<=0||h<=0)continue;geo=new T.CylinderGeometry(r,r,h,40);}
          const selected=this.selected.includes(n.id),line=new T.LineSegments(new T.EdgesGeometry(geo),new T.LineBasicMaterial({color:selected?0x88d8c2:inset?0x4b6262:0x64747b,transparent:true,opacity:inset?.35:.6}));
          line.matrixAutoUpdate=false;line.matrix.copy(world);this.ghosts.add(line);
          if(!inset){const hit=new T.Mesh(geo,new T.MeshBasicMaterial({transparent:true,opacity:0,depthWrite:false,side:T.DoubleSide}));hit.userData.id=n.id;hit.matrixAutoUpdate=false;hit.matrix.copy(world);this.ghosts.add(hit);this.ghostHits.push(hit);}else geo.dispose();
        }
      }
      this.annotationView.update();this.syncPivot();
    }
    drawSnow(results){
      const T=THREE,M=this.model,used=new Set();this.renderedSnow=0;
      for(const result of results){if(!M.nodes.has(result.id)||!M.active(result.id))continue;
        const geometry=UXData.cellGeometry(result.id,M),worldPose=geometry.centers,q=geometry.rotation;
        // 单个 cell 用固定毫米三边，中心排布独立；与渐进绘制、保存共用几何定义。
        for(const p of result.pieces){
          const key=result.id+'|'+p.key+'|'+p.name;used.add(key);let mesh=this.snowMeshes.get(key);
          if(mesh&&mesh.instanceMatrix.count!==p.gray.length){this.snow.remove(mesh);mesh.material.dispose();mesh.dispose?.();this.snowMeshes.delete(key);mesh=null;}
          if(!mesh){mesh=new T.InstancedMesh(this.unit,new T.MeshBasicMaterial(),p.gray.length);mesh.frustumCulled=false;this.snowMeshes.set(key,mesh);this.snow.add(mesh);}
          const geometryKey=JSON.stringify([geometry.description,p.region,p.grid,result.settings.filter?[p.data_sha256,p.used,result.settings.windowMode,result.settings.black,result.settings.white,result.settings.cutoff]:false]);
          const colorKey=JSON.stringify([result.signature,p.data_sha256,this.exposure]);
          const updatePositions=mesh.userData.geometryKey!==geometryKey,updateColors=mesh.userData.colorKey!==colorKey;
          if(!updatePositions&&!updateColors){this.renderedSnow+=mesh.count;continue;}
          const mat=new T.Matrix4(),pos=new T.Vector3(),color=new T.Color(),size=new T.Vector3(...geometry.size);let count=0;
          for(let i=0;i<p.gray.length;i++){if(!p.mask[i])continue;
            if(updatePositions){pos.fromArray(UXData.position(p,i)).applyMatrix4(worldPose);mat.compose(pos,q,size);mesh.setMatrixAt(count,mat);}
            if(updateColors||updatePositions){const g=Math.min(1,p.gray[i]*this.exposure);mesh.setColorAt(count,color.setRGB(g,g,g));}count++;
          }
          mesh.count=count;if(updatePositions)mesh.instanceMatrix.needsUpdate=true;if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;
          mesh.userData={sourceId:result.id,tensor:p.key,geometryKey,colorKey};this.renderedSnow+=count;
        }
      }
      for(const [key,mesh] of this.snowMeshes)if(!used.has(key)){this.snow.remove(mesh);mesh.material.dispose();mesh.dispose?.();this.snowMeshes.delete(key);}
      this.render();
    }
  }
  window.UXScene=Scene;
})();
