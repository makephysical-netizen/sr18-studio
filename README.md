# SR18 Studio

Explore a LiDAR scan, test a counting rule or check your own CSV. I built these independent tools for the Benewake SR18 and for anyone working with point clouds.

**[Open Studio](https://makephysical-netizen.github.io/sr18-studio/)** · [Try a real scan](https://makephysical-netizen.github.io/sr18-studio/real-scans/) · [Use your CSV](https://makephysical-netizen.github.io/sr18-studio/checks/) · [Download six demos](https://makephysical-netizen.github.io/sr18-studio/apps/six-lidar-labs-1.2.zip) · [Connect an SR18](https://makephysical-netizen.github.io/sr18-studio/connect/)

[![Two pallets, one occupied bay. On the left is the model. On the right are points sampled from its surfaces.](docs/apps/show/bays.jpg)](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse-bay-occupancy.html#t=5.0&p=2)

**Two pallets. Why does only one count?** [Pause at 5 seconds](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse-bay-occupancy.html#t=5.0&p=2). Bay A has held its load for 4 seconds, B for 1. Change **Minimum time** from **2** to **0.5**. Now both qualify.

*Illustration from a 3D model and its sampled surfaces. The simulation uses timed observations. [How the figures were made](docs/apps/NOTICE.txt).*

## Six examples you can run

Choose a picture to open a specific moment. Try the controls without a sensor or an account. Each example uses synthetic data.

| **[Count entries and exits](https://makephysical-netizen.github.io/sr18-studio/apps/lidar-people-counting.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/people.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/retail-footfall.html) | **[Measure pallet dwell time](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse-bay-occupancy.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/pallet-bay-dwell.html) |
| :--- | :--- |
| [![A simulated visitor crosses into the store. The counter shows one entry.](docs/apps/people.png)](https://makephysical-netizen.github.io/sr18-studio/apps/lidar-people-counting.html#t=10.0&p=0) | [![Two simulated pallets at 5 seconds. One has met the two-second rule.](docs/apps/warehouse.png)](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse-bay-occupancy.html#t=5.0&p=2) |
| **[Find a 49 cm route error](https://makephysical-netizen.github.io/sr18-studio/apps/robot-loop-closure.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/robotics.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/slam-heading-error.html) | **[Measure a change in volume](https://makephysical-netizen.github.io/sr18-studio/apps/stockpile-volume.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/measurement.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/aggregate-stockpile-volume.html) |
| [![The rotated path misses the corner despite sharing the start point.](docs/apps/robotics.png)](https://makephysical-netizen.github.io/sr18-studio/apps/robot-loop-closure.html#t=5.0&p=5) | [![The pile gains 1.02 cubic metres. The original profile is dashed.](docs/apps/measurement.png)](https://makephysical-netizen.github.io/sr18-studio/apps/stockpile-volume.html#t=10.0&p=1.3) |
| **[Count vehicles by lane](https://makephysical-netizen.github.io/sr18-studio/apps/traffic-counting.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/traffic.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/two-lane-vehicle-counts.html) | **[Review a zone visit](https://makephysical-netizen.github.io/sr18-studio/apps/zone-dwell-time.html)** · [CSV](https://makephysical-netizen.github.io/sr18-studio/apps/safety.csv) · [Python](https://makephysical-netizen.github.io/sr18-studio/cases/zone-dwell-events.html) |
| [![A virtual gate registers the first car. A second car approaches from the other side.](docs/apps/traffic.png)](https://makephysical-netizen.github.io/sr18-studio/apps/traffic-counting.html#t=2.0&p=0) | [![A simulated track has spent three seconds in the zone. One event was recorded.](docs/apps/safety.png)](https://makephysical-netizen.github.io/sr18-studio/apps/zone-dwell-time.html#t=5.0&p=3) |

[All six demos and short videos](https://makephysical-netizen.github.io/sr18-studio/apps/) · [Choose by picture](https://makephysical-netizen.github.io/sr18-studio/#applications) · [Follow new examples](https://makephysical-netizen.github.io/sr18-studio/#follow)

**Offline** — Extract [Labs 1.2](https://makephysical-netizen.github.io/sr18-studio/apps/six-lidar-labs-1.2.zip) and open `index.html`. Each task includes its own 10-second dataset, controls, a walkthrough and a CSV export.

## Inspect a real scan

[![The highlighted sector of a real Velodyne scan contains 66 returns before filtering and none after.](docs/tour/sector.jpg)](https://makephysical-netizen.github.io/sr18-studio/real-scans/)

[Open scan 04](https://makephysical-netizen.github.io/sr18-studio/real-scans/). Select **|z| ≤ 0.5** to hide all 66 returns in the highlighted sector. Select **All heights** to bring them back. The sensor never moved.

*Velodyne VLP-16 · KUCL, Kang & Doh · [Source, CC BY 4.0 and changes](docs/tour/NOTICE.txt) · [Watch the 24-second example](https://makephysical-netizen.github.io/sr18-studio/#real-scan)*

### Try nine short experiments

[Is that second track a reflection?](https://makephysical-netizen.github.io/sr18-studio/notes/glass.html) Start with the simulated glass panel. Change the tolerance from 8 cm to 1 cm and check which target stays visible. [See all nine experiments](https://makephysical-netizen.github.io/sr18-studio/notes/) · [Download the videos and interactive pages](https://makephysical-netizen.github.io/sr18-studio/notes/field-notes-1.1.zip).

## Six LiDAR checks you can run in a browser

[Open a CSV](https://makephysical-netizen.github.io/sr18-studio/checks/) or pick a short example below. **Run these rows** uses the displayed values. **Download these rows** saves them for inspection. If the names or units differ in your own file, use **Match your columns**.

| Task | Small input | Python example |
| --- | --- | --- |
| [Count entries and exits](https://makephysical-netizen.github.io/sr18-studio/checks/doorway-counts.html) | [3 rows](https://makephysical-netizen.github.io/sr18-studio/checks/doorway-counts.html#first-csv) | [supervision](https://makephysical-netizen.github.io/sr18-studio/cases/retail-footfall.html#experiment) |
| [Measure pallet dwell time](https://makephysical-netizen.github.io/sr18-studio/checks/pallet-bays.html) | [4 rows](https://makephysical-netizen.github.io/sr18-studio/checks/pallet-bays.html#first-csv) | [SQLite](https://makephysical-netizen.github.io/sr18-studio/cases/pallet-bay-dwell.html#experiment) |
| [Find a 49 cm route error](https://makephysical-netizen.github.io/sr18-studio/checks/route-error.html) | [3 rows](https://makephysical-netizen.github.io/sr18-studio/checks/route-error.html#first-csv) | [Open3D](https://makephysical-netizen.github.io/sr18-studio/cases/slam-heading-error.html#experiment) |
| [Measure a change in volume](https://makephysical-netizen.github.io/sr18-studio/checks/volume-change.html) | [3 rows](https://makephysical-netizen.github.io/sr18-studio/checks/volume-change.html#first-csv) | [PyVista](https://makephysical-netizen.github.io/sr18-studio/cases/aggregate-stockpile-volume.html#experiment) |
| [Count vehicles by lane](https://makephysical-netizen.github.io/sr18-studio/checks/lane-counts.html) | [3 rows](https://makephysical-netizen.github.io/sr18-studio/checks/lane-counts.html#first-csv) | [Norfair](https://makephysical-netizen.github.io/sr18-studio/cases/two-lane-vehicle-counts.html#experiment) |
| [Review a zone visit](https://makephysical-netizen.github.io/sr18-studio/checks/zone-events.html) | [5 rows](https://makephysical-netizen.github.io/sr18-studio/checks/zone-events.html#first-csv) | [GeoPandas](https://makephysical-netizen.github.io/sr18-studio/cases/zone-dwell-events.html#experiment) |

[Single HTML tool, 210 KiB](https://github.com/makephysical-netizen/sr18-studio/releases/download/quick-checks-v1.0.0/SR18-Checks.html) · [ZIP with sample inputs and expected results](https://github.com/makephysical-netizen/sr18-studio/releases/download/quick-checks-v1.0.0/SR18-Quick-Checks.zip) · [Version and checksums](https://github.com/makephysical-netizen/sr18-studio/releases/tag/quick-checks-v1.0.0)

<details>
<summary>Compare an export, share a result or reproduce a case</summary>

Extract the CSV tool ZIP and open `START.html`. Compare **Export result CSV** with the corresponding file in `samples/`. The short robot CSV illustrates a 5 cm offset. The full rotated route reaches 49 cm.

In a demo, open **Share this moment** below the scene. **Copy replay link** saves the time and setting. **Copy with results** adds the values and data row. At 5 seconds that is row 51, excluding the header.

[Compare 18 variations](https://makephysical-netizen.github.io/sr18-studio/cases/) · [Download the Python cases and videos](https://github.com/makephysical-netizen/sr18-studio/releases/download/industry-cases-v1.1.1/SR18-Cases-1.1.1.zip) · [Case feedback](https://github.com/makephysical-netizen/sr18-studio/issues/new?template=case_feedback.yml)

</details>

## Connect a sensor or open a recording

| What you have | Recommended first step | What to look for |
| --- | --- | --- |
| SR18 and USB to RS-485 | [Check the adapter and data path](https://makephysical-netizen.github.io/sr18-studio/connect/) | A port alone does not confirm a live scan. |
| ROS 2 PointCloud2 topic | [Run the local reader](https://makephysical-netizen.github.io/sr18-studio/live-ros2/) | Verify frame, rate and mounting, then preview a zone. |
| PCD files | [Replay a timestamped sequence](https://makephysical-netizen.github.io/sr18-studio/replay/) | Compare scan order and timing. |
| RAW or ROS 2 MCAP | [Check for frame and IMU gaps](https://makephysical-netizen.github.io/sr18-studio/quality.html) · [Convert to PCD or CSV](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html) | Check which fields survive a round trip. |
| No hardware | [Try a doorway crossing](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html?app=people) | Click **Load synthetic evidence**, then **Preview doorway layout**. |

[Open a PCD](https://makephysical-netizen.github.io/sr18-studio/scan-check/) · [Browse all tasks](https://makephysical-netizen.github.io/sr18-studio/start.html) · [Review reflection filtering](docs/reflection/backend/) · [Compare Indoor and Smart](https://makephysical-netizen.github.io/sr18-studio/reflection/)

**Use limits.** These simulations explain rules applied to supplied tracks and readings. Live input requires a separate ROS 2 driver. Scene labels and reflection filters are experimental. Do not use these examples for safety functions or vehicle control. This personal project is independent of the manufacturer.

[Ask a question](https://github.com/makephysical-netizen/sr18-studio/discussions/6) · [Report a problem](https://github.com/makephysical-netizen/sr18-studio/issues/new/choose) · [Exercise feed](https://makephysical-netizen.github.io/sr18-studio/updates.xml) · [Release feed](https://github.com/makephysical-netizen/sr18-studio/releases.atom)

GitHub replies are public and require sign-in. Please use a public sample and leave private recordings and site details out of the thread.

<details>
<summary>More downloads and previous versions</summary>

- [Nine 18-second LiDAR experiments](https://makephysical-netizen.github.io/sr18-studio/notes/) · [Field Notes ZIP 1.1](https://makephysical-netizen.github.io/sr18-studio/notes/field-notes-1.1.zip) · [Original ZIP 1.0](https://github.com/makephysical-netizen/sr18-studio/releases/download/field-notes-v1.0/SR18-Field-Notes-02-10.zip). Eight simulations and one real KUCL scan with a transformed copy.
- [Studio offline 1.0](https://github.com/makephysical-netizen/sr18-studio/releases/download/studio-offline-v1.0/SR18-Studio-Offline-1.0.zip). Extract and open `START.html` for five PCDs and the original labs. This archive excludes the Mac installer, driver and vendor SDK.
- [Previous labs 1.1](https://makephysical-netizen.github.io/sr18-studio/apps/six-lidar-labs-1.1.zip) · [CSV checks overview](docs/apps/six-checks.png).
- [Reflection filters in Python](https://makephysical-netizen.github.io/sr18-studio/reflection/reflection-python.zip) · [JavaScript and PCD lab](https://makephysical-netizen.github.io/sr18-studio/reflection/reflection-lab.zip). Review the filtered regions before using the data.

</details>

<details>
<summary>More tools, installation notes, sample licenses and older previews</summary>

## [Find doorway, aisle, rack, person and vehicle candidates in LiDAR point clouds](https://makephysical-netizen.github.io/sr18-studio/live-ros2/)

[Try scene evidence, motion trails and 12 templates](https://makephysical-netizen.github.io/sr18-studio/live-ros2/draw.html) · [Download the local reader](https://github.com/makephysical-netizen/sr18-studio/releases/download/live-ros2-v0.5.0/live-ros2.zip) · [Run the no-hardware example](live-ros2/). Discover LiDAR publishers, set the mount, convert axes and units, estimate floor height and edit regions on ROS 2 Jazzy. View six geometric checks in your browser.

## [Trace a LiDAR drive from PCD files](https://makephysical-netizen.github.io/sr18-studio/vehicle-path/)

[Try a synthetic loop](https://makephysical-netizen.github.io/sr18-studio/vehicle-path/) · [Download the Python kit](https://github.com/makephysical-netizen/sr18-studio/releases/download/vehicle-path-v0.1.0/vehicle-path.zip) · [Check the format and limits](vehicle-path/). Compare raw and corrected relative paths, then export CSV, SVG and a planar PLY overlay.

## [Replay timestamped LiDAR scans](https://makephysical-netizen.github.io/sr18-studio/replay/)

[Try six local checks](https://makephysical-netizen.github.io/sr18-studio/replay/) · [Open a ROS 2 MCAP or PCD sequence](https://makephysical-netizen.github.io/sr18-studio/replay/guide.html) · [Get the offline ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/sequence-v0.1.0/sequence.zip). Step through a recording, spot gaps and export zone transitions. Start with the built-in example.

## [Find gaps and measure a region in your own LiDAR PCD](https://makephysical-netizen.github.io/sr18-studio/scan-check/)

[Open Scan Check](https://makephysical-netizen.github.io/sr18-studio/scan-check/) · [Watch 24 seconds](https://makephysical-netizen.github.io/sr18-studio/scan-check/scan.mp4) · [Download offline HTML + Python](https://github.com/makephysical-netizen/sr18-studio/releases/download/scan-check-v0.1.0/scan-check.zip). Try a real Velodyne VLP-16 example or open an SR18 scan. Files stay on your device. Export a report and replay the measurement.

## [Where did 66 LiDAR returns go?](https://makephysical-netizen.github.io/sr18-studio/real-scans/)

[Explore five real indoor scans](https://makephysical-netizen.github.io/sr18-studio/real-scans/) · [Download the PCDs, video and Python check](https://github.com/makephysical-netizen/sr18-studio/releases/download/real-scans-v1.0.0/kucl-sector-check.zip). Compare 180 sectors at two height settings. These are separate Velodyne VLP-16 captures from [KUCL v1.0](https://doi.org/10.5281/zenodo.2640062) by Jaehyeon Kang and Nakju Lett Doh, converted to PCD under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [attribution and changes](https://makephysical-netizen.github.io/sr18-studio/real-scans/NOTICE.txt). Use your own SR18 PCD to repeat the check.

**[Check your own PCD sequence](https://makephysical-netizen.github.io/sr18-studio/field/)** · [Get the Python kit, 50 synthetic frames and six videos](https://github.com/makephysical-netizen/sr18-studio/releases/download/field-checks-v0.1.0/sr18-field-checks.zip) · [Discuss field issues](https://github.com/makephysical-netizen/sr18-studio/discussions)

## [Six LiDAR industry cases with Python and CSV](https://makephysical-netizen.github.io/sr18-studio/cases/)

[Download all six cases, videos and both gap exercises · 4.3 MiB](https://github.com/makephysical-netizen/sr18-studio/releases/download/industry-cases-v1.1.1/SR18-Cases-1.1.1.zip). Extract the ZIP and open `START.html`. Try the 18 comparisons in a browser and save a sample as CSV. Python is optional. Each page lists its tested library and version. The inputs are synthetic. [Earlier casebook](https://github.com/makephysical-netizen/sr18-studio/releases/tag/industry-cases-v1.0.0).

| Industry | Question | Sample result |
| --- | --- | --- |
| [Retail analytics](https://makephysical-netizen.github.io/sr18-studio/cases/retail-footfall.html) | One shopper, two crossings. How many visits? | 1 entry · 1 exit |
| [Warehouse operations](https://makephysical-netizen.github.io/sr18-studio/cases/pallet-bay-dwell.html) | Did a pallet stay, or just pass through? | 1 occupied bay at 5 s |
| [Mobile robotics](https://makephysical-netizen.github.io/sr18-studio/cases/slam-heading-error.html) | The robot came home. Is the map aligned? | 0.49 m peak error |
| [Aggregates and bulk materials](https://makephysical-netizen.github.io/sr18-studio/cases/aggregate-stockpile-volume.html) | How much aggregate arrived between scans? | +1.02 m³ |
| [Transport analytics](https://makephysical-netizen.github.io/sr18-studio/cases/two-lane-vehicle-counts.html) | Four crossings. Which lane carried more traffic? | 3 in lane 1 · 1 in lane 2 |
| [Facilities monitoring](https://makephysical-netizen.github.io/sr18-studio/cases/zone-dwell-events.html) | When should a visit become a dwell event? | 1 event at 5 s |

**Both bays show a return. Why does the display say zero?** [Open the warehouse telemetry example](https://makephysical-netizen.github.io/sr18-studio/cases/pallet-bay-dwell.html#bay-telemetry) or [download the sample messages and offline guide](https://github.com/makephysical-netizen/sr18-studio/releases/download/industry-cases-v1.1.1/SR18-Bay-States-1.0.zip). These simulated updates are designed for testing a dashboard.

**What if a vehicle turns back during a data gap?** [Compare five Norfair runs](https://makephysical-netizen.github.io/sr18-studio/cases/two-lane-vehicle-counts.html#crossing-evidence). One prediction crosses the line in two very different situations. See why three counted passes stay at three. [Offline comparison, CSV and Python tests](https://github.com/makephysical-netizen/sr18-studio/releases/download/industry-cases-v1.1.1/SR18-Traffic-Gaps-1.0.zip). This supplement uses synthetic tracks.

**[Try six LiDAR applications](https://makephysical-netizen.github.io/sr18-studio/apps/)** · [Download all six for offline use](https://makephysical-netizen.github.io/sr18-studio/apps/six-lidar-labs-1.2.zip) · [Checksums](https://makephysical-netizen.github.io/sr18-studio/apps/SHA256SUMS.txt)

Run an interactive exercise in a browser, watch the short video or change one parameter and export a CSV. These simplified examples use synthetic tracks and shapes. They require no sensor or installation.

| Replay a specific moment | Result at that moment |
| --- | --- |
| [Count doorway crossings](https://makephysical-netizen.github.io/sr18-studio/apps/lidar-people-counting.html#t=10.0&p=0) | One entry and one exit |
| [Check pallet occupancy](https://makephysical-netizen.github.io/sr18-studio/apps/warehouse-bay-occupancy.html#t=5.0&p=2) | Only bay A qualifies at 5 s |
| [Check robot loop closure](https://makephysical-netizen.github.io/sr18-studio/apps/robot-loop-closure.html#t=5.0&p=5) | The far corner misses by 0.49 m. Select **Show result** to see the endpoint match. |
| [Measure stockpile change](https://makephysical-netizen.github.io/sr18-studio/apps/stockpile-volume.html#t=10.0&p=1.3) | A gain of 1.02 m³ |
| [Count vehicles in two lanes](https://makephysical-netizen.github.io/sr18-studio/apps/traffic-counting.html#t=2.0&p=0) | One crossing in lane 1 at 14.4 km/h. Select **Show result** to see all four crossings. |
| [Review a zone dwell event](https://makephysical-netizen.github.io/sr18-studio/apps/zone-dwell-time.html#t=5.0&p=3) | A dwell event at 5 s |

**[Choose a task by file or tool](https://makephysical-netizen.github.io/sr18-studio/start.html)** · [Rotate a 3D sample](https://makephysical-netizen.github.io/sr18-studio/#cloud) · [Get the developer kit](#sr18-studio-developer-kit-010)

**A scan is missing a slice, but the CRC count is zero.** [Try the angle probe at 50°](https://makephysical-netizen.github.io/sr18-studio/scan-gaps.html). Two consecutive packets in the example are 10.8° apart. Check the 17 missing steps, then open your own Capture Quality RAW report locally.

| I want to… | Start here | Check the example |
| --- | --- | --- |
| Measure a PCD region | [PCD Region](#measure-a-region-in-a-point-cloud) | 847 returns, nearest range 1.5 m |
| Check mounting height and blind spots | [Mount Planner](https://makephysical-netizen.github.io/sr18-studio/mount-planner.html) | Compare the beam paths at a 20 cm box |
| Convert MCAP to PCD or CSV | [Point Cloud Roundtrip](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html) | 1,728 points and 18 rings in frame one |
| Count zone visits | [Offline Lab](https://makephysical-netizen.github.io/sr18-studio/offline-lab.html) | Four entries and four exits |
| Try ROS 2 without hardware | [Gazebo](https://makephysical-netizen.github.io/sr18-studio/start.html#gazebo) · [Nav2](https://makephysical-netizen.github.io/sr18-studio/start.html#nav2) | Compare simulated rates or retained obstacle marks |
| Measure a ROS 2 map | [Room Map](https://makephysical-netizen.github.io/sr18-studio/room-map.html) · [ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/room-map-v0.1.0/SR18_Room_Map_0.1.0.zip) | Compare SLAM Toolbox wall spacing with the PGM image size |
| Measure or label a scene | [PCD to LAS](https://makephysical-netizen.github.io/sr18-studio/start.html#las) · [Volume and QGIS](https://makephysical-netizen.github.io/sr18-studio/start.html#volume) · [CVAT](https://makephysical-netizen.github.io/sr18-studio/start.html#cvat) | Check a known shape, then change one input |

**Which seven-frame sample?** The [Developer Kit](https://makephysical-netizen.github.io/sr18-studio/start.html#ros2) has 75,600 points and no IMU messages. The [Offline Lab ROS 2 example](https://makephysical-netizen.github.io/sr18-studio/start.html#jazzy) has 12,096 points and 280 IMU messages. [Check a recording](https://makephysical-netizen.github.io/sr18-studio/quality.html) before comparing results.

**[Try the point cloud in your browser](https://makephysical-netizen.github.io/sr18-studio/)**. Drag to orbit, scrub through seven synthetic frames, or download the current frame as a binary PCD. The demo runs without hardware or an app install.

The Apple silicon Mac app is currently a local preview. The native viewer uses the Benewake SDK to view live point clouds, replay RAW and PCD recordings, and export frames as PCD or CSV. A publicly downloadable installer is pending Developer ID signing, notarization, and redistribution clearance. Follow this repository for updates.

## Follow a workflow

Paste the [exercise feed (RSS)](https://makephysical-netizen.github.io/sr18-studio/updates.xml) into your reader. Each item links to an interactive page and has two categories, the application and the type of exercise. For example, filter for **Warehouse occupancy** to compare two pallet bays, check a four-row CSV and investigate missing readings. To follow published downloads, use the [GitHub release feed (Atom)](https://github.com/makephysical-netizen/sr18-studio/releases.atom).

## Work with LiDAR data without a sensor

### Measure a room with ROS 2 and SLAM Toolbox

[Inspect a map in the browser](https://makephysical-netizen.github.io/sr18-studio/room-map.html) · [Download Room Map 0.1.0](https://github.com/makephysical-netizen/sr18-studio/releases/download/room-map-v0.1.0/SR18_Room_Map_0.1.0.zip) · [Python and ROS 2 instructions](room-map/README.md) · [Release](https://github.com/makephysical-netizen/sr18-studio/releases/tag/room-map-v0.1.0)

Can you measure a room when two walls are missing? Compare six synthetic occupancy grids or open a local PGM. The example projects 3D clouds to LaserScan, builds a map with SLAM Toolbox and checks the exported image and YAML through Nav2 Map Server. Try ideal odometry, a 12 cm drift and a case with too little evidence.

### Count visits and try other offline examples

**[Count zone crossings in your browser](https://makephysical-netizen.github.io/sr18-studio/offline-lab.html)** · **[Download Offline Lab 0.1.0 (ZIP)](https://github.com/makephysical-netizen/sr18-studio/releases/download/offline-lab-v0.1.0/SR18_Offline_Lab_0.1.0.zip)** · [Python wheel](https://github.com/makephysical-netizen/sr18-studio/releases/download/offline-lab-v0.1.0/sr18_offline_lab-0.1.0-py3-none-any.whl) · [Test record](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#verification)

Try eight anonymous tracks. One jumps straight across the zone. Another disappears inside. See which entries and exits the data supports, then export the events and uncertain intervals as CSV.

For the full lab, unzip the kit and run `python3 -m sr18_lab demo my-run` from its root. The core tools use Python 3.9 or later with no additional packages. Expect 8 matched events, a 3 m³ reference box and 10 labelled point clouds.

- [From fixed-view PCD files to zone counts](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#start-start-with-a-fixed-pcd-sequence). Generate a small scan sequence, remove the crossing frame and compare the surviving events.
- [Replay ROS 2 Jazzy MCAP and check TF](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#ros). Explore the optional Gazebo Harmonic scene and compare two Nav2 obstacle inputs.
- [Convert local PCD geometry to LAS, PLY and GeoPackage](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#survey). Measure a known volume in CloudCompare or open a coverage mask in QGIS.
- [Score a LiDAR odometry loop or check CVAT cuboids](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#learning). Try a known failure and inspect the residuals.
- [Check IMU timing, camera projections and repeat observations](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#evidence). The inputs are synthetic. Hardware calibration and field validation remain separate.

See the [source and licences](offline-lab/README.md) and [versioned release](https://github.com/makephysical-netizen/sr18-studio/releases/tag/offline-lab-v0.1.0). The package includes no manufacturer software or field recording.

## Check LiDAR mounting height and blind spots

**[Open the SR18 Mount Planner](https://makephysical-netizen.github.io/sr18-studio/mount-planner.html)** · [Offline app and Python kit](https://github.com/makephysical-netizen/sr18-studio/releases/download/mount-planner-v0.1.0/SR18_Mount_Planner_0.1.0.zip) · [Source and field guide](mount-planner/) · [SHA-256](https://github.com/makephysical-netizen/sr18-studio/releases/download/mount-planner-v0.1.0/SR18_Mount_Planner_0.1.0.zip.sha256)

Can a 20 cm box sit under the lowest beam? Put it 1.2 m away, tilt the sensor or add a post. The side view and 360° map show which paths reach the box. Select **Try sample PCD** to see how a missing sector differs from a recorded zero range. The example uses fictional beam spacing.

To check your own setup, load a beam table and a PCD in sensor coordinates. Extended PCDs can also supply an estimated profile. Use separate measurements to verify the actual installation. The Python tools run offline on 3.9+ with the standard library.

## Convert ROS 2 MCAP to PCD and CSV

**[Download Point Cloud Roundtrip 0.1.0 (ZIP)](https://github.com/makephysical-netizen/sr18-studio/releases/download/point-cloud-roundtrip-v0.1.0/SR18_Point_Cloud_Roundtrip_0.1.0.zip)** · [Check a PCD header in your browser](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html#check) · [Python source, field map and examples](point-cloud-roundtrip/) · [SHA-256](https://github.com/makephysical-netizen/sr18-studio/releases/download/point-cloud-roundtrip-v0.1.0/SR18_Point_Cloud_Roundtrip_0.1.0.zip.sha256)

**Missing ring or point timestamps after a LiDAR export?** Inspect a ROS 2 PointCloud2 bag, extract a PCD or CSV per frame and rebuild the messages from either set of files. Keep the manifest and companion data to restore IMU, TF, frame IDs, log time and publish time. Ordinary XYZI files alone cannot recover absent fields.

From the extracted ZIP on macOS or Linux, try both paths on seven synthetic scans.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python roundtrip.py demo -o demo
```

Expect **7 frames, 12,096 points and two MATCH lines**. This small [MCAP sample](https://github.com/makephysical-netizen/sr18-studio/releases/download/point-cloud-roundtrip-v0.1.0/sr18-roundtrip-demo.mcap) is independent of the 10,800-point frames in the browser demo. [Check playback speed in ROS 2 Jazzy](point-cloud-roundtrip/ros2/check_playback.py) · [RViz2 view and launcher](point-cloud-roundtrip/ros2/) · [Release and wheel](https://github.com/makephysical-netizen/sr18-studio/releases/tag/point-cloud-roundtrip-v0.1.0).

For SR18 RAW to MCAP, use the optional bridge with an authorized local decoder. For a standalone PCD to CSV conversion, use `python roundtrip.py convert samples/studio.pcd -o frame.csv` and keep its `.csv.sr18.json` sidecar. The [field map](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html#matrix) explains timestamp units and channel handling.

## Check a LiDAR recording for dropped frames and IMU gaps

**[Download SR18 Capture Quality 0.1.0 (ZIP)](https://github.com/makephysical-netizen/sr18-studio/releases/download/capture-quality-v0.1.0/SR18_Capture_Quality_0.1.0.zip)** · [How to read a report](https://makephysical-netizen.github.io/sr18-studio/quality.html) · [SHA-256](https://github.com/makephysical-netizen/sr18-studio/releases/download/capture-quality-v0.1.0/SR18_Capture_Quality_0.1.0.zip.sha256)

**[See the sample report](https://makephysical-netizen.github.io/sr18-studio/quality-report-en.html)** · [Expected JSON](https://makephysical-netizen.github.io/sr18-studio/quality-expected.json) · [JSON Schema](https://makephysical-netizen.github.io/sr18-studio/quality-schema.json). You can inspect the result in a browser before installing anything.

**Zero CRC errors, but a slice of the scan is missing?** Check SR18 RAW packet sequences and azimuth steps, or look for timestamp jumps in ROS 2 (ROS2) MCAP recordings with PointCloud2 and Imu. Run locally with Python 3.9+. No sensor, account or SDK is needed for the demo.

```sh
python3 -ISB check.py --demo --out demo
```

Open `demo/index.html`. The synthetic example has 17 missing steps, 1 IMU gap and 0 boundary CRC rejects. For your own file, try `python3 -ISB check.py scan.mcap --out report`. A missing counter reads as unknown. The ZIP includes the Python source, offline wheel and tests. [Installable Python wheel](https://github.com/makephysical-netizen/sr18-studio/releases/download/capture-quality-v0.1.0/sr18_capture_quality-0.1.0-py3-none-any.whl#sha256=78c5dc9de951203c5b688052fe010cba94f892ad488fc7d6e62f9618d27e1766) · [Release notes and limits](https://github.com/makephysical-netizen/sr18-studio/releases/tag/capture-quality-v0.1.0).

### Check ROS 2 MCAP data quality with your own topics

[Build a command for your ROS 2 bag](https://makephysical-netizen.github.io/sr18-studio/ros2-mcap.html#own)

Start with the [seven-frame MCAP](https://makephysical-netizen.github.io/sr18-studio/sr18-synthetic-bag.mcap) from the [Developer Kit](https://github.com/makephysical-netizen/sr18-studio/releases/tag/developer-kit-v0.1.0). Put it beside `check.py`. Run `python3 -ISB check.py sr18-synthetic-bag.mcap --out sample-report` and open `sample-report/index.html`. Expect 75,600 points and no IMU messages. The `limited` verdict and `imu.missing` are intentional. [Expected JSON](https://makephysical-netizen.github.io/sr18-studio/ros2-mcap-expected.json) · [MCAP SHA-256](https://makephysical-netizen.github.io/sr18-studio/sr18-synthetic-bag.mcap.sha256). Synthetic points and static transform by makephysical-netizen under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

When investigating LiDAR packet loss or missing points, compare message header time with recorded time. A pause in the recorder alone cannot establish device loss. Check independent receiver counters or the RAW stream when available.

If you cloned the repository, run `cd capture-quality` first. Try the demo above or run `python3 -ISB verify.py` for 50 offline tests. For a Python project, install the wheel in a virtual environment. The same API accepts a finalized `.raw` or `.mcap` file.

```python
from sr18_quality import check_file

report = check_file("scan.mcap")
print(report["verdict"], report["findings"])
if report["complete"]:
    print(report["groups"]["imu"]["values"].get("long_intervals"))
```

[Browse the source and tests](https://github.com/makephysical-netizen/sr18-studio/tree/main/capture-quality) · [Quick reference for developers](https://makephysical-netizen.github.io/sr18-studio/llms.txt). Keep recordings and personal identifiers out of public issues.

## Measure a region in a point cloud

[Download SR18 PCD Region 0.1.0 (ZIP)](https://github.com/makephysical-netizen/sr18-studio/releases/download/pcd-region-v0.1.0/SR18_PCD_Region_0.1.0.zip) · [SHA-256](https://github.com/makephysical-netizen/sr18-studio/releases/download/pcd-region-v0.1.0/SR18_PCD_Region_0.1.0.zip.sha256) · [Release notes](https://github.com/makephysical-netizen/sr18-studio/releases/tag/pcd-region-v0.1.0)

**How close is the nearest point inside a box?** Extract the ZIP and open `Measure.html`. Drag a box in the top and side views. On the included synthetic frame, the default box contains **847 returns**. The closest one is **1.5 m** from the file origin. Switch between the 4-field Web PCD and the 7-field Viewer-style PCD to check that both give the same answer.

Try it with a binary PCD from your own SR18. The tool runs locally. No sensor, account or app installation is needed. An empty box means the distance is unknown.

For Python 3.9+, run these commands from the extracted folder to check the files and move the crop box to +Y.

```sh
python3 -ISB verify.py
python3 -ISB region.py samples/4-field.pcd --box -0.5 0.5 0.5 2.5 -0.1 0.4
```

Expect 572 returns and 1.62268 m. The ZIP includes an optional offline wheel, expected JSON and a guide. Tools and original text use MIT. The synthetic data and sample results use CC BY 4.0. See `NOTICE.txt` for credit and changes.

## SR18 Studio Developer Kit 0.1.0

> Legacy developer sample. Use its offline Python and MCAP examples. Do not start here for a direct USB connection or expect the bundled node to build with public SDK 2.1.7.

[Download the Developer Kit (ZIP)](https://github.com/makephysical-netizen/sr18-studio/releases/download/developer-kit-v0.1.0/SR18_Studio_Developer_Kit_0.1.0.zip) · [Release notes and checksum](https://github.com/makephysical-netizen/sr18-studio/releases/tag/developer-kit-v0.1.0)

Try the Python CLI and ROS 2 Jazzy (ROS2) playback with the included synthetic MCAP recording. The ZIP includes a local wheel, Python and ROS 2 examples, and the Web App source. Open `Quick-Start.html` inside the extracted ZIP. Live USB capture requires a separately obtained compatible SDK. Kit code uses MIT and the synthetic data uses CC BY 4.0.

## Read a point cloud in Python

**[Download the developer sample ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/developer-sample-v0.1.0/SR18_Developer_Sample_0.1.0.zip)** with seven synthetic PCD frames, a Python reader, a data dictionary and checksums. Extract it and open a terminal in the extracted folder. With Python 3.9 or later, run:

```sh
python3 read_pcd.py sample/12_00_00_000.pcd
```

Expect 10,800 points across 18 channels. Add `--channel 7` to select 600 points.

The sample's Python reader and [generator](examples/make_pcd_timing_sample.py) are licensed under [MIT](https://opensource.org/license/mit). The seven original synthetic PCD files and their timing manifest are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the data to makephysical-netizen, link to the [source release](https://github.com/makephysical-netizen/sr18-studio/releases/tag/developer-sample-v0.1.0) and license, and indicate changes. The ZIP contains both notices. These terms cover the listed sample files. The macOS app, Benewake SDK, logos and hardware recordings are outside their scope.

## Reproduce the sample

With Python 3.9 or later, clone the repository and generate the same data shown in the browser demo. The script uses the Python standard library.

```sh
git clone https://github.com/makephysical-netizen/sr18-studio.git
cd sr18-studio
python3 examples/make_pcd_timing_sample.py timing-sample
```

Expect seven binary `.pcd` files with 10,800 points per frame and a `frame-times.txt` timing manifest. Use a fresh output directory to run it again.

## Test in the macOS preview

In SR18 Studio 1.6.4 on an Apple silicon Mac, choose **Open RAW / PCD…**, select the `timing-sample` folder itself, and click **Open**. The app should show **7** frames and **10,800** points in the current frame. Drag to orbit the cloud. Use **Next** to step or press **Play** to reach **7 / 7**. Enable **Loop** to return to frame 1 after frame 7. Use the same picker for an individual RAW or PCD file.

For scripted checks, you can launch Studio with the sample folder from the same Terminal directory. This command assumes Studio is installed in your user Applications folder.

```sh
open -n -a "$HOME/Applications/SR18 Studio.app" --args --pcd "$PWD/timing-sample"
```

The expected first-to-last duration is 9.6 seconds at 1×, 4.8 seconds at 2×, and 2.4 seconds at 4×, before app rendering and observation overhead. The filenames, file modification times, first point timestamps, and Studio timing manifest encode the same 1.2- and 2.0-second intervals.

## Choose a language

Click the globe **Language** button beside **Diagnostics**. The menu lists 22 languages by their native names and includes **Follow System**. You can also use **Language** in the macOS menu bar. Studio applies the selection immediately and remembers it. Some advanced diagnostics and device messages use English fallback.

## Connect a sensor

On an Apple silicon Mac with the Studio preview installed, connect the SR18 data adapter, select it under **Data RX**, keep **Listen only · no commands** selected, and choose **Connect and Listen**. Select **Diagnostics** if the adapter appears but no points or telemetry arrive. For hardware and SDK resources, see [Benewake SR18](https://github.com/BenewakeTechnology/SR18).

## Compatibility

Two-way RAW and PCD exchange was verified with Studio 1.6.2 and SR18_LIDAR_VIEW 2.2.3 in Parallels Windows 11 ARM. See [Compatibility](COMPATIBILITY.md) for the versions tested, reproduction steps, and playback speed differences.

## Share a result

[Share a result or a difficult step](https://makephysical-netizen.github.io/sr18-studio/start.html#feedback). A short description of what worked with your own input, approximate time and host tool helps me choose the next example. Use public sample steps and omit private files.

If you run into a problem or want support for a specific setup, [open an issue](https://github.com/makephysical-netizen/sr18-studio/issues/new/choose). Include the browser or Studio version, OS, input type, and the steps you tried. Remove local paths, device identifiers, and private capture details before sharing diagnostics.

</details>
