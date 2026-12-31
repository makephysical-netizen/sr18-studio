(()=>{
 const el=id=>document.getElementById(id), n=notes[Number(document.body.dataset.id)-2];
 const slider=el('param'), clock=el('clock'), run=el('run');
 g=el('scene').getContext('2d');
 function refresh(){
   const r=draw(n.id,Number(clock.value),Number(slider.value));
   el('reading').textContent=r.value;el('reading').style.color=r.color;
   el('metric').textContent=r.label;el('setting').textContent=slider.value;
   el('time').textContent=Number(clock.value).toFixed(1)+' s';
   if(n.id===10)el('file').textContent=sourceName+' · '+fullCount+' valid points · '+cloud.rows.length+' sampled for display. RMS uses all valid points.';
 }
 let frame=0;
 function stop(){cancelAnimationFrame(frame);frame=0;run.textContent='Play'}
 run.onclick=()=>{
  if(frame)return stop();
  if(+clock.value>=10)clock.value=0;
  const start=performance.now()-clock.value*1000;
  function tick(now){
   clock.value=(now-start)/1000;refresh();
   if(+clock.value>=10)return stop();
   frame=requestAnimationFrame(tick)
  }
  run.textContent='Pause';frame=requestAnimationFrame(tick)
 };
 slider.oninput=refresh;clock.oninput=()=>{stop();refresh()};
 for(const key of ['base','alt'])el(key).onclick=()=>{slider.value=n[key];refresh()};
 el('reset').onclick=()=>{stop();slider.value=n.base;clock.value=n.hero;refresh()};
 if(n.id===10){
  let version=0;
  el('sample').onclick=()=>{version++;cloud=null;el('pick').value='';el('error').textContent='';el('reset').click()};
  el('pick').onchange=async e=>{
   const f=e.target.files[0];if(!f)return;
   const v=++version;
   try{
    if(f.size>67108864)throw Error('Limit: 64 MiB.');
    const buf=await f.arrayBuffer();if(version!==v)return;
    setCloud(buf,f.name);el('error').textContent='';refresh()
   }catch(err){el('error').textContent='Could not load this file. Previous scan retained. '+err.message}
  }
 }
 prepareArt(n.id,refresh);
 refresh()
})();
