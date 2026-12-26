# Indoor clipping and LiDAR reflection review

[Automatic plane detection and Python integration](backend/) · [Download the Python kit](reflection-python.zip)

Try the [browser demo](https://makephysical-netizen.github.io/sr18-studio/reflection/) or open `index.html` locally. The scene is synthetic. No account, sensor, ROS, camera or build step is needed. Pause before comparing modes. **Save PCD** exports the selected full frame in binary XYZI format, even though the top-down view spans a 9 m radius.

- **Raw** preserves the input.
- **Indoor** keeps points on the sensor side of a plane, allowing a 9 cm margin. This deliberately removes real objects beyond the boundary, at every height.
- **Smart** reflects far-side points across the plane. It looks for nearby measured points on the sensor side within 8.5 cm, checks local agreement and requires matches in two of the previous four frames. Above-ceiling and low returns are tested too. The high-return counter uses 1.25 m above the reference, not a limit on filtering.

## Use your own frames

Load `filter.js` as a classic browser script, or use Node as below. Supply a measured plane in a fixed sensor frame. No office calibration or real recordings are bundled.

```js
const {create} = require('./filter.js').ReflectionFilter;
// Example plane y = 1 metre. The origin must be on the kept side.
const filter = create([0, 1, 0], 1);
function processFrame(xyzi, seconds) {
  const frame = filter.run(xyzi, seconds);
  if (!frame.valid || !frame.ready) return xyzi;
  return frame.output('smart');
}
```

Each frame must be a fresh Float32Array of x, y, z in metres and intensity. Use increasing timestamps in seconds. Use a new instance for a new stream, calibration or sensor pose. The equation is normal dot point = offset, with a positive offset. **Use a stationary sensor only.** The built-in scene check is tuned for dense stationary scans. Failure returns raw points. The synthetic demo bypasses that check because the plane is defined by construction. Do not bypass it for an unverified scene.

The 30 cm cell agreement test requires at least 65% local matches. Points within 32 cm of the plane are not mirror candidates. Repeated matches use a 14 cm cell. A gap above 550 ms or a clock reset restarts the history. The scene check requires nearby plane support and enough mirror matches at middle heights. The check can reject a valid installation, especially for sparse sensors. It is not an automatic material detector.

## Limits and tests

Symmetric real objects can look identical to mirror images. Fast reflections, multi-bounce paths, narrow windows and unmatched returns may survive. Keep originals. Use these outputs for inspection only. Do not use them to clear obstacles, control machinery, or determine whether a room is empty.

Run `node test.cjs` for deterministic checks. This is an independent hobby project, not an official sensor release.
