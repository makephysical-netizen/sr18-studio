# Draw LiDAR zones, counting lines and fences on ROS 2 point clouds

Use this local dashboard when you can see a LiDAR topic but need to check whether its points, frame, timing and recovery make sense. It reads **sensor_msgs/msg/PointCloud2** from an existing ROS 2 driver. No vendor SDK is bundled. This is my independent hobby project.

Tested on Ubuntu 24.04 with ROS 2 Jazzy. The monitor uses Python, NumPy, rclpy, sensor_msgs, diagnostic_msgs and tf2_msgs. Use the system Python that came with ROS. No cloud account, GPU or browser extension is needed. The page listens on loopback only.

## Scene evidence

[Try a crossing](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html?app=people) or [try a vehicle path](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html?app=traffic). Select **Load synthetic evidence** to see precomputed results from 25 synthetic XYZ frames. Select **Preview** to edit the proposed layout. The gold trail shows observed positions. Exporting a layout saves boundaries only.

On your local ROS 2 stream, use a stationary LiDAR. Start with an empty background. Open **Draw on point cloud** and review **Scene evidence**. The diamond marks the source of the current suggestion. Check the scale, orientation and label before applying. If no label fits, try **Suggest from points** for an unlabeled geometric draft or draw manually.

- A doorway candidate needs a gap between upright surfaces. A path crossing the finite opening adds evidence. Verify the IN direction.
- Parallel surfaces with a relatively clear interior suggest an aisle. Repeated horizontal bands with upright ends suggest a rack. Check the actual bay and dimensions.
- The first eight frames establish a 3D background. New returns are grouped by proximity and matched across time. Vertical span, footprint and displacement suggest a person or vehicle. Only the most recent qualifying path per class is displayed, for up to six seconds. These are temporary tracks, without identity recognition.
- A transverse vehicle gate needs at least 4 m of predominantly X travel. The opposite lane is assumed. A nested outline is only an editing aid.
- Moderate means repeated structural support or at least four consistent motion observations. Stronger means a straighter track with at least eight observations, or an observed opening crossing. Neither tier is a calibrated probability. A missing label means insufficient evidence. Reflective surfaces, beams, occlusion, parallel walls and partial targets can all mislead the rules.
- Fixed-scene reasoning stops in moving mode. Sensor odometry is separate and unavailable in this standalone reader. Restart after moving the sensor. No map, visitor identity, vehicle ID or trajectory is included in a layout.

Run `python3 -m unittest test_semantics` for the synthetic checks. This is an experimental, rule-based system. No field accuracy claim or safety certification is implied.

## Suggest from points

[Try the six tasks with synthetic data](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html). Pick an application, click **Suggest from points**, then adjust or undo the draft. Try **Next footprint** to cycle through compact groups. Export a draft without uploading a scan.

1. For ROS 2, use **Review mount** first. Check the units and axes. A stationary sensor needs at least four consistent floor votes in five observations. Compare the height, roll and pitch against a known reference before clicking **Use estimate**. A platform can mimic the floor. Verify yaw separately. Confirm the axes and click **Start / restart** before proposing a zone.
2. Open **Draw on point cloud**. Select your task, click **Suggest from points** and check the frozen preview. Analysis continues. Use **Resume view** to gather a new preview. **Apply & restart** clears tracking history in the shared session. Close without applying to discard changes.
3. Check the result against a measured landmark or a known crossing. If evidence is sparse, use a template or draw manually. After any mount change, review all existing zones again.

The editor works locally on sampled XY points in metres. On a fixed stream it keeps up to five recent distinct previews, using majority support in 25 cm cells from three frames onward. A moving sensor uses one frame and offers only mapping and measurement. The browser demo uses a single synthetic XY preview without mount estimation.

