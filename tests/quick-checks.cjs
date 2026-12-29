'use strict';
// Run node tests/quick-checks.cjs from a checkout. No downloads or dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createHash } = require('node:crypto');
const docs = path.resolve(__dirname, '../docs');
const checks = path.join(docs, 'checks');
const read = name => fs.readFileSync(path.join(checks, name), 'utf8');
const hashes = read('SHA256SUMS.txt').trim().split('\n');
for (const line of hashes) {
  const [digest, name] = line.split('  ');
  assert.equal(path.basename(name), name);
  const b = fs.readFileSync(path.join(checks, name));
  assert.equal(createHash('sha256').update(b).digest('hex'), digest, name);
}
const html = read('SR18-Checks.html');
function source(start, end) {
  const i = html.indexOf(start), j = html.indexOf(end, i);
  assert(i >= 0 && j > i);
  return html.slice(i,j);
}
// Exercise the actual routines embedded in the standalone edition.
const code = source('const Quick=(()=>', 'if(typeof module') +
             source('const ColumnMatch=(()=>', '// Shared by a single tool');
const {Quick: Q, ColumnMatch: C} = vm.runInNewContext(
  code + '\n({Quick, ColumnMatch})', {TextEncoder}, {timeout: 3000}
);
const results = data => data.stats.map(s => s[1]).join('|');
const expected = {
  people: '1|1|0', warehouse: '1 / 2|3 s|0', robotics: '0.49 m|0.00 m|5 s',
  measurement: '+1.02 m³|3.39 m³|4.41 m³', traffic: '4|3|1', safety: '1|5 s|1'
};
for (const [task, value] of Object.entries(expected)) {
  const csv = fs.readFileSync(path.join(docs,'apps',task+'.csv'),'utf8');
  assert.equal(C.direct(csv), task);
  assert.equal(results(Q.analyse(Q.parse(task,csv))), value);
}
const table = C.read('time_ms;position_cm\n0;-50\n150;50\n300;-50');
const mapped = C.convert(table, 'line', {
  time_s: {i:0, unit:'ms'}, position_m: {i:1, unit:'cm'}
});
const trip = Q.parse('people', mapped.text);
assert.equal(results(Q.analyse(trip)), '1|1|0');
assert.equal(results(Q.analyse(trip, 2)), '0|0|0');
const count = (task,text) => results(Q.analyse(Q.parse(task,text)));
assert.equal(count('traffic','time_s,lane_1,lane_2\n0,1,0\n1,3,1'), '3|2|1');
assert.equal(count('people','time_s,track_id,position_m\n0,A,-1\n0,B,1\n.1,A,-1\n.1,B,1'),'0|0|0');
assert.equal(count('people','time_s,position_m\n0,-1\n2,1'),'0|0|0');
assert.throws(()=>C.direct('time_s,position_m,track\n0,-1,A\n.1,1,B'), /track/);
assert.throws(()=>count('people','time_s,position_m\n0,-1\n0,1'), /repeats/);
assert.throws(()=>count('traffic','time_s,lane_1,lane_2\n0,3,2\n1,2,1'), /decrease/);
console.log('PASS: six CSV checks, conversion, line placement, gaps, separate tracks, counters and '+hashes.length+' file hashes.');
