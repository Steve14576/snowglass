/* 旋转轴面刻度：圈内15°吸附，圈外自由。只修正当前手势，不建立对象或撤销栈。 */
(() => {
  'use strict';
  const STEP=Math.PI/12,TAU=2*Math.PI,UPRIGHT=Math.PI/2;
  const BASIS={X:[[0,1,0],[0,0,1]],Y:[[0,0,1],[1,0,0]],Z:[[1,0,0],[0,1,0]]};
  class RotationSnap {
    constructor(scene){
      this.scene=scene;this.control=scene.gumball;this.state=null;this.pointer=null;
      this.canvas=document.createElement('canvas');this.canvas.className='rotation-guide';this.canvas.dataset.version='rotate-axis-3';this.canvas.setAttribute('aria-hidden','true');
      this.note=document.createElement('output');this.note.className='rotation-readout';this.note.setAttribute('aria-label','旋转角度与吸附状态');
      scene.element.append(this.canvas,this.note);this.canvas.hidden=this.note.hidden=true;
      this.control.setRotationSnap(null);this.installGizmo();
      // 必须先于 Scene 的 objectChange 监听器：模型只接收最终角度。
      this.control.addEventListener('objectChange',()=>this.correct());
      const remember=e=>{if(e.pointerType!=='mouse'&&e.pointerType!=='pen')return;this.pointer={x:e.clientX,y:e.clientY};};
      const doc=scene.renderer.domElement.ownerDocument;
      scene.renderer.domElement.addEventListener('pointerdown',remember,true);
      doc.addEventListener('pointermove',remember,true);
      doc.addEventListener('pointerup',remember,true);
      doc.addEventListener('pointercancel',e=>{if(this.control.dragging&&this.state){
        // 补全控制器正常pointerup路径：一并结束监听和模型手势。
        doc.dispatchEvent(new PointerEvent('pointerup',{button:0,pointerId:e.pointerId,pointerType:e.pointerType,clientX:e.clientX,clientY:e.clientY}));
      }},true);
    }
    installGizmo(){
      const T=THREE,g=this.control,gizmo=g._gizmo,visual=gizmo?.gizmo?.rotate,picker=gizmo?.picker?.rotate;
      if(!visual||!picker)throw Error('旋转抓手需要Three.js r128控制器');
      const style=getComputedStyle(this.scene.element),tint=new T.Color();
      const [h,s,l]=style.getPropertyValue('--ink').trim().split(/\s+/).map(parseFloat);
      if([h,s,l].every(Number.isFinite))tint.setHSL(h/360,s/100,l/100);
      // 删除E的显示和拾取；不能只隐藏黄圈，留下不可见的鼠标目标。
      for(const group of [visual,picker])for(const child of group.children.slice())if(child.name==='E'){group.remove(child);child.geometry.dispose();}
      for(const [axis,[a,b]] of Object.entries(BASIS)){
        const u=new T.Vector3(...a),v=new T.Vector3(...b),ring=[],ticks=[];
        for(let i=0;i<=96;i++)ring.push(u.clone().multiplyScalar(Math.cos(i*TAU/96)).addScaledVector(v,Math.sin(i*TAU/96)));
        for(const child of visual.children.filter(child=>child.name===axis)){
          child.geometry.dispose();
          child.geometry=child.isLine?new T.BufferGeometry().setFromPoints(ring):new T.BoxGeometry(.09,.09,.09).translate(...v.toArray());
          child.userData.rotationGrabber=!child.isLine;
        }
        for(let i=0;i<24;i++){
          const direction=u.clone().multiplyScalar(Math.cos(i*STEP)).addScaledVector(v,Math.sin(i*STEP));
          ticks.push(direction.clone().multiplyScalar(i%6===0 ? .84 : i%3===0 ? .90 : .95),direction);
        }
        const lines=new T.LineSegments(new T.BufferGeometry().setFromPoints(ticks),new T.LineBasicMaterial({color:tint,transparent:true,opacity:.85,depthTest:false,depthWrite:false,toneMapped:false}));
        lines.name=axis;lines.userData.rotationTicks=true;lines.renderOrder=Infinity;visual.add(lines);
      }
      const update=gizmo.updateMatrixWorld;
      gizmo.updateMatrixWorld=force=>{
        update.call(gizmo,force);if(g.mode!=='rotate')return;
        // 原控制器每帧按eye的atan2转动端点；这里覆盖真实visual和picker，代理姿态无需再猜。
        for(const group of [visual,picker])for(const child of group.children){
          if(!BASIS[child.name])continue;child.quaternion.identity();
          if(child.userData.rotationGrabber&&this.state&&g.axis===child.name)child.quaternion.setFromAxisAngle(new T.Vector3().crossVectors(new T.Vector3(...BASIS[child.name][0]),new T.Vector3(...BASIS[child.name][1])),this.state.last);
          if(child.userData.rotationTicks){child.visible=child.visible&&(!BASIS[g.axis]||g.axis===child.name);child.material.color.copy(tint);child.material.opacity=BASIS[g.axis]?1:.65;}
        }
        T.Object3D.prototype.updateMatrixWorld.call(gizmo,force);
      };
    }
    frame(axis){
      const {camera}=this.scene,g=this.control;
      if(!g.object||!g.visible||g.mode!=='rotate')return null;
      camera.updateMatrixWorld();g.object.updateMatrixWorld();
      const center=new THREE.Vector3().setFromMatrixPosition(g.object.matrixWorld);
      const basis=BASIS[axis];
      let u,v;
      if(basis){[u,v]=basis.map(a=>new THREE.Vector3(...a));}
      else{const normal=camera.position.clone().sub(center).normalize();
        u=new THREE.Vector3(1,0,0).applyQuaternion(camera.quaternion);u.addScaledVector(normal,-u.dot(normal)).normalize();v=normal.clone().cross(u).normalize();}
      const factor=camera.isOrthographicCamera?(camera.top-camera.bottom)/camera.zoom:
        center.distanceTo(camera.position)*Math.min(1.9*Math.tan(camera.fov*Math.PI/360)/camera.zoom,7);
      return {axis,center,u,v,normal:u.clone().cross(v).normalize(),radius:factor*g.size/7*(axis==='E'?1.25:1)};
    }
    sample(frame){
      if(!frame||!this.pointer)return null;
      const {camera,renderer}=this.scene,r=renderer.domElement.getBoundingClientRect();if(!r.width||!r.height)return null;
      const ray=new THREE.Raycaster();camera.updateMatrixWorld();
      ray.setFromCamera(new THREE.Vector2((this.pointer.x-r.left)/r.width*2-1,1-(this.pointer.y-r.top)/r.height*2),camera);
      if(Math.abs(ray.ray.direction.dot(frame.normal))<1e-4)return null;
      const point=ray.ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(frame.normal,frame.center),new THREE.Vector3());
      if(!point)return null;point.sub(frame.center);
      const x=point.dot(frame.u),y=point.dot(frame.v),length=Math.hypot(x,y);
      return length>frame.radius*1e-5?{angle:Math.atan2(y,x),outside:length>frame.radius}:null;
    }
    begin(){
      if(this.control.mode!=='rotate')return;
      const frame=this.frame(this.control.axis),sample=this.sample(frame);
      this.state={frame,outside:sample?.outside??true,offset:0,last:0,unwrapped:0,previous:sample?.angle??null,start:UPRIGHT,acquiring:null,valid:!!sample,quaternion:this.control.object.quaternion.clone()};
      this.control.setRotationSnap(null);
    }
    end(){this.state=null;this.control.setRotationSnap(null);}
    correct(){const g=this.control,s=this.state;
      if(!s||!g.dragging||g.mode!=='rotate'||!Number.isFinite(g.rotationAngle))return;
      const sample=this.sample(s.frame);s.valid=!!sample;
      if(!sample){g.object.quaternion.copy(s.quaternion);g.rotationAngle=s.last;return;}
      let raw=g.rotationAngle;
      if(g.axis!=='XYZE'){
        if(s.previous!==null){let delta=sample.angle-s.previous;while(delta>Math.PI)delta-=TAU;while(delta<-Math.PI)delta+=TAU;s.unwrapped+=delta;}
        s.previous=sample.angle;raw=s.unwrapped;
      }
      const outside=sample.outside;
      if(outside!==s.outside){
        // 跨进内圈时等候下一个刻度；跨到外圈从当前角度自由接续。
        s.offset=s.last-raw;
        if(!outside)s.acquiring={base:s.last,raw};
        else s.acquiring=null;
        s.outside=outside;
      }
      const candidate=raw+s.offset;let angle=candidate;
      if(!outside){
        if(s.acquiring){
          const a=s.acquiring,direction=Math.sign(raw-a.raw);
          if(direction){
            const tick=direction>0?(Math.floor(a.base/STEP+1e-9)+1)*STEP:(Math.ceil(a.base/STEP-1e-9)-1)*STEP;
            if(direction*(candidate-tick)>=-1e-10){angle=tick;s.acquiring=null;}
            else angle=a.base;
          }else angle=a.base;
        }else angle=Math.round(angle/STEP)*STEP;
      }
      s.last=angle;
      const local=g.space==='local'&&g.axis!=='E'&&g.axis!=='XYZE';
      const rotation=new THREE.Quaternion().setFromAxisAngle(g.rotationAxis,angle-g.rotationAngle);
      if(local)g.object.quaternion.multiply(rotation).normalize();else g.object.quaternion.premultiply(rotation).normalize();
      // 赋值仅更新辅助角度，不会再发出objectChange或增加一次模型手势。
      s.quaternion.copy(g.object.quaternion);g.rotationAngle=angle;
    }
    projected(frame,angle,radius){
      if(!frame||!this.scene.camera)return null;
      radius??=frame.radius;
      const p=frame.center.clone().addScaledVector(frame.u,Math.cos(angle)*radius).addScaledVector(frame.v,Math.sin(angle)*radius).project(this.scene.camera);
      if(!Number.isFinite(p.x)||p.z<-1||p.z>1)return null;
      return {x:(p.x+1)*this.scene.element.clientWidth/2,y:(1-p.y)*this.scene.element.clientHeight/2};
    }
    line(ctx,a,b){if(!a||!b)return;ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();}
    draw(){const g=this.control,element=this.scene.element,s=this.state;
      const frames=s?[s.frame]:g.axis?[this.frame(g.axis)]:['X','Y','Z'].map(axis=>this.frame(axis));
      const visible=g.mode==='rotate'&&frames.some(Boolean)&&!this.scene.previewReadOnly&&!this.scene.commandTool?.active;
      this.canvas.hidden=!visible;this.note.hidden=!visible;if(!visible)return;
      this.scene.camera.updateMatrixWorld();
      const ratio=Math.min(devicePixelRatio||1,2),w=element.clientWidth,h=element.clientHeight;
      if(this.canvas.width!==Math.round(w*ratio)||this.canvas.height!==Math.round(h*ratio)){this.canvas.width=Math.round(w*ratio);this.canvas.height=Math.round(h*ratio);}
      const ctx=this.canvas.getContext('2d'),style=getComputedStyle(element),color=key=>'hsl('+style.getPropertyValue(key).trim()+')';
      ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
      const active=s&&!s.outside&&!s.acquiring&&s.valid;
      for(const frame of frames.filter(Boolean)){
        const start=0,details=frame.axis!=='XYZE';ctx.globalAlpha=details ? .85 : .55;
        const token=s?'--ink':['X','Y','Z'].includes(frame.axis)?`--axis-${frame.axis.toLowerCase()}`:'--rotation-guide';
        ctx.strokeStyle=color(token);ctx.lineWidth=1;
        // 圆和刻度已在真实gizmo高清层；Canvas只保留角度文字与当前指针。
        if(details)for(let i=0;i<24;i++){
          const a=start+i*STEP;
          if(i%6===0){const p=this.projected(frame,a,frame.radius*.84);if(p){ctx.fillStyle=ctx.strokeStyle;ctx.font='10px Consolas';ctx.fillText(String(i*15)+'°',p.x+3,p.y);}}
          // 90°为真实方块抓手的闲置位置，和三维刻度使用同一基底。
        }
        if(s){const a=s.start+s.last;ctx.globalAlpha=1;ctx.strokeStyle=color(active?'--accent':'--info');ctx.lineWidth=2;
          this.line(ctx,this.projected(frame,a,frame.radius*.1),this.projected(frame,a,frame.radius*1.1));
          const p=this.projected(frame,a);if(p){ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(p.x,p.y,3,0,TAU);ctx.fill();}
        }
      }
      ctx.globalAlpha=1;const frame=frames.find(Boolean),anchor=this.projected(frame,s?s.start+s.last:UPRIGHT);
      this.note.textContent=s?`${g.axis==='E'?'视线':g.axis==='XYZE'?'自由轴':g.axis}: ${(s.last*180/Math.PI).toFixed(2)}° · ${!s.valid?'请调整视角':active?'圈内15°吸附':s.outside?'圈外自由':'圈内待吸附'}`:'圈内15°吸附 · 圈外自由';
      this.note.style.left=Math.max(4,Math.min((anchor?.x??w/2)+12,w-this.note.offsetWidth-4))+'px';
      this.note.style.top=Math.max(4,Math.min((anchor?.y??h/2)+12,h-this.note.offsetHeight-4))+'px';
    }
  }
  window.UXRotationSnap=RotationSnap;
})();
