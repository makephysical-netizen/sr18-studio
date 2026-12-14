// Optional offline smoke tests. Use Node.js 20+ with this trusted local package.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const page = [path.join(__dirname, "mount-planner.html"),
              path.join(__dirname, "../docs/mount-planner.html")].find(p => fs.existsSync(p));
assert.ok(page, "Keep the HTML from the same release next to these tests.");
const src = fs.readFileSync(page, "utf8");
const engine = src.match(/<script id="geometry">([\s\S]*?)<\/script>/)[1];
const M = vm.runInNewContext(engine + "\nMount", {Uint8Array}, {timeout: 4000});
const wanted = {
  upright: [17, 0], tilted: [49, 0], inverted: [34, 0], blocked: [0, 17],
  rover: [121, 0], table: [130, 0], slope: [65, 0], side: [90, 65]
};
let cells = 0;
for (const [name, expected] of Object.entries(wanted)) {
  const c = M.preset(name);
  const rays = M.prepare(c);
  const first = M.predict(c, rays);
  assert.deepEqual([first.clear, first.body], expected);
  assert.deepEqual(M.predict(c), first);
  for (const row of M.sectors(c, rays)) {
    assert.equal(row.support, row.clear + row.body + row.ground + row.range);
    if (cells % 97 === 0) {
      const full = M.predict(c, rays, row.front_m, row.bearing_deg);
      for (const k of ["clear", "body", "range", "ground", "support"]) {
        assert.equal(full[k], row[k]);
      }
    }
    cells++;
  }
}
assert.equal(cells, 13824);
assert.throws(() => M.check({...M.preset(), z: -1}));
assert.throws(() => M.angles("wrong,fields"));
assert.throws(() => M.readPCD(Buffer.from("DATA binary\n")));
const text = "VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nWIDTH 3\nHEIGHT 1\n" +
             "POINTS 3\nDATA ascii\n0 0 0\n1 0 0\nnan 1 2\n";
const rows = M.readPCD(Buffer.from(text));
const s = M.observe(M.preset(), rows, "ros").stats;
assert.equal(s.unknown, 1);
assert.equal(s.invalid, 1);
assert.equal(s.positive, 1);
assert.equal(s.zero, 0);
assert.throws(() => M.estimate(rows, "ros"));
for (const degrees of [2.5, -2.5, 177.5, -177.5, 357.5]) {
  const ang = degrees * Math.PI / 180;
  const data = M.observe(M.preset(), [{x: Math.cos(ang), y: Math.sin(ang), z: 0}], "ros");
  const idx = Math.floor((degrees+362.5) % 360 / 5);
  assert.equal(data.sectors[idx][0], 1);
}
console.log("PASS  8 scenarios, " + cells + " polar placements, input and sector checks");
if (process.argv[2]) {
  const demo = process.argv[2];
  const c = JSON.parse(fs.readFileSync(path.join(demo, "scene.json"), "utf8"));
  for (const [i, front] of [[1, 1.2], [2, 2.2], [3, 3.4]]) {
    for (const trial of ["A", "B"]) {
      c.front = front;
      const file = path.join(demo, "demo-" + i + "-" + trial + ".pcd");
      const pts = M.readPCD(fs.readFileSync(file));
      const result = M.observe(c, pts, "ros").stats;
      assert.equal(result.rows, 9990);
      assert.equal(result.conflicts, 0);
      assert.equal(M.estimate(pts, "ros").length, 18);
      assert.throws(() => M.estimate(pts, "sdk"));
      assert.equal(M.observe(c, pts, "sdk").stats.comparison, "angle_conflict");
      if (i === 1) assert.equal(result.front_error_m, null);
      else assert.ok(Math.abs(result.front_error_m-(trial === "A" ? .005 : -.007)) < 1e-6);
    }
  }
  console.log("PASS  6 synthetic frames, duplicate-axis guard and front residuals");
}
