// Synthetic application illustrations. The model in lab.js is the sole data source.
// All coordinates are in metres until the fixed 1280 x 720 orthographic projection.
// The static Blender scenes provide context. No sensor inference runs on a rendered image.
'use strict';
const StudioScenes = (() => {
  const files = {
    people: ['door', 'pedestrian'],
    warehouse: ['warehouse0', 'warehouse1', 'warehouse3'],
    robotics: ['loop', 'robot'],
    measurement: ['bin'],
    traffic: ['road', 'car'],
    safety: ['zone', 'worker']
  };
  const cameras = {
    people: [709.901,402.762,145.627,-44.699,-71.027,-91.646,-125.917],
    warehouse: [635.906,439.884,160.517,19.325,34.119,-90.918,-135.241],
    robotics: [432.713,526.074,103.644,0,0,-95.405,-40.497],
    measurement: [647.220,457.240,167.86,-24.79,-48.133,-86.454,-149.683],
    traffic: [643.262,353.35,52.441,8.141,10.193,-41.881,-32.15],
    safety: [621.411,455.153,123.886,22.639,33.195,-84.49,-93.801]
  };
  function projection(id) {
    const [x0,y0,dx,dy,ex,ey,ez]=cameras[id];
    return (x,y=0,z=0) => [x0+x*dx+y*ex,y0+x*dy+y*ey+z*ez];
  }
  function metrics(id,r,p,t) {
    switch(id) {
      case 'people': return ['Entries',r[3],'Exits',r[4],'Position',r[1].toFixed(2)+' m'];
      case 'warehouse': return ['Present',r[2]+r[3],'Occupied',r[4]+r[5],'Minimum',p+' s'];
      case 'robotics': return ['Current error',r[6].toFixed(2)+' m','Peak so far',r[7].toFixed(2)+' m','Rotation',p+'°'];
      case 'measurement': return ['Peak height',r[2].toFixed(2)+' m','Volume',r[3].toFixed(2)+' m³','Change',(r[4]>0?'+':'')+r[4].toFixed(2)+' m³'];
      case 'traffic': return ['Lane 1',r[2],'Lane 2',r[3],'Last speed',r[4]===null?'—':r[4].toFixed(1)+' km/h'];
      case 'safety': return ['In zone',r[2]?'Yes':'No','Dwell',r[3].toFixed(1)+' s','Events',r[4]];
    }
  }
  // Use only the requested task's images. A failed download must never freeze the math.
  function load(id,ready,failed,dir='art/') {
    const assets={};
    Promise.all(files[id].map(name=>new Promise((resolve,reject)=>{
      const im=new Image();
      im.onload=()=>{assets[name]=im;resolve()};
      im.onerror=reject;
      im.src=dir+name+'.webp';
    }))).then(()=>ready(assets),failed);
  }
  const navy='#06111f',white='#ffffff',mint='#64f5d8',amber='#ffc16a',sky='#a0d9ff';
  function frame(c,id,t,p,sample,cars,assets,mode='live') {
    const P=projection(id), r=sample(id,t,p), m=metrics(id,r,p,t);
    const {abs,PI,min,max,cos,sin,hypot,round}=Math;
    const scale=1280/({people:7.90,warehouse:7.80,robotics:12.35,measurement:7.33,traffic:23.96,safety:9.98})[id];
    const clean=mode==='art',foot=mode!=='art'&&mode!=='strip';
    c.save();
    c.imageSmoothingEnabled=true;
    c.imageSmoothingQuality='high';
    function type(text,x,y,size,weight=500,colour=white,align='left') {
      c.fillStyle=colour;c.font=weight+' '+size+'px "Helvetica Neue",Arial,sans-serif';
      c.textAlign=align;c.textBaseline='alphabetic';c.fillText(String(text),x,y);
    }
    function poly(points,stroke,lineWidth,fill=null,dash=[]) {
      c.beginPath();c.moveTo(...points[0]);
      for(let i=1;i<points.length;i++)c.lineTo(...points[i]);
      if(fill){c.fillStyle=fill;c.fill()}
      if(stroke){c.lineWidth=lineWidth;c.strokeStyle=stroke;c.setLineDash(dash);c.stroke();c.setLineDash([])}
    }
    function edge(points,colour,width=5,dash=[]) {
      poly(points,'rgba(0,9,23,.67)',width+4,null,dash);poly(points,colour,width,null,dash);
    }
    function mark([x,y],colour,radius=7){
      c.beginPath();c.arc(x,y,radius,0,2*PI);
      c.fillStyle=colour;c.fill();c.lineWidth=3;c.strokeStyle=navy;c.stroke();
    }
    function region(x,y,w,d) {
      return [[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]].map(([s,k])=>P(x+s*w/2,y+k*d/2));
    }
    function sticker(text,x,y,colour=white,size=27,align='center') {
      c.save();
      c.font='600 '+size+'px "Helvetica Neue",Arial,sans-serif';
      let w=c.measureText(text).width;
      const cx=min(1256-w/2,max(24+w/2,x+(align==='center'?0:w*(align==='left'?.5:-.5))));
      c.fillStyle='rgba(4,14,27,.92)';c.fillRect(cx-w/2-13,y-size-8,w+26,size+20);
      type(text,cx,y,size,600,colour,'center');c.restore();
    }
    function backdrop(name) { c.drawImage(assets[name],0,0,1280,720) }
    function model(name,index,x,y,height,width) {
      const im=assets[name], side=im.width/4, [u,v]=P(x,y,height), s=width*scale;
      c.drawImage(im,side*(index%4),side*Math.floor(index/4),side,side,u-s/2,v-s/2,s,s);
    }
    function shade(x,y,w,d,strength=.57,angle=0) {
      c.save();c.translate(x,y);c.rotate(angle);c.scale(w,d);
      const gradient=c.createRadialGradient(0,0,.15,0,0,1);
      gradient.addColorStop(0,'rgba(4,8,16,'+strength+')');gradient.addColorStop(1,'rgba(4,8,16,0)');
      c.fillStyle=gradient;c.fillRect(-1,-1,2,2);c.restore();
    }
    function walk(x) {
      const visitor=id==='people', wayBack=visitor&&t>5;
      const n=round(t*(visitor?6:5))%8+(wayBack?8:0);
      const [u,v]=P(x,0,0);
      shade(u,v,.44*scale,.158*scale,.58,visitor?-.296:.185);
      shade(u+(visitor?1:-1)*.18*scale,v-.163*scale,.373*scale,.154*scale,.32,visitor?-.578:.643);
      mark([u,v],mint,7);
      // Both sprites are cut from 2.56 m square render windows centered 0.92 m above grade.
      model(visitor?'pedestrian':'worker',n,x,0,.92+(visitor&&x>0&&x<1.67?.071:0),2.56);
    }
    function arrow(x,y,ux,uy,colour,h=21) {
      const l=hypot(ux,uy);if(l===0)return;
      const dx=h*ux/l,dy=h*uy/l;
      edge([[x-dx-.56*dy,y-dy+.56*dx],[x,y],[x-dx+.56*dy,y-dy-.56*dx]],colour,5);
    }
    function dimTop(y0,y1,alpha=.81){
      const g=c.createLinearGradient(0,y0,0,y1);
      g.addColorStop(0,'rgba(4,13,24,'+alpha+')');g.addColorStop(1,'rgba(4,13,24,0)');
      c.fillStyle=g;c.fillRect(0,min(y0,y1),1280,abs(y1-y0));
    }
    function footer(items) {
      if(!foot)return;
      dimTop(720,491,.98);
      dimTop(749,551,.91);
      const d=1180/items.length;
      for(let j=0;j<items.length;j++){
        const [lab,val,col]=items[j], x=51+j*d;
        type(lab,x,616,32,500,'#e7edf3');
        type(val,x,679,53,600,col||white);
      }
    }
    if(!assets){
      c.fillStyle=navy;c.fillRect(0,0,1280,720);
      type(mode==='fallback'?'Scene unavailable. The values remain interactive.':'Loading scene…',51,330,37);
      footer([[m[0],m[1]],[m[2],m[3]],[m[4],m[5]]]);c.restore();return m;
    }
    if(id==='people'){
      backdrop('door');
      const x=r[1], d=t<=5?1:-1, lo=P(p,-1.26,.067),hi=P(p,1.26,.067);
      const q=P(x),start=P(d===1?-3:1.5);
      edge([lo,hi],amber,6);mark(lo,amber);mark(hi,amber);
      if(t>0)edge([start,q],mint,6);
      const [u,v]=P(x+d*.661);
      arrow(u,v,145*d,-44.7*d,mint);
      walk(x);
      if(!clean){
        // Keep the label on the near edge when the visitor passes behind the far end.
        const near=abs(x-p+1.04)<1.01;
        if(near)sticker('Gate',lo[0]+20,min(lo[1]+14,560),amber,28,'left');
        else sticker('Gate',hi[0]-13,hi[1]-22,amber,28,'right');
      }
      footer([['Entries',r[3],mint],['Exits',r[4]],['Position',m[5]]]);
    }
    if(id==='warehouse'){
      backdrop('warehouse'+(r[2]+2*r[3]));
      const cells=[];
      for(let j=0;j<2;j++){
        const x=j?1.4:-1.4,inBay=r[2+j],ok=r[4+j],color=ok?mint:inBay?amber:'#dae3ee';
        const edges=region(x,0,2,1.77);
        // Hide the far edge of the rectangle where the pallet occludes the floor.
        const rim=inBay?[edges[3],edges[0],edges[1],edges[2],P(x+.64,.885)]:edges;
        edge(rim,color,4.5);
        if(inBay){
          const h=j?1.096:1.544;
          for(let u of [-1,1])for(let v of [-1,1]){
            const q=P(x+u*.775,v*.637,h);
            const corner=[P(x+u*.669,v*.637,h),q,P(x+u*.775,v*.53,h),q,P(x+u*.775,v*.637,h-.121)];
            edge(corner,white,2);
          }
        }
        cells.push([j?'Bay B':'Bay A',ok?'Occupied':inBay?'Waiting':'Empty',color,inBay?(t-(j?4:1)).toFixed(1)+' s':'']);
      }
      if(foot){
        dimTop(720,500,.98);dimTop(753,537,.92);
        for(let j=0;j<2;j++){
          const [name,state,color,dwell]=cells[j],x=53+j*624;
          type(name,x,613,30,500,color);type(state,x,677,52,600);type(dwell,x+495,677,51,500,color,'right');
        }
        poly([[619,599],[619,676]],'#97aabd77',2);
      }
    }
    if(id==='safety'){
      backdrop('zone');
      const x=(t-5)*.65,regionColor=r[2]?amber:white;
      const path=region(0,0,3.9,2.26);
      poly(path,null,0,r[2]?'rgba(242,142,26,.24)':'rgba(224,241,255,.10)');edge(path,regionColor,5);
      const line=[P(-3.25),P(x)];edge(line,mint,5);
      if(t>=2)mark(P(-1.95),amber,8);if(t>=8)mark(P(1.95),amber,8);
      walk(x);
      if(!clean){
        const [u,v]=P(-1.95,-1.13);
        sticker('Zone',u+16,v+41,regionColor,27,'left');
      }
      footer([['Inside',m[1]],['Dwell / limit',r[3].toFixed(1)+' / '+p+' s',r[2]?amber:white],['Events',r[4],r[4]?mint:white]]);
    }
    if(id==='traffic'){
      backdrop('road');
      const gate=[P(p,-3.56),P(p,3.56)];
      edge(gate,amber,6);mark(gate[0],amber);mark(gate[1],amber);
      cars.forEach(([when,lane,v],i)=>{
        const x=(t-when)*v,y=lane===1?1.78:-1.78,[u,w]=P(x,y);
        if(u<-180||u>1460)return;
        const hit=when+p/v,passed=hit>=0&&hit<=t;
        edge([P(x-Math.sign(v)*3.531,y),P(x,y)],passed?mint:white,4);
        shade(u+8,w-5,158,65,.83,.152);shade(u,w,114,41,.96,.14);
        model('car',i,x,y,.682,5.28);
        // A count is recorded at the centre of a vehicle, not at its bumper.
        mark([u,w-18],passed?mint:white,7.5);
      });
      if(!clean)sticker('Gate',gate[1][0],gate[1][1]-30,amber,28);
      footer([['Lane 1   →',r[2],mint],['Lane 2   ←',r[3],mint],['Last crossing',m[5]]]);
    }
    if(id==='robotics'){
      backdrop('loop');
      const ref=[[0,0],[4,0],[4,4],[0,4],[0,0]];
      const estimate=[];
      for(let j=0;j<=Math.floor(t/2.5);j++){
        const row=sample(id,2.5*j,p);estimate.push(P(row[4],row[5]));
      }
      const target=P(r[4],r[5]),position=P(r[2],r[3]);
      estimate.push(target);
      edge(ref.map(q=>P(...q)),white,4,[14,10]);
      edge(estimate,mint,6);
      if(t>=5&&p!==0){
        const worst=sample(id,5,p),f=P(4,4),q=P(worst[4],worst[5]);
        edge([f,q],amber,5);mark(f,white,8);mark(q,mint,8);
      }
      // Show the robot on the reference route; only the plotted estimate rotates.
      shade(position[0]+7,position[1],65,43,.76);
      model('robot',Math.floor(t/2.5)%4,r[2],r[3],.228,1.51);
      if(r[6]>.008)edge([position,target],amber,5);
      mark(target,mint,9);mark(position,white,5.4);
      if(!clean){
        const u=638;
        c.save();c.shadowColor='rgba(0,0,0,.9)';c.shadowBlur=6;
        poly([[u-100,293],[u-51,293]],white,5,null,[9,6]);
        poly([[u-100,348],[u-51,348]],mint,6);
        type('Reference',u-33,303,28,600,white);
        type('Estimate',u-33,358,28,600,mint);c.restore();
      }
      footer([['Heading',m[5]],['Error now',m[1]],['Peak error',m[3],amber]]);
    }
    if(id==='measurement'){
      backdrop('bin');
      // Slip-free analytical projection. No height quantization or stored screenshot.
      const [u,v]=P(0,0),rx=scale*r[1],ry=rx*sin(31*PI/180),h=-cameras[id][6]*r[2],h0=-cameras[id][6];
      shade(u+29,v-22,rx+68,ry+33,.92);
      c.save();c.translate(u,v);
      let seed=181243;
      const random=()=>((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296);
      // The rear arc is hidden when the cone rises above the line of sight.
      const minor=Math.asin(min(1,ry/h)),begin=-minor,end=PI+minor;
      const xy=(s,a)=>[s*rx*cos(a),s*ry*sin(a)-(1-s)*h];
      function arc(s,n=160) {
        return Array.from({length:n+1},(_,j)=>xy(s,begin+j/n*(end-begin)));
      }
      const base=arc(1);
      for(let i=0;i<160;i++){
        const k=begin+(end-begin)*i/160;
        const lit=cos(k-2.52);
        const overlap=xy(1,k+(end-begin)/154);
        poly([[0,-h],base[i],overlap],null,0,'rgb('+round(198+38*lit)+','+round(136+46*lit)+','+round(74+37*lit)+')');
      }
      for(let i=0;i<11515;i++){
        const s=Math.sqrt(random()),a=begin+(end-begin)*random(),q=xy(s,a);
        const width=.73+random()*1.98;
        c.fillStyle=random()>.49?'rgba(255,241,217,.24)':'rgba(85,43,12,.2)';
        c.fillRect(q[0],q[1],width,width*.86);
      }
      for(let j=1;j<9;j++)poly(arc(j/9,88),'rgba(255,238,198,.67)',1.45);
      poly(base,'#f9e4bc',3);
      if(!clean){
        edge([[-rx,0],[0,-h0],[rx,0]],white,3.2,[12,10]);
        edge([[-rx,0],[0,-h],[rx,0]],mint,5);
        edge([[0,0],[0,-h]],mint,3);
        mark([0,-h],mint,8);mark([0,0],white,5.5);
        const y=-h;
        edge([[0,y],[rx+60,y]],mint,2.2,[7,6]);edge([[rx+36,y],[rx+36,0]],mint,3);
        edge([[rx+6,0],[rx+53,0]],mint,3);
        sticker(r[2].toFixed(2)+' m',rx+66,y*.5+6,mint,28,'left');
      }
      c.restore();
      footer([['Radius',r[1].toFixed(2)+' m'],['Volume',m[3]],['Change',m[5],r[4]<0?amber:mint]]);
    }
    if(mode==='poster'){
      dimTop(-18,113,.87);
      type('Simulation',44,55,29,600,white);
      type(t.toFixed(1)+' s',1235,55,29,600,white,'right');
    }
    c.restore();
    return m;
  }
  return {files,projection,metrics,load,frame};
})();
if(typeof module!=='undefined')module.exports=StudioScenes;
