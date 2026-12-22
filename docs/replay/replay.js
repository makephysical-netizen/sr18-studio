'use strict';
(()=>{
 const $=id=>document.getElementById(id),studio=location.pathname==='/replay.html',canvas=$('plot'),c=canvas.getContext('2d');
 const labels={people:'People',warehouse:'Warehouse',robotics:'Robotics',measurement:'Measurement',traffic:'Traffic',safety:'Safety'};
 let app=new URLSearchParams(location.search).get('app'),rows=[],fixed=true,idx=0,current,last,report,revision=0,play=false,busy=false,session;
 let zoom=54,yaw=0,pitch=0;
 if(!Object.hasOwn(labels,app))app='people';
 if(studio){document.querySelector('a[href="guide.html"]').href='https://makephysical-netizen.github.io/sr18-studio/replay/guide.html';$('home').href='/';$('local').hidden=false}
 const say=(id,v)=>$(id).textContent=v;
 const fmt=n=>n==null?'Unknown':String(+n.toFixed(3));
 for(const [k,label] of Object.entries(labels)){
  const b=document.createElement('button');b.textContent=label;b.id=k;b.onclick=()=>{app=k;display()};$('apps').append(b);
 }
 function display(){
  for(const k of Object.keys(labels))$(k).setAttribute('aria-pressed',String(k===app));
  const r=report?.[idx]||last;if(!r)return;
  const [v,n]={
   people:[r.gate+' returns','Gate · X 1–2 m, Y ±0.4 m. Check sampling before counting people.'],
   warehouse:[r.zone+' returns','Test bay · Check presence and continuity before assigning stock status.'],
   robotics:[r.cells+' cells','Observed XY grid · 20 cm cells within 10 m. Sensor frame only.'],
   measurement:[fmt(r.span_m)+(r.span_m===null?'':' m'),'Observed X span in the test zone. At least two returns required.'],
   traffic:[r.road+' returns','Lane strip · X ±1 m, Y 2–6 m. Inspect returns before estimating flow.'],
   safety:[fmt(r.nearest_m)+(r.nearest_m===null?'':' m'),'Nearest horizontal return beyond 5 cm. No clearance guarantee.']
  }[app];
  say('value',v);say('why',n+' All checks use Z −1 to 1.5 m.');
  say('detail',(r.gap?'Gap · continuity reset. ':'')+r.points.toLocaleString('en-US')+' points · '+r.frame_id+' · '+(fixed?'Zone '+r.state+' threshold · '+(r.dwell_s===null?(r.state==='above'?'analyze all for dwell':'no dwell'):fmt(r.dwell_s)+' s above threshold'):'Moving or unknown · no entry or dwell.'));
  say('model',r.models?.[app]||'');
 }
 function draw(){
  c.fillStyle='#092333';c.fillRect(0,0,960,660);if(!current)return;
  const a=Math.cos(yaw),b=Math.sin(yaw),u=Math.cos(pitch),v=Math.sin(pitch);
  const xy=(x,y,z)=>[480+zoom*(a*x-b*y),330-zoom*((b*x+a*y)*u+z*v)];
  c.strokeStyle='#193c49';c.lineWidth=1;c.beginPath();
  for(let k=-15;k<=15;k++){c.moveTo(...xy(k,-15,0));c.lineTo(...xy(k,15,0));c.moveTo(...xy(-15,k,0));c.lineTo(...xy(15,k,0))}
  c.stroke();c.strokeStyle='#ffa447';c.beginPath();
  for(const p of [[2,-.4],[3,-.4],[3,.4],[2,.4]])c.lineTo(...xy(...p,0));c.closePath();c.stroke();
  const stride=3*Math.max(1,Math.ceil(current.length/180000));
  for(let i=0;i<current.length;i+=stride){
   const x=current[i],y=current[i+1],z=current[i+2];if(!x&&!y&&!z)continue;
   const [l,h]=xy(x,y,z);if(l<0||l>960||h<0||h>660)continue;
   c.fillStyle=z< -1||z>1.5?'#4d6c7b':x>=2&&x<=3&&Math.abs(y)<=.4?'#ffae4e':'#63dec7';
   c.fillRect(l,h,2.6,2.6)
  }
  c.fillStyle='white';c.font='18px system-ui';c.fillText('1 m grid · display stride '+stride/3+' · statistics use all points',18,30)
 }
 let drag;canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,yaw,pitch];canvas.setPointerCapture(e.pointerId)};
 canvas.onpointermove=e=>{if(drag){yaw=drag[2]+(e.clientX-drag[0])*.01;pitch=Math.max(-1.55,Math.min(1.55,drag[3]+(e.clientY-drag[1])*.01));draw()}};
 canvas.onpointercancel=canvas.onpointerup=()=>drag=null;
 canvas.onwheel=e=>{e.preventDefault();zoom=Math.min(400,Math.max(2,zoom*Math.exp(-e.deltaY*.001)));draw()};
 $('reset').onclick=()=>{yaw=pitch=0;zoom=54;draw()};
 function stop(){play=false;say('play','Play')}
 function reset(){
  revision++;stop();report=last=current=null;$('events').hidden=true;rows=[];busy=false;idx=0;$('seek').disabled=false;draw();
  for(const id of ['source','clock','value','why','detail','model','summary','error'])say(id,'');
  $('error').hidden=true;$('save').disabled=true;$('run').disabled=true;$('seek').max=0
 }
 function fail(e){reset();$('error').hidden=false;say('error',e.message||String(e))}
 async function show(i,token,previous,models=false){
  const r=rows[i],a=r.file?ScanCore.decode(await r.file.arrayBuffer()).points:Sequence.example(i);
  if(token!==revision)return;
  const s=Sequence.step(a,r,previous,fixed);
  if(!previous && i && !report)s.dwell_s=null;
  if(models){
   if(i===0||r.gap)session=crypto.randomUUID();
   const params=new URLSearchParams({id:session,start:+(i===0||r.gap),t:r.t,fixed:+fixed});
   const res=await fetch('/api/sequence?'+params,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:new Float32Array(a)});
   const out=await res.json();if(!res.ok)throw Error(out.error);
   s.models=out;
   const points=[];for(let j=0;j<a.length;j+=3)if(a[j]||a[j+1]||a[j+2])points.push([a[j],a[j+1],a[j+2]]);
   const m=window.sequenceMeasure([points],{x:2,X:3,y:-.4,Y:.4,base:-1,top:1.5,cell:.1,noise:.02}).stats;
   s.models.measurement='Measurement · '+m.points+' zone samples · '+fmt(m.coverage*100)+'% coverage';
  }
  if(token!==revision)return;
  idx=i;last=s;current=a;$('seek').value=i;
  say('source',r.file?r.name:'Synthetic · fixed mount');say('clock',(i+1)+' / '+rows.length+' · '+fmt(r.t)+' s');
  draw();display();return s
 }
 async function init(files){
  reset();const token=revision;
  try{
   if(!files){rows=Array.from({length:40},(_,i)=>({name:'example-'+i,frame:'synthetic',t:i/10,ns:String(i*100000000),dt:i?.1:0,gap:false}));fixed=true}
   else{
    if(!$('confirm').checked)throw Error('Confirm sensor-local meters and axes before opening your files.');
    const map=new Map(files.map(f=>[f.name,f])),csv=map.get('frames.csv');
    if(map.size!==files.length||!csv||csv.size>2000000||files.some(f=>f.size>ScanCore.limit))throw Error('Choose one frames.csv plus PCD files within the size limit.');
    const text=await csv.text();if(token!==revision)return;
    rows=Sequence.parse(text,map);fixed=$('mode').value==='fixed'
   }
   $('seek').max=rows.length-1;await show(0,token);if(token===revision)$('run').disabled=false;
  }catch(e){if(token===revision)fail(e)}
 }
 $('demo').onclick=()=>init();$('open').onclick=()=>$('files').click();
 $('files').onchange=e=>{const a=Array.from(e.target.files);e.target.value='';if(a.length)init(a)};
 $('confirm').onchange=$('mode').onchange=()=>{if(rows[0]?.file)reset()};
 $('engines').onchange=()=>{if(busy)reset();report=null;if(last)delete last.models;$('events').hidden=true;$('save').disabled=true;say('model','');say('summary','')};
 async function jump(i){
  if(!rows.length||busy)return;stop();const token=++revision;
  try{await show(Math.min(rows.length-1,Math.max(0,i)),token)}catch(e){if(token===revision)fail(e)}
 }
 $('seek').oninput=e=>jump(+e.target.value);$('prev').onclick=()=>jump(idx-1);$('next').onclick=()=>jump(idx+1);
 $('play').onclick=async()=>{
  if(!rows.length||busy)return;
  const token=++revision;if(play)return stop();
  play=true;say('play','Pause');
  try{
   if(idx===rows.length-1)await show(0,token);
   let deadline=performance.now();
   while(play&&token===revision){
    const next=(idx+1)%rows.length;if(!next&&!$('loop').checked){stop();break}
    const ms=1000*(next?rows[next].dt:.1)/+$('speed').value;
    if(next&&rows[next].gap)say('detail','Gap of '+fmt(rows[next].dt)+' s · continuity resets. Use +1 to jump.');
    deadline+=ms;
    await new Promise(resolve=>setTimeout(resolve,Math.max(0,deadline-performance.now())));
    if(performance.now()-deadline>500)deadline=performance.now();
    if(token!==revision)return;
    await show(next,token,next?last:null)
   }
  }catch(e){if(token===revision)fail(e)}
 };
 $('run').onclick=async()=>{
  if(!rows.length||busy)return;
  $('events').hidden=true;const token=++revision;stop();busy=true;$('seek').disabled=true;$('run').disabled=$('save').disabled=true;report=null;
  const out=[],models=studio&&$('engines').checked;
  try{
   for(let i=0;i<rows.length;i++){
    say('summary','Checking '+(i+1)+' / '+rows.length);
    out.push(await show(i,token,out[i-1],models));if(token!==revision)return;
    if(i%8===0)await new Promise(r=>setTimeout(r,0));if(token!==revision)return;
   }
   report=out;busy=false;$('seek').disabled=false;
   const menu=$('events');menu.replaceChildren(new Option('Jump to a change…',''));
   out.forEach((r,i)=>{if(r.transition||r.gap)menu.add(new Option(fmt(r.seconds)+' s · '+(r.gap?'Gap':r.transition==='enter'?'Rise':'Fall'),i))});
   menu.hidden=menu.length===1;$('save').disabled=$('run').disabled=false;
   say('summary',out.length+' frames · '+out.filter(v=>v.gap).length+' gaps'+(fixed?' · '+out.filter(v=>v.transition==='enter').length+' rises · '+out.filter(v=>v.transition==='exit').length+' falls':' · sensor-relative only'));
  }catch(e){if(token===revision)fail(e)}
 };
 $('events').onchange=e=>{if(e.target.value!=='')jump(+e.target.value)};
 $('save').onclick=()=>{
  if(!report)return;
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({version:1,fixed,synthetic:!rows[0].file,zone_m:[2,3,-.4,.4,-1,1.5],threshold:10,gap_s:.35,frames:report},null,2)],{type:'application/json'}));a.download='replay.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
 };
 init();
})();
