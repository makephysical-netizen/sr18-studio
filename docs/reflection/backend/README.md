# LiDAR reflection filtering for Python pipelines

Use a stationary scanner near a measured glass partition. Try the synthetic targets first. This is a personal experiment. It does not detect glass automatically.

## Run in a clean environment

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy
python test_filter.py
python exercise.py
```

The exercise moves a synthetic target, its exact mirror and an independent far-side target at six speeds from 0.25 to 1.6 m/s. It reports remaining mirror points after warm-up and checks both real targets. Exact simulated reflections are easier than real glass.

## Feed one ordered stream

```python
import numpy as np
from reflection import Filter
from test_filter import scene

# Synthetic plane y = 1 metre. Replace with your own calibration.
engine = Filter([0, 1, 0], 1.0, mode="smart", tilt=0)
for i in range(5):
    points = scene()
    offsets = np.arange(len(points)) * 1e-5
    raw = points.astype("<f4").tobytes()
    data, times, info = engine.apply(raw, i * 0.2, offsets)
    if info.get("reason") == "Learning":
        continue
    cloud = np.frombuffer(data, "<f4").reshape(-1, 4)
    assert len(times) == len(cloud)
    print(info)
```

Input is little-endian float32 XYZI in metres. Use increasing timestamps in seconds and the same point order for offsets. The plane equation is normal dot XYZ = positive offset. Tilt is the slope used for the height check (z minus tilt times x). Set it for your sensor. The default slope in this experimental adapter is 0.11. Never reuse a plane after moving the scanner.

- Raw preserves every input byte. Indoor clips beyond a 9 cm plane margin at every height, including genuine far-side objects.
- Smart requires geometric reflection evidence. The Python backend adds dense moving clusters to the browser demo's repeated-cell test. It checks two shifted 60 cm grids, at least nine points and 96% agreement, then requires nearby dense support in the previous frame. It can miss weak reflections and suppress symmetric real targets.
- Check active mode for every frame. A scene mismatch yields raw data. Smart needs two warm-up frames and restarts after a time discontinuity. Archive the original stream. Never use a filtered absence to clear a hazardous area.

## Studio integration reference

The standalone Python module works without ROS or Studio. The patch documents the changes to the development build of Studio. It requires a matching source tree with the runtime, server and optional room monitor. It is not a complete Studio distribution. Check compatibility first with `git apply --check studio.patch` from the webapp root. The adapter reads a locally measured plane8.json next to runtime.py with keys normal and offset, and optional tilt. No real calibration or recordings are included. Keep it disabled until calibrated. The companion panel8.js replaces the previous panel in the live build, after filter.js and window.studioReflectionPlane are initialized with the same local calibration. Use the parent directory's filter.css.

Filter once upstream of analytics. Keep XYZI, per-point acquisition times and frame IDs aligned. People and warehouse consume the same recent frames. Traffic and robotics read the live stream. Safety joins filtered tracks by timestamp. Measurement reads the live binary endpoint. Live mapping uses the same filtered points and time offsets. The original and filtered frames are available together for inspection. Applying a mode resets tracking and the current robot map. Stop recording, playback and active mapping before switching. Raw recordings and offline files are unchanged. For moving mapping sessions choose Raw.

These tests cover processing behavior, not personnel safety or occupancy accuracy. Unlabelled office scans cannot establish a false-positive or false-negative rate.
