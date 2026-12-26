'use strict';
const pi=Math.PI, tau=pi*2, teal='#64f5d4',gold='#ffbe58',blue='#67b9ff',fog='#9ebbd1',white='#f2faff',pink='#ff847d',ink='#081828';
let g,cloud,sourceName='KUCL 04',fullCount=0;
function setCloud(data,name){
 const points=ScanCore.decode(data).points, rows=[];
 for(let i=0;i<points.length;i+=3){
   const x=points[i],y=points[i+1],z=points[i+2];
   if([x,y,z].every(Number.isFinite)&&Math.hypot(x,y)>0.0001)rows.push([x,y,z]);
 }
 if(rows.length<3)throw Error('At least three finite, off-axis points required.');
 fullCount=rows.length;
 const stride=Math.ceil(rows.length/23000),shown=rows.filter((_,i)=>i%stride===0);
 const radii=shown.map(a=>Math.hypot(...a)).sort((a,b)=>a-b);
 cloud={rows:shown,r:radii[Math.floor(.89*shown.length)],rms:Math.sqrt(rows.reduce((s,[x,y])=>s+x*x+y*y,0)/rows.length)};
 sourceName=name;
}
function text(x,y,s,c=white,size=25,bold=600,align='left',width=860){
 g.fillStyle=c;g.font=bold+' '+size+'px system-ui,sans-serif';g.textAlign=align;g.textBaseline='middle';g.fillText(s,x,y,width);
}
function box(x,y,w,h,c,r=0){g.beginPath();g.roundRect(x,y,w,h,r);g.fillStyle=c;g.fill()}
function path(pts,c,w=2,fill=false){
 g.beginPath();for(const p of pts)g.lineTo(...p);
 if(fill){g.closePath();g.fillStyle=c;g.fill()}else{g.strokeStyle=c;g.lineWidth=w;g.stroke()}
}
function circle(x,y,r,c,fill=true,w=2){g.beginPath();g.arc(x,y,r,0,tau);if(fill){g.fillStyle=c;g.fill()}else{g.strokeStyle=c;g.lineWidth=w;g.stroke()}}
function ring(x,y,c){circle(x,y,24,c+'2b');circle(x,y,13,c);circle(x,y,5,ink)}
function dash(a,b,c){g.setLineDash([9,9]);path([a,b],c,3);g.setLineDash([])}
function badge(x,y,s,c){const w=s.length*13+32;box(x-w/2,y-21,w,42,'#0a1b2ef5',9);text(x,y,s,c,21,650,'center',w-10)}
function result(l,v,col=teal){return {label:l,value:String(v),color:col}}
function group(x,y,c){
 for(let j=0;j<90;j++){
 const a=j*2.4,r=28*Math.sqrt(j/90);
 circle(x+r*Math.cos(a),y+1.38*r*Math.sin(a),2.5,c);
 }
}
function rays(x,y,a,walls){
 let dx=Math.cos(a),dy=Math.sin(a),best=1e5;
 for(const [x0,y0,x1,y1] of walls){
  const u=x1-x0,v=y1-y0,k=dx*v-dy*u;if(Math.abs(k)<1e-7)continue;
  let d=((x0-x)*v-(y0-y)*u)/k,s=((x0-x)*dy-(y0-y)*dx)/k;
  if(d>=0&&s>=0&&s<=1)best=Math.min(best,d);
 }
 return [x+dx*best,y+dy*best,best];
}
const rect=(x,y,w,h)=>[[x,y,x+w,y],[x+w,y,x+w,y+h],[x+w,y+h,x,y+h],[x,y+h,x,y]];
function draw(id,t,p){
 const c=g.createLinearGradient(0,0,880,590);c.addColorStop(0,'#0c2338');c.addColorStop(1,'#102c42');box(0,0,900,620,c);
 for(let x=0;x<900;x+=40)path([[x,0],[x,620]],'#1b394d',1);
 for(let y=0;y<620;y+=40)path([[0,y],[900,y]],'#1b394d',1);
 if(id===2){
  const y=175+t*26,x=244+56*Math.sin(.64*t),mirror=900-x+6;
  const matched=Math.abs(900-mirror-x)/2<=p+1e-9;
  box(449,36,5,548,blue);badge(450,63,'GLASS',blue);
  path(Array.from({length:61},(_,i)=>[244+56*Math.sin(.64*t*i/60),175+t*26*i/60]),teal,4);
  dash([x,y],[mirror,y],blue);group(x,y,teal);group(mirror,y,matched?'#537186':gold);
  if(matched){circle(mirror,y,50,teal,false);path([[mirror-30,y+37],[mirror+30,y-37]],teal,4)}
  badge(x,y-78,'TRACK',teal);badge(mirror,y-78,matched?'MATCHED':'GHOST?',matched?teal:gold);
  group(745,505,blue);badge(715,574,'REAL TARGET',blue);
  return result('Mirror test · 3 cm offset',matched?'1 match':'No match',matched?teal:gold)
 }
 if(id===3){
  const walls=[...rect(68,65,764,482),[446,65,446,224],[446,371,446,547],...rect(131,117,118,86),...rect(607,392,148,68)];
  for(let [a,b,c,d] of walls)path([[a,b],[c,d]],'#68869b',5);
  const at=s=>[152+58*s,302+60*Math.sin(s*.64)];
  const poses=Array.from({length:Math.floor(t*3)+1},(_,i)=>at(i/3));
  let err=0;
  for(const [i,[x,y]] of poses.entries()){
   const now=i===poses.length-1;
   for(let j=0;j<180;j++){
    const a=j*tau/180,[xx,yy,d]=rays(x,y,a,walls),b=a+p*pi/180;
    if(now&&j%7===0)path([[x,y],[xx,yy]],'#4cacc866',1.5);
    const u=x+d*Math.cos(b),v=y+d*Math.sin(b);
    err=Math.max(err,Math.hypot(u-xx,v-yy));box(u-1.6,v-1.6,3.2,3.2,now?white:p?gold:teal)
   }
  }
  path(poses,blue,5);ring(...poses.at(-1),teal);badge(450,589,poses.length+' SCANS  /  KNOWN POSES',fog);
  return result('Largest return shift', (err/80).toFixed(2)+' m',p?gold:teal)
 }
 if(id===4){
  const sx=104,sy=310-p*71,wall=[[433,222,433,398]];
  let count=0;
  path([[433,222],[900,sy+(222-sy)*796/329],[900,sy+(398-sy)*796/329],[433,398]],'#ef99452e',1,true);
  for(let j=0;j<11;j++){
   let y=81+46*j,x=774,dy=y-sy;
   const ok=rays(sx,sy,Math.atan2(dy,x-sx),wall)[2]>Math.hypot(x-sx,dy);
   if(ok){count++;path([[sx,sy],[x,y]],'#56d6be88',2)}
   else dash([433,sy+dy*329/670],[x,y],'#bc8446');
   circle(x,y,12,ok?teal:gold);
  }
  box(403,222,30,176,'#7798ad',6);badge(416,186,'RACK',white);ring(sx,sy,teal);badge(106,sy+53,'LiDAR',teal);badge(732,36,'TARGETS',fog);
  return result('Targets with line of sight',count+' / 11')
 }
 if(id===5){
  const x=450+104*(-3+Math.min(t,10-t)*.9),gate=450+104*p;
  for(let y of [130,444]){box(50,y,800,45,'#28495f',6);for(let i=0;i<80;i++)circle(54+i*10,y+23+10*Math.sin(i*13),2,blue)}
  dash([gate,95],[gate,520],gold);badge(gate,60,'GATE',gold);
  path([[138,308],[x,308]],teal,5);group(x,308,teal);
  const s=(p+3)/.9,enter=+(p<1.5&&t>=s),exit=+(p<1.5&&t>=10-s);
  badge(195,562,'IN   '+enter,teal);badge(700,562,'OUT   '+exit,blue);badge(x,224,t>=5?'← RETURN':'ENTER →',white);
  return result('Directional crossings',enter+' in  /  '+exit+' out')
 }
 if(id===6){
  const h=1+(p-1)*t/10;
  for(let i=1;i<=35;i++){
   const s=i/35;
   for(let j=0;j<160;j++){
    let a=j*tau/160+.04*t;
    circle(440+305*s*Math.cos(a),445+101*s*Math.sin(a)-h*190*(1-s),2.7,s<.23?white:s<.55?teal:blue);
   }
  }
  dash([135,445],[440,255],gold);dash([440,255],[745,445],gold);path([[440,445-h*190],[440,445]],white,2);
  badge(440,405-h*190,'h = '+h.toFixed(2)+' m',white);badge(197,73,'REFERENCE  1 m',gold);
  badge(660,569,'RADIUS  1.8 m',blue);
  const d=pi*1.8**2*(h-1)/3;return result('Change from baseline',(d>0?'+':'')+d.toFixed(2)+' m³')
 }
 if(id===7){
  let n=0;
  for(let [i,start,stop] of [[0,1,8],[1,4,5.5]]){
   const x=70+404*i,hit=t>=start&&t<stop,dt=hit?t-start:0,yes=hit&&dt>=p;
   const c=yes?teal:hit?gold:fog;n+=+yes;
   box(x,113,352,373,'#081a2c',20);badge(x+176,65,'BAY '+(i?'B':'A'),c);
   if(hit){for(let j=0;j<7;j++)box(x+38+j*41,176,32,210,c,4);box(x+38,207,278,13,'#1c4857');box(x+38,337,278,13,'#1c4857')}
   box(x+35,433,280,11,'#264254',5);box(x+35,433,280*(hit?Math.min(1,dt/Math.max(.001,p)):0),11,c,5);
   badge(x+176,532,yes?'OCCUPIED':hit?'WAITING':'EMPTY',c);text(x+176,581,dt.toFixed(1)+' s',white,23,600,'center');
  }
  return result('Occupied bays',n+' / 2')
 }
 if(id===8){
  const gate=450+22*p;let counts=[0,0];
  box(0,137,900,349,'#0b1a2a');dash([0,311],[900,311],fog);
  for(const [s,l,v] of [[2,0,4],[4,1,-3],[6,0,5],[8,0,4]]){
   const when=s+p/v;
   if(when>=0&&when<=t)counts[l]++;
   const y=l?399:222,x=450+22*(t-s)*v,col=l?blue:teal;
   box(x-43,y-29,86,58,col,11);box(x-20,y-23,40,46,'#15506a',7);
   text(x,y-54,(Math.abs(v)*3.6).toFixed(1)+' km/h',white,19,600,'center');
  }
  path([[gate,115],[gate,505]],gold,4);badge(gate,70,'GATE',gold);badge(215,562,'LANE 1  →  '+counts[0],teal);badge(672,562,'LANE 2  ←  '+counts[1],blue);
  return result('Crossings by lane',counts[0]+'  /  '+counts[1])
 }
 if(id===9){
   const palette=['#28435d',blue,teal,gold,pink,'#28435d'];
   const color=(x,y)=>y<20||y>=200||x<0||x>=400?palette[0]:palette[Math.floor(x/100)+1];
   badge(226,89,'CAMERA',white);badge(674,89,'LiDAR RGB',white);
   box(26,176,400,220,palette[0]);for(let j=0;j<4;j++)box(26+100*j,196,100,180,palette[j+1]);
   let bad=0,total=0;
   for(let u=4;u<400;u+=8)for(let v=4;v<220;v+=8){
    const z=3+(u>200?.65:0),x=(u-200)*z/420,y=(v-110)*z/420;
    const a=420*x/z+200+p,b=420*y/z+110,co=color(a,b);
    if(co!==color(u,v))bad++;total++;
    circle(474+u,176+v,3.1,co)
   }
   for(let j=1;j<4;j++)dash([474+100*j,166],[474+100*j,412],white);
   const row=196+((t*36)%180);path([[26,row],[426,row]],'#ffffffaa',2);
   badge(450,487,'OFFSET   '+p+' px',gold);text(450,548,'Dashed lines mark the correct edges.',fog,24,500,'center');
   return result('Wrong colors',bad+' / '+total,bad?gold:teal)
 }
 if(id===10){
  if(!cloud)setCloud(new TextEncoder().encode(scanSample).buffer,'KUCL 04');
  const scale=288/cloud.r,cs=Math.cos(p*pi/180),sn=Math.sin(p*pi/180);
  for(let r of [100,200,280])circle(450,300,r,'#2f5268',false);
  for(const [x,y] of cloud.rows){
    const X=1000*y,Y=-1000*x;
    const a=(-Y*cs-X*sn)/1000,b=(-Y*sn+X*cs)/1000;
    box(450+x*scale,300-y*scale,2.4,2.4,teal);
    if(p)box(450+a*scale,300-b*scale,2,2,gold);
  }
  ring(450,300,white);badge(450,570,p?'TEAL + GOLD':'ALIGNED',p?gold:teal);
  return result('RMS XY difference', (2*cloud.rms*Math.abs(Math.sin(p*pi/360))).toFixed(2)+' m',p?gold:teal)
 }
}
