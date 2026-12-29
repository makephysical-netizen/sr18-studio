// SR18 Studio | Local CSV checks. No packages or network calls.
'use strict';
const Quick=(()=>{
 const MAX=4*1024*1024, EPS=1e-8, cap=25000;
 const assert=(ok,msg)=>{if(!ok)throw new Error(msg)};
 const fmt=(v,n=2)=>v===null?'—':String(Number(v.toFixed(n)));
 const fixed=(v,n=2)=>Math.abs(v)<.5*10**(-n)?(0).toFixed(n):v.toFixed(n);
 const signed=v=>(v>=.005?'+':'')+fixed(v);
 function split(s,line,delimiter=',') {
  const cells=[];let field='',quoted=false,closed=false;
  for(let i=0;i<s.length;i++){
   const c=s[i];
   if(quoted){if(c==='"'){if(s[i+1]==='"'){field+='"';i++}else{quoted=false;closed=true}}else field+=c}
   else if(c===delimiter){cells.push(field.trim());field='';closed=false}
   else if(c==='"'&&!closed&&field.trim()===''){field='';quoted=true}
   else{assert(!closed||c===' ','Row '+line+' has text outside a quoted field. Save as comma-separated UTF-8 CSV.');field+=c}
  }
  assert(!quoted,'Row '+line+' has an unclosed quote. Keep each observation on one line.');
  cells.push(field.trim());return cells;
 }
 const known={
  people:[['line','time_s position_m'],['hour','period start_utc in out zone']],
  warehouse:[['bays','time_s present_a present_b'],['bayevents','utc area event']],
  robotics:[['compare','time_s x_m y_m estimated_x_m estimated_y_m'],['trace','stamp_s x_m y_m']],
  measurement:[['cone','time_s radius_m height_m'],['survey','scan volume common fill cut net'],['stock','time_s volume_m3']],
  traffic:[['lanes','time_s lane_1 lane_2'],['vehicles','sensor_s lane']],
  safety:[['inside','time_s inside'],['alerts','event_id sensor_s event person']]
 };
 const names={people:'Doorway counts',warehouse:'Warehouse bays',robotics:'Robot route',measurement:'Stockpile volume',traffic:'Lane counts',safety:'Zone events'};
 const identify=h=>Object.entries(known).map(([name,sets])=>[name,sets.find(([,s])=>s.split(' ').every(x=>h.includes(x)))?.[0]]).filter(a=>a[1]);
 function inspect(text,task){
  assert(typeof text==='string'&&text.length<=MAX&&new TextEncoder().encode(text).length<=MAX,'Use one CSV under 4 MiB. Split longer recordings into continuous time windows.');
  assert(!/[\0\uFFFD]/.test(text),'Save as UTF-8 CSV. This file contains binary data or an unreadable character.');
  const lines=text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').trimEnd().split('\n');
  assert(lines.length>1,'Include the header and at least one observation. Try the example CSV.');
  assert(lines.length<=cap+1,'Use at most 25,000 rows per file. Split by time window.');
  assert(lines[0].length<=4096,'Use a header under 4,096 characters.');
  const h=split(lines[0],1).map(k=>k.toLowerCase());
  assert(h.length>=2&&h.length<=64&&h.every(k=>/^[a-z][a-z0-9_]*$/.test(k)),'Use the example headers with commas. Export your spreadsheet as a UTF-8 CSV.');
  assert(h.length===new Set(h).size,'Each header must appear once. Remove the duplicate column.');
  const ids=identify(h);
  if(!ids.length&&!task){
   const score=Object.entries(known).flatMap(([key,types])=>types.map(([,spec])=>{
    const required=spec.split(' '),missing=required.filter(name=>!h.includes(name));
    return {key,matched:required.length-missing.length,missing}
   })).sort((a,b)=>b.matched-a.matched||a.missing.length-b.missing.length);
   const a=score[0],b=score[1];
   if(a.matched>0 && (a.matched>b.matched||a.missing.length<b.missing.length))throw Error('For '+names[a.key]+', add '+a.missing.join(', ')+'. See the CSV formats below.');
   throw Error('No matching CSV layout. Check the column names below or open a sample to see its format.');
  }
  if(!ids.length)throw Error('Missing columns. Start with '+known[task][0][1].split(' ').join(', ')+'. Download the example for all supported formats.');
  assert(ids.length===1,'The header combines more than one task. Use one task per file.');
  return {h,lines,owner:ids[0][0],kind:ids[0][1]};
 }
 function parse(task,text){
  assert(Object.hasOwn(known,task),'Choose a listed task first.');
  const {h,lines,owner,kind}=inspect(text,task);
  if(owner!==task){let e=Error('This looks like '+names[owner]+'. Open that check and select the file again.');e.other=owner;throw e}
  let notes=[],gapAware=['line','bays','inside','trace','compare'].includes(kind);
  const aggregate=['hour','bayevents','vehicles','alerts','survey'].includes(kind), rows=[],last=new Map(),keys=new Set();
  const ask=(s,min,max,step,v,preset)=>({label:s,min,max,step,v,preset});
  const field=(d,k)=>d[h.indexOf(k)];
  const trustedDate=(s,line,col)=>{
   const ms=Date.parse(s);
   assert(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(s)&&Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,19)===s.slice(0,19),'Row '+line+' needs a UTC date in '+col+' such as 2026-01-01T08:00:00Z.');
   return ms/1000;
  };
  const unique=(k,line)=>{assert(!keys.has(k),'Duplicate record at row '+line+'. Check the event ID or timestamp.');keys.add(k)};
  const constant=k=>{
   if(!h.includes(k))return undefined;
   const first=rows[0].setting;
   assert(rows.every(r=>r.setting===first),'The file mixes settings in '+k+'. Split it by setting.');return first;
  };
  let source=new Set();
  for(let i=1;i<lines.length;i++){
   const ln=i+1;
   assert(lines[i].length<=4096,'Row '+ln+' is too long. Use short fields and unbroken rows.');
   const a=split(lines[i],ln);assert(a.length===h.length,'Row '+ln+' needs '+h.length+' columns. Check the commas and empty cells.');
   const get=k=>field(a,k);
   const num=(k,min=-1e9,max=1e9,integer=false)=>{
    let s=get(k),v=Number(s);
    assert(s!==undefined&&/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(s)&&Number.isFinite(v)&&v>=min&&v<=max&&(!integer||Number.isSafeInteger(v)),'Row '+ln+' needs '+(integer?'a whole number':'a number')+' from '+min+' to '+max+' in '+k+'. Check units and missing values.');
    return v;
   };
   const binary=k=>num(k,0,1,true), count=k=>num(k,0,1e9,true);
   const id=k=>{const v=get(k);assert(/^[a-z0-9_][a-z0-9_ .:-]{0,47}$/i.test(v||''),'Row '+ln+' needs a short anonymous label in '+k+'. Use letters, digits or underscores.');return v};
   const r={ln},k=kind;
   if(h.includes('source'))source.add(id('source').toLowerCase());
   if(!aggregate){
    r.t=num(k==='trace'?'stamp_s':'time_s',0,1e10);r.track=(k==='line'||k==='inside')&&h.includes('track_id')?id('track_id'):'1';
    assert(!last.has(r.track)||r.t>last.get(r.track),'Row '+ln+' repeats or reverses time. Sort each track by increasing seconds and remove duplicate times.');
    last.set(r.track,r.t);
    if(k==='line'){r.x=num('position_m',-1e5,1e5);if(h.includes('gate_m'))r.setting=num('gate_m',-1e5,1e5)}
    if(k==='bays'){r.a=binary('present_a');r.b=binary('present_b');if(h.includes('minimum_s'))r.setting=num('minimum_s',0,86400)}
    if(k==='inside'){r.inside=binary('inside');if(h.includes('threshold_s'))r.setting=num('threshold_s',0.01,86400)}
    if(k==='compare'||k==='trace'){r.x=num('x_m');r.y=num('y_m');if(k==='compare'){r.ex=num('estimated_x_m');r.ey=num('estimated_y_m')}}
    if(k==='cone'){r.h=num('height_m',0,1e5);r.rad=num('radius_m',.000001,1e5);if(h.includes('volume_m3'))r.reading=num('volume_m3',0,1e15)}
    if(k==='stock')r.vol=num('volume_m3',0,1e15);
    if(k==='lanes'){if(h.includes('last_speed_kmh')&&get('last_speed_kmh')!=='')r.kmh=num('last_speed_kmh',0,1e4);r.a=count('lane_1');r.b=count('lane_2');if(h.includes('gate_m'))r.setting=num('gate_m');let prev=rows.at(-1);assert(!prev||prev.a<=r.a&&prev.b<=r.b,'Counters decrease at row '+ln+'. Split the file at each counter reset.')}
   }else if(k==='hour'){
    r.t=trustedDate(get('start_utc'),ln,'start_utc');r.a=count('in');r.b=count('out');r.zone=id('zone');r.period=id('period');unique(JSON.stringify([r.t,r.zone]),ln);
    if(h.includes('gaps'))r.gaps=count('gaps');
   }else if(k==='bayevents'){
    r.t=trustedDate(get('utc'),ln,'utc');r.place=id('area');r.event=id('event');
    assert(['placed','removed','blocked','cleared','time limit','unblocked'].includes(r.event.toLowerCase()),'Row '+ln+' has an unknown event. Use Placed, Removed, Blocked, Cleared, Unblocked or Time limit.');
    unique(JSON.stringify([r.t,r.place,r.event.toLowerCase()]),ln)
   }else if(k==='vehicles'){
    r.t=num('sensor_s',0,1e10);r.lane=num('lane',1,2,true);if(h.includes('kmh')&&get('kmh')!=='')r.kmh=num('kmh',0,1e4);
    if(h.includes('track')){r.track=id('track');unique(JSON.stringify([r.t,r.track]),ln)}
    if(h.includes('event_id'))unique('e'+id('event_id'),ln);
   }else if(k==='alerts'){
    r.t=num('sensor_s',0,1e10);r.event=id('event');r.person=get('person')?id('person'):'';r.key=id('event_id');unique(r.key,ln);
    if(h.includes('seconds')&&get('seconds')!=='')r.sec=num('seconds',0,1e8)
   }else if(k==='survey'){
    r.t=num('scan',1,1e6,true);r.vol=num('volume',0,1e15);unique(r.t,ln);
    const supplied=['common','fill','cut','net'].map(z=>get(z)!=='');
    if(supplied.some(Boolean)){
     assert(supplied.every(Boolean),'Row '+ln+' has an incomplete comparison. Include common, fill, cut and net or leave all four blank.');
     r.common=num('common',0,1);r.fill=num('fill',0,1e15);r.cut=num('cut',0,1e15);r.net=num('net',-1e15,1e15);
     assert(Math.abs(r.fill-r.cut-r.net)<=.015,'Row '+ln+' has inconsistent fill, cut and net volumes. Check that all three use the same reference.');
    }
   }
   rows.push(r);
  }
  assert(source.size<=1,'The file mixes data sources. Use one source per check.');
  rows.sort((a,b)=>a.t-b.t||a.ln-b.ln);
  const first=rows[0],end=rows.at(-1),elapsed=end.t-first.t;
  if(!aggregate)assert(rows.length>=2&&elapsed>0,'Include at least two observations at different times.');
  if(['hour','bayevents','vehicles','alerts','survey'].includes(kind)&&rows.some((r,i)=>r.ln!==i+2))notes.push('Rows sorted by time or scan number.');
  if(kind==='cone'&&rows.some(o=>o.reading!==undefined&&Math.abs(o.reading-Math.PI*o.rad**2*o.h/3)>.0001))notes.push('The supplied volume differs from the cone calculation. This result uses radius and height. To compare measured volumes directly, keep only time_s and volume_m3.');
  if(kind==='hour')assert(rows.every(r=>r.period===first.period),'Choose one aggregation period. Mixing hours with days double-counts traffic.');
  if(kind==='survey'){assert(rows.length>1&&first.t===1&&first.net===undefined,'Include scan 1 as the reference and at least one later scan.');for(const r of rows.slice(1))assert(r.net!==undefined&&r.common>0,'Scan '+r.t+' has no common observations. Repeat the scan with overlap before reporting a change.')}
  const knob=(kind==='line'?ask('Counting line (m)',Math.min(-2,...rows.map(x=>Math.floor(x.x))),Math.max(2,...rows.map(x=>Math.ceil(x.x))),.05,constant('gate_m')??0,2):
   kind==='bays'?ask('Minimum stay (s)',0,8,.1,constant('minimum_s')??2,.5):
   kind==='inside'?ask('Dwell threshold (s)',.1,10,.1,constant('threshold_s')??3,7):
   kind==='compare'?ask('Heading correction (°)',-180,180,.5,0,-5):
   kind==='cone'?ask('Last height (m)',0,Math.max(2,Math.ceil(end.h*1.6)),.01,end.h,.8):
   kind==='survey'?ask('Compare scan with first',2,rows.length,1,rows.length,2):
   kind==='stock'?ask('Compare row with first',2,rows.length,1,rows.length,2):
   kind==='lanes'||kind==='vehicles'?ask('Through time (s)',0,Math.max(elapsed,.1),.1,elapsed,Math.min(7,elapsed)):null);
  if(knob){knob.min=Math.min(knob.min,knob.v);knob.max=Math.max(knob.max,knob.v);if(knob.max-knob.min<EPS)return {task,kind,rows,notes,gapAware,knob:null,source:[...source][0]}}
  if(kind==='lanes')constant('gate_m');
  return {task,kind,rows,notes,gapAware,knob,source:[...source][0]};
 }
 const stamp=t=>new Date(t*1000).toISOString();
 const ss=x=>fmt(x,4)+' s';
 const issue=(n)=>n+' gap'+(n===1?'':'s')+' over the interval limit. Each break starts a new observation. No crossing or duration is inferred across it.';
 function analyse(d,v=d.knob?.v,gap=.35,margin=0){
  const {kind:k,rows:r,knob}=d,notes=d.notes.slice(),f=r[0],e=r.at(-1),body=[],lines=[];
  assert(!knob||Number.isFinite(v)&&v>=knob.min&&v<=knob.max,'Use a value within the displayed limits.');
  assert(Number.isFinite(gap)&&gap>=.01&&gap<=86400,'The gap limit must be between 0.01 and 86,400 seconds.');
  assert(Number.isFinite(margin)&&margin>=0&&margin<=100,'Use a deadband from 0 to 100 m.');
  const plot=(name,xy,step=false)=>lines.push({name,xy,step});
  const series=(name,fn,rows=r,step=false)=>{
   const points=[];
   rows.forEach((x,i)=>{
    if(d.gapAware&&i>0&&x.t-rows[i-1].t>gap+EPS)points.push(null);
    points.push([x.t-f.t,fn(x,i)]);
   });plot(name,points,step);
  };
  let gaps=0,head,stats,reason,axes=['Elapsed time (s)',''],focus='';const changed=knob&&Math.abs(v-knob.v)>EPS;
  if(k==='line'||k==='inside'){
   let a=0,b=0,n=0,m=0;const prev=new Map(),tracks=new Map(),starts=new Set(),hold=new Set(),states=[];
   const gate=k==='line';
   head=gate?['time_s','track_id','position_m','gate_m','deadband_m','break_before','event','entries','exits']:['time_s','track_id','inside','threshold_s','break_before','observed_s','event','events'];
   for(const x of r){
    const id=x.track,old=prev.get(id),broken=!!old&&x.t-old.t>gap+EPS;
    if(broken){gaps++;tracks.delete(id)}
    let s=tracks.get(id)||{},event='';
    if(gate){
     const side=Math.abs(x.x-v)<=margin+EPS?0:Math.sign(x.x-v);
     if(side&&s.side&&side!==s.side){
      if(side>0){event='entry';a++}else{event='exit';b++}
     }
     if(side)s.side=side;
     body.push([x.t,id,x.x,v,margin,+broken,event,a,b]);states.push([x.t-f.t,a,b]);
    }else{
     if(x.inside&&s.start===undefined){s.start=x.t;s.fired=false;n++;if(!old||broken)starts.add(id)}
     let duration=s.start===undefined?0:x.t-s.start;
     m=Math.max(m,duration);
     if(s.start!==undefined&&!s.fired&&duration+EPS>=v){a++;event='dwell';s.fired=true;hold.add(id)}
     if(!x.inside)s={};
     body.push([x.t,id,x.inside,v,+broken,duration,event,a]);states.push([x.t-f.t,duration,a]);
    }
    prev.set(id,x);tracks.set(id,s)
   }
   if(gate){
    stats=[['Entries',a],['Exits',b],['Net change',a-b]];
    reason='A crossing needs a recorded position on each side. Touching the line and turning back adds nothing. Entries and exits count movements, not unique visitors.';
    if(prev.size===1){series('Position',x=>x.x);series('Line',()=>v);axes[1]='Position (m)'}
    else {plot('Entries',states.map(x=>[x[0],x[1]]),true);plot('Exits',states.map(x=>[x[0],x[2]]),true);axes[1]='Crossings'}
    if(margin)notes.push('Positions within ±'+fmt(margin,3)+' m of the line are neutral. A track must reach the other side of the full band.');
   }else{
    const first=body.find(x=>x[6]==='dwell');
    stats=[['Dwell events',a],['First event',first?ss(first[0]):'—'],['Track IDs flagged',hold.size]];
    reason='One event per uninterrupted visit. Duration starts at the first inside sample and ends at the first outside sample. Gaps split visits.';
    if(starts.size)notes.push('Some visits start inside. Only observed time is counted.');
    if(prev.size===1){series('Observed stay',(_,i)=>states[i][1]);series('Threshold',()=>v);axes[1]='Stay (s)'}else{plot('Dwell events',states.map(x=>[x[0],x[2]]),true);axes[1]='Events'}
   }
   if(prev.size>1)notes.push(prev.size+' track IDs. Keep tracking IDs stable. Swaps or splits may change the count.');
   if(prev.size===1)notes.push('One track in this file. Use a track_id column to separate multiple tracks.');
  }
  else if(k==='bays'){
   head=['time_s','minimum_s','present_A','present_B','occupied_A','occupied_B','break_before'];
   let a,b,peak=0,at=null,last=0;const seq=[];
   for(const [i,x]of r.entries()){
    const broken=i>0&&x.t-r[i-1].t>gap+EPS;if(broken){gaps++;a=b=undefined}
    a=x.a?(a??x.t):undefined;b=x.b?(b??x.t):undefined;
    const aa=+(a!==undefined&&x.t-a+EPS>=v),bb=+(b!==undefined&&x.t-b+EPS>=v);
    if(aa+bb>peak){peak=aa+bb;at=x.t}
    last=aa+bb;seq.push(aa+bb);body.push([x.t,v,x.a,x.b,aa,bb,+broken])
   }
   stats=[['Peak occupied',peak+' / 2'],['Peak first seen',at===null?'—':ss(at)],['Occupied at end',last]];
   reason='Only a continuous stay reaches the minimum. A pass can appear occupied if you shorten that time. A missing return alone cannot establish that a bay is free. Check the sight line before treating a zero as empty.';
   series('Bays with a return',x=>x.a+x.b,r,true);series('Qualified bays',(x,i)=>seq[i],r,true);axes[1]='Bays';
  }
  else if(k==='compare'||k==='trace'){
   const pair=k==='compare',alpha=(v||0)*Math.PI/180,c=Math.cos(alpha),s=Math.sin(alpha);
   head=pair?['time_s','x_m','y_m','adjusted_x_m','adjusted_y_m','error_m','correction_deg','break_before']:['stamp_s','x_m','y_m','distance_m','break_before'];
   let len=0,peak=0,last=0,worst=0;let xy=[],ref=[];
   for(const [i,o]of r.entries()){
    const broken=i>0&&o.t-r[i-1].t>gap+EPS;if(broken){gaps++;xy.push(null);ref.push(null)}
    if(i&&!broken)len+=Math.hypot(o.x-r[i-1].x,o.y-r[i-1].y);
    if(pair){
     const u=o.ex-f.ex,q=o.ey-f.ey,x=f.ex+c*u-s*q,y=f.ey+s*u+c*q;
     last=Math.hypot(x-o.x,y-o.y);if(last>peak){peak=last;worst=o.t}
     xy.push([x,y]);ref.push([o.x,o.y]);body.push([o.t,o.x,o.y,x,y,last,v,+broken]);
    }else{xy.push([o.x,o.y]);body.push([o.t,o.x,o.y,len,+broken])}
   }
   if(pair){
    stats=[['Largest error',fixed(peak)+' m'],['At the end',fixed(last)+' m'],['Worst sample',peak<.00001?'—':ss(worst)]];
    reason='The two paths share timestamps. A small final error can hide a large offset along the route. Corrections rotate the estimate around its first point.';
    plot('Reference',ref);
   }else{
    stats=[['Observed path',fixed(len)+' m'],['End to start',fixed(Math.hypot(e.x-f.x,e.y-f.y),4)+' m'],['Positions',r.length]];
    reason='This trajectory has no independent reference. Start-to-end distance describes closure only. It cannot establish mapping accuracy.';
   }
   plot(pair?'Estimate':'Route',xy);axes=['X (m)','Y (m)'];
  }
  else if(['cone','stock','survey'].includes(k)){
   const cone=k==='cone',survey=k==='survey',idx=cone?r.length-1:((v??r.length)-1);
   assert(Number.isInteger(idx)&&idx>=1&&idx<r.length,'Choose one comparison row.');
   const vol=r.map((o,i)=>cone?Math.PI*o.rad*o.rad*(i===r.length-1?v:o.h)/3:o.vol);
   const net=survey?r[idx].net:vol[idx]-vol[0];
   if(survey){
    head=['scan','total_m3','common_fraction','fill_m3','cut_m3','net_m3','selected'];
    r.forEach((o,i)=>body.push([o.t,o.vol,o.common??'',o.fill??'',o.cut??'',o.net??'',+(i===idx)]));
    reason='Scan '+r[idx].t+' vs scan 1. Fill '+fixed(r[idx].fill)+' m³, cut '+fixed(r[idx].cut)+' m³. Net uses the shared area and the export tolerance, so it may differ from the change in total volume.';
    if(r[idx].common<.999999)notes.push('Common coverage is '+fixed(100*r[idx].common,1)+'%. Check missing surfaces before using this number.');
   }else{
    head=cone?['time_s','radius_m','height_m','volume_m3','change_m3']:['time_s','volume_m3','change_m3','selected'];
    r.forEach((o,i)=>body.push(cone?[o.t,o.rad,i===r.length-1?v:o.h,vol[i],vol[i]-vol[0]]:[o.t,vol[i],vol[i]-vol[0],+(i===idx)]));
    reason=cone?'Volume uses a cone with the supplied radius and height. Changing the final height only adjusts the last observation. Use the same base for both scans.':'Totals are compared with the first observation. Verify that the same footprint and base were measured.';
   }
   stats=[['Change',signed(net)+' m³'],['First',fixed(vol[0])+' m³'],['Selected',fixed(vol[idx])+' m³']];
   plot('Volume',r.map((o,i)=>[survey?o.t:o.t-f.t,vol[i]]));plot('Reference',[[survey?f.t:0,vol[0]],[survey?e.t:e.t-f.t,vol[0]]]);axes=[survey?'Scan':'Elapsed time (s)','Volume (m³)'];focus=idx
  }
  else if(k==='lanes'||k==='vehicles'){
   const raw=k==='vehicles';head=['time_s','lane_1','lane_2','total','in_window','reported_kmh'];let a=0,b=0,unspecified=0;const speeds=[];
   const startCount=raw?0:f.a+f.b;
   if(raw&&!r.some(x=>x.track))notes.push('Each row must be a single crossing. An event list cannot identify stopped vehicles.');
   for(const x of r){
    const inside=x.t-f.t<=(v??Infinity)+EPS;
    const prior=a+b;
    if(inside){if(raw){if(x.lane===1)a++;else b++}else{a=x.a-f.a;b=x.b-f.b}}
    if(inside){
     const added=a+b-prior;
     if(added===1&&x.kmh!==undefined)speeds.push(x.kmh);
     else if(added>0)unspecified+=added;
     body.push([x.t,a,b,a+b,1,added===1?(x.kmh??''):'']);
    }
   }
   if(speeds.length)notes.push('Reported speed at '+speeds.length+' of '+(a+b)+' crossings averages '+fmt(speeds.reduce((a,b)=>a+b,0)/speeds.length,1)+' km/h. Repeated display rows are excluded.');
   if(unspecified)notes.push(unspecified+' crossings have no individual speed reading. A counter jump can cover more than one vehicle.');
   if(!raw){
    notes.unshift('First reading '+startCount+' ('+f.a+' + '+f.b+'). Last reading in this window '+(startCount+a+b)+' ('+(f.a+a)+' + '+(f.b+b)+'). New crossings '+(a+b)+'. The first reading is the baseline.');
    if(startCount)notes.push('The counter already had a value when this file began. Earlier crossings are excluded from this window.')
   }
   stats=[[raw?'Crossings':'New crossings',a+b],['Lane 1',a],['Lane 2',b]];
   reason='Only completed crossings within the selected window count. The window begins at '+ss(f.t)+'. A waiting vehicle adds no crossing.';
   plot('Lane 1',body.map(x=>[x[0]-f.t,x[1]]),true);plot('Lane 2',body.map(x=>[x[0]-f.t,x[2]]),true);axes[1]='Crossings';
  }
  else if(k==='hour'){
   head=['start_utc','entries','exits','net','zones'];const groups=new Map();
   for(const x of r){if(!groups.has(x.t))groups.set(x.t,{...x,n:0});let g=groups.get(x.t);assert(g.a===x.a&&g.b===x.b,'Rows for the same period disagree on the door totals. Check filters and gate IDs.');g.n++}
   let a=0,b=0;for(const g of groups.values()){a+=g.a;b+=g.b;body.push([stamp(g.t),g.a,g.b,g.a-g.b,g.n])}
   if(r.some(x=>x.gaps>0))notes.push('This export reports gaps. Check the original observations before interpreting the totals.');
   stats=[['Entries',a],['Exits',b],['Periods',groups.size]];
   reason='The same gate totals are repeated for each zone. Each period counts once. A person who returns can produce another entry.';
   plot('Entries',body.map((x,i)=>[i+1,x[1]]));plot('Exits',body.map((x,i)=>[i+1,x[2]]));axes=['Period','Gate totals'];
  }
  else if(k==='bayevents'){
   head=['utc','area','event','last_known_state','occupied_bays'];let placed=0,removed=0,n=0,flags=0;const state=new Map();
   for(const x of r){
    const a=x.place,ev=x.event.toLowerCase(),old=state.get(a);
    if(ev==='placed'||ev==='removed'){
     const occ=ev==='placed';if(occ)placed++;else removed++;
     assert(old?.t!==x.t,'Conflicting bay changes at the same time. Check row '+x.ln+'.');
     if(old?.occ===occ)flags++;
     n+=Number(occ)-Number(!!old?.occ);state.set(a,{t:x.t,occ});
    }
    body.push([stamp(x.t),a,x.event,state.has(a)?(state.get(a).occ?'occupied':'empty'):'unknown',n]);
   }
   if(flags)notes.push('Repeated bay changes appear in the log. Confirm that no events are missing.');
   stats=[['Last known occupied',state.size?n:'—'],['Placed',placed],['Removed',removed]];
   reason='Only Placed and Removed update occupancy. Aisle warnings do not identify a load. Areas with no occupancy event remain unknown.';
   plot('Last known occupied',body.map((x,i)=>[r[i].t-f.t,x[4]]),true);axes[1]='Bays';
  }
  else if(k==='alerts'){
   head=['sensor_s','event_id','event','person','observed_s'];let people=new Set(),dwell=0;
   for(const x of r){if(x.person)people.add(x.person);if(x.event.toLowerCase()==='dwell')dwell++;body.push([x.t,x.key,x.event,x.person,x.sec??''])}
   stats=[['Events',r.length],['Person IDs',people.size],['Dwell events',dwell]];
   reason='Several alerts can refer to one track. Track IDs do not establish identity or the number of people on site.';
   plot('Recorded events',r.map((x,i)=>[x.t-f.t,i+1]),true);axes[1]='Events';
  }
  assert(stats&&body.length,'No usable observations.');
  if(gaps)notes.unshift(issue(gaps));
  if(d.task==='safety')notes.push('For offline review only. Never use this check to protect people or control equipment.');
  if(changed)notes.unshift('What-if result. The source file stays unchanged.');
  return {stats,head,body,lines,axes,reason,notes,gaps,focus,changed};
 }
 const csv=matrix=>matrix.map(row=>row.map(v=>{let x=typeof v==='number'?fmt(v,9):String(v);if(typeof v!=='number'&&/^[=+@\-\t\r]/.test(x))x="'"+x;return /[",\r\n]/.test(x)?'"'+x.replaceAll('"','""')+'"':x}).join(',')).join('\r\n')+'\r\n';
 return {parse,analyse,csv,known,names,MAX,split,inspect,detect:text=>inspect(text).owner};
})();
if(typeof module!=='undefined')module.exports=Quick;
