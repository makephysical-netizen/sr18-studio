'use strict';
const el=id=>document.getElementById(id);
const labels={people:'People',warehouse:'Warehouse',robotics:'Robotics',measurement:'Measurement',traffic:'Traffic',safety:'Safety & security'};
const focus=new URLSearchParams(location.search).get('app');
const cells={};
function tile(parent,name,highlight=false){
  const row=document.createElement(parent==='apps'?'article':'div');
  const title=document.createElement('b'), value=document.createElement('span');
  if(highlight) row.classList.add('focus');
  if(parent==='apps'){title.textContent=name;row.append(title,value)}
  else{value.textContent=name;row.append(title,value)}
  el(parent).append(row);
  return parent==='apps'?value:title;
}
for(const k of Object.keys(labels).sort((a,b)=>Number(b===focus)-Number(a===focus))){
  cells[k]=tile('apps',labels[k],focus===k);
}
const metrics=['Usable points','Input Hz','Output Hz','Processing p95'].map(n=>tile('metrics',n));
const ctx=document.querySelector('canvas').getContext('2d');
function plot(xy){
  ctx.clearRect(0,0,800,800);
  ctx.lineWidth=1.5;
  for(let i=0;i<=800;i+=80){
    ctx.strokeStyle=i===400?'#557590':'#26364a';
    ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,800);ctx.moveTo(0,i);ctx.lineTo(800,i);ctx.stroke();
  }
  ctx.strokeStyle='#ffbf79';ctx.lineWidth=2;
  const box=(el('setup').open?draft:active)?.[el('zone').value];
  if(box&&el('zone').value!=='safety'){
    const [x,y,u,v]=box;
    ctx.strokeRect(400-40*v,400-40*u,40*(v-y),40*(u-x));
  }
  const shown=el('setup').open?draft:active;
  if(shown)drawExtras(ctx,shown,el('zone').value,400,40);
  ctx.fillStyle='#5dedcf';
  for(const [x,y] of xy)ctx.fillRect(398-y*40,398-x*40,5,5);
  ctx.fillStyle='#ffbf79';ctx.beginPath();ctx.arc(400,400,7,0,2*Math.PI);ctx.fill();
}
let first=true,lastTopics='',revision=0;
function render(data){
  const s=data?.stream,m=s?.sample,c=s?.counts||{};
  el('status').textContent=s?.status||(data?'Reader stopped':'Reader unavailable');
  el('status').className=m?'ok':'';
  el('engine').textContent=data?.engine||'POINTCLOUD2';
  el('source').textContent=s?[s.topic,s.frame,data.mode,data.profile.height+' m',data.profile.axes+' · '+data.profile.units,'Session '+data.session,'Segment '+(s.epoch+1)].join('  /  '):'Choose a local ROS 2 topic to begin.';
  el('notice').textContent=data?.engine==='Studio'?'Studio uses example zones and the default 0.85 m warehouse and traffic mount. A gap resets analysis. The amber box measures X span, not object size.':'Signal checks only. Counts are point returns, not people, vehicles or alarms.';
  if(data&&first){
    first=false;el('setup').open=!s;
    if(s){el('topic').value=s.topic;el('frame').value=s.frame;el('mode').value=data.mode;el('reliable').checked=s.context.qos.startsWith('Reliable')}
  }
  if(data&&JSON.stringify(data.topics)!==lastTopics){
    lastTopics=JSON.stringify(data.topics);
    el('topics').replaceChildren(...data.topics.map(t=>new Option(t,t)));
  }
  const values=m?[m.points.toLocaleString(),s.input_hz,s.output_hz,s.p95_ms+' ms']:[];
  metrics.forEach((x,i)=>x.textContent=values[i]??'—');
  for(const [k,v] of Object.entries(cells))v.textContent=m?.result.apps[k]||'No current data';
  updateSetup(data);refreshEditor(data);plot(m?.result.xy||[]);
  el('health').textContent=s?[
    'Selected '+(m?.result.selected??'—')+' points · '+(data.profile?.height??'—')+' m mount · '+data.profile.axes+' · '+data.profile.units,
    'Domain '+s.context.domain+' · '+s.context.qos+' · '+(s.context.compatibility||'Discovering')+' · publishers '+(s.context.publishers??'…'),
    'TF (not applied) · '+s.context.tf+' · header time for motion, monotonic clock for freshness',
    ...(s.context.device?['SR18 · '+Object.entries(s.context.device).map(([k,v])=>k+' '+v).join(' · ')]:[]),
    'Received '+(c.received||0)+' · processed '+(c.processed||0)+' · replaced '+(c.superseded||0),
    'Breaks '+(c.breaks||0)+' · recoveries '+(c.recoveries||0)+' · timestamp gaps '+(c.gaps||0),
    'Long intervals (>1.6× recent median) '+(c.long_intervals||0)+' · unverified '+(c.unverified_source||0),
    'Invalid headers '+(c.invalid_header||0)+' · reversed / repeated '+(c.out_of_order||0)+' · rejected '+(c.rejected||0),
    ...(m?['Stamp '+m.stamp_ns+' ns · last arrival '+s.age_ms+' ms ago · discarded '+m.discarded,m.fields.join(', ')]:[]),
    ...s.history.slice(-5).reverse().map(r=>'+'+r.elapsed_s+' s · '+r.reason)
  ].join('\n'):'No active session';
  el('save').disabled=!m;
}
async function read(){
  const r=await fetch('/state',{signal:AbortSignal.timeout(1000)});
  if(!r.ok)throw Error('Unavailable');
  return r.json();
}
async function poll(){
  const rev=revision;
  const data=await read().catch(()=>null);
  if(rev===revision)render(data);
  setTimeout(poll,220);
}
async function choose(q){
  el('error').textContent='';
  try{
    const r=await fetch('/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(q)});
    if(!r.ok)throw Error((await r.json()).error||'Selection rejected');
    revision++;render(null);el('setup').open=!!q.stop;
  return true;
  }catch(e){el('error').textContent=e.message;return false}
}
el('form').onsubmit=e=>{
  e.preventDefault();
  choose({profile:readProfile(),topic:el('topic').value.trim(),frame:el('frame').value.trim(),mode:el('mode').value,reliable:el('reliable').checked,axes:el('axes').checked});
};
el('stop').onclick=()=>choose({stop:true});
el('save').onclick=async()=>{
  const d=await read().catch(()=>null);
  if(!d?.stream?.sample){render(d);return}
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));
  a.download='lidar-'+d.stream.sample.stamp_ns+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};

