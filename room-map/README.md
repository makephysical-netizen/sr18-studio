# SR18 Room Map 0.1.0

**How big is this room?** One map is exactly 160 by 120 pixels at 5 cm per pixel. That works out to 8 by 6 metres, yet two walls are missing. Try the two maps in the viewer before trusting the image dimensions.

[Try the browser example](https://makephysical-netizen.github.io/sr18-studio/room-map.html) · [Download the ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/room-map-v0.1.0/SR18_Room_Map_0.1.0.zip) · [Checksums](https://github.com/makephysical-netizen/sr18-studio/releases/download/room-map-v0.1.0/SHA256SUMS.txt)

I made this as a hobby exercise for people learning to work with 3D LiDAR and ROS 2. All six examples use synthetic data. No sensor, vendor SDK, robot or account is required.

## Try it in a minute

1. Open the browser example or open `room-map.html` from the extracted ZIP. The map is already there. Select **Full room** and **5 Hz**. Check the red wall guides. Tap a cell or use the arrow keys.
2. Switch to **Missing walls**. The example should say **Cannot measure**. A grey cell is unknown. It cannot establish that a wall is absent or that a route is clear.
3. Select **Drift +12 cm**. Compare the error of the synthetic odometry with that of the mapped poses. Change the simulated rate to **10 Hz**.
4. Select **Save sample PGM**, then **Open local PGM** to load it again. Enter **0.05** metres per cell for these samples. The browser reads your file locally and makes no upload.

## Inspect your own PGM

Use one axis-aligned rectangular room. Check the matching map YAML for `resolution` in metres per cell, `negate: 0` and a trinary palette. A PGM alone carries no reliable metric scale. The viewer and the Python inspector use the lower-left grid cell as (0, 0). They do not transform coordinates into a global frame.

Use an 8-bit binary P5 image with maxval 255, 30 to 2,048 cells per side, a header up to 4 KiB and values 0 (occupied), 205 (unknown), 254 or 255 (free). Supported resolutions range from 0.000001 to 1 metre per cell. Arbitrary grayscale maps, rotated rooms and multiple rooms are outside this example.

From the extracted folder, with Python 3 and NumPy installed, run the following commands.

```sh
python3 -m unittest -v test_room
python3 inspect_room.py room-m5.pgm --resolution 0.05
```

The first command runs 16 geometry and image tests. The second uses the 5 Hz **Full room** download from the browser. Substitute your own path and scale. JSON output lists cell counts and, when supported, `spacing_m` in X and Y. An incomplete wall check returns a nonzero exit code and `measurement_error`. Invalid files fail before measurement.

## Rebuild the maps on ROS 2 Jazzy

Use a clean Ubuntu 24.04 environment with the [Jazzy apt repository](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) configured. These commands use the system Python. Use a separate local ROS domain with no running robots, custom discovery configuration or bridges. The example publishes synthetic point clouds and TF locally. It never publishes motion commands.

```bash
sudo apt update
sudo apt install ros-jazzy-ros-base ros-jazzy-rosbag2-storage-mcap \
  ros-jazzy-pointcloud-to-laserscan ros-jazzy-slam-toolbox \
  ros-jazzy-tf2-ros-py ros-jazzy-nav2-map-server python3-numpy python3-yaml
source /opt/ros/jazzy/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID=77
python3 -m unittest -v test_room test_jazzy
python3 map_room.py --hz 5 --out full5
python3 verify_map.py full5
python3 inspect_room.py full5/room.pgm --resolution 0.05
```

The suite runs 26 tests on Jazzy. Change 77 if that domain is busy. Each replay covers 16 seconds including both endpoints, plus startup time. Choose a new output folder for each run. Allow about 14 MB for each MCAP. The output includes the `input` bag, projection and mapper YAML, `poses.csv`, `room.pgm`, `room.yaml`, the original `occupancy.npy`, `result.json` and `nodes.log`.

```bash
python3 map_room.py --hz 10 --out full10
python3 verify_map.py full10
python3 map_room.py --hz 5 --drift --out drift5
python3 verify_map.py drift5
python3 map_room.py --hz 10 --drift --out drift10
python3 verify_map.py drift10
```

### Check the edge case

Try one rate at a time. These rectangular scenes omit the alcoves. On the tested build, the map lost long wall support at its outer edge. The first command of each pair **exited with status 1** after writing the map. Verify the reason in `result.json`. Run the reload command separately even if the wall test failed.

```bash
python3 map_room.py --hz 5 --plain --out edge5
python3 verify_map.py edge5
python3 map_room.py --hz 10 --plain --out edge10
python3 verify_map.py edge10
```

`verify_map.py` uses [Nav2 Map Server](https://index.ros.org/p/nav2_map_server/) in isolation. It checks the frame, origin, orientation, dimensions, resolution, every cell and the repeated wall decision. A reload can match perfectly while `wall_test` is false. A change in a mapper version can affect coverage. Inspect the actual grid if your result differs. Use the cropped-wall test in `test_room.py` for a fixed negative control.

## What was checked

Ubuntu 24.04 arm64, ROS 2 Jazzy, NumPy 1.26.4, rosbag2 MCAP 0.26.11, pointcloud_to_laserscan 2.0.2, SLAM Toolbox 2.8.5, Nav2 Map Server 1.3.14. One complete six-run set gave these observations.

| Scene | Simulated Hz | Scans / poses | Grid cells | X × Y spacing | Changed cells on reload |
| --- | ---: | ---: | ---: | --- | ---: |
| Full room | 5 | 81 / 78 | 170 × 130 | 8.00 × 6.00 m | 0 |
| Full room | 10 | 161 / 158 | 170 × 130 | 8.00 × 6.00 m | 0 |
| Drift | 5 | 81 / 78 | 170 × 130 | 8.00 × 6.00 m | 0 |
| Drift | 10 | 161 / 158 | 171 × 130 | 8.00 × 6.00 m | 0 |
| Missing walls | 5 | 81 / 78 | 160 × 120 | Insufficient evidence | 0 |
| Missing walls | 10 | 161 / 158 | 160 × 121 | Insufficient evidence | 0 |

- Each frame contains 18 idealized elevations at 600 or 300 bearings. The generator writes XYZ PointCloud2 and Odometry pairs. All 1,452 serialized messages matched their hashes and paired timestamps on MCAP readback. The replay converts odometry into TF and publishes the clouds.
- [pointcloud_to_laserscan](https://index.ros.org/p/pointcloud_to_laserscan/) produced all 726 scans. Each of the 290,700 planar ranges was checked against the ray intersections with a tolerance of 0.0001 m.
- [SLAM Toolbox](https://index.ros.org/p/slam_toolbox/) returned 708 poses. The observed missing pose indices were 1, 2 and 3 in each run, consistent with [startup filtering](https://github.com/SteveMacenski/slam_toolbox/blob/jazzy/src/slam_toolbox_common.cpp#L704-L759). The last grid had the last scan stamp. Nav2 returned all 127,090 cells unchanged.
- The two drift runs add a linear X bias from 0 to 0.12 m to odometry. At matched pose times, XY root mean square error was 7.08 cm and 7.00 cm for the input, 0.51 cm and 0.57 cm for the mapped poses at 5 and 10 Hz respectively. The trajectories share the initial frame and use no post-alignment. This result is specific to the synthetic scene.

The room has two posts and, in the full and drift scenes, two 0.50 m recesses that extend the positive grid limits. The estimator does not receive the reference wall positions. It needs two distinct long bands on each axis, at least 60% span coverage per band, support at both ends and an observed free interior. It uses weighted centreline spacing. The reported difference from 8.00 × 6.00 m was zero cells at the tested 5 cm scale. As a separate length check, the low-Y wall and low-X wall have uninterrupted runs of 161 and 121 occupied cells in all four positive examples. The distances between the first and last cell centres are 8.00 and 6.00 m. The length errors are also zero cells at this resolution. A gap or unsupported endpoint yields a null edge length even when spacing can still be estimated. The synthetic exercise requires both lengths and both spacings within two cells (0.10 m) each. These measurements cannot establish physical sensor accuracy or navigation performance.

## Reuse

[MIT code](LICENSE) · [CC BY 4.0 synthetic data and attribution](NOTICE.txt) · [Share a result without attaching private data](https://makephysical-netizen.github.io/sr18-studio/start.html#feedback)
