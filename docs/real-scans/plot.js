"use strict";
const $=id=>document.getElementById(id), ctx=$('plot').getContext('2d');
const tau=2*Math.PI, angle=(x,y)=>Math.floor(((Math.atan2(y,x)*180/Math.PI+360)%360)/10)%36;
let filtered=false;
for(let i=0;i<5;i++) $('scan').add(new Option('Scan 0'+(i+1),i));
for(let i=0;i<36;i++) $('sector').add(new Option(i*10+'°–'+(i+1)*10+'°',i));
const data=scans.map(points=>{
 const counts=[Array(36).fill(0),Array(36).fill(0)],rows=[];
 for(const [x,y,z] of points){
  const r=Math.hypot(x,y);
  if(r<.05)continue;
  const k=angle(x,y),inBand=Math.abs(z)<=.5;
  counts[0][k]++;if(inBand)counts[1][k]++;
  if(r<=6)rows.push([544+x*56,400-y*56,k,inBand]);
 }
 return {counts,rows};
});
function draw(){
 const i=+$('scan').value,k=+$('sector').value,f=+filtered;
 const {counts,rows}=data[i], n=counts[f][k], missing=counts.map(a=>a.filter(v=>!v).length);
 $('number').textContent=n+' returns';
 $('delta').textContent=counts[0][k]+' at all heights · '+counts[1][k]+' in band';
 $('summary').textContent='Empty sectors out of 36: '+missing[0]+' at all heights, '+missing[1]+' in band.';
 $('why').textContent=!counts[0][k]?'No returns at any height. Check the scene and capture settings.':!counts[1][k]?'All returns here fall outside the selected height band.':'This direction has returns within the band.';
 $('pcd').href='scan000'+(i+1)+'.pcd';
 $('all').setAttribute('aria-pressed',String(!filtered));$('band').setAttribute('aria-pressed',String(filtered));
 const c=ctx;c.fillStyle='#0c2033';c.fillRect(0,0,1088,800);
 c.save();c.translate(544,400);
 for(let j=0;j<36;j++){
  c.beginPath();c.moveTo(0,0);c.arc(0,0,336,-(j+1)*tau/36,-j*tau/36);c.closePath();
  c.fillStyle=j===k?'#72512c':counts[f][j]?'#102d43':'#352d43';c.fill();c.strokeStyle='#224459';c.stroke();
 }
 for(let j=1;j<=6;j++){c.beginPath();c.arc(0,0,56*j,0,tau);c.strokeStyle='#345165';c.stroke()}
 c.restore();
 for(const [x,y,j,b] of rows)if(!filtered||b){c.fillStyle=j===k?'#ffda72':'#6ae4d8';c.fillRect(x-1.5,y-1.5,3,3)}
 c.font='bold 25px system-ui';c.fillStyle='#dfeff4';c.fillText('90°',520,43);c.fillText('0°',900,409);c.fillText('180°',124,409);c.fillText('270°',512,777);
 c.fillStyle='#ffda72';c.fillText(k*10+'°–'+(k+1)*10+'°',24,45);
 c.fillText(n+' returns',24,81);c.fillStyle='#7ee1d7';c.fillText(filtered?'|z| ≤ 0.5':'All heights',888,47);
}
$('plot').onclick=e=>{const r=e.target.getBoundingClientRect();$('sector').value=angle((e.clientX-r.left)/r.width*1088-544,400-(e.clientY-r.top)/r.height*800);draw()};
$('all').onclick=()=>{filtered=false;draw()};$('band').onclick=()=>{filtered=true;draw()};
$('sector').onchange=$('scan').onchange=draw;
function reset(){$('scan').value=3;$('sector').value=22;filtered=false;draw()}
$('reset').onclick=reset;reset();
