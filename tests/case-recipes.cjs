// Run node tests/case-recipes.cjs from any checkout. No package install needed.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const docs=path.resolve(__dirname,'../docs');
const folder=path.join(docs,'cases');
const lib=path.join(folder,'recipes');
const read=(...p)=>fs.readFileSync(path.join(...p),'utf8');
const published=read(docs,'checks','SR18-Checks.html');
for(const f of ['plot.js','engine.js']) assert(published.includes(read(lib,f).trim()), f);
const source=published.slice(published.indexOf('const Quick=(()=>'),published.indexOf('if(typeof module'));
const Q=vm.runInNewContext(source+'\nQuick',{TextEncoder},{timeout:3000});
const graph=require(path.join(lib,'plot.js'));
const want={
  people:['1|1|0','1|1|0','0|1|-1','0|0|0'],
  warehouse:['1 / 2|3 s|0','2 / 2|4.5 s|0','2 / 2|5.3 s|0'],
  robotics:['0.49 m|0.00 m|5 s','0.00 m|0.00 m|—','0.20 m|0.00 m|5 s'],
  measurement:['+1.02 m³|3.39 m³|4.41 m³','+0.92 m³|3.05 m³|3.97 m³'],
  traffic:['4|3|1','3|2|1','3|3|0'],
  safety:['1|5 s|1','0|—|0','0|—|0']
};
let tested=0,rows=0;
const assets=new Set(),tasks=new Set();
for(const f of fs.readdirSync(folder).filter(n=>n.endsWith('.html')&&n!=='index.html')){
  const html=read(folder,f);
  const data=JSON.parse(html.match(/<script id="case-data" type="application\/json">([^<]+)<\/script>/)[1]);
  const {task,views,inputs}=data;
  assert(!tasks.has(task));
  tasks.add(task);
  assert.equal(views.length,want[task].length);
  assert.equal(new Set(views.map(v=>v.code)).size,views.length);
  assert(fs.existsSync(path.join(lib,data.script)));
  assert.equal(data.url,'https://makephysical-netizen.github.io/sr18-studio/cases/'+f);
  for(const [i,v] of views.entries()){
    assert(/^[a-z0-9-]+$/.test(v.code));
    assert(html.includes('id="lab-'+v.code+'"'));
    const csv=read(lib,'csv',v.file);
    assert.equal(inputs[v.file],csv);
    if(!assets.has(v.file))rows+=csv.trimEnd().split('\n').length-1;
    assets.add(v.file);
    const d=Q.parse(task,csv);
    const res=Q.analyse(d,v.setting??undefined);
    const actual=res.stats.map(s=>s[1]).join('|');
    assert.equal(actual,v.expected,v.file);
    assert.equal(actual,want[task][i],v.file);
    assert.equal(res.gaps,v.gaps);
    assert.equal(v.gaps,Number(v.argument==='gap' && task!=='traffic'));
    if(task==='people'){
      const events=res.body.filter(row=>row[6]).map(r=>r[0]+' '+r[6]).join(',');
      assert.equal(events,['3.4 entry,6.7 exit','3.4 exit,6.7 entry','6.7 exit',''][i]);
    }
    if(task==='warehouse'){
      const at5=res.body.find(r=>r[0]===5);
      assert.equal(at5[4]+at5[5],[1,2,0][i]);
    }
    for(const narrow of [true,false]){
      const svg=graph(res,false,narrow);
      assert(svg.startsWith('<svg')&&svg.includes('<path')&&!/NaN|Infinity|undefined|<script/i.test(svg));
    }
    tested++;
  }
}
assert.deepEqual([...tasks].sort(),Object.keys(want).sort());
assert.deepEqual([...assets].sort(),fs.readdirSync(path.join(lib,'csv')).sort());
assert.equal(tested,18);
assert.equal(assets.size,14);
assert.equal(rows,1206);
console.log('PASS six tasks, 18 comparisons, 14 CSVs, 1206 rows and 36 charts match the released checker.');
