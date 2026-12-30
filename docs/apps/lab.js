"use strict";
const config = {
 people:["People counting","Door crossings","Count a visit without counting it twice","Gate position (m)",-2,2,.25,0,"A visitor walks through a doorway and returns. Scrub back to see when each crossing is counted.","At 10 s, check for one entry and one exit. Move the gate to 2 m. Neither leg reaches it.","Set a gate across the path. Compare both directions with a manual tally, then repeat with two people side by side.","The input is a single assigned track. Occlusion and identity changes require separate tests.","Follow the incoming track","Watch the entry counter at the gate","Check the exit on the return trip","time_s,position_m,gate_m,entries,exits"],
 warehouse:["Warehouse occupancy","Storage bays","When is a pallet really in the bay?","Minimum time (s)",0,5,.5,2,"Compare a brief pass through bay B with a pallet left in bay A. Adjust the time required to mark a bay occupied.","At 5 s only A qualifies. Set the minimum to 0.5 s and B qualifies too. At 10 s both are empty.","Measure each empty bay and the lowest load. Check whether passing workers or forklifts change occupancy.","Presence is supplied by the example. A dwell rule alone cannot identify a pallet.","Bay A receives a pallet","Compare the shorter visit in B","Check when both bays clear","time_s,minimum_s,present_A,present_B,occupied_A,occupied_B"],
 robotics:["Robot mapping","Loop closure","Can a closed loop still have a bad map?","Heading error (°)",-15,15,1,5,"Compare a reference route with a rotated estimate. The robot returns to the start even when the route is misaligned.","At 10 s the endpoint error is zero. Peak error is 0.49 m at 5°. Set the angle to 0° to remove the offset.","Mark three non-collinear landmarks. Compare their measured positions with the map and check frame orientation.","This tests coordinate geometry on a known path. It does not run SLAM or control a robot.","Follow the reference path","Inspect the offset at the far corner","Compare endpoint and peak errors","time_s,angle_deg,x_m,y_m,estimated_x_m,estimated_y_m,error_m,peak_m"],
 measurement:["Stockpile volume","Volume change","How much material did the pile gain?","Final height (m)",.5,2,.1,1.3,"Estimate a change in volume for a conical pile with a fixed 1.8 m radius. Compare two scans against the same base.","At 10 s, raising the peak from 1.0 to 1.3 m adds 1.02 m³. Choose 0.8 m to see a loss of 0.68 m³.","Measure the base plane, mask out walls and compare against a known volume. Inspect missing surfaces from a second position.","The example uses the exact cone formula. A pile reconstructed from points will also depend on sampling and occlusion.","Start at the reference height","Watch the profile change","Read the signed volume difference","time_s,radius_m,height_m,volume_m3,change_m3"],
 traffic:["Traffic counting","Two-lane traffic","Count vehicles across two lanes","Gate position (m)",-8,8,1,0,"Track four crossings and inspect the speed of each vehicle at a virtual gate. Move the gate to test the observation window.","At 10 s the two lanes show 3 and 1 at the default gate. The first crossing is at 2 s and 14.4 km/h.","Measure lane width, align the road axis and compare the time and speed of matched crossings with a reference.","The vehicles follow ideal tracks at constant speeds. This exercise excludes classification and speed accuracy claims.","Start with the first lane","Compare crossing time and speed","Check the totals for both lanes","time_s,gate_m,lane_1,lane_2,last_speed_kmh"],
 safety:["Zone monitoring","Dwell events","How long was a track inside the zone?","Dwell threshold (s)",1,7,.5,3,"Follow an anonymous track through a marked zone. Replay the instant the dwell threshold is met.","The visit runs from 2 to 8 s. A 3 s threshold triggers at 5 s. At 7 s the same visit produces no event.","Review recorded boundary crossings, delayed inputs and missing observations. Log false and missed events separately.","Educational replay only. Do not use this page to protect people, trigger machinery or certify a safety system.","Watch the track enter","Compare elapsed time and threshold","The event remains in the log","time_s,threshold_s,inside,elapsed_s,events"]
};
function sample(id,t,p){
 if(id==='people'){
  const x=-3+Math.min(t,10-t)*.9;
  const enter=+(p<1.5&&t>=(p+3)/.9),exit=+(p<1.5&&t>=10-(p+3)/.9);
  return [t,x,p,enter,exit];
 }
 if(id==='warehouse'){
  const a=+(t>=1&&t<8),b=+(t>=4&&t<5.5);
  return [t,p,a,b,+(a&&t>=1+p),+(b&&t>=4+p)];
 }
 if(id==='robotics'){
  const a=p*Math.PI/180,x=Math.max(0,Math.min(t,7.5-t,2.5))*1.6,y=Math.max(0,Math.min(t-2.5,10-t,2.5))*1.6;
  const u=x*Math.cos(a)-y*Math.sin(a),v=y*Math.cos(a)+x*Math.sin(a);
  return [t,p,x,y,u,v,Math.hypot(x-u,y-v),(t>=5?Math.sqrt(32):Math.hypot(x,y))*2*Math.abs(Math.sin(a/2))];
 }
 if(id==='measurement'){
  const h=1+(p-1)*t/10,k=Math.PI*1.8**2/3;
  return [t,1.8,h,k*h,k*(h-1)];
 }
 if(id==='traffic'){
  const hits=cars.map(([when,lane,v])=>[when+p/v,lane,v]).filter(([s])=>s>=0&&s<=t).sort((a,b)=>a[0]-b[0]);
  return [t,p,hits.filter(h=>h[1]===1).length,hits.filter(h=>h[1]===2).length,hits.length?Math.abs(hits.at(-1)[2])*3.6:null];
 }
 return [t,p,+(t>=2&&t<8),Math.max(0,Math.min(6,t-2)),+(p<=6&&t>=2+p)];
}
const cars=[[2,1,4],[4,2,-3],[6,1,5],[8,1,4]];
// A replay contains two public slider values. Accept exactly the steps shown in this lab.
const replayPages = {
 people: 'lidar-people-counting', warehouse: 'warehouse-bay-occupancy',
 robotics: 'robot-loop-closure', measurement: 'stockpile-volume',
 traffic: 'traffic-counting', safety: 'zone-dwell-time'
};
function replayFrame(id, hash) {
 if (!Object.hasOwn(replayPages, id) || typeof hash !== 'string' || hash.length > 26) return null;
 const match = /^#t=(10(?:\.0)?|[0-9](?:\.[0-9])?)&p=(-?(?:0|[1-9][0-9]?)(?:\.[0-9]{1,2})?)$/.exec(hash);
 if (!match) return null;
 const t = Number(match[1]), p = Number(match[2]), rule = config[id];
 const low = Math.round(rule[4]*100), step = Math.round(rule[6]*100);
 if (p < rule[4] || p > rule[5] || (Math.round(p*100)-low) % step !== 0) return null;
 return {t, p: p || 0};
}
function replayLink(id, t, p) {
 if (typeof t !== 'number' || typeof p !== 'number') throw new RangeError('Invalid replay values');
 const fragment = '#t='+t.toFixed(1)+'&p='+p;
 const check = replayFrame(id, fragment);
 if (!check || check.t !== t || check.p !== p) throw new RangeError('Unsupported replay step');
 // Do not copy a local file name, a query string or a user-provided URL.
 return 'https://makephysical-netizen.github.io/sr18-studio/apps/'+replayPages[id]+'.html'+fragment;
}
function csvSample(id, t, p) {
 return sample(id, t, p).map(v => v == null ? '' : +v.toFixed(6)).join(',');
}
if(typeof module!=='undefined')module.exports={sample,config,replayLink,replayFrame,csvSample};
if(typeof document!=='undefined'){
 const $=id=>document.getElementById(id),id=document.body.dataset.task,d=config[id];
 const canvas=$('scene'),c=canvas.getContext('2d');
 const mint='#68f3c7',blue='#83baff',amber='#ffbe75',ink='#eaf5fc',muted='#95afc2';
 function label(s,x,y,size=24,color=ink,weight=500){c.fillStyle=color;c.font=weight+' '+size+'px system-ui';c.fillText(s,x,y)}
 function box(x,y,w,h,color){c.fillStyle=color;c.fillRect(x,y,w,h)}
 function line(a,b,u,v,color,w=3){c.beginPath();c.moveTo(a,b);c.lineTo(u,v);c.strokeStyle=color;c.lineWidth=w;c.stroke()}
 function dot(x,y,r,color){c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fillStyle=color;c.fill()}
 function draw(t,p,video=false){
  const row=sample(id,t,p);let metrics;
  box(0,0,1280,720,'#0c1c2b');
  label('SR18   /   '+d[0].toUpperCase(),48,56,26,mint,700);
  label('SYNTHETIC     '+t.toFixed(1)+' s',959,56,24,muted,600);
  box(44,91,802,464,'#10283b');
  for(let i=0;i<20;i++)line(45+42*i,92,45+42*i,553,'#1b394e',1);
  for(let j=0;j<12;j++)line(45,92+42*j,845,92+42*j,'#1b394e',1);
  c.save();c.beginPath();c.rect(44,91,802,464);c.clip();
  if(id==='people'||id==='safety'){
   const X=v=>445+111*v,x=id==='people'?row[1]:(t-5)*.65;
   if(id==='people'){
    line(X(p),155,X(p),505,amber,5);label('GATE',X(p)+10,187,22,amber);
    label(t<5?'INBOUND  →':'←  RETURN',82,513,24,blue);
   }else{
    box(X(-1.95),194,3.9*111,263,row[2]?'#654331':'#284961');
    label('ZONE',X(-1.95)+15,231,22,amber);
   }
   for(let i=24;i>0;i--){
    const s=Math.max(0,t-i*.065);
    const v=id==='people'?sample(id,s,p)[1]:(s-5)*.65;
    dot(X(v),325,6-i*.17,blue);
   }
   dot(X(x),325,21,mint);dot(X(x),325,11,'#10283b');
   metrics=id==='people'?['Entries',row[3],'Exits',row[4],'Position',x.toFixed(2)+' m']:['In zone',row[2]?'Yes':'No','Dwell',row[3].toFixed(1)+' s','Events',row[4]];
  }else if(id==='warehouse'){
   for(let i=0;i<2;i++){
    const x=100+i*388,inside=row[2+i],occ=row[4+i];
    label('BAY '+(i?'B':'A'),x,159,26,ink,700);
    box(x,188,292,252,occ?mint:inside?amber:muted);box(x+4,192,284,244,'#10283b');
    if(inside)for(let j=0;j<6;j++)box(x+40+j*37,224,32,180,occ?mint:amber);
    label(occ?'Occupied':inside?'Waiting':'Empty',x,491,30,occ?mint:ink);
   }
   metrics=['Present',row[2]+row[3],'Occupied',row[4]+row[5],'Minimum',p+' s'];
  }else if(id==='robotics'){
   const X=x=>260+x*72,Y=y=>477-y*72;
   label('Reference',66,127,22,blue);label('Estimate',670,127,22,mint);
   for(let j=1;j<=100;j++){
    const a=sample(id,(j-1)/10,p),b=sample(id,j/10,p);
    line(X(a[2]),Y(a[3]),X(b[2]),Y(b[3]),blue,5);
    if(j<=t*10)line(X(a[4]),Y(a[5]),X(b[4]),Y(b[5]),mint,5);
   }
   dot(X(row[2]),Y(row[3]),12,blue);dot(X(row[4]),Y(row[5]),9,mint);
   metrics=['Current error',row[6].toFixed(2)+' m','Peak so far',(t>=5?sample(id,5,p)[7]:row[7]).toFixed(2)+' m','Rotation',p+'°'];
  }else if(id==='measurement'){
   const H=490-row[2]*166;
   for(let j=0;j<=42;j++){
    const a=j/42;line(105+a*340,490-a*(490-H),785-a*340,490-a*(490-H),'#267470',5);
   }
   for(let j=0;j<=2;j++){
    const y=490-j*166;label(j+' m',54,y,21,muted);line(105,y,786,y,'#627a8b',1)
   }
   for(const x of [105,785]){line(x,490,445,324,amber);line(x,490,445,H,mint,5)}
   label('Reference 1 m',575,142,23,amber);
   metrics=['Peak height',row[2].toFixed(2)+' m','Volume',row[3].toFixed(2)+' m³','Change',(row[4]>0?'+':'')+row[4].toFixed(2)+' m³'];
  }else{
   for(let j=0;j<2;j++){
    const y=242+173*j;box(44,y-61,802,122,'#22435b');label(j?'L2  ←':'L1  →',65,y-72,22,ink);
   }
   const X=x=>445+x*34;
   line(X(p),116,X(p),514,amber,5);
   cars.forEach(([s,l,v],i)=>{const x=X((t-s)*v),y=l===1?242:415;box(x-40,y-21,80,42,l===1?mint:blue);label('V'+(i+1),x-15,y+7,20,'#10283b',700)});
   metrics=['Lane 1',row[2],'Lane 2',row[3],'Last speed',row[4]==null?'—':row[4].toFixed(1)+' km/h'];
  }
  c.restore();
  for(let j=0;j<3;j++){label(metrics[j*2],890,151+j*147,25,muted);label(String(metrics[2*j+1]),890,210+j*147,43,ink,700)}
  label(video?d[t<3.3?12:t<6.7?13:14]:d[3]+'   '+p,48,630,32,ink,600);
  box(48,670,1184,7,'#29485c');box(48,670,1184*t/10,7,mint);
  return metrics;
 }
 let timer=null;
 let onFrame=()=>{};
 const pause=()=>{clearInterval(timer);timer=null;$('play').textContent='Play'};
 function update(){
  const t=+$('time').value,p=+$('parameter').value;
  $('clock').textContent=t.toFixed(1)+' s';$('value').textContent=p;
  const m=draw(t,p);$('result').textContent=[0,2,4].map(i=>m[i]+' '+m[i+1]).join(' · ');
  onFrame(t,p,$('result').textContent);
 }
 $('play').onclick=()=>{
  if(timer)return pause();
  if(+$('time').value===10)$('time').value=0;
  update();$('play').textContent='Pause';
  timer=setInterval(()=>{$('time').value=Math.min(100,Math.round(+$('time').value*10)+1)/10;update();if(+$('time').value===10)pause()},100);
 };
 $('reset').onclick=()=>{pause();$('time').value=0;$('parameter').value=d[7];update()};
 $('end').onclick=()=>{pause();$('time').value=10;update()};
 $('time').oninput=()=>{pause();update()};$('parameter').oninput=update;
 $('export').onclick=()=>{
  const p=+$('parameter').value,rows=[d[15]];
  for(let i=0;i<=100;i++)rows.push(csvSample(id,i/10,p));
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));a.download=id+'-series.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 };
 if ($('share')) {
  let current;
  const clearMessage = () => {
   $('copy-status').textContent = '';
   $('replay-state').hidden = true;
  };
  onFrame = (t, p, result) => {
   clearMessage();
   const row = Math.round(t*10)+1;
   const link = replayLink(id,t,p);
   const label = 'Data row '+row+' of 101';
   const note = [
    'SR18 Studio · '+d[0]+' · Synthetic demo',
    t.toFixed(1)+' s · '+d[3]+' '+p+' · '+label,
    result, d[15], csvSample(id,t,p), link
   ].join('\n');
   current = {link,note};
   $('row-label').textContent = label+' · time_s = '+t.toFixed(1);
   $('replay-preview').value = note;
   $('reopen').href = link;
  };
  function changeFrame(t,p) {
   pause();
   $('time').value = t;
   $('parameter').value = p;
   update();
  }
  function loadFrame() {
   const hash = location.hash;
   if (!/^#(?:t|p)=/.test(hash)) return;
   const frame = replayFrame(id,hash);
   if (frame) changeFrame(frame.t,frame.p);
   else changeFrame(0,d[7]);
   $('replay-state').textContent = frame
    ? 'Shared example · Paused at '+frame.t.toFixed(1)+' s'
    : 'This replay has invalid settings. Showing the default example.';
   $('replay-state').hidden = false;
  }
  if ($('jump')) $('jump').onclick = () => changeFrame(Number($('jump').dataset.time), +$('parameter').value);
  $('share').ontoggle = () => { if ($('share').open) pause() };
  async function copyFrame(linkOnly) {
   pause();
   const selected = current;
   const text = linkOnly ? selected.link : selected.note;
   const status = $('copy-status');
   try {
    await navigator.clipboard.writeText(text);
    if (selected === current) status.textContent = linkOnly ? 'Replay link copied.' : 'Link, results and one data row copied.';
   } catch {
    if (selected !== current) return;
    const preview = $('replay-preview');
    preview.focus();
    preview.setSelectionRange(linkOnly ? selected.note.length-selected.link.length : 0, selected.note.length);
    status.textContent = 'The requested text is selected. Use Copy on your device.';
   }
  }
  $('copy-link').onclick = () => copyFrame(true);
  $('copy-note').onclick = () => copyFrame(false);
  addEventListener('hashchange',loadFrame);
  update();
  loadFrame();
 } else {
  update();
 }
}
