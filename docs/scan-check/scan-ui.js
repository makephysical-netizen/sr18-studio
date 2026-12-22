'use strict';
(()=>{
const $=id=>document.getElementById(id),plot=$('plot'),c=plot.getContext('2d'),keys=['xmin','xmax','ymin','ymax'];
const studio=location.pathname==='/scan-check.html';
let dirty=false,current,analysis,box=null,sliced=true,items=[],pending=0,drag=null,cache;
const p=()=>analysis.report,fmt=x=>Number(x.toPrecision(6)).toString();
const names=['report','csv','json'];
const enable=v=>names.forEach(k=>$(k).disabled=!v);
const tell=s=>{$('error').hidden=!s;$('error').textContent=s};
const fail=e=>{tell(e.message);enable(false);analysis=null;c.clearRect(0,0,960,720);
 for(const k of ['count','near','median','far','summary','comparison','advice','guide','caption','rangeNote','strips'])$(k).textContent='—'};
for(let j=0;j<36;j++)$('sector').add(new Option(j*10+'° – '+(j+1)*10+'°',j));
const bounds=()=>[$('low').valueAsNumber,$('high').valueAsNumber];
function fitting(){
 let m=0;if(!current)return;
 const a=current.points,s=ScanCore.scale[$('unit').value];
 for(let i=0;i<a.length;i+=3)if(Number.isFinite(a[i])&&Number.isFinite(a[i+1]))
  m=Math.max(m,Math.abs(a[i]),Math.abs(a[i+1]));
 $('radius').value=fmt(Math.max(.001,m*s*1.04));
}
function rangeNote(r){
 return !r.selected?'No measured points here. Treat this region as unknown.':!r.range_m?'Confirm scale and sensor axes first. Distances are unavailable.':'3D ranges from the sensor origin, in meters. Bounds include their edges.';
}
function advice(r,k){
 const msg=!r.full[k]?'No raw observations. Check the sensor field of view, packet coverage and obstructions. Repeat with a known target.':!r.filtered[k]?'The height band removes every return here. Check mounting height and Z direction before moving the sensor.':'This band contains returns. They may be clutter. Verify with a target of the intended height.';
 return (r.centered&&r.unit!=='unknown'?'':'Unconfirmed frame. Counts describe file coordinates only. ')+msg;
}
function guidance(r){
 const empty=r.full.map(v=>!v),spans=[];
 for(let i=0;i<36;i++){
  if(!empty[i]||empty[(i+35)%36])continue;
  let n=1;while(n<36&&empty[(i+n)%36])n++;
  spans.push([i,n]);
 }
 if(empty.every(v=>v))return 'No azimuth evidence. Check units, range and source format.';
 if(!r.centered||r.unit==='unknown')return 'Confirm sensor-centered coordinates before planning a move.';
 if(!spans.length)return 'Every sector has raw returns. Test a target at the required height before accepting coverage.';
 const [i,n]=spans.sort((a,b)=>b[1]-a[1])[0];
 return 'Largest raw gap: '+i*10+'° to '+((i+n)*10%360)+'° ('+n*10+'°). Compare another scan. If the gap persists, inspect the mount or try a second viewpoint.';
}
function redraw(){
 if(!analysis)return;
 const r=p(),k=+$('sector').value;
 $('full').setAttribute('aria-pressed',String(!sliced));$('slice').setAttribute('aria-pressed',String(sliced));
 $('comparison').textContent=r.full[k]+' → '+r.filtered[k]+' returns';
 $('summary').textContent=r.full.filter(v=>!v).length+' empty sectors at all heights · '+r.filtered.filter(v=>!v).length+' in band (36 total).';
 $('advice').textContent=advice(r,k);$('guide').textContent=guidance(r);
 $('strips').replaceChildren();
 r.full.forEach((n,i)=>{const span=document.createElement('span');span.className=(n?r.filtered[i]?'ok':'lost':'none')+(i===k?' pick':'');span.title=i*10+'° · '+n+' → '+r.filtered[i];span.onclick=()=>{$('sector').value=i;redraw()};$('strips').append(span)});
 const radius=$('radius').valueAsNumber;
 if(!Number.isFinite(radius)||radius<.001){fail(Error('Choose a view radius of at least 0.001.'));return}
 const s=330/radius,scale=ScanCore.scale[r.unit],a=current.points;
 c.fillStyle='#0e2336';c.fillRect(0,0,960,720);c.save();c.translate(480,360);
 for(let j=0;j<36;j++){
  c.beginPath();c.moveTo(0,0);c.arc(0,0,330,-(j+1)*Math.PI/18,-j*Math.PI/18);c.closePath();
  c.fillStyle=j===k?'#80612f':!r.full[j]?'#583355':!r.filtered[j]?'#674527':'#102b40';c.fill();c.strokeStyle=j===k?'#ffd37f':'#27455a';c.stroke();
 }
 for(let j=1;j<=4;j++){c.beginPath();c.arc(0,0,330*j/4,0,Math.PI*2);c.strokeStyle='#365268';c.stroke()}
 let visible=0;
 for(let i=0;i<analysis.mask.length;i++){
  const mask=analysis.mask[i];if(!mask||sliced&&mask===1)continue;
  const x=a[3*i]*scale*s,y=-a[3*i+1]*scale*s;
  if(Math.hypot(x,y)>330)continue;visible++;
  c.fillStyle=analysis.bins[i]===k?'#ffdc79':mask===3?'#60ead2':mask===1?'#a4bace':'#6293b3';c.fillRect(x-1.1,y-1.1,2.2,2.2)
 }
 if(box){c.strokeStyle='#ebfff8';c.lineWidth=2;c.strokeRect(box[0]*s,-box[3]*s,(box[1]-box[0])*s,(box[3]-box[2])*s)}
 c.restore();c.font='bold 21px system-ui';c.fillStyle='#fff';c.fillText('+X',830,366);c.fillText('+Y',465,24);
 c.fillText(fmt(radius)+(r.unit==='unknown'?' units':' m'),20,35);c.fillText(k*10+'°–'+(k+1)*10+'°',20,693);
 c.fillStyle='#86eeda';c.fillText(sliced?'Height band':'All heights',785,693);
 $('caption').textContent=visible.toLocaleString('en-US')+' plotted · '+r.rejected+' invalid/origin points skipped · '+r.axis_excluded+' excluded from sectors near the vertical axis.';
 cache=c.getImageData(0,0,960,720);
}
function update(){
 if(!current)return;
 try{
  const unit=$('unit').value,band=bounds();
  if(box)box=[...box.slice(0,4),...band];
  analysis=ScanCore.analyze(current,{unit,band,box,centered:$('centered').checked});
  const r=p();r.sha256=current.sha;r.source=current.name;if(current.demo)r.credit='KUCL v1.0 / Kang and Doh / https://doi.org/10.5281/zenodo.2640062 / CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ / Converted and summarized';
  $('units').textContent=unit==='unknown'?'file units':'m';
  $('count').textContent=r.selected.toLocaleString('en-US')+' points in region';
  for(const [id,key] of [['near','nearest'],['median','median'],['far','farthest']])$(id).textContent=r.range_m?fmt(r.range_m[key])+' m':'—';
  $('rangeNote').textContent=rangeNote(r);tell('');enable(!dirty);redraw();if(dirty)tell("Apply the new bounds before export.");
  if(!r.sha256&&analysis)tell('No secure browser digest available. Use localhost or HTTPS for verified JSON replay.');
 }catch(e){fail(e)}
}
function clear(){dirty=false;box=null;keys.forEach(k=>$(k).value='')}
function defaults(demo=false){
 clear();sliced=true;
 const unknown=$('unit').value==='unknown';fitting();
 let half=unknown?$('radius').valueAsNumber:.5;
 if(unknown)for(let i=2;i<current.points.length;i+=3)if(Number.isFinite(current.points[i]))half=Math.max(half,Math.abs(current.points[i]));
 $('low').value=-half;$('high').value=half;
 if(demo)$('radius').value=6;
 update();
}
async function load(name,get,known=false,demo=false){
 const id=++pending;drag=null;current=null;fail(Error('Reading…'));clear();
 $('source').textContent=name;$('meta').textContent='';
 try{
  const data=await get();if(id!==pending)return;
  const parsed=ScanCore.decode(data,/\.csv$/i.test(name));
  let sha=null;
  if(globalThis.crypto?.subtle)sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
  if(id!==pending)return;
  current={...parsed,name,sha,demo};
  const m=current.meta;
  $('meta').textContent=m.points.toLocaleString('en-US')+' points · '+m.encoding+' · '+m.fields.join(', ')+' · XYZ analysis only';
  $('unit').value=known?'m':'unknown';$('centered').checked=known;$('sector').value=demo?22:0;
  defaults(demo);
 }catch(e){if(id===pending)fail(e)}
}
function sample(){
 $('choose').hidden=true;
 return load('KUCL 04 · VLP-16 sample',()=>new TextEncoder().encode(scanSample).buffer,true,true)
}
function pick(){
 const file=items[+$('choose').value];if(!file)return;
 load(file.name,()=>{if(!/\.(csv|pcd)$/i.test(file.name)||file.size>ScanCore.limit)throw Error('Choose a PCD or numeric XYZ CSV up to 64 MiB.');return file.arrayBuffer()})
}
function files(list){
 if(!list.length)return;items=Array.from(list);$('choose').replaceChildren();
 items.forEach((f,i)=>$('choose').add(new Option(f.name,i)));$('choose').hidden=items.length===1;pick();
}
$('choose').onchange=pick;$('sample').onclick=sample;$('open').onclick=()=>$('files').click();
$('files').onchange=e=>{files(e.target.files);e.target.value=''};
document.ondragover=e=>{e.preventDefault();document.body.classList.add('over')};
document.ondragleave=()=>document.body.classList.remove('over');
document.ondrop=e=>{e.preventDefault();document.body.classList.remove('over');files(e.dataTransfer.files)};
$('sector').onchange=redraw;
$('full').onclick=()=>{sliced=false;redraw()};$('slice').onclick=()=>{sliced=true;redraw()};
$('unit').onchange=()=>defaults();$('centered').onchange=update;
for(const id of ['low','high','radius'])$(id).onchange=update;
$('fit').onclick=()=>{fitting();update()};
$('apply').onclick=()=>{dirty=false;box=keys.map(k=>$(k).valueAsNumber);update()};
$('clear').onclick=()=>{clear();update()};
keys.forEach(k=>$(k).oninput=()=>{dirty=true;enable(false);tell('Apply the new bounds before export.')});
function pointer(e){const b=plot.getBoundingClientRect();return [(e.clientX-b.left)*960/b.width,(e.clientY-b.top)*720/b.height]}
plot.onpointerdown=e=>{if(!analysis)return;drag=pointer(e);plot.setPointerCapture(e.pointerId)};
plot.onpointermove=e=>{if(!drag)return;const [x,y]=pointer(e);c.putImageData(cache,0,0);c.strokeStyle='white';c.lineWidth=2;c.strokeRect(...drag,x-drag[0],y-drag[1])};
plot.onpointercancel=()=>{drag=null;redraw()};
plot.onpointerup=e=>{
 if(!drag)return;
 const [u,v]=drag,[x,y]=pointer(e),s=$('radius').valueAsNumber/330;drag=null;
 if(Math.abs(x-u)<4||Math.abs(y-v)<4){
  $('sector').value=Math.floor((Math.atan2(360-y,x-480)*180/Math.PI+360)%360/10);redraw();return
 }
 dirty=false;box=[(Math.min(x,u)-480)*s,(Math.max(x,u)-480)*s,(360-Math.max(y,v))*s,(360-Math.min(y,v))*s];
 keys.forEach((k,i)=>$(k).value=String(box[i]));update();
};
plot.onwheel=e=>{if(!analysis)return;e.preventDefault();$('radius').value=fmt(Math.max(.001,$('radius').valueAsNumber*(e.deltaY>0?1.25:.8)));redraw()};
function save(file,mime,body){
 const a=document.createElement('a');a.download=file;a.href=URL.createObjectURL(new Blob([body],{type:mime}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function sectors(){return p().full.map((a,i)=>[10*i,10*i+10,a,p().filtered[i],!a?'unknown':p().filtered[i]?'observed':'filtered'])}
$('json').onclick=()=>save('scan-check.json','application/json',JSON.stringify(p(),null,2));
$('csv').onclick=()=>save('scan-sectors.csv','text/csv','start_deg,end_deg,full,filtered,status\r\n'+sectors().map(r=>r.join(',')).join('\r\n')+'\r\n');
const safe=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
$('report').onclick=()=>{
 const r=p(),k=+$('sector').value;
 const lines=['<h1>LiDAR coverage and range</h1><p>'+safe(current.name)+' · '+new Date().toISOString()+'</p>',
 '<h2>Region</h2><p>'+safe($('count').textContent)+' · '+rangeNote(r)+'</p>',
 '<p>Nearest / median / farthest: '+['near','median','far'].map(k=>$(k).textContent).join(' / ')+'</p>',
 '<p>Source unit: '+r.unit+' · Sensor-centered Z up: '+r.centered+' · Z band: '+r.band.join(' to ')+' · XY bounds: '+(r.box?r.box.slice(0,4).join(', '):'unbounded')+' ('+$('units').textContent+')</p>',
 '<h2>Coverage</h2><p>'+$('sector').selectedOptions[0].text+' · '+$('comparison').textContent+' · '+advice(r,k)+'</p><p>'+$('summary').textContent+' '+$('caption').textContent+'</p>',
 '<p>'+guidance(r)+'</p>',
 '<img alt="Top view" src="'+plot.toDataURL()+'"><p>Plot cropped to the displayed radius. Counts use the entire scan. Gold marks the selected sector. An empty sector does not establish clearance. No hardware or safety certification.</p>',
 '<table><tr><th>From °</th><th>To °</th><th>Raw</th><th>Band</th><th>State</th></tr>'+sectors().map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table>',
 '<h2>Reproduction</h2><p>Scan Check 1 · 10° sectors from +X to +Y, lower edge included. Exclude near-axis returns below 0.05 m when units are known. Region limits include both edges. The report summarizes XYZ only. Keep the source for all original attributes.</p><pre>'+safe(JSON.stringify({sha256:r.sha256,input:r.input},null,2))+'</pre>'];
 if(current.demo)lines.push('<p>KUCL v1.0 · Kang and Doh · https://doi.org/10.5281/zenodo.2640062 · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · Converted, plotted and summarized.</p>');
 save('scan-report.html','text/html','<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Scan Check report</title><style>body{font:16px/1.55 system-ui;margin:3vw auto;width:min(94%,820px);color:#103340;overflow-wrap:anywhere}table,img{width:100%}td,th{text-align:left;border-bottom:1px solid #bbb}pre{white-space:pre-wrap;word-break:break-all}</style>'+lines.join('')+'</html>')
};
if(studio){
 $('home').href='/';$('home').textContent='Studio';$('snap').hidden=false;
 $('movie').href='https://makephysical-netizen.github.io/sr18-studio/scan-check/scan.mp4';
 $('snap').onclick=()=>{$('choose').hidden=true;load('Studio snapshot',async()=>{const r=await fetch('/api/frame.pcd',{cache:'no-store'});if(r.status!==200)throw Error('No Studio frame available.');return r.arrayBuffer()},true)};
}
if(studio&&new URLSearchParams(location.search).has("frame")) $("snap").click();else sample();
})();
