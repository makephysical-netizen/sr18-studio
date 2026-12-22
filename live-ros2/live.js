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
  if(box){
    const [x,y,u,v]=box;
    ctx.strokeRect(400-40*v,400-40*u,40*(v-y),40*(u-x));
  }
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
  updateSetup(data);plot(m?.result.xy||[]);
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
  }catch(e){el('error').textContent=e.message}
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
  people:'People: centre X is the gate, Y sets gate width. Minimum size 0.5 m, within ±7 m.',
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
  field.oninput=()=>{draft[el('zone').value][i]=field.valueAsNumber};
  label.append(field);el('bounds').append(label);return field;
});
function zone(){
  inputs.forEach((field,i)=>field.value=draft[el('zone').value][i]);
  el('hint').textContent=hints[el('zone').value];
}
el('zone').onchange=zone;
const angles=['roll','pitch','yaw','height'];
function fill(v){
  draft=structuredClone(v);zone();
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
poll();
