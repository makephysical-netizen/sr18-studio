# SR18 Offline Lab for ROS 2 Jazzy

Generate a small bag, play and check it twice, then try a simulated scene or compare two stationary costmaps. Everything uses synthetic data. No serial driver, sensor SDK, device, robot, planner or controller is needed.

This is a source package. It is not registered in a ROS distribution. Test only in a dedicated ROS domain with no connection to a robot or a running deployment.

## Use the container

Start here if Docker is already available. Run these commands in the directory containing this README and the Dockerfile. Pull the pinned [ROS base image](https://hub.docker.com/_/ros) once while online. The subsequent build and replay need no network.

```sh
docker pull ros:jazzy-ros-base-noble@sha256:c7f97b40c5f31c00622bad14535a1fda6cc4d650f3c4c1b21e898cb68e68f75c
docker build --pull=false --network none -t sr18-offline-lab:0.1.0 .
docker run --rm --network none --read-only --user 1000:1000 \
  --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:rw,nosuid,nodev,size=300m --shm-size=128m sr18-offline-lab:0.1.0
```

The image runs `seven` as an unprivileged user. The image keeps the package inventory at `/lab/versions.tsv`. The generated bag is temporary. Remove only your own test image when finished using `docker image rm sr18-offline-lab:0.1.0`. The pinned build was verified on Linux ARM64. The separate Linux x86-64 check used an existing Jazzy base. Gazebo, display libraries, Nav2 and the scan converter are optional and external to the core recipe.

## Build from source

Start on [Ubuntu 24.04 with ROS 2 Jazzy](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) and ROS apt sources configured. The install step uses the network. From the top of the extracted lab, open Bash and choose a new workspace.

```sh
sudo apt update
sudo apt install ros-jazzy-ros-base ros-jazzy-rosbag2-storage-mcap \
  ros-jazzy-tf2-ros-py ros-jazzy-ros2launch python3-colcon-common-extensions
source /opt/ros/jazzy/setup.bash
mkdir -p lab-ws/src
cp -R ros2/sr18_offline_lab lab-ws/src/
cd lab-ws
colcon build --packages-select sr18_offline_lab --cmake-args -DBUILD_TESTING=OFF
source install/setup.bash
export ROS_DOMAIN_ID=72
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 run sr18_offline_lab seven
```

Use a free nonzero domain from 1 to 101. Repeat the two source commands and exports in each new shell. To retain a new, local bag for inspection, use `ros2 run sr18_offline_lab seven --keep my-bag` and run `ros2 bag info my-bag`. Close the test shell to remove the overlay from your environment.

## Read the result

Each of two independent player processes starts paused. A local subscriber waits for discovery and the TF chain before resuming it. Look for these values in the final JSON.

| Item | Per playback |
| --- | --- |
| `/sr18_lab/points` | 7 PointCloud2 messages, 1,728 samples each, 12,096 total |
| Cloud fields | x, y, z, intensity, ring, channel and `t` in nanoseconds from scan start |
| `/sr18_lab/imu` | 280 Imu messages at 5 ms spacing, no attitude estimate |
| `lab_base` → `lab_lidar` → `lab_imu` | 0.45 m + 0.02 m along Z |
| Cloud header times | 0.2 s spacing, 1.2 s from first to last |
| `all_fields_and_point_bytes_match` | true |

The bag stores two streams. The test broadcasts the synthetic static TF separately. Replaying the retained bag by itself will not publish TF. Disk readback must preserve every CDR byte. The transport check accepts an otherwise identical message ending with the zero bytes needed to reach a four-byte boundary. The JSON reports how often that happened and retains the strict raw equality result.

## Run the Gazebo exercise

Use an environment with the [Gazebo Harmonic integration](https://gazebosim.org/docs/harmonic/ros_installation/), working rendering and ROS 2 Jazzy. The worlds have no external assets.

```sh
sudo apt install ros-jazzy-ros-gz ros-jazzy-rosgraph-msgs xvfb xauth
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a ros2 run sr18_offline_lab sim_check --hz 5
LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a ros2 run sr18_offline_lab sim_check --hz 10
```

The check starts a server, a [ROS message bridge](https://github.com/gazebosim/ros_gz/tree/ros2/ros_gz_bridge) and static TF. It reads nine clouds from `/sr18_sim/lidar/points`, checks the `/clock` stream, and compares the wall, side, post, ramp and low box with their known surfaces. It stops its own processes. A `gz_frame_id` warning from the SDFormat parser can appear. The actual output frame must still be `lab_lidar`.

To explore the scene in a graphical session, run `ros2 launch sr18_offline_lab sim.launch.py hz:=5 gui:=true`. Press Ctrl+C in its foreground terminal when done. For a separate RViz2 session on the same domain, use `lab_world` as the fixed frame and add `/sr18_sim/lidar/points` as PointCloud2 with Best Effort reliability. With the default `gui:=false` the GPU lidar still needs a rendering context.

The synthetic sensor is one metre above the reference frame, with a uniform illustrative −8 to +40 degree vertical span. The two modes have 600 or 300 columns and 18 rows per scan. A slot without a finite XYZ is a missed return. Rates refer to simulation time. Noise, material response, beam calibration and multi-return behavior are outside the model. The virtual 10 Hz result cannot verify a hardware mode.

## Compare obstacle observations

With an unused domain, run the following in the sourced native workspace. Both configurations use a stationary costmap only.

```sh
sudo apt install ros-jazzy-nav2-costmap-2d ros-jazzy-pointcloud-to-laserscan \
  ros-jazzy-sensor-msgs-py ros-jazzy-lifecycle-msgs
ros2 run sr18_offline_lab observe --csv observations.csv
```

The check runs the [Nav2 obstacle layer](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_plugins/obstacle/) with PointCloud2, then uses [pointcloud_to_laserscan](https://github.com/ros-perception/pointcloud_to_laserscan) and a LaserScan input. The two paths receive the same synthetic XYZ sequence. They share the same floor-relative 0.05–0.60 m height window and a 0.30 m sensor height. The scan filter uses sensor-relative heights. Only the low-box fixture changes its ray intersections with pitch. The inputs are already levelled. This is not a dynamic TF or material simulation.

- `config/cloud.yaml` and `config/scan.yaml` use 5 cm cells. `config/project.yaml` is the projection profile. The two 56-step runs include distances 1.25 m and 2.25 m, with level and 4° downward sampling.
- `transparent_proxy` deliberately supplies the distant background alone. A missed detection illustrates missing information. It cannot predict how real glass reflects light.
- Distinguish `stale` from `seen`. A costmap may retain a previous mark during silence, a ray gap or a scan with no finite returns. The first measured appearance and clearing times are host observations after publication. They depend on CPU load, scheduling and map sampling.
- Read every row, including failures. An unambiguous observation that contradicts the fixture fails the run. Missing data and proxy misses remain in the output. The expected counts are in the [test record](../../VERIFICATION.md).

If another publisher is already present, close only your own test processes or choose an unused domain. A missing optional ROS executable means the native packages above are unavailable. Running `seven` does not install those tools.

## Why did an obstacle mark disappear?

Install the optional [Spatio-Temporal Voxel Layer](https://github.com/SteveMacenski/spatio_temporal_voxel_layer) on the same isolated Jazzy system if you observed stale marks. From a sourced shell, use the built package.

```sh
sudo apt install ros-jazzy-spatio-temporal-voxel-layer
ros2 run sr18_offline_lab observe --path retention --csv retention.csv
```

This separate experiment checks two distances and four observation conditions on each of three paths. It starts with an empty region, publishes two target clouds and then spends about 1.2 seconds in one condition. The CSV distinguishes a longer range observed along the ray (`farther_returns`) from a silent stream, no finite returns or a sector gap (`unknown`).

- The two ordinary paths can clear a marked cell when they receive valid farther returns. During a gap a mark can persist.
- `config/expiry.yaml` isolates a timer. It uses the same point stream, a 0.60 s linear decay and no sensor-based clearing. Footprint updates keep map publications active near the stationary origin, outside the measured regions. The timer can erase a mark even without a new sighting.
- Read the two time columns separately. One starts at the last target publication. The other starts at the first probe. Empty time cells mean no transition was observed in the window. Host scheduling affects both measurements.

The exercise measures memory in a stationary grid. Expiry provides no evidence of available space. These settings are intentionally different to distinguish two mechanisms. They are not recommended operating parameters.

[Back to Offline Lab](../../README.md)

