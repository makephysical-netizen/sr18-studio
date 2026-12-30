'use strict';
// Run with node tests/share-moments.cjs. No browser or dependencies required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.join(__dirname, '..');
const folder = path.join(root, 'docs', 'apps');
const {config, sample, csvSample, replayFrame, replayLink} = require('../docs/apps/lab.js');
const read = filename => fs.readFileSync(path.join(folder, filename), 'utf8');
const index = read('index.html');
const readme = fs.readFileSync(path.join(root, 'README.md'), 'utf8');
const site = 'https://makephysical-netizen.github.io/sr18-studio/apps/';
const examples = [
  ['people', 'lidar-people-counting', 10, 0, '10,-3,0,1,1'],
  ['warehouse', 'warehouse-bay-occupancy', 5, 2, '5,2,1,1,1,0'],
  ['robotics', 'robot-loop-closure', 5, 5, '5,5,4,4,3.636156,4.333402,0.493497,0.493497'],
  ['measurement', 'stockpile-volume', 10, 1.3, '10,1.8,1.3,4.410796,1.017876'],
  ['traffic', 'traffic-counting', 2, 0, '2,0,1,0,14.4'],
  ['safety', 'zone-dwell-time', 5, 3, '5,3,1,3,1']
];
const missingOrInvalid = ['', '#t=3', '#p=2', '#t=0&p=', '#t=01&p=2', '#t=0&p=3&p=4',
  '#t=-1&p=1', '#t=10.1&p=1', '#t=1.33&p=1', '#t=5&p=0.001', '#t=3&p=1&x=7',
  '#t=3&p=1.0000', '#t=3&p=1e0', '#t=0&p=NaN', '#t=4&p=2%26a', '#t=4&p=2?test',
  '#t=3&p=1\n', '#t=3&p=1#jump', '#t=3&p=1&extra=unrelated', '#t=3&p='+'0'.repeat(100)];
let checked = 0;
for (const [id, page, start, setting, row] of examples) {
  const d = config[id], html = read(page + '.html');
  const series = read(id + '.csv').trim().split(/\r?\n/);
  const first = replayLink(id, start, setting);
  assert.equal(first, site + page + '.html#t=' + start.toFixed(1) + '&p=' + setting);
  assert(readme.includes('(' + first + ')'));
  assert(index.includes('href="' + first.slice(site.length).replace('&', '&amp;') + '"'));
  assert(html.includes('data-task="' + id + '"') && html.includes('id="share"'));
  assert(html.includes('id="copy-link"') && html.includes('id="copy-note"'));
  assert(html.includes('https://github.com/makephysical-netizen/sr18-studio/discussions/6'));
  assert.equal(csvSample(id, start, setting), row, id);
  for (const hash of missingOrInvalid) assert.equal(replayFrame(id, hash), null, id + hash);
  for (const p of [d[4]-d[6], d[5]+d[6], d[4]+d[6]/2]) {
    assert.equal(replayFrame(id, '#t=5.0&p='+p), null);
    assert.throws(() => replayLink(id, 5, p), RangeError);
  }
  const steps = Math.round((d[5]-d[4])/d[6]);
  for (let k=0; k<=steps; k++) {
    const p = Number((d[4]+k*d[6]).toFixed(2));
    for (let i=0; i<=100; i++) {
      const t = i/10;
      const link = new URL(replayLink(id, t, p));
      assert.equal(link.origin + link.pathname, site + page + '.html');
      assert.equal(link.search, '');
      assert.deepEqual(replayFrame(id, link.hash), {t, p});
      const values = sample(id, t, p);
      assert.equal(csvSample(id, t, p), values.map(x => x == null ? '' : Number(x.toFixed(6))).join(','));
      if (p === d[7]) assert.equal(csvSample(id, t, p), series[i+1]);
      checked++;
    }
  }
}
assert.equal(replayFrame('unsupported', '#t=0&p=0'), null);
assert.throws(() => replayLink('people', 1.01, 0), RangeError);
assert.throws(() => replayLink('people', 1, '0'), RangeError);
assert.equal(checked, 10605);
console.log('PASS six shared examples, '+checked+' replay states, all 606 shipped CSV rows and invalid settings');
