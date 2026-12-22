const a=require('node:assert/strict'),s=require('./sequence.js');
const files=new Map([['a.pcd',1],['b.pcd',2]]);
const parse=(v)=>s.parse('file,time_s,frame_id\n'+v,files);
const r=parse('a.pcd,1700000000.000000001,lidar\nb.pcd,1700000000.000000002,lidar');
a.equal(r[1].ns,'1700000000000000002');a.equal(r[1].dt,1e-9);
for(const text of ['a.pcd,1,L\nb.pcd,2,R','a.pcd,1,L\nc.pcd,2,L','a.pcd,1,L\nb.pcd,1,L','a.pcd,1,L\nb.pcd,0,L','a.pcd,0,L\na.pcd,1,L','a.pcd,0,\nb.pcd,1,','a.pcd,,L\nb.pcd,1,L','a.pcd,1,L\nb.pcd,1.0000000001,L'])a.throws(()=>parse(text));
let prev,events=[];
for(let i=0;i<40;i++){
 prev=s.step(s.example(i),{dt:.1,t:i*.1},prev,true);if(prev.transition)events.push(prev.transition);
}
a.deepEqual(events,['enter','exit']);
const gap=parse('a.pcd,1,L\nb.pcd,1.350000001,L')[1];
a.equal(gap.gap,true);
const restart=s.step(s.example(20),gap,prev,true);
a.equal(restart.dwell_s,0);a.equal(restart.transition,'');
a.equal(s.step(s.example(20),gap,prev,false).dwell_s,null);
a.throws(()=>s.step([NaN,0,0],gap,null,true));
console.log('PASS timestamps, missing input, frame change, gaps, transitions and motion');
