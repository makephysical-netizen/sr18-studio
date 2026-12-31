'use strict';
const pi=Math.PI, tau=pi*2, teal='#64f5d4',gold='#ffbe58',blue='#67b9ff',fog='#9ebbd1',white='#f2faff',pink='#ff847d',ink='#081828';
let g,cloud,sourceName='KUCL 04',fullCount=0;
function setCloud(data,name){
 const points=ScanCore.decode(data).points, rows=[];
 for(let i=0;i<points.length;i+=3){
   const x=points[i],y=points[i+1],z=points[i+2];
   if([x,y,z].every(Number.isFinite)&&Math.hypot(x,y)>0.0001)rows.push([x,y,z]);
 }
 if(rows.length<3)throw Error('At least three finite, off-axis points required.');
 fullCount=rows.length;
 const stride=Math.ceil(rows.length/23000),shown=rows.filter((_,i)=>i%stride===0);
 const radii=shown.map(a=>Math.hypot(...a)).sort((a,b)=>a-b);
 cloud={rows:shown,r:radii[Math.floor(.89*shown.length)],rms:Math.sqrt(rows.reduce((s,[x,y])=>s+x*x+y*y,0)/rows.length)};
 sourceName=name;
}

let noteAssets=null;
function prepareArt(id,refresh){
 const key=FieldArt.tasks[id]||(id===2?'people':null);
 const ready=art=>{
  noteAssets=art;
  g.canvas.width=1280;g.canvas.height=720;
  g.canvas.dataset.art='ready';refresh();
 };
 if(!key){ready({});return}
 StudioScenes.load(key,ready,()=>{
  g.canvas.dataset.art='failed';refresh();
 },'../apps/art/');
}
function draw(id,t,p){
 if(id===10&&!cloud)setCloud(new TextEncoder().encode(scanSample).buffer,'KUCL 04');
 if(!noteAssets){
  const unavailable=g.canvas.dataset.art==='failed';
  g.fillStyle='#10273b';g.fillRect(0,0,g.canvas.width,g.canvas.height);
  g.fillStyle='#edf6fc';g.font='500 29px Arial';g.fillText(unavailable?'Scene assets unavailable. Please reload.':'Loading scene…',40,306);
  return {label:'Scene',value:unavailable?'Unavailable':'…',color:fog};
 }
 return FieldArt.draw(g,id,t,p,noteAssets,{scenes:StudioScenes,sample,cars},cloud);
}