const hints={
  region:'Shared input crop. All other regions use points inside it. Default ±40 m.',
  people:'People: the centre gate is replaced by a custom counting line when drawn, Y sets gate width. Minimum size 0.5 m, within ±7 m.',
  warehouse:'Warehouse: first bay. The Studio second bay and aisle keep their example locations. Minimum 0.5 m, within ±7 m.',
  robotics:'Robotics: points for mapping. Keep enough geometry for tracking.',
  measurement:'Measurement: X span of returns inside the rectangle and height band.',
  traffic:'Traffic: two lanes split the Y range. Use symmetric X ±10–40 m and a total width of 5.2–10 m.',
  safety:'Safety: inner danger zone. Studio keeps its outer perimeter. Corners must be within 7 m.'
};
let draft,active,latest,sourceKey='',candidate;
for(const k of Object.keys(hints))el('zone').add(new Option(labels[k]||'All applications',k));
el('zone').value=Object.hasOwn(labels,focus)?focus:'measurement';
const inputs=['Min X','Min Y','Max X','Max Y'].map((n,i)=>{
  const label=document.createElement('label'),field=document.createElement('input');
  label.textContent=n+' (m)';field.type='number';field.step='any';field.required=true;
  field.oninput=()=>{if(el("zone").value==="safety")draft.danger=null;draft[el('zone').value][i]=field.valueAsNumber};
  label.append(field);el('bounds').append(label);return field;
});
function zone(){
  inputs.forEach((field,i)=>field.value=draft[el('zone').value][i]);
  el('hint').textContent=hints[el('zone').value];
}
el('zone').onchange=zone;
const angles=['roll','pitch','yaw','height'];
function fill(v){
  draft={...structuredClone(latest.defaults),...structuredClone(v)};zone();
  for(const k of angles)el(k).value=v[k];
  el('basis').value=v.axes;el('units').value=v.units;el('lo').value=v.z[0];el('hi').value=v.z[1];
}
function readProfile(){
  for(const k of angles)draft[k]=el(k).valueAsNumber;
  draft.axes=el('basis').value;draft.units=el('units').value;
  draft.z=[el('lo').valueAsNumber,el('hi').valueAsNumber];
  return draft;
}
function storageKey(){return JSON.stringify(['lidar-setup-v1',el('topic').value,el('frame').value,el('mode').value])}
el('remember').onclick=()=>{
  try{
    if(!el('form').reportValidity())return;
    localStorage.setItem(storageKey(),JSON.stringify(readProfile()));
    el('error').textContent='Saved a draft in this browser. Restart to validate and apply.';
  }catch{el('error').textContent='Browser storage unavailable'}
};
el('restore').onclick=()=>{
  try{const v=JSON.parse(localStorage.getItem(storageKey()));if(!v)throw Error();fill(v);el('error').textContent='Loaded saved draft.'}
  catch{el('error').textContent='No usable setup for this topic, frame and mount.'}
};
el('defaults').onclick=()=>fill(latest.defaults);
function allowed(){
  return candidate?.height && latest?.stream?.topic===el('topic').value && latest.stream.frame===el('frame').value &&
    latest.mode===el('mode').value && active.axes===el('basis').value && active.units===el('units').value;
}
el('suggest').onclick=()=>{if(allowed())for(const k of ['roll','pitch','height'])el(k).value=candidate[k]};
function updateSetup(data){
  latest=data;
  candidate=data?.stream?.sample?.result.calibration;
  if(!data){el('suggest').disabled=true;el('cal').textContent='No fresh data';return}
  active=data.profile;
  if(!draft)fill(active);
  el('suggest').disabled=!allowed();
  el('cal').textContent=candidate?.height?
    'Estimated '+candidate.height+' m · roll '+candidate.roll+'° · pitch '+candidate.pitch+'° · '+candidate.rms_mm+' mm residual · '+Math.round(candidate.support*100)+'% support':
    (candidate?.status||'No fresh data');
  const key=JSON.stringify(data.sources.map(({age,...v})=>v));
  if(sourceKey===key)return;
  sourceKey=key;
  el('sources').replaceChildren(...data.sources.map(src=>{
    const btn=document.createElement('button');
    btn.type='button';btn.disabled=src.count!==1||!src.frame||!['x','y','z'].every(k=>src.fields.includes(k));
    btn.textContent=[src.topic,src.node,src.count!==1?'Multiple publishers':src.frame||'Waiting for header',src.frame&&!['x','y','z'].every(k=>src.fields.includes(k))?'Missing XYZ':'',
      src.reliable?'Reliable':'Best effort',src.derived?'Possible derived / replay':''].filter(Boolean).join(' · ');
    btn.title=(src.fields||[]).join(', ');
    btn.onclick=()=>{
      el('topic').value=src.topic;el('frame').value=src.frame;el('reliable').checked=src.reliable;
      el('axes').checked=false;fill(src.topic===data.stream?.topic?data.profile:data.defaults);
    };return btn;
  }));
}
for(const k of ['topic','frame','basis','units','mode'])el(k).oninput=()=>el('axes').checked=false;
const dialog=el('editor'), map=el('map'), pen=map.getContext('2d');
const tools={area:'Rectangle',line:'Counting line',road:'Traffic gate',outer:'Outer fence',inner:'Danger fence'};
let scene,session,historyBack=[],historyNext=[],drag=null,corners=[],frozen=null,frame=null,library=[],busy=false;
const task=()=>el('task').value,tool=()=>el('tool').value;
const rect=([x,y,u,v])=>[[x,y],[u,y],[u,v],[x,v]];
function peopleLine(v){
  const [x,y,u,w]=v.people;
  return v.countLine||[(x+u)/2,y,(x+u)/2,w];
}
function stroke(g,path,colour,close,o,s){
  g.beginPath();
  path.forEach(([x,y],i)=>i?g.lineTo(o-s*y,o-s*x):g.moveTo(o-s*y,o-s*x));
  if(close){g.closePath();g.fillStyle=colour+'15';g.fill()}
  g.strokeStyle=colour;g.lineWidth=3;g.stroke();
  for(const [x,y] of path){g.fillStyle=colour;g.beginPath();g.arc(o-s*y,o-s*x,4,0,2*Math.PI);g.fill()}
}
function drawExtras(g,v,k,o,s){
  if(k==='people'){
    const [x,y,u,w]=peopleLine(v),a=Math.atan2(w-y,u-x);
    stroke(g,[[x,y],[u,w]],'#75acff',false,o,s);
    const mid=[(x+u)/2,(y+w)/2];
    const end=[mid[0]-Math.sin(a)*32/s,mid[1]+Math.cos(a)*32/s];
    stroke(g,[mid,end],'#75acff',false,o,s);
    const px=o-s*end[1],py=o-s*end[0];
    g.save();g.translate(px,py);g.rotate(Math.atan2(py-o+s*mid[0],px-o+s*mid[1]));
    g.fillStyle='#75acff';g.beginPath();g.moveTo(7,0);g.lineTo(-9,-8);g.lineTo(-9,8);g.fill();g.restore();
    g.fillStyle='#c8dfff';g.font='bold 18px system-ui';g.fillText('IN',o-s*end[1]+6,o-s*end[0]-2);
  }
  if(k==='traffic'){
    const [x,y,u,w]=v.traffic,t=v.roadGate??0;
    stroke(g,[[t,y],[t,w]],'#75acff',false,o,s);
  }
  if(k==='safety'){
    stroke(g,v.perimeter||latest.defaults.perimeter,'#75acff',true,o,s);
    stroke(g,v.danger||rect(v.safety),'#ff996c',true,o,s);
  }
}
function paint(){
  if(!dialog.open)return;
  const r=Number(el('range').value),s=450/r;
  pen.clearRect(0,0,900,900);
  for(let i=0;i<=900;i+=90){
    pen.strokeStyle=i===450?'#456281':'#22364c';pen.lineWidth=1.5;pen.beginPath();
    pen.moveTo(i,0);pen.lineTo(i,900);pen.moveTo(0,i);pen.lineTo(900,i);pen.stroke();
  }
  pen.fillStyle='#67e6ca';
  for(const [x,y] of frozen||frame||[])pen.fillRect(448-s*y,448-s*x,5,5);
  pen.fillStyle='#fff';pen.beginPath();pen.arc(450,450,6,0,Math.PI*2);pen.fill();
  if(task()!=='safety'||!scene.danger)stroke(pen,rect(scene[task()]),'#ffbf79',true,450,s);
  drawExtras(pen,scene,task(),450,s);
  if(corners.length)stroke(pen,corners,'#fff',false,450,s);
  if(drag)stroke(pen,tool()==='area'?rect([...drag.a,...drag.b]):[drag.a,drag.b],'#ffffff',tool()==='area',450,s);
  el('grid').textContent=(r/5)+' m grid · ±'+r+' m';
  const format=a=>a.map(n=>Number(n).toFixed(2)).join(', ');
  const v=scene[task()];
  el('geometry').textContent=tool()==='line'?'Gate '+format(peopleLine(scene)):
    tool()==='road'?'Gate X '+scene.roadGate+' m':
    ['outer','inner'].includes(tool())?(corners.length?corners.length+' draft corners':(tool()==='outer'?scene.perimeter:scene.danger||rect(v)).length+' active draft corners'):
    format(v)+' m · '+((v[2]-v[0])*(v[3]-v[1])).toFixed(2)+' m²';
  el('undo').disabled=!corners.length&&!historyBack.length;
  el('redo').disabled=!!corners.length||!historyNext.length;
  el('finish').disabled=corners.length<3;
  el('applyDraw').disabled=busy||!!corners.length||!!drag||!frame||latest?.session!==session;
}
function refreshEditor(data){
  frame=data?.stream?.sample?.result.xy;
  el('draw').disabled=!frame;
  el('drawingStatus').textContent=frame?'Edit areas, fences and counting lines':'Waiting for a live frame';
  if(dialog.open){
    if(data&&data.session!==session)el('warning').textContent='Source changed. Close and reopen the editor.';
    paint();
  }
}
function edit(change){
  historyBack.push(structuredClone(scene));if(historyBack.length>60)historyBack.shift();
  historyNext=[];change();el('warning').textContent='';paint();
}
function changeTool(){
  corners=[];drag=null;
  el('tips').textContent=tool()==='area'?'Drag between opposite corners. '+hints[task()]:
    tool()==='line'?'Drag between two endpoints. The IN arrow shows the positive side. Minimum 0.5 m.':
    tool()==='road'?'Click to place a gate across both lanes. +X travels up. Leave 5 m at each end.':
    'Blue outer perimeter, orange danger area. Click 3–12 corners inside a 7 m radius, then close the polygon. Edges must not cross.';
  el('finish').hidden=!['inner','outer'].includes(tool());
  el('reverse').hidden=tool()!=='line';paint();
}
function changeTask(){
  const k=task();
  el('preset').replaceChildren(new Option('Custom geometry',''));
  library.forEach(([app,name],i)=>{if(k===app)el('preset').add(new Option(name,String(i)))});
  const options=k==='safety'?['inner','outer','area']:k==='people'?['area','line']:k==='traffic'?['area','road']:['area'];
  el('tool').replaceChildren(...options.map(n=>new Option(tools[n],n)));
  el('instructions').textContent='Templates replace only the selected task geometry. Check scale and alignment.';
  el('range').value=k==='traffic'?'20':k==='robotics'||k==='region'?'40':'10';
  changeTool();
}
for(const [k,name] of Object.entries({...labels,region:'All applications · input crop'}))el('task').add(new Option(name,k));
el('draw').onclick=()=>{
  if(!frame)return;
  scene=structuredClone(active);session=latest.session;library=latest.templates;
  frozen=null;historyBack=[];historyNext=[];el('warning').textContent='';
  el('freeze').textContent='Freeze view';el('task').value=el('zone').value;
  dialog.showModal();changeTask();
};
el('preset').onchange=()=>{
  if(el('preset').value==='')return;
  const [,name,guide,patch]=library[Number(el('preset').value)];
  corners=[];drag=null;edit(()=>Object.assign(scene,structuredClone(patch)));
  el('instructions').textContent=name+' · '+guide;
};
el('task').onchange=changeTask;el('tool').onchange=changeTool;
el('range').onchange=paint;
el('freeze').onclick=()=>{
  frozen=frozen?null:frame;
  el('freeze').textContent=frozen?'Resume view':'Freeze view';paint();
};
el('cancelDraw').onclick=()=>dialog.close();
el('resetTask').onclick=()=>{
  corners=[];drag=null;
  edit(()=>{for(const k of [task(),...({people:['countLine'],traffic:['roadGate'],safety:['perimeter','danger']}[task()]||[])])scene[k]=structuredClone(latest.defaults[k])});
  changeTask();
};
el('undo').onclick=()=>{
  if(corners.length)corners.pop();
  else if(historyBack.length){historyNext.push(scene);scene=historyBack.pop()}
  el('preset').value='';paint();
};
el('redo').onclick=()=>{if(historyNext.length){historyBack.push(scene);scene=historyNext.pop();paint()}};
el('reverse').onclick=()=>edit(()=>{const [x,y,u,v]=peopleLine(scene);scene.countLine=[u,v,x,y]});
function point(e){
  const b=map.getBoundingClientRect(),r=Number(el('range').value);
  return [(e.clientY-b.top)/b.height,(e.clientX-b.left)/b.width].map(q=>Math.round((1-2*Math.min(1,Math.max(0,q)))*r*100)/100);
}
map.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0||busy)return;
  const a=point(e);el('preset').value='';
  if(['outer','inner'].includes(tool())){if(corners.length<12)corners.push(a);paint();return}
  if(tool()==='road'){edit(()=>scene.roadGate=a[0]);return}
  map.setPointerCapture(e.pointerId);drag={a,b:a};paint();
};
map.onpointermove=e=>{
  if(!e.isPrimary)return;
  const a=point(e);el('coords').textContent='X '+a[0]+' · Y '+a[1]+' m';
  if(drag){drag.b=a;paint()}
};
map.onpointercancel=()=>{drag=null;paint()};
map.onpointerup=e=>{
  if(!drag||!e.isPrimary)return;
  const [x,y]=drag.a,[u,w]=point(e);drag=null;
  if(tool()==='line'){edit(()=>scene.countLine=[x,y,u,w]);return}
  const box=[Math.min(x,u),Math.min(y,w),Math.max(x,u),Math.max(y,w)];
  if(task()==='traffic'){box[2]=Math.max(10,Math.abs(x),Math.abs(u));box[0]=-box[2]}
  edit(()=>{scene[task()]=box;if(task()==='safety')scene.danger=null});
};
el('finish').onclick=()=>{
  if(corners.length<3)return;
  edit(()=>{scene[tool()==='outer'?'perimeter':'danger']=corners;corners=[]});
};
const geometryKeys=['region',...Object.keys(labels),'danger','perimeter','countLine','roadGate'];
function downloadLayout(){
  const geometry=Object.fromEntries(geometryKeys.map(k=>[k,scene[k]]));
  const payload=JSON.stringify({format:'lidar-layout/1',geometry},null,2);
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([payload],{type:'application/json'}));
  a.download='lidar-layout.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
