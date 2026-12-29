// Numeric SVG only. No filenames, track labels or free-text cells enter SVG.
'use strict';
function chart(result,thumb=false,narrow=false) {
 const W=thumb?400:narrow?430:680,H=thumb?158:narrow?270:286;
 const pad=thumb?[17,20,15,20]:narrow?[31,19,51,72]:[32,24,51,83];
 const [top,right,bottom,left]=pad,ww=W-left-right,hh=H-top-bottom;
 const lines=result.lines,plan=result.axes[0]==='X (m)';
 let lx=Infinity,rx=-Infinity,ly=Infinity,ry=-Infinity,total=0;
 for(const line of lines)for(const pos of line.xy)if(pos){
  let [x,y]=pos;
  if(!Number.isFinite(x)||!Number.isFinite(y))throw Error('Unable to plot a non-finite value.');
  lx=Math.min(lx,x);rx=Math.max(rx,x);ly=Math.min(ly,y);ry=Math.max(ry,y);total++
 }
 if(!total)return '';
 if(!plan&&!result.axes[1].includes('Position'))ly=Math.min(0,ly);
 if(rx-lx<1e-9){rx+=.5;lx-=.5}
 if(ry-ly<1e-9){ry+=.5;ly-=.5}
 if(plan){
  const scale=Math.max((rx-lx)/ww,(ry-ly)/hh)*1.13;
  let x0=(lx+rx)/2,y0=(ly+ry)/2;
  lx=x0-scale*ww/2;rx=x0+scale*ww/2;ly=y0-scale*hh/2;ry=y0+scale*hh/2;
 }else{const m=(ry-ly)*.075;ry+=m;if(ly<0)ly-=m}
 const round=x=>Number(x.toFixed(2)),X=x=>round(left+(x-lx)/(rx-lx)*ww),Y=y=>round(H-bottom-(y-ly)/(ry-ly)*hh);
 const tick=v=>Math.abs(v)>=9999||(v!==0&&Math.abs(v)<.001)?v.toExponential(1):String(Number(v.toPrecision(3)));
 let s='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '+W+' '+H+'" aria-hidden="true" focusable="false"><rect width="'+W+'" height="'+H+'" fill="#102c36"/>';
 const label=(x,y,t,anchor='middle',color='#c5dcde',size=narrow?14:15)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" font-size="'+size+'" fill="'+color+'" font-family="system-ui,sans-serif">'+t+'</text>';
 const grid=(a,b,c,d)=>'<path d="M'+a+' '+b+' L'+c+' '+d+'" stroke="#31505c" stroke-width="1"/>';
 const steps=narrow?3:4;
 for(let i=0;i<=steps;i++){
  const x=lx+(rx-lx)*i/steps,y=ly+(ry-ly)*i/steps;
  s+=grid(X(x),top,X(x),H-bottom)+grid(left,Y(y),W-right,Y(y));
  if(!thumb)s+=label(left-10,Y(y)+5,tick(y),'end')+label(X(x),H-bottom+21,tick(x),i===steps?'end':i===0?'start':'middle');
 }
 if(!thumb)s+=label(left,top-13,result.axes[1],'start')+label(left+ww/2,H-4,result.axes[0]);
 for(const [i,data]of lines.entries()){
  const color=['#74f3c7','#ffce79'][i%2],width=thumb?3.1:narrow?2.9:3.3;
  let path='',prev=null,dots=[],prevOnly=false;let lastPoint=null;
  for(const point of data.xy){
   if(!point){if(prevOnly)dots.push(prev);prev=null;prevOnly=false;continue}
   const [a,b]=point,x=X(a),y=Y(b);
   if(prev&&prev[0]===x&&prev[1]===y)continue;
   if(!prev)path+='M'+x+' '+y;
   else if(data.step)path+='H'+x+'V'+y;
   else path+='L'+x+' '+y;
   prevOnly=!prev;prev=[x,y];lastPoint=prev;
  }
  if(lastPoint)dots.push(lastPoint);
  if(result.focus!==''&&Number.isInteger(result.focus)&&i===0&&data.xy[result.focus]){let [x,y]=data.xy[result.focus];dots.push([X(x),Y(y)])}
  s+='<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" stroke-linejoin="round"'+(i?' stroke-dasharray="8 7"':'')+'/>';
  for(const [x,y]of dots)s+='<circle cx="'+x+'" cy="'+y+'" r="'+(i?3.3:4.6)+'" fill="'+color+'" stroke="#102c36" stroke-width="1.4"/>';
 }
 return s+'</svg>';
}
if(typeof module!=='undefined')module.exports=chart;
