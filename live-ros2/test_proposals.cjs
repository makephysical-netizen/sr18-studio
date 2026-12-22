// Run with node test_proposals.cjs. Exercise the exact editor functions.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const js = fs.readFileSync(__dirname+'/live.js','utf8');
const core = js.slice(js.indexOf('const rect='),js.indexOf('function peopleLine')) +
             js.slice(js.indexOf('function propose('),js.indexOf('function mountInfo'));
const {propose,stableView} = Function(core+';return {propose,stableView}')();
const v={region:[-40,-40,40,40]};
const tasks=['people','warehouse','robotics','measurement','safety','traffic'];
const strip=Array.from({length:300},(_,i)=>[i/10,1]);
for(const k of tasks){
  for(const pts of [[],[[1,1]],strip,Array(200).fill([NaN,42])])assert(!propose(pts,k,v).patch);
}
const road=[];
for(let i=-150;i<=150;i++)for(const y of [1,4,7])road.push([i/10,y]);
// The 3% tail trim and whole-metre floor leave 14 m on each side.
assert.deepEqual(propose(road,'traffic',v).patch.traffic,[-14,1,14,7]);
assert(!propose(road.filter(([x])=>x>0),'traffic',v).patch);
assert(!propose(road,'traffic',v,true).patch);
assert(!propose(road,'traffic',{region:[-9,-1,9,9]}).patch);
const stable=stableView([[[1,1],[1,1]],[[2,2]],[[2,2]]]);
assert.deepEqual(stable,[[2,2],[2,2]]);
for(let i=0;i<60;i++){
  const dx=1+i*.04, dy=i%4-2;
  const pts=[];
  for(let j=0;j<200;j++){
    const a=j*Math.PI/100;
    pts.push([dx+.42*Math.cos(a),dy+.38*Math.sin(a)],[5*Math.cos(a),5*Math.sin(a)]);
  }
  const all=Object.fromEntries(tasks.map(k=>[k,propose(pts,k,v).patch]));
  assert(!all.traffic);
  for(const k of ['warehouse','measurement','safety']){
    const [l,b,r,t]=all[k][k];
    assert(l<=dx-.42&&r>=dx+.42&&b<=dy-.38&&t>=dy+.38);
    assert(!propose(pts,k,v,true).patch||k==='measurement');
  }
  assert(all.safety.perimeter.every(p=>Math.hypot(...p)<7));
  assert(all.safety.perimeter[0][0]<all.safety.danger[0][0]);
  const [a,b,c,d]=all.people.countLine;
  assert(Math.hypot(a-c,b-d)>=.5);
  assert(all.robotics.robotics[2]>4.5);
}
console.log('PASS 60 translated footprints, gates, fences, road, moving mode, sparse inputs and voting');
