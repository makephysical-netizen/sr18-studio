# SR18 Mount Planner

Can a low box pass between two LiDAR beams? Will the sensor see over the edge of the chassis? Change the pose, add a post or move the box. Then compare the prediction with a PCD frame.

[Open the interactive planner](https://makephysical-netizen.github.io/sr18-studio/mount-planner.html) · [Download the offline ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/mount-planner-v0.1.0/SR18_Mount_Planner_0.1.0.zip) · [ZIP checksum](https://github.com/makephysical-netizen/sr18-studio/releases/download/mount-planner-v0.1.0/SR18_Mount_Planner_0.1.0.zip.sha256)

I built this independent hobby project for people planning a Benewake SR18 installation. The app and the Python tools run locally. No account, sensor, SDK or Python packages are needed for the examples.

## Try it in a minute

1. Open `mount-planner.html` in the ZIP, or use the link above. Choose **Upright**. A 20 cm high box at 2.2 m receives 17 model rays. Move the front face to 1.2 m and it falls between the floor and the lowest beam.
2. Select **Tilted 12°**, **Inverted** and **Front post**. Each button loads a complete scenario. At the original distance you get 49, 34 and 0 unblocked rays respectively. The post intercepts all 17 original paths.
3. Choose **Try sample PCD**. The fictional scan contains 9,402 positive returns and 588 explicit zero ranges. A 27° wedge was omitted. The 5° evidence bins show a grey gap and a separate amber band.
4. At 2.2 m, 16 recorded returns match the front and one direction has zero range. The median error is +5 mm by construction. Choose **Clear** to return to your setup.

All example counts use 18 **evenly spaced teaching angles**. The [SR18 product overview](https://en.benewake.com/SR18/index.html) gives the nominal field of view. Actual beam spacing, offsets and the scan phase change the result. The example numbers describe a synthetic scene and cannot establish sensor accuracy.

## Use a recording

Choose the coordinate convention, then **Open PCD** or drop a file onto the recording panel. Use a frame in sensor coordinates before applying the mounting pose.

| Input | Choose | What the file can show |
| --- | --- | --- |
| Native SDK axes, +Y forward and +X right | SDK | The planner maps `(x, y, z)` to `(y, -x, z)` in metres |
| Sensor cloud in [ROS coordinates](https://www.ros.org/reps/rep-0103.html) | ROS | +X forward, +Y left, +Z up |
| XYZI or seven-field frame | Check the exporter | Positive points. Origins without a range field remain unknown |
| Extended frame with `azimuth_raw` and `channel` or `ring` | Check the exporter | Encoder checks, beam estimates and directed zero ranges when the range field is present |

The file reader accepts one uncompressed [PCD](https://pointclouds.org/documentation/tutorials/pcd_file_format.html) in ASCII or little-endian binary, up to 32 MiB and 200,000 rows. It accepts scalar fields and floating-point XYZ in metres. It does not apply a VIEWPOINT transform. For MCAP or a supported RAW workflow, first [export a PCD](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html). Keep range and encoder fields if available. A file with only valid returns cannot recover zero ranges.

### Choose the beam angles

- Prefer your own verified angle table. Select **CSV template** for the header and replace all example rows. Use `ring,channel,elevation_deg,ros_azimuth_offset_deg`, rings 0 to 17, `channel = 17 - ring`, increasing elevation and offsets positive counterclockwise. Choose **Load angles**.
- If the frame carries the expected SR18 encoder, use **Estimate angles from PCD**. The encoder increases clockwise in hundredths of a degree. The planner reconstructs each ring from at least three distinct positive encoder positions. Every point must agree within 0.05° and estimated offsets must lie within ±45°. These are input checks chosen for this tool.
- An estimate recovers the geometry already present in XYZ. It cannot independently validate calibration. Use a separate frame to check repeatability. The scene JSON retains the estimated flag. A bare CSV cannot carry that flag.
- Keep the beam table local unless you have permission to distribute it. The saved scene and JSON report include angles. The app sends no frames or settings over the network.

## Run with Python 3.9 or newer

Extract the ZIP and run these commands from its top-level directory. Use a new output folder each time.

```sh
python3 make_fixture.py demo
python3 mount.py --scene demo/scene.json --pcd demo/demo-2-A.pcd --axes ros --map -o first
python3 mount.py --scene demo/scene.json --series demo/stations.csv -o repeats
python3 -m unittest -v
```

Open `first/report.json` and `repeats/stations.csv`. Compare with [the expected results](expected.csv). At 1.2 m the front error is empty. Trials A and B at 2.2 m and 3.4 m have injected offsets of +5 mm and −7 mm. The fixture generator writes a separate set of six artificial PCD frames to the new directory.

To recover the example profile, then apply it to a different capture, run

```sh
python3 mount.py --pcd demo/demo-2-A.pcd --axes ros --estimate -o fitted
python3 mount.py --scene fitted/scene.json --pcd demo/demo-2-B.pcd --axes ros -o held-out
```

With your own setup, save the scene in the browser and substitute the actual file paths and axes. The CLI can also run without measurements.

```sh
python3 mount.py --preset blocked -o post
python3 mount.py --scene mount-scene.json --angles my-angles.csv --pcd scan.pcd --axes sdk -o field
```

As a Python module, `mount.py` has no import-time side effects.

```python
import mount

scene = mount.preset("tilted")
scene["front"] = 1.2
prediction = mount.predict(scene)
print(prediction["clear"], prediction["rings"])
```

With Node.js 20 or newer, run `node test_web.cjs demo` to check the bundled browser engine against all eight scenarios and the same six PCDs. The Python and browser tools use no network dependencies.

## Measure a real box

1. Park the platform. Measure the sensor rotation centre in the base frame. Enter X, Y and Z in metres. Use fixed-axis roll, pitch and yaw about X, Y and Z in degrees. The rotation is `Rz(yaw) Ry(pitch) Rx(roll)`. Positive pitch lowers the front. Inverted means roll 180°. The export gives a proposed base-to-cloud pose. It leaves IMU alignment to a separate procedure.
2. Enter the body and posts as opaque boxes with centre positions in the base frame. The ground is `z = x tan(slope)`, rising along base +X. The target stands vertically with its near face toward the sensor. Lift is referenced to the ground under that face centre. A slope may intersect the box.
3. Record an empty view. Place a measured box at several marked distances on a fixed bearing. Measure the horizontal distance from the sensor projection to the near face. Capture at least two distinct frames per position. Keep one mounting pose per series.
4. Compare each view with the empty frame. In the app set the measured distance, open a frame and select **Compare repeat measurements**. Keep each trial, then download **Trial CSV** before closing the tab.
5. Alternatively, copy [the station template](stations-template.csv) beside the PCDs. Set `station,repeat,front_m,pcd,axes` and run `python3 mount.py --scene mount-scene.json --series stations.csv -o field-series`. Use relative paths below the CSV directory. Each station needs a consistent distance. A file hash cannot be reused to count as another measurement.

## Read the outputs

| Output | Interpretation |
| --- | --- |
| `scene.json` | Load in either interface. Includes the pose, dimensions, limits, scan settings, blockers and any supplied angles |
| `report.json` | Model counts, transform, per-ring reach, distance sweep and optional observation summary. An input SHA-256 identifies the frame without embedding it |
| `distance.csv` | Independent front-distance trials along the selected bearing. Unblocked rays can disappear and reappear between sample distances |
| `sectors.csv` | 72 bearings × 24 distances with `--map`. Counts refer to different box placements. Summing them would count a ray more than once |
| `stations.csv` | One recorded trial per row. `front_error_m` is the median projected distance of matched front points minus the reference distance. An empty field means no estimate |

**Model.** Only the first intersection counts. Ground or a blocker wins a tie. A first target surface outside the configured range is excluded. Ring counts come from the full 3D box. The side view projects representative rays near the chosen bearing and cuts the body through the centre plane. The map shows a reach if any path is open, then prioritises body, ground and range limits. A grey model cell means no sampled ray intersects this box there.

**Observations.** A stored origin with `distance_cm = 0` is an explicit zero range. It receives a direction only with an angle table, ring or channel, an encoder value, three distinct confirming positive directions in that ring and no angle conflict. Unlabelled origins, invalid data and directions absent from the file are counted separately. Evidence bins are 5° wide, centred on multiples of 5°, including their lower boundary. Sector 0 faces +X. A zero value does not prove why a measurement is missing.

**Comparison.** A return is eligible if its ray reaches the modelled box and its range is within the chosen tolerance of the first surface. Only front-face matches contribute to the front estimate. Other points may match the top or a side. A result labelled `candidate` still needs a known target and background check. `angle_conflict` suppresses the comparison. `review_invalid` requires data review. `no_direction` and `no_front_match` yield no front estimate.

This static model omits motion, reflectivity, transparency, weather, finite beam size and multipath. It cannot demonstrate that a target will be detected or that a route is safe.

## Reuse and feedback

Original code and documentation use the [MIT license](LICENSE). Artificial measurements and their sample outputs use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [NOTICE.txt](NOTICE.txt) for attribution and scope. No vendor SDK, factory calibration or physical recordings are included.

[Report a reproducible issue](https://github.com/makephysical-netizen/sr18-studio/issues) with the version, scenario, coordinate convention and expected result. A small invented example usually works best. Remove device information, real scans and private mounting data before sharing.
