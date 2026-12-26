// Browser/Node, XYZI in metres. The origin must be the optical centre.
(function(root){
"use strict";
function create(normal,offset,checkScene=true,tilt=0){
 const length=Math.hypot(...normal);
 if(normal.length!==3||!Number.isFinite(length)||length<1e-6||!Number.isFinite(offset)||offset<=0)throw Error("Invalid plane");
 const [nx,ny,nz]=normal.map(v=>v/length),h=offset/length;
 const history=[];let stamp=-Infinity,prev;
 function run(p,t){
  if(!(p instanceof Float32Array)||p.length%4||!Number.isFinite(t))throw Error("Expected XYZI and a numeric timestamp");
  if(t===stamp&&p===prev?.input)return prev;
  if(t<=stamp||t-stamp>.55)history.length=0;
  stamp=t;
  const n=p.length/4,d=new Float32Array(n),mask=new Uint8Array(n);
  const grid=new Map(),key=(x,y,z)=>(x*4096+y)*4096+z;
  const index=(x,y,z,w)=>key(Math.floor(x/w),Math.floor(y/w),Math.floor(z/w));
  let eligible=0,agree=0,support=0,far=0,matched=0,upper=0,removed=0,crop=0;
  const span=new Set(),current=new Set(),areas=new Map();
  for(let i=0;i<n;i++){
   const j=i*4,x=p[j],y=p[j+1],z=p[j+2];
   if(!(Math.abs(x)<160&&Math.abs(y)<160&&Math.abs(z)<160)){mask[i]=8;continue}
   d[i]=nx*x+ny*y+nz*z-h;
   if(Math.abs(d[i])<=.09)support++;
   if(d[i]>.09){mask[i]=1;crop++}
   if(d[i]>=-.32)continue;
   const id=index(x,y,z,.085);
   if(!grid.has(id))grid.set(id,[]);
   grid.get(id).push(j);
  }
  // Search both above and below the instrument. No floor or ceiling cutoff.
  for(let i=0;i<n;i++){
   if(d[i]<=.32||mask[i]===8)continue;
   far++;
   const area=index(p[4*i],p[4*i+1],p[4*i+2],.30);
   const cell=areas.get(area)||[0,0];cell[0]++;areas.set(area,cell);
   const j=4*i,x=p[j]-2*d[i]*nx,y=p[j+1]-2*d[i]*ny,z=p[j+2]-2*d[i]*nz;
   const level=p[j+2]-tilt*p[j],anchor=level<1.25&&level>-.95&&p[j]**2+p[j+1]**2<81;
   if(anchor)eligible++;
   const id=index(x,y,z,.085);
   let found=false;
   outer:for(let a=-1;a<=1;a++)for(let b=-1;b<=1;b++)for(let c=-1;c<=1;c++){
    const v=grid.get(id+key(a,b,c));if(!v)continue;
    for(const k of v)if((x-p[k])**2+(y-p[k+1])**2+(z-p[k+2])**2<=.085**2){found=true;break outer}
   }
   if(!found)continue;
   cell[1]++;mask[i]|=4;matched++;if(anchor)agree++;
   span.add(Math.floor((p[j]*ny-p[j+1]*nx)*2));
  }
  for(let i=0;i<n;i++){
   if(!(mask[i]&4))continue;
   const j=4*i;
   const [size,hits]=areas.get(index(p[j],p[j+1],p[j+2],.30));
   if(hits<.65*size)continue;
   const token=index(p[j],p[j+1],p[j+2],.14);
   current.add(token);
   if(history.reduce((s,f)=>s+Number(f.has(token)),0)<2)continue;
   mask[i]|=2;removed++;
   if(p[j+2]-tilt*p[j]>=1.25)upper++;
  }
  const valid=!checkScene||(support>=350&&matched>=90&&span.size>=6&&eligible>=100&&agree>=.53*eligible);
  if(!valid){history.length=0;removed=upper=crop=0;mask.fill(0)}
  else {history.push(current);if(history.length>4)history.shift()}
  function output(mode){
   if(!['raw','indoor','smart'].includes(mode))throw Error("Bad mode");
   const bit=mode==='indoor'?1:mode==='smart'?2:0;
   const q=new Float32Array(p.length);let k=0;
   for(let i=0;i<n;i++)if(!(mask[i]&bit)){for(let j=0;j<4;j++)q[k++]=p[i*4+j]}
   return q.slice(0,k);
  }
  return prev={input:p,agree,eligible,valid,mask,output,removed,upper,crop,matched,far,support,ready:history.length>=3};
 }
 return {run};
}
root.ReflectionFilter={create};
})(typeof module!=='undefined'&&module.exports?module.exports:globalThis);
