// Fixed views for the numerical experiments in Field Notes.
// The KUCL comparison uses the input scan and a rotated copy of the same scan.
'use strict';
const FieldArt = (()=>{
 const {PI,abs,cos,sin,floor,max,min,sqrt,hypot}=Math;
 const tasks={5:'people',6:'measurement',7:'warehouse',8:'traffic'};
 const white='#f4f8fe',blue='#80c2ff',mint='#75f0d6',amber='#ffbf65',sub='#acbfce',ink='#0c1b2a';
 const result=(label,value,color=mint)=>({label,value,color});
 function draw(g,id,t,p,art,models,cloud=null){
   const {scenes,sample,cars}=models;
   if(tasks[id]){
     const r=sample(tasks[id],t,p);
     scenes.frame(g,tasks[id],t,p,sample,cars,art,'live');
     if(id===5)return result('Directional crossings',r[3]+' in  /  '+r[4]+' out');
     if(id===6)return result('Change from baseline',(r[4]>0?'+':'')+r[4].toFixed(2)+' m³');
     if(id===7)return result('Occupied bays',(r[4]+r[5])+' / 2');
     return result('Crossings by lane',r[2]+'  /  '+r[3]);
   }
   function rect(x,y,w,h,c){g.fillStyle=c;g.fillRect(x,y,w,h)}
   function line(points,c,w=2,dash=[],fill=null){
     g.beginPath();
     points.forEach(([a,b],i)=>i?g.lineTo(a,b):g.moveTo(a,b));
     if(fill){g.fillStyle=fill;g.fill()}
     if(c){g.setLineDash(dash);g.lineWidth=w;g.strokeStyle=c;g.stroke();g.setLineDash([])}
   }
   function dot(x,y,r,col,edge,w=2){
     g.beginPath();g.arc(x,y,r,0,2*PI);
     if(col){g.fillStyle=col;g.fill()}
     if(edge){g.strokeStyle=edge;g.lineWidth=w;g.stroke()}
   }
   function label(s,x,y,z=30,c=white,align='left',weight=500,limit=600){
     g.fillStyle=c;g.font=weight+' '+z+'px "Helvetica Neue",Arial,sans-serif';g.textAlign=align;g.textBaseline='alphabetic';g.fillText(s,x,y,limit);
   }
   function axis(a,b,c,d){line([[a,b],[c,d]],'#20384c',1.4)}
   function wash(x,y,w,h){
     const gr=g.createLinearGradient(x,y,x+w,y+h);
     gr.addColorStop(0,'#162c40');gr.addColorStop(1,'#061420');rect(x,y,w,h,gr)
   }
   wash(0,0,1280,720);
   if(id===2){
     const x=244+56*sin(.64*t),y=175+t*26,mirror=906-x;
     const matches=abs(900-mirror-x)/2<=p+1e-9;
     const P=(u,v)=>[640+(u-450)*1.16+(v-300)*.293,410+(v-300)*.642];
     for(let j=-1;j<11;j++)line([P(100*j,0),P(100*j,630)],'#2c415580',1.34);
     for(let j=0;j<10;j++)line([P(-80,80*j),P(980,80*j)],'#2c415580',1.34);
     const floorA=P(450,4),floorB=P(450,592);
     const pts=[floorA,[floorA[0],floorA[1]-125],[floorB[0],floorB[1]-125],floorB,floorA];
     line(pts,blue,2,[],'rgba(109,195,251,.18)');
     for(let j=0;j<4;j++){
       let q=P(450,4+196*j);
       line([q,[q[0],q[1]-125]],'#90cdf17a',2);
     }
     label('Glass',floorA[0]+24,163,27,blue);
     const A=P(x,y),B=P(mirror,y),C=P(745,505);
     const way=Array.from({length:52},(_,k)=>P(244+56*sin(.64*t*k/51),175+t*26*k/51));
     line(way,mint,4);line([A,B],blue,2.3,[10,8]);
     for(let j=0;j<2;j++){
       const u=j?B:A,col=j?amber:mint;
       g.save();g.translate(...u);if(j)g.scale(-1,1);
       g.fillStyle='#06121d91';g.beginPath();g.ellipse(0,0,60,17,-.24,0,2*PI);g.fill();
       if(j)g.globalAlpha=matches?.36:.67;
       const img=art.pedestrian,n=floor(6*t)%8,s=img.width/4;
       g.drawImage(img,s*(n%4),s*floor(n/4),s,s,-144,-224,288,288);
       g.restore();
       dot(...u,7,col,ink,2);
       if(j&&matches)line([[u[0]-58,u[1]-36],[u[0]+55,u[1]-163]],mint,5);
       label(j?(matches?'Mirror match':'Candidate'):'Track',u[0],u[1]+50,30,col,'center',600);
     }
     // This separate, explicitly supplied target is never hidden by the mirror test.
     for(let j=0;j<80;j++){
       const a=j*.643,r=27*sqrt(j/80);
       dot(C[0]+r*cos(a),C[1]+r*sin(a)*.68,2.4,blue);
     }
     label('Separate target',C[0]+15,C[1]+60,27,blue,'center');
     return result('Mirror test · 3 cm offset',matches?'1 match':'No match',matches?mint:amber);
   }
   if(id===3){
     const box=(x,y,w,h)=>[[x,y,x+w,y],[x+w,y,x+w,y+h],[x+w,y+h,x,y+h],[x,y+h,x,y]];
     const walls=[...box(68,65,764,482),[446,65,446,224],[446,371,446,547],...box(131,117,118,86),...box(607,392,148,68)];
     const P=(x,y)=>[214+x*.947,76+y*.947];
     const at=t=>[152+58*t,302+60*sin(.64*t)];
     const poses=Array.from({length:floor(t*3)+1},(_,i)=>at(i/3));
     for(let i=0;i<10;i++)line([P(68+i*80,65),P(68+i*80,547)],'#31455791',1);
     for(let i=0;i<7;i++)line([P(68,65+i*80),P(832,65+i*80)],'#31455791',1);
     for(const [a,b,c,d]of walls)line([P(a,b),P(c,d)],'#667a8a',10);
     let error=0;
     for(const [k,[x,y]] of poses.entries()){
       const now=k===poses.length-1;
       for(let j=0;j<180;j++){
          const a=j*PI/90,dx=cos(a),dy=sin(a);let dist=1e5;
          for(const [x0,y0,x1,y1] of walls){
            const u=x1-x0,v=y1-y0,h=dx*v-dy*u;
            if(abs(h)<1e-7)continue;
            const d=((x0-x)*v-(y0-y)*u)/h,s=((x0-x)*dy-(y0-y)*dx)/h;
            if(d>=0&&s>=0&&s<=1)dist=min(dist,d);
          }
          const b=a+p*PI/180,u=x+dist*cos(b),v=y+dist*sin(b);
          const q=P(u,v);error=max(error,hypot(u-x-dist*dx,v-y-dist*dy));
          if(now&&j%5===0)line([P(x,y),q],'#a8dbfa51',1.35);
          rect(q[0]-1.84,q[1]-1.84,3.68,3.68,now?white:p?'#ffbe5999':'#73f2d8b9');
       }
     }
     line(poses.map(q=>P(...q)),mint,5);
     for(let j=0;j<poses.length;j+=3)dot(...P(...poses[j]),5,mint,ink,2);
     dot(...P(...poses.at(-1)),11,white,ink,3);
     return result('Largest return shift',(error/80).toFixed(2)+' m',p?amber:mint);
   }
   if(id===4){
     const sx=104,sy=310-p*71,tx=774;
     const P=(x,y)=>[68+1.23*x,90+.888*y];
     const box0=P(400,222),box1=P(433,398);
     for(let j=0;j<11;j++)line([P(j*88,20),P(j*88,580)],'#28455c69',1.5);
     for(let j=0;j<7;j++)line([P(0,41+j*90),P(912,41+j*90)],'#28455c69',1.5);
     g.save();g.beginPath();g.rect(0,106,1280,503);g.clip();
     line([P(433,222),P(840,sy+(222-sy)*736/329),P(840,sy+(398-sy)*736/329),P(433,398)],null,0,[],'#fdad5426');
     let count=0;
     for(let j=0;j<11;j++){
        const yy=81+46*j,intercept=sy+(yy-sy)*329/670;
        const blocked=intercept>=222-1e-10&&intercept<=398+1e-10;
        if(!blocked)count++;
        const a=P(sx,sy),b=P(tx,yy),m=P(433,intercept);
        line([a,blocked?m:b],blocked?'#506779':mint,2.3);
        if(blocked)line([m,b],amber,2.2,[8,8]);
        dot(...b,12,blocked?ink:mint,blocked?amber:ink,3.5);
     }
     g.restore();
     rect(box0[0]-4,box0[1]-5,box1[0]-box0[0]+8,box1[1]-box0[1]+10,'#70869c');
     for(let k=0;k<3;k++){
       rect(box0[0],box0[1]+k*52,40,49,'#c5915d');
       rect(box0[0]+17,box0[1]+k*52,6,49,'#ecc593');
     }
     label('Rack',box0[0]+20,258,27,white,'center');const sensor=P(sx,sy);
     dot(...sensor,16,mint,'#14303c',4);dot(...sensor,28,null,'#67f2d593',2);
     label('LiDAR',sensor[0]-46,sensor[1]+8,26,white,'right');
     label('Visible',1090,321,27,mint);label('Hidden',1090,385,27,amber);
     dot(1063,312,11,mint);dot(1063,376,11,ink,amber,3);
     return result('Targets with line of sight',count+' / 11');
   }
   if(id===9){
     const pal=['#203751',blue,mint,amber,'#ff8174'];
     const color=(x,y)=>y<20||y>=200||x<0||x>=400?pal[0]:pal[floor(x/100)+1];
     const l=70,r=692,y0=225,s=1.28;
     label('Camera target',l,188,32,white);label('Projected returns',r,188,32,white);
     rect(l,y0,400*s,220*s,pal[0]);
     for(let k=0;k<4;k++)rect(l+100*s*k,y0+20*s,100*s,180*s,pal[k+1]);
     let bad=0,total=0;
     for(let u=4;u<400;u+=8)for(let v=4;v<220;v+=8){
       const z=3+(u>200?.65:0),x=(u-200)*z/420,y=(v-110)*z/420;
       const a=420*x/z+200+p,b=420*y/z+110,co=color(a,b);
       if(co!==color(u,v))bad++;total++;
       dot(r+u*s,y0+v*s,4.18,co);
     }
     for(let j=1;j<4;j++)line([[r+100*j*s,y0-11],[r+100*j*s,y0+220*s+13]],white,2,[5,6]);
     const row=20+((t*36)%180);
     line([[l,y0+row*s],[l+400*s,y0+row*s]],'#ffffffbe',2);
     label('White lines mark the target edges.',640,586,29,sub,'center');
     return result('Wrong colors',bad+' / '+total,bad?amber:mint);
   }
   if(id===10&&cloud){
     const scale=352/cloud.r,cs=cos(p*PI/180),sn=sin(p*PI/180);
     for(let j of [80,160,240,320,400])dot(643,365,j,null,'#344e64',1.1);
     for(const [x,y]of cloud.rows){
       // Simulate the millimetre, swapped-axis input. Then apply the residual yaw.
       const X=1000*y,Y=-1000*x,a=(-Y*cs-X*sn)/1000,b=(-Y*sn+X*cs)/1000;
       rect(643+x*scale,365-y*scale,2.05,2.05,mint);
       if(p)rect(643+a*scale,365-b*scale,2.05,2.05,amber);
     }
     dot(643,365,7,white,ink,3);
     return result('RMS XY difference',(2*cloud.rms*abs(sin(p*PI/360))).toFixed(2)+' m',p?amber:mint);
   }
 }
 return {draw,tasks};
})();
if(typeof module!=='undefined')module.exports=FieldArt;
