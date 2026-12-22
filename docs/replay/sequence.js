'use strict';
const Sequence=(()=>{
 function requireValue(ok,msg){if(!ok)throw Error(msg)}
 function seconds(s){
  const a=/^(\d{1,12})(?:\.(\d{1,9}))?$/.exec(s.replace(/^0[Ee]-\d+$/,'0'));
  requireValue(a,'Use nonnegative seconds with at most 9 decimal places.');
  return BigInt(a[1])*1000000000n+BigInt((a[2]||'').padEnd(9,'0'));
 }
 function parse(text,files){
  const [head,...lines]=text.trim().split(/\r?\n/),cols=head.split(',');
  requireValue(cols[0]==='file'&&cols[1]==='time_s'&&new Set(cols).size===cols.length,'Expected file,time_s as the first columns.');
  requireValue(lines.length>=2&&lines.length<=3000,'Choose 2–3000 frames.');
  let last=null,first,frame;const seen=new Set();
  return lines.map((line,i)=>{
   const a=line.split(','),name=a[0],ns=seconds(a[1]||''),id=a[cols.indexOf('frame_id')]||'';
   requireValue(a.length===cols.length&&/^[^/\\:"\r\n]+\.pcd$/i.test(name)&&files.has(name)&&!seen.has(name),'Missing, repeated or invalid PCD at row '+(i+2));
   if(!i){first=ns;frame=id}
   requireValue(id===frame&&(!cols.includes('frame_id')||!!id),'Frame ID missing or changed. Transform scans first.');
   requireValue(last===null||ns>last,'Duplicate or reversed time at row '+(i+2));
   const dt=i?Number(ns-last)/1e9:0;
   requireValue(ns-first<=86400000000000n,'Split recordings longer than one day.');
   seen.add(name);last=ns;
   return {file:files.get(name),name,ns:String(ns),t:Number(ns-first)/1e9,dt,frame,gap:dt>.35};
  });
 }
 function example(i){
  const a=[];
  for(let j=0;j<800;j++){
   const u=j*Math.PI/400,r=5+.5*Math.sin(5*u);
   a.push(r*Math.cos(u),r*Math.sin(u),-.6+j%6*.2)
  }
  for(let j=0;j<100;j++)a.push(2.5+(j%10-5)*.028,(i-20)*.065+(Math.floor(j/10)-5)*.028,.2+j%5*.1);
  return new Float64Array(a);
 }
 function step(xyz,r,prior,fixed,min=10){
  let count=0,zone=0,near=Infinity,gate=0,road=0,span=[Infinity,-Infinity],cells=new Set();
  for(let i=0;i<xyz.length;i+=3){
   const x=xyz[i],y=xyz[i+1],z=xyz[i+2];
   requireValue(Number.isFinite(x)&&Number.isFinite(y)&&Number.isFinite(z)&&Math.max(Math.abs(x),Math.abs(y),Math.abs(z))<10000,'Check finite XYZ in local meters.');
   if(x===0&&y===0&&z===0)continue;
   count++;
   if(z< -1||z>1.5)continue;
   const d=Math.hypot(x,y);
   if(d>.05)near=Math.min(near,d);
   if(x>=2&&x<=3&&Math.abs(y)<=.4){zone++;span=[Math.min(span[0],x),Math.max(span[1],x)]}
   if(x>1&&x<2&&Math.abs(y)<.4)gate++;
   if(Math.abs(x)<1&&y>2&&y<6)road++;
   if(d<10)cells.add(Math.floor(x*5)*200+Math.floor(y*5));
  }
  requireValue(count,'No usable points.');
  const reset=!prior||r.gap,on=zone>=min;
  return {file:r.name,time_ns:r.ns,frame_id:r.frame||'unconfirmed',seconds:r.t,interval_s:r.dt,gap:r.gap,points:count,gate,zone,road,cells:cells.size,nearest_m:near===Infinity?null:near,span_m:zone>=2?span[1]-span[0]:null,
   state:fixed?(on?'above':'below'):'sensor-relative',transition:!fixed||reset||prior.state===(on?'above':'below')?'':on?'enter':'exit',
   dwell_s:fixed&&on?(!reset&&prior.state==='above'?prior.dwell_s+r.dt:0):null};
 }
 return {parse,step,example};
})();
if(typeof module!=='undefined')module.exports=Sequence;