| Task | What the draft represents | What you must check |
| --- | --- | --- |
| People | A low-clutter strip across a possible approach | Actual route, endpoints and IN arrow |
| Warehouse | A compact group with a margin for the first bay | Correct pallet location, empty vs loaded |
| Robotics | Central 94% extent per axis, padded by 40 cm within the crop | Walls, corners and omitted far obstacles |
| Measurement | A compact footprint with a margin | Target, visible span and height band |
| Traffic | A longitudinal band with support on both sides and a transverse gate | Two assumed 3 m lanes, X direction and real road boundaries |
| Perimeter | Two nested outlines around a compact group | Actual hazard geometry and required separation |

Geometry cannot identify a door, pallet, lane or hazard by itself. A different object may be selected. Use for exploration only. Never rely on these suggestions for safety, access control or vehicle motion. For optional editor checks run `node test_proposals.cjs` in the extracted directory.

## Start in a browser

[Try the drawing demo](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html) or open **draw.html** in the extracted folder. It runs locally with synthetic points. No ROS installation is required for drawing a draft.

Choose an application and a template. A template replaces that task’s geometry only. Freeze the view to hold the point preview while drawing. Live analysis continues. The plot uses metres with X up and Y left. Choose a 5, 10, 20 or 40 m half-range. Drag diagonally for a rectangle. Redraw to replace it, or undo and redo individual edits.

| Application | Templates | What to draw |
| --- | --- | --- |
| People | Office doorway, Wide lobby | Drag a gate segment across the route. Reverse it to switch the IN side. Draw the occupancy rectangle separately. |
| Warehouse | Pallet bay, Rack face | Drag a rectangle over the first bay. Verify empty and occupied examples. |
| Robotics | Corridor, Room mapping | Choose a large enough crop to keep features on both sides. |
| Measurement | Parcel bench, Bulk material | Select a footprint. Verify the height band and compare visible X span against a ruler. |
| Traffic | Two-lane road, Driveway | Draw a symmetric two-lane corridor. Click to place a gate across both lanes. |
| Safety | Machine cell, Loading dock | Click 3–12 corners, then **Close polygon**. Blue is the outer perimeter. Orange is the danger area. Avoid crossing edges. |

Use **Export layout** to save a JSON draft containing the six tasks and the shared crop. It excludes point data, topic, units, height band, mount and orientation. In the local reader, select **Draw on point cloud → Load layout**. Review every boundary on your own points. **Apply & restart** validates the draft and starts a fresh analysis for all tabs. Invalid geometry keeps the previous analysis. Closing the editor discards edits. Save the applied profile under **Mount & zones** to reuse it in that browser.

Gate length must be at least 0.5 m. People and warehouse rectangles have a 0.5 m minimum dimension and fit within ±7 m. Fence vertices stay within a 7 m radius, with at least 0.15 m per edge and 0.25 m² per polygon. Road rectangles snap to symmetric X limits of at least ±10 m. The full Y width must be 5.2–10 m. Keep the gate within ±10 m and at least 5 m from either end.

The browser demo is a layout editor. The downloadable reader measures returns near each line (within 10 cm) and inside the perimeter. These are geometric checks for setup, not tracked crossings. It does not include the private application models.

## Try it without a LiDAR

