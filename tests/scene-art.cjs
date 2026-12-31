'use strict';
// Run from the project root with node tests/scene-art.cjs. No external modules.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const crypto = require('node:crypto');
const path = require('node:path');
const read = name => fs.readFileSync(path.join('docs', name));
const {files, projection, metrics} = require('../docs/apps/scenes.js');
const {sample, config, replayPages, replayLink, csvSample} = require('../docs/apps/lab.js');

function verifyFolder(dir) {
  const manifest = read(dir + '/SHA256SUMS.txt').toString().trim().split('\n');
  for (const row of manifest) {
    const [hash, file] = row.split('  ');
    assert(!path.isAbsolute(file) && !file.includes('..'));
    assert.equal(crypto.createHash('sha256').update(read(dir + '/' + file)).digest('hex'), hash, file);
  }
}
function webp(name) {
  const b = read('apps/' + name + '.webp');
  assert.equal(b.toString('ascii', 0, 4), 'RIFF');
  assert.equal(b.toString('ascii', 8, 12), 'WEBP');
  assert.equal(b.readUInt32LE(4) + 8, b.length);
}
function still(name, w, h) {
  const b = read(name);
  assert.equal(b.toString('ascii', 1, 4), 'PNG');
  assert.deepEqual([b.readUInt32BE(16), b.readUInt32BE(20)], [w, h]);
}
verifyFolder('notes');
verifyFolder('apps');
assert.deepEqual(Object.keys(files).sort(), Object.keys(config).sort());
let checks = 0;
for (const [id, rule] of Object.entries(config)) {
  const page = read('apps/' + replayPages[id] + '.html').toString();
  assert(page.indexOf('src="scenes.js"') >= 0 && page.indexOf('src="scenes.js"') < page.indexOf('src="lab.js"'));
  assert(page.includes('id="readout"') && page.includes('six-lidar-labs-1.2.zip'));
  for (const name of files[id]) webp('art/' + name);
  webp('show/' + id);
  still('apps/' + id + '.png', 1280, 720);
  still('field/' + id + '.png', 1280, 720);
  const project = projection(id);
  const [x, y] = project(0);
  assert(x >= 0 && x <= 1280 && y >= 0 && y <= 720);
  assert(project(0, 0, 1)[1] < y);
  for (let t = 0; t <= 100; t++) {
    for (let p = rule[4]; p <= rule[5] + 1e-9; p += rule[6]) {
      const values = metrics(id, sample(id, t / 10, p), p, t / 10);
      assert.equal(values.length, 6);
      assert(!/undefined|NaN|Infinity|null/.test(values.join(' ')));
      checks++;
    }
  }
}
// A picture opens its illustrated frame. The separate text links can still
// start a complete exercise or show the final result of a round trip.
const overview = read('index.html').toString();
const gallery = read('apps/index.html').toString();
const readme = fs.readFileSync('README.md', 'utf8');
const times = {people: 3.9, warehouse: 5, robotics: 5, measurement: 10, traffic: 3.6, safety: 5};
for (const [id, t] of Object.entries(times)) {
  const p = config[id][7];
  const url = replayLink(id, t, p);
  const local = url.split('/apps/')[1].replace('&', '&amp;');
  assert(readme.includes('](docs/apps/' + id + '.png)](' + url + ')'), id);
  assert(overview.includes('class="play-task" href="apps/' + local + '"><picture><source srcset="apps/show/' + id + '.webp"'), id);
  assert(gallery.includes('<a href="' + local + '"><img src="' + id + '.png"'), id);
  const rows = read('apps/' + id + '.csv').toString().trim().split(/\r?\n/);
  assert.equal(rows[1 + Math.round(10 * t)], csvSample(id, t, p), id);
}
const card = 'https://makephysical-netizen.github.io/sr18-studio/apps/show/studio.jpg';
const cover = read('apps/show/studio.jpg');
assert(cover.length < 1000000 && cover.readUInt16BE(0) === 0xffd8);
for (const tag of ['og:image', 'twitter:image']) {
  assert(overview.includes('"' + tag + '" content="' + card + '"'));
}
for (const file of ['model', 'points']) webp('show/' + file);
for (const file of ['demos', 'checks', 'cases']) still('apps/six-' + file + '.png', 1200, 630);
assert.equal(metrics('warehouse', sample('warehouse', 5, 2), 2, 5)[3], 1);
assert.equal(metrics('warehouse', sample('warehouse', 5, 0.5), 0.5, 5)[3], 2);
for (const file of ['apps/six-lidar-labs-1.2.zip', 'notes/field-notes-1.1.zip']) {
  assert.equal(read(file).readUInt32LE(0), 0x04034b50);
  assert(fs.readFileSync('README.md', 'utf8').includes('/sr18-studio/' + file));
}
console.log('PASS scene files, offline bundles, projections, metrics at ' + checks + ' settings and times');
