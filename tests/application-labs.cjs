'use strict';
// Run with node tests/application-labs.cjs from the project root. No packages required.
const {config,sample}=require('../docs/apps/lab.js');
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const near=(a,b)=>assert(Math.abs(a-b)<1e-6);
assert.equal(Object.keys(config).length,6);
for(const [id,d] of Object.entries(config)){
 const text=fs.readFileSync('docs/apps/'+id+'.csv','utf8').trim().split('\n');
 assert.equal(text.length,102);
 assert.equal(text[0],d[15]);
 for(let i=0;i<=100;i++){
  const row=sample(id,i/10,d[7]);
  const csv=text[i+1].split(',');
  assert.equal(csv.length,row.length);
  row.forEach((v,k)=>v===null?assert.equal(csv[k],''):near(v,Number(csv[k])));
  for(let p=d[4];p<=d[5];p+=d[6])assert(sample(id,i/10,p).every(x=>x===null||Number.isFinite(x)));
 }
}
assert.deepEqual(sample('people',10,0).slice(-2),[1,1]);
assert.deepEqual(sample('people',10,1.5).slice(-2),[0,0]);
assert.deepEqual(sample('warehouse',5,2).slice(-2),[1,0]);
assert.deepEqual(sample('warehouse',5,.5).slice(-2),[1,1]);
assert.deepEqual(sample('warehouse',8,.5).slice(-2),[0,0]);
assert.deepEqual(sample('robotics',7.5,0).slice(2,4),[0,4]);
near(sample('robotics',10,5)[6],0);
near(sample('robotics',10,5)[7],.493497);
near(sample('measurement',10,1.3)[4],1.017876);
near(sample('measurement',10,.8)[4],-.678584);
assert.deepEqual(sample('traffic',10,0).slice(2,4),[3,1]);
assert.equal(sample('traffic',2,0)[4],14.4);
assert.equal(sample('traffic',1,0)[4],null);
assert.equal(sample('safety',4.9,3)[4],0);
assert.equal(sample('safety',5,3)[4],1);
assert.equal(sample('safety',8,6)[4],1);
assert.equal(sample('safety',10,7)[4],0);
for(const line of fs.readFileSync('docs/apps/SHA256SUMS.txt','utf8').trim().split('\n')){
 const [hash,name]=line.split('  ');
 assert.equal(crypto.createHash('sha256').update(fs.readFileSync('docs/apps/'+name)).digest('hex'),hash);
}
console.log('PASS six labs, 606 default rows, controls, boundary checks and file hashes');