In the extracted folder, run these commands in a Bash terminal with ROS 2 Jazzy installed. Use an unused local domain. The example requires domain 71 and local-only discovery. Stop if another project is using that domain.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=71 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
python3 -m unittest test_stream test_site test_drawing test_semantics
python3 simulate.py --floor --pause --seconds 120 &
python3 dashboard.py --topic /demo/points --frame demo
```

Open [the local reader](http://127.0.0.1:17620/). Expect **7,800** synthetic returns at about 5 Hz. A box wall moves. Open **Choose a source · Mount & zones**. After several scans you should see a candidate near 1.20 m with a +6° roll and 0° pitch. Click **Use estimate**, confirm the axes and click **Start / restart**. Without `--floor`, the 4,800-point box has no reference floor. Every ten seconds the example pauses for two seconds. The plot should clear, then reappear in a new segment. The generator exits automatically. Ctrl+C stops the reader. Only the example generator publishes a test cloud. Use a separate shell for your regular driver.

## Connect your own sensor

1. In a new ROS terminal, match your driver's ROS domain and discovery settings. Use a trusted local network. Inspect your actual topic, publisher QoS and header.
   ```bash
   source /opt/ros/jazzy/setup.bash
   ros2 topic list -t
   ros2 topic info -v /sr18/points
   ros2 topic echo /sr18/points --field header --once --qos-reliability best_effort
   python3 dashboard.py
   ```
2. Open the local reader and select **Choose a source**. Click a discovered source to fill in the topic, frame ID and offered reliability, or type your own. The reader briefly subscribes to up to four additional PointCloud2 topics at a time to inspect headers. Source observations can be cached for up to 20 seconds. Discovery continues while analysis is stopped. Exit the program to stop all subscriptions. A publisher may be a recorder or another processor. A topic name cannot verify hardware identity. The topic list includes available PointCloud2 names. For example, an SR18 setup may use `/sr18/points` and `sr18`. Velodyne, Ouster and other ROS drivers use their own topic names and frames. Check both before connecting.
3. Select the source units and axis order. Enter your mount angles and sensor height. Verify the result in the local plot. Choose **Moving** on a vehicle. Choose **Fixed** only for a stationary mount. Click **Start / restart**.
4. Check the plot, input/output Hz, processed count, segment number and stream health. **Save current JSON** includes a sampled XY preview and local topic names. Review it before sharing. This is a diagnostic snapshot, not a recording.

For a terminal-only check, run `python3 cloud_stream.py --topic /sr18/points --frame sr18 --seconds 60`. The terminal emits JSON lines with status and discontinuities. The browser additionally checks the ROS graph, SR18 driver diagnostics when available and direct parent TF receipts. No TF is applied. No device commands are sent.

### Geometry and calibration

The pipeline converts metres or millimetres to metres, remaps the positive input X/Y/Z directions, then rotates about fixed X, Y and Z in order (roll, pitch, yaw in degrees, right-hand rule). FLU means forward/left/up, FRD forward/right/down, RDF right/down/forward and RFU right/forward/up. Coordinates remain relative to the sensor. Floor height for the zone filter is rotated Z plus the sensor height (0.30–3 m). This does not perform global registration, deskewing, sensor fusion or TF lookup. Configure those upstream.

On a stationary mount with a clear, level, sufficiently wide floor, the reader fits planes in the remapped input before manual rotation or cropping. It uses spatial sampling, outlier rejection and a least-squares refinement. A suggestion requires at least four agreeing fits among the last five attempts, including the latest attempt. Height spread must be below 45 mm and roll and pitch spreads below 0.8°. The displayed support is the share of sampled spatial cells consistent with the plane. Residual is the fit error, not proof of installation accuracy.

The estimate covers height, roll and pitch only, for an approximately upright sensor within about 20° after axis remapping. A platform, sloped surface or moving scene can give a misleading plane. Check a known height before accepting. A floor cannot determine yaw. Set heading from a known reference. Moving mode disables suggestions. If the estimate is unavailable, use measured values. No result changes the hardware.

**Edit region** uses min X, min Y, max X, max Y in metres. The shared crop is applied first. Select each tile’s own region from the menu. The top view clips to ±10 m. While editing, its amber rectangle previews the draft in the current frame. **Save setup locally** stores the draft in this browser for the topic, frame and mount. **Load setup** restores it. Use **Start / restart** to validate and activate settings. Changing a source starts a new analysis segment. Review the geometry again when replacing a device.

### QoS and timestamps

- Default subscription is best effort, volatile, depth 1 with a single pending processing slot. Use **Request reliable delivery** or `--reliable` only for a reliable publisher. This requests depth 3 and can help with large recorded scans. A best-effort publisher cannot satisfy a reliable subscriber. Stop the reader if a slow reliable consumer affects the publisher.
- Use one publisher per topic. Multiple publishers pause the dashboard. If a driver restarts, a changed endpoint opens a new segment. Older Jazzy callbacks may omit the publisher ID. The reader checks graph endpoints before processing, but graph discovery is asynchronous. Isolate sources by topic and domain.
- Use nonzero, strictly increasing header timestamps at 5 Hz or faster. Relative timing comes from the header. A monotonic clock measures local freshness, independent of /clock. A header interval over 350 ms or local arrival gap over 650 ms resets analysis. A repeated or reversed timestamp clears the result. Restart the reader to deliberately rewind a bag on the same publisher.
- No fresh scan for one second clears output on the next poll. A sampling interval over 1.6 times the recent median is reported separately. This is a timing clue, not proof of packet loss. Superseded means a newer pending frame replaced one that had not started. p95 measures arrival at the processing queue through result validation over up to 20,000 outputs. It excludes sensor, transport, graph lookup and screen latency.
- The dashboard keeps the last 24 transition records in memory, displays the last five and logs transitions to stdout. One reader is shared between browser tabs. Source changes reset its counters. The local HTTP service has no authentication. Do not expose it on a public interface.

### What the six checks measure

These are geometric examples for testing the signal. Scene evidence includes a small geometric track estimator. The separate Studio application models are outside this download. A return means a point. It does not identify a person, a car or an occupied bay.

| Tile | Example metric in sensor coordinates |
| --- | --- |
| People | Gate region, X 1–3 m and absolute Y ≤ 1.5 m |
| Warehouse | First bay, X −1.35 to −0.55 m and Y −3.2 to −2.45 m |
| Robotics | Occupied 20 cm XY cells within 10 m, excluding the central 5 cm |
| Measurement | X span if at least 10 returns land in X 2–3 m and absolute Y ≤ 0.4 m |
| Traffic | Returns within absolute X ≤ 16 m and 3 ≤ Y ≤ 10 m |
| Safety | Nearest horizontal return in X 0.6–2.4 m and Y 1.1–2.7 m, excluding the central 5 cm |

Default height band is −0.15 to 2.35 m above the floor (sensor-relative Z −1 to 1.5 m at the example mount of 0.85 m). A zero count does not establish that a space is clear. In the last frame of one vehicle recording, 28,486 returns were within 10 m horizontally and none were inside this height band. Check your mounting height and adjust the geometry under **Edit region** before interpreting a zero. Moving mode disables the four fixed-scene examples. The plot samples up to 700 points and clips to ±10 m. Use the numbers for diagnostics only. Never use these checks to control a vehicle or protect people.

### Format and troubleshooting

- XYZ must be distinct scalar FLOAT32 or FLOAT64 fields. Organized rows, padding and both byte orders are supported. The reader uses XYZ only. Other fields are listed, not transformed or exported. Limits are 500,000 points, 32 MiB and a point step from 12 through 512 bytes. Reject a cloud with fewer than 100 usable points or fewer than 25% usable. Nonfinite, all-zero and out-of-range coordinates (any absolute coordinate at least 10,000 m) are discarded.
- If no publisher is discovered, check the driver, domain and topic. For incompatible QoS, clear the reliable option. If the frame differs, check the header and transform upstream. A missing or old direct TF is a diagnostic only. It cannot certify a transform chain. A fresh driver state can appear alongside zero faults. Missing diagnostics do not prove loss of power.
- Tested with live SR18 data and a Velodyne recording published through ROS 2. A recording does not establish physical sensor compatibility. No USB reconnect, other vendor device or task accuracy claim is made by this download.

The code and generated example in this directory are provided under [MIT](LICENSE). ROS packages, drivers, hardware and third-party recordings retain their own terms. No recording is distributed here.
