# Inspect a live ROS 2 point cloud

Use this local dashboard when you can see a LiDAR topic but need to check whether its points, frame, timing and recovery make sense. It reads **sensor_msgs/msg/PointCloud2** from an existing ROS 2 driver. No vendor SDK is bundled. This is my independent hobby project.

Tested on Ubuntu 24.04 with ROS 2 Jazzy. The monitor uses Python, NumPy, rclpy, sensor_msgs, diagnostic_msgs and tf2_msgs. Use the system Python that came with ROS. No cloud account, GPU or browser extension is needed. The page listens on loopback only.

## Try it without a LiDAR

In the extracted folder, run these commands in a Bash terminal with ROS 2 Jazzy installed. Use an unused local domain. The example requires domain 71 and local-only discovery. Stop if another project is using that domain.

```bash
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=71 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
python3 -m unittest test_stream
python3 simulate.py --pause --seconds 120 &
python3 dashboard.py --topic /demo/points --frame demo
```

Open [the local reader](http://127.0.0.1:17620/). Expect **4,800** synthetic returns at about 5 Hz. A box wall moves. Every ten seconds the example pauses for two seconds. The plot should clear, then reappear in a new segment. The generator exits automatically. Ctrl+C stops the reader. Only the example generator publishes a test cloud. Use a separate shell for your regular driver.

## Connect your own sensor

1. In a new ROS terminal, match your driver's ROS domain and discovery settings. Use a trusted local network. Inspect your actual topic, publisher QoS and header.
   ```bash
   source /opt/ros/jazzy/setup.bash
   ros2 topic list -t
   ros2 topic info -v /sr18/points
   ros2 topic echo /sr18/points --field header --once --qos-reliability best_effort
   python3 dashboard.py
   ```
2. Open the local reader and select **Choose a source**. Type your own topic and exact frame ID. The topic list includes available PointCloud2 names. For example, an SR18 setup may use `/sr18/points` and `sr18`. Velodyne, Ouster and other ROS drivers use their own topic names and frames. Check both before connecting.
3. Confirm meters and sensor-local X forward, Y left, Z up. Arrange any needed TF transform upstream. Choose **Moving** on a vehicle. Choose **Fixed** only for a stationary mount. Click **Start / restart**.
4. Check the plot, input/output Hz, processed count, segment number and stream health. **Save current JSON** includes a sampled XY preview and local topic names. Review it before sharing. This is a diagnostic snapshot, not a recording.

For a terminal-only check, run `python3 cloud_stream.py --topic /sr18/points --frame sr18 --seconds 60`. The terminal emits JSON lines with status and discontinuities. The browser additionally checks the ROS graph, SR18 driver diagnostics when available and direct parent TF receipts. No TF is applied. No device commands are sent.

### QoS and timestamps

- Default subscription is best effort, volatile, depth 1 with a single pending processing slot. Use **Request reliable delivery** or `--reliable` only for a reliable publisher. This requests depth 3 and can help with large recorded scans. A best-effort publisher cannot satisfy a reliable subscriber. Stop the reader if a slow reliable consumer affects the publisher.
- Use one publisher per topic. Multiple publishers pause the dashboard. If a driver restarts, a changed endpoint opens a new segment. Older Jazzy callbacks may omit the publisher ID. The reader checks graph endpoints before processing, but graph discovery is asynchronous. Isolate sources by topic and domain.
- Use nonzero, strictly increasing header timestamps at 5 Hz or faster. Relative timing comes from the header. A monotonic clock measures local freshness, independent of /clock. A header interval over 350 ms or local arrival gap over 650 ms resets analysis. A repeated or reversed timestamp clears the result. Restart the reader to deliberately rewind a bag on the same publisher.
- No fresh scan for one second clears output on the next poll. A sampling interval over 1.6 times the recent median is reported separately. This is a timing clue, not proof of packet loss. Superseded means a newer pending frame replaced one that had not started. p95 measures arrival at the processing queue through result validation over up to 20,000 outputs. It excludes sensor, transport, graph lookup and screen latency.
- The dashboard keeps the last 24 transition records in memory, displays the last five and logs transitions to stdout. One reader is shared between browser tabs. Source changes reset its counters. The local HTTP service has no authentication. Do not expose it on a public interface.

### What the six checks measure

These are geometric examples for testing the signal. The separate Studio application models, object classifiers and tracking are outside this download. A return means a point. It does not identify a person, a car or an occupied bay.

| Tile | Example metric in sensor coordinates |
| --- | --- |
| People | Returns in a gate at 1 ≤ X < 2 m and absolute Y ≤ 0.4 m |
| Warehouse | Returns inside the amber bay at 2 ≤ X ≤ 3 m and absolute Y ≤ 0.4 m |
| Robotics | Occupied 20 cm XY cells within 10 m, excluding the central 5 cm |
| Measurement | X span in the bay if at least 10 points land there |
| Traffic | Returns within absolute X ≤ 1 m and 2 ≤ Y ≤ 6 m |
| Safety | Nearest horizontal return outside the central 5 cm |

All example checks use −1 ≤ Z ≤ 1.5 m. A zero count does not establish that a space is clear. In the last frame of one vehicle recording, 28,486 returns were within 10 m horizontally and none were inside this height band. Check your mounting height and adjust the example geometry in `Checks` before interpreting a zero. Moving mode disables the four fixed-scene examples. The plot samples up to 700 points and clips to ±10 m. Use the numbers for diagnostics only. Never use these checks to control a vehicle or protect people.

### Format and troubleshooting

- XYZ must be distinct scalar FLOAT32 or FLOAT64 fields. Organized rows, padding and both byte orders are supported. The reader uses XYZ only. Other fields are listed, not transformed or exported. Limits are 500,000 points, 32 MiB and a point step from 12 through 512 bytes. Reject a cloud with fewer than 100 usable points or fewer than 25% usable. Nonfinite, all-zero and out-of-range coordinates (any absolute coordinate at least 10,000 m) are discarded.
- If no publisher is discovered, check the driver, domain and topic. For incompatible QoS, clear the reliable option. If the frame differs, check the header and transform upstream. A missing or old direct TF is a diagnostic only. It cannot certify a transform chain. A fresh driver state can appear alongside zero faults. Missing diagnostics do not prove loss of power.
- Tested with live SR18 data and a Velodyne recording published through ROS 2. A recording does not establish physical sensor compatibility. No USB reconnect, other vendor device or task accuracy claim is made by this download.

The code and generated example in this directory are provided under [MIT](LICENSE). ROS packages, drivers, hardware and third-party recordings retain their own terms. No recording is distributed here.
