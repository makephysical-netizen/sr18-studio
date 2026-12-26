'use strict';
// Keep original bytes and types separate from the geometry view.
const ScanCore=(()=>{
 const limit=64*1024*1024, max=500000;
 const check=(v,msg)=>{if(!v) throw Error(msg)};
 const numeric=/^[+-]?(?:(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|inf(?:inity)?|nan)$/i;
 const getters={F4:'getFloat32',F8:'getFloat64',I1:'getInt8',I2:'getInt16',I4:'getInt32',I8:'getBigInt64',U1:'getUint8',U2:'getUint16',U4:'getUint32',U8:'getBigUint64'};
 const decoder=new TextDecoder('ascii');
 function scalar(v,t){
  check(v.length<=64 && v.length>0,'Missing or oversized value.');
  if(t[0]==='F'){
   check(numeric.test(v),'Invalid float. Use a numeric XYZ table.');
   if(/inf/i.test(v))return v[0]==='-'?-Infinity:Infinity;
   let x=t==='F4'?Math.fround(Number(v)):Number(v);
   check(!Number.isFinite(x)?/nan/i.test(v):true,'Float overflow.');
   return x;
  }
  check(/^[+-]?\d+$/.test(v),'Invalid integer column.');
  const signed=t[0]==='I',bits=BigInt(+t[1]*8-Number(signed)),top=1n<<bits,x=BigInt(v);
  check(x<top&&x>=(signed?-top:0n),'Integer outside declared range.');
  return x;
 }
 function decode(buffer,table=false){
  check(buffer.byteLength>0&&buffer.byteLength<=limit,'Use a nonempty file up to 64 MiB.');
  const raw=new Uint8Array(buffer),h=Object.create(null);
  let pos=0;
  function line(header){
   let stop=raw.indexOf(10,pos);
   check(!header||(stop>=0&&stop<8192),'Missing DATA or oversized header.');
   if(stop<0)stop=raw.length;
   check(stop-pos<=8192,'Row exceeds 8192 bytes.');
   const s=decoder.decode(raw.subarray(pos,stop));pos=stop+1;
   check(!/[^\x00-\x7F]/.test(s),'Expected ASCII input.');
   return s.trim();
  }
  if(table){
   h.FIELDS=line(true).split(',').map(s=>s.trim());h.TYPE=h.FIELDS.map(()=>'F');h.SIZE=h.FIELDS.map(()=>'8');h.DATA=['csv'];
  }else while(!h.DATA){
   const l=line(true);if(!l||l.startsWith('#'))continue;
   const [k,...args]=l.split(/\s+/);
   check(args.length&&!(k in h),'Duplicate or empty PCD header field.');
   h[k]=args;
  }
  const fields=h.FIELDS||[],m=fields.length,xyz=['x','y','z'].map(k=>fields.indexOf(k));
  check(!h.VERSION||['0.7','.7'].includes(h.VERSION.join(' ')),'Expected PCD v0.7.');
  check(m>=3&&m<=48&&xyz.every(i=>i>=0)&&new Set(fields).size===m&&fields.every(k=>/^[a-zA-Z_][a-zA-Z_0-9]*$/.test(k)),'Use distinct x, y and z columns.');
  check(h.TYPE?.length===m&&h.SIZE?.length===m&&(!h.COUNT||h.COUNT.length===m&&h.COUNT.every(v=>v==='1')),'Use scalar fields with matching sizes.');
  const types=fields.map((_,i)=>h.TYPE[i]+h.SIZE[i]),encoding=h.DATA.join(' ');
  check(types.every(t=>Object.hasOwn(getters,t))&&xyz.every(i=>/^F[48]$/.test(types[i])),'Use float32 or float64 XYZ.');
  const dim=k=>{check(/^\d{1,8}$/.test(h[k]?.join(' ')),'Check PCD dimensions.');return +h[k][0]};
  let n=table?0:dim('POINTS');
  check(table||n>0&&n<=max&&n===dim('WIDTH')*dim('HEIGHT'),'Check PCD dimensions. Limit 500,000 points.');
  check(table||['ascii','binary'].includes(encoding),'Export an ASCII or uncompressed binary PCD.');
  let points=new Float64Array((table?Math.min(max,Math.ceil(raw.length/5)):n)*3);
  if(encoding==='binary'){
   let stride=0;const offset=types.map(t=>{let b=stride;stride+=+t[1];return b});
   check(raw.length-pos===stride*n,'Binary length mismatch. Re-export a complete scan.');
   const view=new DataView(buffer);
   for(let i=0;i<n;i++,pos+=stride)for(let j=0;j<3;j++){
    const col=xyz[j];points[i*3+j]=view[getters[types[col]]](pos+offset[col],true);
   }
  }else{
   let i=0;
   while(pos<raw.length){
    const s=line(false);if(!s)continue;
    const tokens=table?s.split(',').map(v=>v.trim()):s.split(/\s+/);
    check(tokens.length===m&&i<(table?max:n),'Row width or point count mismatch.');
    const values=tokens.map((v,l)=>scalar(v,types[l]));
    for(let j=0;j<3;j++)points[i*3+j]=values[xyz[j]];
    i++;
   }
   check(i>0&&(table||i===n),'Truncated or empty table.');
   if(table){n=i;points=points.slice(0,n*3)}
  }
  return {points,meta:{fields,types,encoding,points:n}};
 }
 const scale={unknown:1,m:1,mm:.001,cm:.01};
 function analyze(frame,{unit='unknown',band=[-.5,.5],box=null,centered=false}={}){
  check(Object.hasOwn(scale,unit),'Choose a scale.');
  for(const [limits,n] of [[band,2],[box,6]]){
   if(limits===null&&n===6)continue;
   check(limits?.length===n&&limits.every((v,i)=>Number.isFinite(v)&&(!(i%2)||v>=limits[i-1])),'Use finite bounds, minimum first.');
  }
  const points=frame.points,s=scale[unit],full=Array(36).fill(0),filtered=full.slice(),dist=[];
  const mask=new Uint8Array(points.length/3),bins=new Int8Array(points.length/3).fill(-1);
  let rejected=0,axis=0;
  for(let i=0;i<points.length;i+=3){
   const x=points[i]*s,y=points[i+1]*s,z=points[i+2]*s;
   if(!Number.isFinite(x)||!Number.isFinite(y)||!Number.isFinite(z)||x===0&&y===0&&z===0){rejected++;continue}
   check(Math.max(Math.abs(x),Math.abs(y),Math.abs(z))<=1e12,'Check coordinate scale.');
   const inside=z>=band[0]&&z<=band[1],j=i/3;
   if(Math.hypot(x,y)<(unit==='unknown'?0:.05)||(x===0&&y===0))axis++;
   else{
    let a=Math.atan2(y,x)*180/Math.PI;if(a<0)a+=360;
    const k=Math.floor(a/10)%36;bins[j]=k;full[k]++;if(inside)filtered[k]++;
   }
   mask[j]=inside?2:1;
   if(inside&&(!box||x>=box[0]&&x<=box[1]&&y>=box[2]&&y<=box[3]&&z>=box[4]&&z<=box[5])){
    dist.push(Math.hypot(x,y,z));mask[j]=3;
   }
  }
  check(rejected<frame.meta.points,'No finite non-origin points.');
  let range_m=null;
  if(dist.length&&unit!=='unknown'&&centered){
   dist.sort((a,b)=>a-b);
   range_m={nearest:dist[0],median:(dist[Math.floor((dist.length-1)/2)]+dist[Math.floor(dist.length/2)])/2,farthest:dist[dist.length-1]};
  }
  return {report:{version:1,input:frame.meta,unit,centered,band,box,rejected,axis_excluded:axis,full,filtered,selected:dist.length,range_m},bins,mask};
 }
 return {decode,analyze,scale,limit};
})();
if(typeof module!=='undefined')module.exports=ScanCore;
