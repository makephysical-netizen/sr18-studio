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
  ctx.strokeRect(384,280,32,40);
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
  el('source').textContent=s?[s.topic,s.frame,data.mode,'Session '+data.session,'Segment '+(s.epoch+1)].join('  /  '):'Choose a local ROS 2 topic to begin.';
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
  plot(m?.result.xy||[]);
  el('health').textContent=s?[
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
  choose({topic:el('topic').value.trim(),frame:el('frame').value.trim(),mode:el('mode').value,reliable:el('reliable').checked,axes:el('axes').checked});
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
poll();
