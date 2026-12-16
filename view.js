import * as T from '/three/three.module.js'
const get=id=>document.getElementById(id)
const colors=window.earthPalette.colors.map(c=>new T.Color('#'+c))
let renderer
export function show(data){
 const {w,h,before,after}=data,canvas=get('scene')
 if(w<2||h<2)throw Error('The preview is smaller than two blocks. Adjust the scale.')
 const dialog=get('preview')
 renderer??=new T.WebGLRenderer({canvas,antialias:true})
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(42,1,.1,10000)
 scene.background=new T.Color('#142f31')
 const sun=new T.DirectionalLight(0xfff3de,2.15)
 sun.position.set(-.6,1,.4)
 scene.add(sun,new T.HemisphereLight(0xe8f6ff,0x93775d,1.6))
 const geo=new T.PlaneGeometry(w-1,h-1,w-1,h-1)
 geo.rotateX(-Math.PI/2)
 const material=new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,flatShading:true})
 scene.add(new T.Mesh(geo,material))
 const rgb=new T.BufferAttribute(new Float32Array(w*h*3),3)
 geo.setAttribute('color',rgb)
 const low=after[0].reduce((a,b)=>Math.min(a,b)),high=after[0].reduce((a,b)=>Math.max(a,b))
 let angle=.55,pitch=.65,base=Math.max(w,h,high-low),radius=base*1.95
 function render(){
   renderer.setSize(canvas.clientWidth,canvas.clientHeight,false)
   camera.aspect=canvas.clientWidth/canvas.clientHeight
   camera.updateProjectionMatrix()
   camera.position.set(Math.sin(angle)*Math.cos(pitch),Math.sin(pitch),Math.cos(angle)*Math.cos(pitch)).multiplyScalar(radius)
   camera.lookAt(0,0,0)
   renderer.render(scene,camera)
 }
 const cube=new T.BoxGeometry(),paint=new T.MeshLambertMaterial()
 let plants
 function vegetation(y,v){
   if(plants){scene.remove(plants);plants.dispose()}
   const count=v.reduce((s,k)=>s+(k>1?3:k),0)
   plants=new T.InstancedMesh(cube,paint,count)
   const matrix=new T.Matrix4(),tint=new T.Color()
   let n=0
   function box(x,a,z,width,height,color){
     matrix.makeScale(width,height,width).setPosition(x,a,z)
     plants.setMatrixAt(n,matrix)
     plants.setColorAt(n++,tint.setHex(color))
   }
   let trees=0,grass=0
   for(let i=0;i<v.length;i++){
     if(!v[i])continue
     const x=i%w-(w-1)/2,z=Math.floor(i/w)-(h-1)/2,a=y[i]-(low+high)/2
     if(v[i]===1){box(x,a+.33,z,.48,.74,0x89bf4c);grass++}
     else{
       trees++
       box(x,a+v[i]/2,z,1,v[i],0x704627)
       box(x,a+v[i]-1,z,4.6,2,0x336a3e)
       box(x,a+v[i]+1,z,2.8,2,0x4e8a47)
     }
   }
   scene.add(plants)
   get('extent').textContent=(data.saved?'Exported ':'Estimated ')+'1:'+Number((data.denominator||1).toFixed(5))+' · Center: '+w+' × '+h+' blocks · Trees: '+trees+' · Grass: '+grass
 }
 function select(edited){
   const [y,m,v]=edited?after:before
   vegetation(y,v)
   for(let i=0;i<w*h;i++){
     geo.attributes.position.setY(i,y[i]-(low+high)/2)
     colors[m[i]].toArray(rgb.array,i*3)
   }
   geo.attributes.position.needsUpdate=rgb.needsUpdate=true
   geo.computeBoundingSphere()
   get('original').classList.toggle('active',!edited)
   get('corrected').classList.toggle('active',edited)
   const histogram={}
   for(const k of m)histogram[k]=(histogram[k]||0)+1
   get('legend').replaceChildren()
   for(const [k,v] of Object.entries(histogram).sort((a,b)=>b[1]-a[1])){
     const label=document.createElement('span')
     label.textContent=(k==='7'?'Water':get('surface').querySelector('[data-id="'+k+'"]').textContent)+' '+(v*100/m.length).toFixed(1)+'%'
     label.style.borderLeft='9px solid #'+colors[k].getHexString()
     get('legend').append(label)
   }
   render()
 }
 get('original').onclick=()=>select(false)
 get('corrected').onclick=()=>select(true)
 get('extent').textContent='Center: '+w+' × '+h+' m · Refined elevation: '+low+' ~ '+high+' m'
 canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId)
 canvas.onpointermove=e=>{
   if(!canvas.hasPointerCapture(e.pointerId))return
   angle-=e.movementX*.008
   pitch=Math.max(.05,Math.min(1.56,pitch+e.movementY*.008))
   render()
 }
 canvas.onwheel=e=>{e.preventDefault();radius=Math.min(base*5,Math.max(base*.25,radius*Math.exp(e.deltaY*.001)));render()}
 get('original').hidden=get('corrected').hidden=!!data.saved
 dialog.showModal()
 const observer=new ResizeObserver(render)
 observer.observe(canvas)
 dialog.onclose=()=>{observer.disconnect();plants.dispose();cube.dispose();paint.dispose();geo.dispose();material.dispose()}
 select(true)
}
