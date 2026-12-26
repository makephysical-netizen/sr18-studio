window.studioReflectionPlane={normal:[0,1,0],offset:1};
let tick=0;
setInterval(()=>{
 if(!window.reflectionDemo)return;
 const pts=[];
 function point(x,y,z){pts.push(x,y,z,12)}
 for(let j=0;j<100;j++){
  const x=-4+j*.08;
  for(let h=0;h<10;h++){
   let z=h*.27-.65;
   point(x,1,z);point(x,-4,z);point(4,-j*.04,z);point(-4,-j*.04,z);
   if(j>15&&j<66){point(x,6,z)}
  }
 }
 for(let k=0;k<100;k++){
  const a=k*Math.PI/50,x=.85+.25*Math.cos(a)+.13*Math.sin(tick/12),y=-1.45+.25*Math.sin(a);
  for(let h=0;h<10;h++){point(x,y,h*.21);point(x,2-y,h*.21)}
  point(-2+.45*Math.cos(a),3+.45*Math.sin(a),1.8)
 }
 window.reflectionDemo(new Float32Array(pts),Date.now()/1000,'SYNTHETIC');
 tick++;
},200);
