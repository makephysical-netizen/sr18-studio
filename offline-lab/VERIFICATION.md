# Offline Lab 0.1.0 verification

I tested the public workflows with generated inputs. This is a hobby project. No sensor, manufacturer software, field recording, calibration or location is required for these checks. A passing exercise establishes the specific software behavior below.

## Reproduce the core checks

```sh
python3 -m unittest discover -s tests
python3 -m sr18_lab demo test-run
python3 -m sr18_lab grade lesson/estimated.csv lesson/reference.csv score
```

The suite covers 103 tests including invalid inputs, boundary cases, file protection and seeded trials. The browser comparison additionally used 601 input sets. Python and the browser agreed on 9,146 events, 19,329 uncertain intervals and per-track time accounting. The browser has smaller file limits than Python. The built-in eight-track exercise contains three duplicates, four entries, four exits, two through visits, one return and 2.2 track-seconds with uncertain occupancy. A crossing is scored only when the observation supports it.

A separate fixed-view PCD exercise generated two background scans and 17 observations of two moving patches. All four reference events matched. Removing the scan at entry produced two partial starts, no observed entries and two observed exits. The test suite checks merges, splits, reordered points, empty results, duplicate times and missing frames. The example has no object classes or identity model. This is a synthetic tracking exercise.

| Environment | What was checked |
| --- | --- |
| Apple silicon Mac, Python 3.9.6, 3.12.16 and 3.14.3 | Standard library tests, fresh virtual environments, offline wheel install, demo, 901-pose score and uninstall |
| Ubuntu 24.04.5 ARM64 virtual machine, Python 3.12.3 | Core tests, separate clean install, regeneration of the two loops, native Jazzy, ARM64 Docker build, simulator, Nav2 and desktop geometry tools |
| Separate Linux x86-64 machine, Ubuntu 24.04.5 container, Python 3.12.3 | Offline install with a temporary pip runner, score and uninstall, plus a fresh colcon build of the core ROS exercise in an existing Jazzy base |
| CVAT server 2.85.0 | Official Sly importer and exporter in an isolated test database, AMD64 container under emulation on ARM64 |

The Mac and the Ubuntu guest share hardware. The x86-64 test used a separate computer. There was no native Windows check of this package. The Python commands do not require a sensor SDK. The ROS source package, desktop programs and optional algorithms have independent prerequisites.

## ROS 2

On each of the native ARM64 guest, ARM64 container and separate x86-64 container, both replays produced seven clouds and 280 IMU messages. Both TF links were received. The composed Z offset was 0.47 m. MCAP bytes matched exactly on disk. Transport added three trailing alignment bytes per cloud and none per IMU. All point bytes and decoded fields matched. The temporary bag was removed after each check.

| Gazebo Harmonic and Jazzy | 5 Hz simulated | 10 Hz simulated |
| --- | --- | --- |
| Samples per cloud | 600 × 18 | 300 × 18 |
| Clouds checked | 9 | 9 |
| First interval | 198 ms | 98 ms |
| Median interval | 200 ms | 100 ms |
| Largest reference-surface residual | 10.51 mm | 21.49 mm |
| No return in last cloud | 8,227 slots | 4,114 slots |

The simulation checked ring order, angular spacing, timestamps, static TF and five surfaces. An early launch test reused an old publisher. The final launch checks for publishers, allows a waiting subscriber, refuses a second simulation on the same domain and was restarted at both rates. The 5 Hz graphical launch also published the expected cloud under a virtual display.

**Nav2 observation test.** The PointCloud2 and projected LaserScan paths each ran 56 steps. Both produced 14 seen targets, 24 expected clear observations, 6 misses and 12 stale states across silence, missing sectors or no returns. The six misses comprise four background-only proxies and two low-box observations without a ray in the height window. Measurements of the enabled paths used Nav2 costmap 1.3.14 and pointcloud_to_laserscan 2.0.2. These are constructed examples of what can fail. They do not estimate a real-world miss rate.

**Mark retention.** Two additional runs compared three paths across two distances and four probe conditions, for 48 rows. The PointCloud2 and LaserScan layers each retained all 12 marks during unknown observations. After valid farther returns they each cleared 4 of 4 marks. The first unmarked updates arrived 13–59 ms and 19–99 ms after the respective probes. With STVL 2.5.5 and a 0.60 s timer, all 16 marks expired 619–718 ms after the last target, including the 12 unknown probes. Expiry does not establish removal. See the [separate retention exercise](ros2/sr18_offline_lab/README.md#why-did-an-obstacle-mark-disappear).

## Survey and 3D exchange

- Six transformed controls were read back through PyQGIS 3.34.4 with zero coordinate difference. Ten coverage layers totalled 1,200 polygons. Area, status, row, column and missing differences were checked. There is no claimed geodetic reference.
- PDAL 2.10.2 and laspy 2.7.0 read the synthetic LAS files. CloudCompare 2.11.3 read the binary PLY files and exported XYZ. The largest difference on six controls was below 0.000001 m. Both 768-point surfaces matched exactly. This build lacked a LAS plugin.
- In the CloudCompare 2.5D Volume dialog, the two matched grids both returned 12.000 m² and 3.000 m³. The incomplete example returned 11.750 m² and 2.813 m³ in the dialog. The extra-layer example returned 2.991 and 2.989 m³. The lab refuses totals in both negative examples.
- The py4dgeo 1.2.1 M3C2 exercise used 672 core points. The repeat scan had no significant changes. The known changes produced 336 rises of 0.03 m and 336 falls of 0.01 m. A separate coverage gap left 60 unknown results. A probe checked both ends of the 0.24 m half-length cylinder. All 2,016 plotted cells matched their CSV positions and classes.
- Blender 5.1.0 imported the six controls and two 768-point clouds with one metre per unit. Maximum control difference was below 0.000001 m. This tests static geometry import and the instanced marker setup. No live renderer or stream recovery was tested.

## Scores and limitations

The supplied 901-pose lesson gives a positional APE RMSE of 0.006176 m and a one-second RPE RMSE of 0.000174 m. The fixed-input score agreed within 1e-9 across the test environments. Last digits can vary with math libraries. The two separate 180-second plane runs had positional APE RMSEs of 0.00618 and 0.00730 m. Both wall-span errors were below 0.001 m on this geometry. Frame 799 of run A reached the iteration limit and remains in the score. The same condition appeared in the ARM64 guest.

The optional KISS-ICP 1.3.0 comparison on these synthetic, slow-turning scans produced positional APE RMSEs of 2.975 and 3.040 m despite an end displacement under 0.18 m for each. Keep both results. This is a controlled failure example with a chosen parameter set. It does not predict the performance of either method on a physical LiDAR.

The CVAT backend re-export preserved 10 frame associations, 4,030 ordered points, 10 ordinary labels, 4 ignore labels and 112 corners. A labels-only export was checked separately. This evaluates a data format, without an image stream or a browser-based annotation session.

The motion fixture recovered a known +15 ms offset. The camera check matched 88 in-frame points out of 96, with separate static and moving holdouts. Reversed time offsets, wrong units, an invalid transform direction, reflected axes and changed geometry were rejected or flagged. The visibility exercise separated 6 unknown trials from 50 misses in 120 constructed observations. Two stem sections passed the exercise and four were withheld. None of these demonstrations determines actual axis signs, hardware modes, registration accuracy, crop or tree measurement performance, or fitness for navigation.

[Commands and installation](README.md) · [Data and code licences](NOTICE.txt)

