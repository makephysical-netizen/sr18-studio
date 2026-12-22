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
  el('notice').textContent=data?.engine==='Studio'?'Check the active mount and task zones before use. A gap resets analysis. The amber box measures X span, not object size.':'Point counts are returns. Scene evidence shows unverified candidates only.';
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
el('reviewMount').onclick=()=>{
  el('setup').open=true;
  el('cal').scrollIntoView({block:'center'});
};
function updateSetup(data){
  latest=data;
  candidate=data?.stream?.sample?.result.calibration;
  if(!data){el('suggest').disabled=true;el('cal').textContent='No fresh data';return}
  active=data.profile;
  el('reviewMount').textContent=candidate?.height?'Review '+candidate.height+' m floor estimate':'Review mount';
  el('reviewMount').title=candidate?.status||'Check height, tilt, axes and units';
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
// Geometric proposals use the same metre-space preview the operator sees.
function propose(points,k,v,moving=false,index=0){
  const fail=reason=>({reason});
  if(moving&&!['robotics','measurement'].includes(k))return fail('Fixed mount required for this task.');
  const [l,b,r,t]=v.region;
  const xy=points.filter(([x,y])=>Number.isFinite(x)&&Number.isFinite(y)&&x>=l&&x<=r&&y>=b&&y<=t&&Math.hypot(x,y)>.25);
  const round=x=>Math.round(100*x)/100;
  const clamp=(x,a,z)=>Math.min(z,Math.max(a,x));
  const bounds=(a,q=0)=>{
    const axis=i=>a.map(p=>p[i]).sort((x,y)=>x-y);
    const x=axis(0),y=axis(1),j=Math.floor(a.length*q),e=a.length-1-j;
    return [x[j],y[j],x[e],y[e]];
  };
  const grid=new Map();
  for(const p of xy){
    const id=Math.floor(p[0]*4)*512+Math.floor(p[1]*4);
    if(!grid.has(id))grid.set(id,[]);
    grid.get(id).push(p);
  }
  const cells=Array.from(grid.values(),a=>a[0]);
  if(cells.length<24)return fail('Too few distinct returns. Broaden the crop or change the view.');
  const [x,y,u,w]=bounds(cells,.03);
  if(Math.min(u-x,w-y)<.65)return fail('Only a narrow strip is visible. Check the axes and crop.');
  const fit=box=>box[0]>=l&&box[1]>=b&&box[2]<=r&&box[3]<=t;
  const done=(patch,why)=>fit(patch[k])?{patch,reason:why+' · '+cells.length+' occupied 25 cm cells. Review before use.'}:fail('Expand the input crop first.');
  if(k==='robotics'){
    const box=[Math.max(l,x-.4),Math.max(b,y-.4),Math.min(r,u+.4),Math.min(t,w+.4)].map(round);
    return done({robotics:box},'Central 94% span per axis plus margin. Check retained walls');
  }
  if(k==='traffic'){
    // Require longitudinal coverage on both sides of the sensor and across Y.
    let best=null;
    for(let j=-25;j<=22;j+=.5){
      const lane=cells.filter(([a,h])=>h>=j&&h<=j+6);
      if(lane.length<36)continue;
      const [a,c,d,e]=bounds(lane,.03);
      const reach=Math.floor(Math.min(-a,d,r,-l,40));
      if(reach<10||e-c<4.8||j<b||j+6>t)continue;
      const bins=new Set(lane.filter(([z])=>Math.abs(z)<reach).map(([z])=>Math.floor(z*5/reach)));
      if(bins.size<8)continue;
      const score=lane.length+bins.size*5-Math.abs(c+e-2*j-6)*4;
      if(!best||score>best.score)best={score,j,reach,lane};
    }
    if(!best)return fail('No supported two-lane span. Align X to travel and verify at least 10 m each way.');
    const {reach,j,lane}=best;
    const mid=lane.map(p=>p[0]).sort((a,b)=>a-b)[Math.floor(lane.length/2)];
    const limit=Math.min(10,reach-5);
    return done({traffic:[-reach,j,reach,j+6],roadGate:round(clamp(mid,-limit,limit))},'Long X span. Assumes two 3 m lanes. Verify road and gate');
  }
  if(k==='people'){
    // Seek a low-clutter corridor backed by returns across several adjacent rays.
    let best=null;
    for(let i=0;i<32;i++){
      const a=i*Math.PI/16,c=Math.cos(a),s=Math.sin(a);
      const local=cells.map(([x,y])=>[x*c+y*s,y*c-x*s]).filter(([d,h])=>d>0&&d<=7&&Math.abs(h)<1.2);
      const far=local.filter(([d])=>d>=1.2).sort((a,b)=>a[0]-b[0]);
      if(far.length<6||new Set(far.map(p=>Math.floor(p[1]*2))).size<3)continue;
      const depth=far[Math.floor(.65*far.length)][0],mid=Math.min(4.4,depth*.57);
      const width=clamp(depth*.28,.55,1.25);
      const clutter=local.filter(([d,h])=>Math.abs(d-mid)<.55&&Math.abs(h)<width).length;
      const pt=(d,h)=>[round(d*c-h*s),round(d*s+h*c)];
      const box=bounds([-.55,.55].flatMap(d=>[-width,width].map(h=>pt(mid+d,h))));
      const score=depth+.05*Math.min(20,far.length)-clutter*.6;
      if(fit(box)&&clutter<8&&(!best||score>best.score))best={score,people:box,countLine:[...pt(mid,-width),...pt(mid,width)]};
    }
    if(!best)return fail('No clear gate candidate. Draw across the walking path.');
    const {people,countLine}=best;
    return done({people,countLine},'Low-clutter crossing candidate. Verify the route and IN arrow');
  }
  if(!['warehouse','safety','measurement'].includes(k))return fail('Choose one application first.');
  const groups=[];
  for(const start of grid.keys()){
    const stack=[start],pts=[];
    let size=0;
    while(stack.length){
      const id=stack.pop(),a=grid.get(id);
      if(!a)continue;
      grid.delete(id);size++;pts.push(...a);
      for(const d of [-513,-512,-511,-1,1,511,512,513])if(grid.has(id+d))stack.push(id+d);
    }
    if(size<3||pts.length<5)continue;
    const [a,c,d,e]=bounds(pts,.03),cx=(a+d)/2,cy=(c+e)/2;
    const width=d-a,height=e-c;
    if(Math.min(width,height)<.12||Math.max(width,height)>3.5||Math.hypot(cx,cy)<.45)continue;
    const margin=k==='measurement'?.1:k==='warehouse'?.2:.35;
    const dx=Math.max(.32,width/2+margin),dy=Math.max(.32,height/2+margin);
    const box=[cx-dx,cy-dy,cx+dx,cy+dy].map(round);
    if(!fit(box)||(k!=='measurement'&&box.some(z=>Math.abs(z)>7)))continue;
    const outer=[box[0]-.65,box[1]-.65,box[2]+.65,box[3]+.65].map(round);
    if(k==='safety'&&(!fit(outer)||rect(outer).some(p=>Math.hypot(...p)>6.99)))continue;
    const score=Math.sqrt(size)/(1+Math.hypot(cx,cy)*.35)/(1+Math.abs(Math.max(width,height)-(k==='warehouse'?1.2:.8)));
    groups.push({box,outer,score});
  }
  if(!groups.length)return fail('No isolated footprint. Try another view or draw manually.');
  const i=index%groups.length;
  const prefix='Footprint '+(i+1)+' of '+groups.length+' · ';
  const {box,outer}=groups.sort((a,b)=>b.score-a.score)[i];
  if(k==='safety')return done({safety:box,perimeter:rect(outer),danger:rect(box)},prefix+'Nested outlines only. Hazard boundaries require human review');
  return done({[k]:box},prefix+(k==='warehouse'?'Possible first bay. Verify empty and loaded states':'Compact footprint. Verify target and height band'));
}
// One vote per distinct frame per cell. Never accumulate a moving sensor.
function stableView(frames){
  if(frames.length<3)return frames.at(-1)||[];
  const votes=new Map();
  for(const points of frames){
    const seen=new Set();
    for(const p of points){
      const id=Math.floor(p[0]*4)*512+Math.floor(p[1]*4);
      if(seen.has(id))continue;
      seen.add(id);
      const list=votes.get(id)||[];
      list.push(p);votes.set(id,list);
    }
  }
  const keep=[];
  for(const list of votes.values()){
    if(list.length>frames.length/2)keep.push(...list);
  }
  return keep;
}
let savedEvidence=null;
function currentEvidence(){
  return frozen?savedEvidence:latest?.stream?.sample?.result?.semantic;
}
function showEvidence(){
  const data=currentEvidence(),plan=data?.plans[task()];
  const same=latest?.session===session&&latest?.stream?.epoch===editEpoch&&frame;
  const card=el('evidence');
  card.textContent=!same?'Waiting for this stream':data?.status||'No supported class. Use a geometric suggestion.';
  if(same&&data){
    for(const item of data.items){
      const row=document.createElement('div');
      const title=document.createElement('strong');
      title.textContent=(plan?.source===item.key?'◆ ':'')+item.label+' · '+item.strength;
      row.append(title,document.createElement('br'),item.basis,item.age>0?' · last observed '+item.age.toFixed(1)+' s ago':'');
      card.append(row);
    }
  }
  el('useEvidence').disabled=!same||!plan||!!drag||!!corners.length||busy;
  el('useEvidence').textContent=plan?'Preview '+data.items.find(x=>x.key===plan.source).label.toLowerCase()+' layout':'No supported layout';
}
el('useEvidence').onclick=()=>{
  const data=currentEvidence(),plan=data?.plans[task()];
  if(!plan||el('useEvidence').disabled)return;
  if(JSON.stringify(active.region)!==JSON.stringify(scene.region)){
    el('warning').textContent='Apply the new crop first.';return;
  }
  const item=data.items.find(x=>x.key===plan.source);
  savedEvidence=data;
  frozen=frozen||frame;hold=hold||snapshots;
  el('freeze').textContent='Resume view';el('preset').value='';
  el('nextChoice').hidden=true;
  const note={people:'Verify the IN arrow and actual crossing.',warehouse:'Check the first bay.',safety:'Illustrative boundaries only. Never use for protection.',measurement:'Check the height band.',robotics:'Verify retained walls.',traffic:'Opposite lane assumed. Check both lanes.'};
  el('proposal').textContent=item.label+' draft · '+note[task()];
  const reach=Math.max(...plan.patch[task()].map(Math.abs));
  el('range').value=String([5,10,20,40].find(r=>r>=reach+.7)||40);
  edit(()=>Object.assign(scene,structuredClone(plan.patch)));
};
function overlayEvidence(scale){
  const data=currentEvidence();
  if(!data||!el('overlay').checked||!frame||latest?.session!==session||latest?.stream?.epoch!==editEpoch)return;
  pen.save();
  for(const q of data.items){
    const colour=q.path.length?'#f4cf63':'#ceadff';
    if(q.outline.length)stroke(pen,q.outline,colour,true,450,scale);
    if(q.path.length)stroke(pen,q.path,colour,false,450,scale);
    const [x,y]=(q.outline[0]||q.path[0]);
    pen.font='bold 18px system-ui';pen.fillStyle=colour;
    pen.fillText(q.label+' ?',Math.max(4,Math.min(765,456-y*scale)),Math.max(20,Math.min(890,440-x*scale)));
  }
  pen.restore();
}
el('overlay').onchange=()=>paint();

function mountInfo(){
  const c=latest?.stream?.sample?.result?.calibration;
  el('mountInfo').textContent=!frame?'No current points':c?.height?
    'Floor candidate '+c.height+' m · roll '+c.roll+'° · pitch '+c.pitch+'°. Confirm in Mount & zones before drawing.':
    c?c.status+' · keeping '+active.height+' m. Check height and heading.':'Synthetic XY only · no mount estimate.';
}
let choiceIndex=0;
el('nextChoice').onclick=()=>{choiceIndex++;suggestScene()};
el('autoScene').onclick=()=>{choiceIndex=0;suggestScene()};
function suggestScene(){
  if(!frame||session!==latest?.session||drag||corners.length||busy)return;
  if(JSON.stringify(active.region)!==JSON.stringify(scene.region)){
    el('proposal').textContent='Apply the new crop first.';return;
  }
  if(latest.stream?.epoch!==editEpoch)return;
  const pts=frozen||frame;
  const frames=hold||snapshots;
  const evidence=frames.length?stableView(frames):pts;
  const {patch,reason}=propose(evidence,task(),scene,latest.mode==='vehicle',choiceIndex);
  el('nextChoice').hidden=!patch||!reason.startsWith('Footprint')||reason.includes(' of 1 ·');
  el('proposal').textContent=(frames.length>2?frames.length+' frames · ':'Single preview · ')+reason;
  if(!patch)return;
  savedEvidence=currentEvidence();hold=frames;frozen=pts;el('freeze').textContent='Resume view';
  el('preset').value='';
  edit(()=>Object.assign(scene,patch));
  const reach=Math.max(...scene[task()].map(Math.abs));
  el('range').value=String([5,10,20,40].find(r=>r>=reach+.7)||40);
  paint();
};

function paint(){
  if(dialog.open){
    mountInfo();showEvidence();

    if(latest?.stream?.epoch!==editEpoch)el('warning').textContent='New stream segment. Reopen the editor.';
    el('autoScene').disabled=latest?.stream?.epoch!==editEpoch||!frame||session!==latest?.session||busy||!!drag||!!corners.length||task()==='region';
    el('nextChoice').disabled=el('autoScene').disabled;
  }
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
  drawExtras(pen,scene,task(),450,s);overlayEvidence(s);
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
  el('applyDraw').disabled=latest?.stream?.epoch!==editEpoch||busy||!!corners.length||!!drag||!frame||latest?.session!==session;
}
let snapshots=[],lastStamp='',lastSource='',editEpoch,hold;
function refreshEditor(data){
  const stream=data?.stream;
  const key=JSON.stringify([data?.session,stream?.epoch]);
  const m=stream?.sample;
  if(key!==lastSource||!m){snapshots=[];lastStamp='';lastSource=key}
  if(m&&lastStamp!==m.stamp_ns){
    lastStamp=m.stamp_ns;
    snapshots=[...snapshots,m.result.xy].slice(data.mode==='vehicle'?-1:-5);
  }
  frame=data?.stream?.sample?.result.xy;
  el('draw').disabled=!frame;
  const info=data?.stream?.sample?.result.semantic;
  el('drawingStatus').textContent=frame?(info?.items.length?'Candidates · '+info.items.map(i=>i.label+' ('+i.strength+')').join(', '):info?.status||'Draw or suggest a layout'):'Waiting for a live frame';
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
  el('nextChoice').hidden=true;
  el('proposal').textContent='Preview a draft from visible returns. Undo or adjust before applying.';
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
  scene=structuredClone(active);session=latest.session;editEpoch=latest.stream?.epoch;hold=null;library=latest.templates;
  frozen=null;historyBack=[];historyNext=[];el('warning').textContent='';
  el('freeze').textContent='Freeze view';el('task').value=el('zone').value;
  dialog.showModal();changeTask();
};
el('preset').onchange=()=>{
  el('nextChoice').hidden=true;
  if(el('preset').value==='')return;
  const [,name,guide,patch]=library[Number(el('preset').value)];
  corners=[];drag=null;edit(()=>Object.assign(scene,structuredClone(patch)));
  el('proposal').textContent='Template selected.';el('instructions').textContent=name+' · '+guide;
};
el('task').onchange=()=>{
  if(!latest.stream){frozen=null;hold=null;el('freeze').textContent='Freeze view'}
  changeTask();
};el('tool').onchange=changeTool;
el('range').onchange=paint;
el('freeze').onclick=()=>{
  el('nextChoice').hidden=true;
  savedEvidence=frozen?null:currentEvidence();frozen=frozen?null:frame;hold=frozen?snapshots:null;
  el('freeze').textContent=frozen?'Resume view':'Freeze view';paint();
};
el('cancelDraw').onclick=()=>dialog.close();
el('resetTask').onclick=()=>{
  corners=[];drag=null;
  edit(()=>{for(const k of [task(),...({people:['countLine'],traffic:['roadGate'],safety:['perimeter','danger']}[task()]||[])])scene[k]=structuredClone(latest.defaults[k])});
  changeTask();
};
el('undo').onclick=()=>{
  el('proposal').textContent='Check the current draft before applying.';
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
  if(!frame||latest.session!==session||latest.stream?.epoch!==editEpoch||busy)return;
  const s=latest.stream,mode=latest.mode,selected=task();
  busy=true;paint();
  const ok=await choose({topic:s.topic,frame:s.frame,mode,reliable:s.context.qos.startsWith('Reliable'),profile:scene,axes:true,expectedSession:session});
  busy=false;
  if(ok){dialog.close();el('zone').value=selected;first=true;draft=null}
  else{el('warning').textContent=el('error').textContent;paint()}
};
poll();
