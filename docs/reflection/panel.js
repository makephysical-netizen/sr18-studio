(function(){
"use strict";
const start=()=>{
 const cfg=window.studioReflectionPlane, standalone=!!document.querySelector('#reflection-demo');
 if(!cfg||document.querySelector('#reflectPanel'))return;
 const $=id=>document.getElementById(id);
 const box=document.createElement(standalone?'section':'dialog');
 box.id='reflectPanel';
 box.innerHTML='<div class="rfHead"><strong>Reflection filter</strong><span id="rfClock">Waiting</span><button id="rfClose">Close</button></div>'+
 '<div class="rfHead"><button data-rf="raw">Raw</button><button data-rf="indoor">Indoor</button><button data-rf="smart">Smart</button><button id="rfPause">Pause</button><button id="rfFile">Save PCD</button></div>'+
 '<div id="rfNote"></div><div id="rfPair"><canvas width="800" height="854"></canvas><canvas width="800" height="854"></canvas></div>'+
 '<div id="rfFoot"></div><small id="rfHelp"></small>';
 (standalone?$('reflection-demo'):document.body).append(box);
 const buttons=[...box.querySelectorAll('[data-rf]')],panes=[...box.querySelectorAll('canvas')];
 const labels={raw:'Raw',indoor:'Indoor',smart:'Smart'};
 let mode='indoor',paused=false,result=null,last=0,src='',stamp=0,engine,fail=false;
 function reset(){engine=ReflectionFilter.create(cfg.normal,cfg.offset,!standalone,cfg.tilt||0);result=null;stamp=0}
 reset();
 function select(name){
  mode=name;buttons.forEach(b=>b.setAttribute('aria-pressed',b.dataset.rf===name));
  document.querySelectorAll('.rfOpen').forEach(b=>b.textContent='Filter · '+labels[name]);
  $('rfNote').textContent={raw:'Original returns. No filtering.',indoor:'Keep the sensor side. All heights. Real objects beyond the boundary are also clipped.',smart:'Suppress repeated 3D mirror matches at all heights. Symmetric objects may be hidden. Unmatched returns remain.'}[name];
  render();
 }
 function draw(canvas,pts,name){
  const c=canvas.getContext('2d');c.fillStyle='#102633';c.fillRect(0,0,800,854);
  const pos=(x,y)=>[400-y*42,462-x*42];let n=0;
  c.lineWidth=1;c.strokeStyle='#213b49';
  for(let k=-9;k<=9;k++){c.beginPath();c.moveTo(...pos(k,-9));c.lineTo(...pos(k,9));c.moveTo(...pos(9,k));c.lineTo(...pos(-9,k));c.stroke()}
  c.fillStyle='#83e2cf';
  for(let i=0;i<pts.length;i+=4){
   if(pts[i]**2+pts[i+1]**2>=81)continue;
   const [x,y]=pos(pts[i],pts[i+1]);c.fillRect(x-1.6,y-1.6,3.2,3.2);n++;
  }
  if(result.valid){
   const [a,b]=cfg.normal,d=cfg.offset/(a*a+b*b);
   c.save();c.beginPath();c.rect(0,84,800,770);c.clip();c.beginPath();c.setLineDash([10,7]);c.strokeStyle='#ffb66e';c.lineWidth=2;
   for(let k of [-17,17])c.lineTo(...pos(a*d+b*k,b*d-a*k));c.stroke();c.restore()
  }
  c.fillStyle='white';c.beginPath();c.arc(...pos(0,0),7,0,Math.PI*2);c.fill();
  c.font='bold 34px system-ui';c.fillText(name,25,42);
  c.fillStyle='#9bdacb';c.font='24px system-ui';c.fillText(n.toLocaleString('en-US')+' points within 9 m',25,77);
  canvas.dataset.points=n;
 }
 function render(){
  if(!result){$('rfFile').disabled=true;return}
  if(!standalone&&!box.open)return;
  const active=result.valid&&(mode!=='smart'||result.ready);
  draw(panes[0],result.input,'Raw');
  draw(panes[1],result.output(mode),active?labels[mode]:'Raw · filter inactive');
  $('rfClock').textContent=(paused?'PAUSED':src)+'  /  '+new Date(stamp*1000).toLocaleTimeString();
  $('rfFoot').textContent=!result.valid?'Plane not verified · showing raw points':!active?'Checking consecutive frames…':
   (mode==='smart'?result.removed+' removed · '+result.upper+' high returns included':(mode==='indoor'?result.crop:0)+' removed')+' · full frame '+result.input.length/4+' points';
  $('rfFile').disabled=!active||fail;
 }
 $('rfHelp').textContent=standalone?'Synthetic scene · metres · sensor at white dot. Preview only.':'Live sensor comparison only. Main 3D view follows the selection. Recordings, examples, measurements, maps, counts and alerts retain their own inputs.';
 function accept(p,t,source){
  if(t===stamp&&result&&src===source)return result;
  if(src!==source||t<=stamp||t-stamp>.55)reset();
  src=source;stamp=t;last=Date.now();fail=false;
  result=engine.run(p,t);if(!paused)render();document.querySelectorAll('.rfOpen').forEach(b=>b.textContent='Filter · '+(result.valid?labels[mode]:'Raw (check plane)'));return result;
 }
 let snapshot=null;
 $('rfPause').onclick=()=>{
  paused=!paused;$('rfPause').textContent=paused?'Resume':'Pause';
  snapshot=paused?{result,stamp,src}:null;
  if(!paused&&Date.now()-last>1400)clear();
  render()
 };
 function frozen(fn){
  if(!paused||!snapshot)return fn();
  const saved={result,stamp,src};
  ({result,stamp,src}=snapshot);try{return fn()}finally{({result,stamp,src}=saved)}
 }
 buttons.forEach(b=>b.onclick=()=>frozen(()=>select(b.dataset.rf)));
 $('rfFile').onclick=()=>frozen(()=>{
   if(!result||fail)return;
   const p=result.output(mode),n=p.length/4;
   const h=['# .PCD v0.7','VERSION 0.7','FIELDS x y z intensity','SIZE 4 4 4 4','TYPE F F F F','COUNT 1 1 1 1','WIDTH '+n,'HEIGHT 1','VIEWPOINT 0 0 0 1 0 0 0','POINTS '+n,'DATA binary',''].join('\n');
   const a=document.createElement('a');a.download='reflection-'+mode+'-'+Math.floor(stamp*1000)+'.pcd';a.href=URL.createObjectURL(new Blob([h,p]));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
 });
 function clear(){
  reset();fail=true;$('rfClock').textContent='No fresh frame';$('rfFoot').textContent='Waiting for a verified live source';$('rfFile').disabled=true;
  panes.forEach(c=>c.getContext('2d').clearRect(0,0,800,854))
 }
 if(standalone){$('rfClose').hidden=true;window.reflectionDemo=accept;select(mode);return}
 $('rfClose').onclick=()=>box.close();
 box.onclose=()=>{paused=false;snapshot=null;$('rfPause').textContent='Pause'};
 function open(){if(!box.open)box.showModal();if(Date.now()-last>1400)clear();render()}
 const hosts=['header.top .tools','#pa .tools','#wh .tools','#rb .tools','#ms .tools','#ta .tools','#sf .tools','#perception .tools','#mapstudio .mapstudio-flex','#sitecheck .sc-row','#fp-dialog .tools','#pl-dialog h2','#start-dialog h2'];
 if(!$('cloud'))hosts.push('header');
 for(const sel of hosts){
  const host=document.querySelector(sel);if(!host)continue;
  const b=document.createElement('button');b.className='rfOpen';b.type='button';b.onclick=open;b.title='Live reflection filter';host.append(b)
 }
 select(mode);
 window.reflectionDisplay=(frame,meta,state)=>{
   if(!meta||!state||state.source!=='device'||state.playback?.state!=='live'||state.live?.sample||meta.time_source!=='host_synced'||Math.abs(Date.now()/1000-Number(meta.stamp))>1.35)return frame;
   const r=accept(new Float32Array(frame),Number(meta.stamp),'LIVE');
   return r.valid?r.output(mode).buffer:frame
 };
 if(location.hash==='#reflection')open();
 async function poll(){
   try{
    if(box.open&&!paused&&Date.now()-last>250){
      const s=await (await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(1100)})).json();
      const r=await fetch('/api/frame.bin',{cache:'no-store',signal:AbortSignal.timeout(1100)});
      if(r.status===200){const meta=JSON.parse(r.headers.get('X-SR18-Frame'));if(+meta.stamp>stamp)window.reflectionDisplay(await r.arrayBuffer(),meta,s)}
    }
   }catch(e){}finally{if(box.open&&!paused&&Date.now()-last>1400)clear();setTimeout(poll,135)}
 }
 poll();
};
if(document.readyState!=='complete')document.addEventListener('DOMContentLoaded',start);else start();
})();