el('exportLayout').onclick=()=>{
  if(corners.length){el('warning').textContent='Close the fence before export.';return}
  downloadLayout();
};
el('openLayout').onclick=()=>el('layoutFile').click();
el('layoutFile').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  try{
    if(file.size>16384)throw Error();
    const {format,geometry:v}=JSON.parse(await file.text());
    const num=x=>Number.isFinite(x)&&Math.abs(x)<=40;
    const vector=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(num);
    if(format!=='lidar-layout/1'||!v||Object.keys(v).length!==geometryKeys.length)throw Error();
    for(const k of geometryKeys){
      const x=v[k];
      if(k==='roadGate'){if(!num(x))throw Error()}
      else if(k==='perimeter'||k==='danger'){
        if(k==='danger'&&x===null)continue;
        if(!Array.isArray(x)||x.length<3||x.length>12||!x.every(a=>vector(a,2)))throw Error();
      }else if(!(k==='countLine'&&x===null)&&!vector(x,4))throw Error();
    }
    corners=[];drag=null;edit(()=>Object.assign(scene,v));changeTask();
    el('warning').textContent='Draft loaded. Review all regions against this mount before applying.';
  }catch{el('warning').textContent='Invalid layout. Choose a lidar-layout/1 JSON file.'}
};
el('applyDraw').onclick=async()=>{
  if(!frame||latest.session!==session||busy)return;
  const s=latest.stream,mode=latest.mode,selected=task();
  busy=true;paint();
  const ok=await choose({topic:s.topic,frame:s.frame,mode,reliable:s.context.qos.startsWith('Reliable'),profile:scene,axes:true,expectedSession:session});
  busy=false;
  if(ok){dialog.close();el('zone').value=selected;first=true;draft=null}
  else{el('warning').textContent=el('error').textContent;paint()}
};
poll();
