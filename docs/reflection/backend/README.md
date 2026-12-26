# Find a likely glass reflection plane in LiDAR scans

A stationary LiDAR can see a second copy of an object behind glass. This Python example suggests one near-vertical mirror plane from XYZ geometry. It needs no camera, ROS, vendor SDK or manually entered boundary. A reflective metal surface or a symmetric layout can look similar. This is a personal experiment.

## Try the synthetic room

Unzip the [Python kit](../reflection-python.zip) and enter the reflection-python directory. With Python 3.9 or newer, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy
python suggest.py
python -m unittest test_filter test_auto
python exercise.py
```

On Windows activate with `.venv\\Scripts\\activate`. The synthetic example should report **review** and an offset near 0.8 m. No points are deleted by the suggestion tool.

## Try a fixed sensor

Collect 15 fresh scans without moving the sensor. Use sensor-centred coordinates in metres, Z up. Save the arrays in chronological order with `numpy.savez("room.npz", *frames)`, one N by 3 or N by 4 numeric array per scan. Run `python suggest.py room.npz`. Only load recordings you trust. Do not stack or duplicate one frame. The example accepts 700 to 60,000 points per frame and is tuned for dense, stationary scans.

- **keep_raw** means there is insufficient evidence. Check that the plane is visible and that both sides have enough measured returns.
- **review** means inspect the proposed boundary. The plane satisfies normal dot XYZ = offset. The sensor side contains the origin. Offset is perpendicular distance in metres. Agreement measures the fraction of far-side returns with a geometric counterpart. It is not a probability of glass.
- Fit candidates from near and wider regions. Compare mirrored points with real points and with two deliberately shifted planes. Require spatial spread, fresh validation frames and agreement between two separate windows. A failed window can be retried. The tool does not segment multiple panes or infer their physical edges.

## Use the result after review

```python
from auto_plane import recommend
from reflection import Filter
from test_auto import sample

frames = sample(angle=35, h=.8)
plane = recommend(frames)
if plane:
    engine = Filter(plane["normal"], plane["offset"], mode="smart", tilt=0)
    for i, points in enumerate(frames):
        raw = points.astype("<f4").tobytes()
        data, times, info = engine.apply(raw, i * 0.2)
        if info.get("reason") != "Learning":
            print(info)
```

The filter accepts ordered little-endian float32 XYZI bytes. Keep one engine per stream and supply increasing timestamps in seconds. Optional per-point offsets must follow the original order. For level scans set tilt to zero. Keep the original frames.

- **Indoor** removes all points more than 9 cm beyond the plane, including real objects. Use only for a room bounded by that plane.
- **Smart** checks mirror matches across heights, local agreement and recent 3D support within 3.5 cm. Dense moving groups have a separate previous-frame check. A strong match can prevent a competing, less accurate match from erasing a nearby object. Weak reflections may remain. Perfectly symmetric real objects are still ambiguous.
- **Raw** preserves the scan. Choose it for moving map acquisition and whenever the boundary is uncertain. A failed scene check falls back to Raw. Never use filtered absence as proof that a room is empty or that an area is safe.

## Studio integration

The independent Python example runs without Studio. The reference patch targets the pre-filter development tree. It is not a complete Studio distribution. Check with `git apply --check studio.patch` at the webapp root. Place auto_plane.py, reflection.py and live_plane.py in sr18_web. Load the parent filter.js and filter.css with panel9.js replacing any earlier live panel. Keep the live display hook. The browser-only demo illustrates the earlier fixed-plane method.

The first scan proposes a boundary. In Filter, review the cyan line, select Indoor or Smart and choose **Use suggested plane**. Rescan after moving the scanner. No accepted boundary means Raw. A new suggestion does not replace a saved boundary until confirmed. Applying resets tracks, traffic state and the live robot map. Stop live mapping, recording and playback before changing modes. People, warehouse, traffic, safety, robotics and measurement use the filtered live stream. Frame timestamps and per-point time offsets stay aligned. Original recordings remain unchanged.

Tests cover synthetic rotations, noise, ordinary walls, unsupported geometry, competing echoes and moving targets. Unlabelled office scans were used for integration checks. No private frames, plane coordinates or device settings are included.
