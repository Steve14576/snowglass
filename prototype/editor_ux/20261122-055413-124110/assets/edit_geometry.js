/* 编辑命令的取点与临时预览；不写对象树，不参与生产。 */
(() => {
  'use strict';
  const PLANES={xy:[0,1,2],xz:[0,2,1],yz:[1,2,0]},axis=i=>new THREE.Vector3().setComponent(i,1);
  const tint=(token='--edit-preview')=>{
    const [h,s,l]=getComputedStyle(document.documentElement).getPropertyValue(token).trim().split(/\s+/).map(parseFloat);
    return [h,s,l].every(Number.isFinite)?new THREE.Color().setHSL(h/360,s/100,l/100):new THREE.Color(0xffbd69);
  };
  const numbers=text=>{const raw=String(text).trim(),tokens=/[,，;；]/.test(raw)?raw.split(/[,，;；]/):raw.split(/\s+/);if(tokens.some(v=>!v.trim()))throw Error('数值不能留空');return tokens.map(Number);};
  function vector(text){const v=numbers(text);if(v.length!==3||v.some(n=>!Number.isFinite(n)))throw Error('输入三个世界坐标，例如 0, 0, 0（mm）');return v;}
  function scalar(text,positive=true){const v=numbers(text);if(v.length!==1||!Number.isFinite(v[0])||(positive?v[0]<=0:v[0]===0))throw Error(positive?'输入正的长度数值（mm）':'输入非零高度（mm，可负）');return v[0];}
  function textFrame(position,plane){const rotation=plane==='xy'?new THREE.Matrix4():plane==='xz'?new THREE.Matrix4().makeRotationX(Math.PI/2):new THREE.Matrix4().makeRotationY(Math.PI/2);
    return new THREE.Matrix4().makeTranslation(...position).multiply(rotation).multiply(UXCoordinates.inverse());}
  class Geometry {
    constructor(scene){this.scene=scene;this.preview=new THREE.Group();this.hidden=new THREE.Group();this.hits=[];scene.scene.add(this.preview,this.hidden);}
    ray(e){const rect=this.scene.renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();this.scene.camera.updateMatrixWorld();ray.setFromCamera(new THREE.Vector2((e.clientX-rect.left)/rect.width*2-1,1-(e.clientY-rect.top)/rect.height*2),this.scene.camera);return ray;}
    point(e,plane,base=[0,0,0]){const normal=axis(PLANES[plane][2]),p=new THREE.Plane().setFromNormalAndCoplanarPoint(normal,new THREE.Vector3(...base));return this.ray(e).ray.intersectPlane(p,new THREE.Vector3())?.toArray()||null;}
    along(e,base,i){const ray=this.ray(e).ray,a=axis(i),v=ray.origin.clone().sub(new THREE.Vector3(...base)),dot=ray.direction.dot(a),den=1-dot*dot;if(den<1e-8)return null;
      const length=(a.dot(v)-dot*ray.direction.dot(v))/den,t=(dot*a.dot(v)-ray.direction.dot(v))/den;if(t<0)return null;return length;}
    sample(c,e,locked=false){const s=c.step(),v=c.values;
      if(s.type==='point')return this.point(e,c.plane,s.base?.(c)||[0,0,0]);
      if(s.type==='scalar'){
        if(s.axis!==undefined){const n=this.along(e,s.base(c),typeof s.axis==='function'?s.axis(c):s.axis);return n===null?null:(s.signed?n:Math.abs(n))*(s.factor||1);}
        const p=this.point(e,c.plane,v.center||v.position||[0,0,0]);if(p&&(locked||c.drag||!(c.input||'').trim()))c.measurePoint=p.slice();return p?new THREE.Vector3(...p).distanceTo(new THREE.Vector3(...(v.center||v.position||[0,0,0]))):null;
      }return null;}
    clear(group=this.preview){this.scene.clear(group);}
    reset(){this.clear();this.clear(this.hidden);this.hits=[];this.scene.render();}
    mark(p,selected=true){if(!Array.isArray(p)||p.length!==3||p.some(v=>!Number.isFinite(v)))return;
      const geometry=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...p)]),point=new THREE.Points(geometry,new THREE.PointsMaterial({color:tint(selected?'--edit-preview':'--info'),size:selected?9:6,sizeAttenuation:false,depthTest:false,depthWrite:false}));
      point.renderOrder=100;point.frustumCulled=false;this.preview.add(point);
    }
    measurement(c){const s=c.step();if(s.type!=='scalar')return;const current=c.current(),value=Number.isFinite(current)?current:Number.isFinite(c.hover)?c.hover:null,selected=Number.isFinite(current),base=new THREE.Vector3(...(s.base?.(c)||c.values.center||c.values.position||[0,0,0]));
      let from=base.clone(),to=base.clone(),direction;
      if(s.axis!==undefined){const i=typeof s.axis==='function'?s.axis(c):s.axis;direction=axis(i);
        if(value===null){const distance=Math.max(.001,this.scene.camera.position.distanceTo(base)),span=distance*2*Math.tan(this.scene.camera.fov*Math.PI/360)*72/Math.max(1,this.scene.renderer.domElement.clientHeight);
          const guide=new THREE.Line(new THREE.BufferGeometry().setFromPoints([base.clone().addScaledVector(direction,-span/2),base.clone().addScaledVector(direction,span/2)]),new THREE.LineDashedMaterial({color:tint('--axis-'+['x','y','z'][i]),dashSize:span/16,gapSize:span/24,depthTest:false,depthWrite:false}));guide.computeLineDistances();guide.renderOrder=98;guide.frustumCulled=false;this.preview.add(guide);return;
        }
        const extent=value/(s.factor||1);if(s.factor===2){from.addScaledVector(direction,-extent);to.addScaledVector(direction,extent);}else to.addScaledVector(direction,extent);
      }else{if(value===null)return;direction=c.measurePoint?new THREE.Vector3(...c.measurePoint).sub(base):axis(PLANES[c.plane][0]);if(direction.lengthSq()<1e-12)direction=axis(PLANES[c.plane][0]);to.addScaledVector(direction.normalize(),value);}
      const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints([from,to]),new THREE.LineBasicMaterial({color:tint(selected?'--edit-preview':'--info'),depthTest:false,depthWrite:false}));line.renderOrder=99;line.frustumCulled=false;this.preview.add(line);this.mark(from.toArray(),selected);this.mark(to.toArray(),selected);
    }
    feedback(c){const seen=new Set();for(const key of ['center','corner','opposite','position']){const p=c.values[key];if(!Array.isArray(p))continue;const signature=p.join(',');if(!seen.has(signature)){seen.add(signature);this.mark(p);}}
      if(c.step().type==='point'){const current=c.current(),p=Array.isArray(current)?current:c.hover;if(Array.isArray(p))this.mark(p,Array.isArray(current));}
      this.measurement(c);
    }
    wire(geometry,matrix){const line=new THREE.LineSegments(new THREE.EdgesGeometry(geometry),new THREE.LineBasicMaterial({color:tint(),depthTest:false}));geometry.dispose();line.matrixAutoUpdate=false;line.matrix.copy(matrix);this.preview.add(line);}
    box(c){const v=c.values,current=c.current();if(c.id!=='box')return null;
      if((v.boxMode||'three')==='center'){
        let center=v.center?.slice(),dims=(v.dims||[0,0,0]).slice();
        if(c.step().key==='center')center=current||c.hover;
        const i=c.step().dimension;if(i!==undefined)dims[i]=current||c.hover||0;
        return center?{center,dims}:null;
      }
      if(!v.corner)return null;
      const axes=PLANES[c.plane],other=c.step().key==='opposite'?(current||c.hover||v.opposite):v.opposite;if(!Array.isArray(other))return null;
      const center=v.corner.map((n,i)=>(n+other[i])/2),dims=v.corner.map((n,i)=>Math.abs(other[i]-n));
      const h=c.step().key==='height'?(current??c.hover??v.height):v.height;if(h!==null&&h!==undefined){dims[axes[2]]=Math.abs(h);center[axes[2]]=v.corner[axes[2]]+h/2;}
      return {center,dims};
    }
    text(value,font,height,frame){const size=UXAnnotationMath.dimensions(value,font,height),metric=size.metric,canvas=document.createElement('canvas'),limit=this.scene.renderer.capabilities.maxTextureSize,ratio=Math.min(1,limit/metric.canvasWidth,limit/metric.canvasHeight);canvas.width=Math.max(1,Math.ceil(metric.canvasWidth*ratio));canvas.height=Math.max(1,Math.ceil(metric.canvasHeight*ratio));
      const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);ctx.font=metric.cssFont;ctx.fillStyle='hsl('+getComputedStyle(document.documentElement).getPropertyValue('--edit-preview').trim()+')';ctx.fillText(value,metric.padding+metric.left,metric.padding+metric.ascent);
      const texture=new THREE.CanvasTexture(canvas),mesh=new THREE.Mesh(new THREE.PlaneGeometry(1,1),new THREE.MeshBasicMaterial({map:texture,transparent:true,alphaTest:.01,side:THREE.DoubleSide,depthTest:false}));
      mesh.matrixAutoUpdate=false;mesh.matrix.copy(frame).multiply(UXCoordinates.basis()).multiply(new THREE.Matrix4().makeScale(metric.canvasWidth*size.factor,metric.canvasHeight*size.factor,1));this.preview.add(mesh);}
    show(c){this.clear();const current=c.current(),v=c.values;
      if(c.id==='box'){const b=this.box(c);if(b)this.wire(new THREE.BoxGeometry(...b.dims.map(n=>Math.max(.00001,n))),new THREE.Matrix4().makeTranslation(...b.center));}
      else if(c.id==='sphere'){
        const center=c.step().key==='center'?(current||c.hover||v.center):v.center;if(Array.isArray(center)){const r=c.step().key==='radius'?(current??c.hover??v.radius):v.radius;if(r>0)this.wire(new THREE.SphereGeometry(r,24,16),new THREE.Matrix4().makeTranslation(...center));}
      }else if(c.id==='text-free'){
        const p=c.step().key==='position'?(current||c.hover||v.position):v.position;if(p&&v.text){this.text(v.text,v.labelFont,v.labelSize,textFrame(p,c.plane));}
      }else if(c.id==='text-labels'&&v.source){
        try{const plan=c.model.planLabels(v.source,{axis:v.axis||'z',mode:v.mode??2,side:v.side||'',gap:v.gap??1});for(const l of plan.labels)this.text(l.text,plan.font,plan.height,new THREE.Matrix4().fromArray(l.matrix));}catch{}
      }
      this.feedback(c);this.scene.render();
    }
    reveal(model){this.clear(this.hidden);this.hits=[];
      for(const id of model.leaves(['work','refs','annotations'])){const n=model.nodes.get(id);if(model.active(id))continue;let target=id;
        for(const ancestor of model.ancestors(id))if(model.canHide(ancestor)&&!model.active(ancestor))target=ancestor;
        let geometry,pickGeometry,matrix=model.world(id);
        if(n.type==='ghost'){const d=n.data;geometry=d.shape==='box'?new THREE.BoxGeometry(...d.dims):d.shape==='sphere'?new THREE.SphereGeometry(d.radius,24,16):new THREE.CylinderGeometry(d.radius,d.radius,d.height,24);matrix=model.geometryFrame(id);}
        else if(n.type==='label'){geometry=new THREE.PlaneGeometry(1,1);pickGeometry=new THREE.BoxGeometry(1,1,UXAnnotationView.hitDepth(model.resolve(id,'labelDepth').value));}
        else geometry=new THREE.BoxGeometry(1,1,1);
        const mesh=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:tint(),wireframe:true,side:THREE.DoubleSide,depthTest:false}));mesh.matrixAutoUpdate=false;mesh.matrix.copy(matrix);mesh.userData={id:target,proxyRole:'cross'};
        const outline=new THREE.LineSegments(new THREE.EdgesGeometry(geometry),new THREE.LineBasicMaterial({color:0xffd24a,depthTest:false,visible:false}));outline.matrixAutoUpdate=false;outline.matrix.copy(matrix);outline.userData={id:target,proxyRole:'outline'};this.hidden.add(mesh,outline);
        let hit=mesh;
        if(pickGeometry){hit=new THREE.Mesh(pickGeometry,new THREE.MeshBasicMaterial({visible:false}));hit.matrixAutoUpdate=false;hit.matrix.copy(matrix);hit.userData.id=target;this.hidden.add(hit);}
        this.hits.push(hit);
      }this.scene.render();}
    select(ids){const chosen=new Set(ids);
      for(const mesh of this.hidden.children){const selected=chosen.has(mesh.userData.id);
        if(mesh.userData.proxyRole==='cross')mesh.material.visible=!selected;
        else if(mesh.userData.proxyRole==='outline')mesh.material.visible=selected;
      }this.scene.render();}
    hiddenPick(e){this.hidden.updateMatrixWorld(true);return this.ray(e).intersectObjects(this.hits,false)[0]?.object.userData.id||null;}
    hiddenBox(rect,crossing=false){this.hidden.updateMatrixWorld(true);const r=this.scene.renderer.domElement.getBoundingClientRect(),targets=this.hidden.children.filter(m=>m.material.visible!==false);return [...new Set(targets.filter(m=>{
      // 点选厚盒只扩大单击命中；左右框选仍按原可见平面／线框计算。
      m.geometry.computeBoundingBox();const b=m.geometry.boundingBox,p=new THREE.Vector3();let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
      for(const x of [b.min.x,b.max.x])for(const y of [b.min.y,b.max.y])for(const z of [b.min.z,b.max.z]){p.set(x,y,z).applyMatrix4(m.matrixWorld).project(this.scene.camera);const sx=r.left+(p.x+1)*r.width/2,sy=r.top+(1-p.y)*r.height/2;left=Math.min(left,sx);right=Math.max(right,sx);top=Math.min(top,sy);bottom=Math.max(bottom,sy);}
      return crossing?right>=rect.left&&left<=rect.right&&bottom>=rect.top&&top<=rect.bottom:left>=rect.left&&right<=rect.right&&top>=rect.top&&bottom<=rect.bottom;
    }).map(m=>m.userData.id))];}
  }
  window.UXEditGeometry={Geometry,PLANES,vector,scalar,textFrame};
})();
