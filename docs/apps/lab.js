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
if(typeof module!=='undefined')module.exports={sample,config,replayLink,replayFrame,csvSample,cars,replayPages};
if(typeof document!=='undefined'&&document.body.dataset.task){
 const $=id=>document.getElementById(id),id=document.body.dataset.task,d=config[id];
 const canvas=$('scene'),c=canvas.getContext('2d');
 const compact=window.matchMedia ? window.matchMedia("(max-width: 651px)") : {matches:false};
 let art=null, style='live';
 function draw(t,p){
  return StudioScenes.frame(c,id,t,p,sample,cars,art,compact.matches&&art?"strip":style);
 }
 let timer=null;
 // Refresh the picture without changing the shared row, slider, playing state or clipboard.
 function repaint() { draw(+$('time').value,+$('parameter').value) }
 if(compact.addEventListener)compact.addEventListener("change",repaint);
 StudioScenes.load(id,ready=>{
  art=ready; canvas.dataset.art='ready'; repaint();
 },()=>{
  style='fallback'; canvas.dataset.art='failed'; repaint();
 });
 let onFrame=()=>{};
 const pause=()=>{clearInterval(timer);timer=null;$('play').textContent='Play'};
 function update(){
  const t=+$('time').value,p=+$('parameter').value;
  $('clock').textContent=t.toFixed(1)+' s';$('value').textContent=p;
  const m=draw(t,p);$('result').textContent=[0,2,4].map(i=>m[i]+' '+m[i+1]).join(' · ');
  const readout=$('readout');
  if(readout){
   const pairs=id==='warehouse'?['Bay A','', 'Bay B','', 'Minimum',p+' s']:m;
   if(id==='warehouse'){
    const obs=sample(id,t,p);
    for(let j=0;j<2;j++){
     pairs[2*j+1]=obs[4+j]?'Occupied':obs[2+j]?'Waiting':'Empty';
     if(obs[2+j])pairs[2*j]+=' · '+(t-(j?4:1)).toFixed(1)+' s';
    }
   }
   const spans=[0,2,4].map(k=>{
    const el=document.createElement('span'),value=document.createElement('strong');
    el.textContent=pairs[k];value.textContent=pairs[k+1];el.append(value);return el;
   });
   readout.replaceChildren(...spans);
  }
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
