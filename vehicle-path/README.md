# LiDAR Vehicle Path · 0.1.0 preview

Use an ordered folder of LiDAR point clouds to trace a drive and see whether the vehicle passed its starting area again. Runs locally with Python and NumPy. No sensor, GNSS, ROS installation or sign-in required for the example.

[See the demo](https://makephysical-netizen.github.io/sr18-studio/vehicle-path/) · [Download the ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/vehicle-path-v0.1.0/vehicle-path.zip)

## Try a synthetic loop

Extract the ZIP and open a terminal inside the extracted folder. From a repository checkout, use the vehicle-path directory. Use Python 3.10–3.12 in a virtual environment.

```sh
python -m pip install "numpy>=1.24,<3"
python pathmap.py --demo --out example
```

Open **example/map.svg** in a browser. Expect a roughly 50 m circle, 121 scans and one confirmed revisit. Teal represents estimated motion. Gray dots are sampled returns projected onto the horizontal plane. Choose a new output folder for each run.

## Use your own data

Export scans in sensor-local meters, +X forward, +Y left and +Z up. Keep the sensor nearly level. Use dense scans with substantial overlap and stationary structures. Put uncompressed, scalar binary PCD 0.7 files and frames.csv in the same directory. Float XYZ is required. Use acquisition seconds from a single clock, with at most nine decimal places.

```csv
file,time_s,frame_id
000000.pcd,1.000000000,lidar
000001.pcd,1.103082324,lidar
```

```sh
python pathmap.py --level-xyz-meters scans --out drive
python -m unittest -v test_path
```

Limits are 2–3,000 scans, 100–500,000 points per scan and 64 MiB per file. Split recordings at gaps over 350 ms. A change of frame, time reversal or lost tracking stops the run. The tool assumes the supplied sensor axes and applies no TF or PCD viewpoint transform. [Convert a ROS 2 MCAP to PCD](https://makephysical-netizen.github.io/sr18-studio/replay/guide.html) first if needed.

- **trajectory.csv** includes acquisition nanoseconds, raw and adjusted XY in meters and unwrapped yaw in radians. Import time_ns as text in a spreadsheet.
- **returns.ply** is a sparse 2D overlay with Z set to zero. Keep the original PCDs for 3D work.
- **summary.json** records distance and the 1-based confirmation frame, or null when no revisit was accepted.

## How to check a result

Compare the raw and adjusted tracks with independent references throughout the drive. The matcher compares scans against a rolling local map. Near the start it searches heading and translation, checks competing matches and reverse alignment, and requires two consistent observations. It distributes one correction by traveled distance. It never forces the last point to the origin. Repeated structures, slopes, large turns, moving objects and low overlap may cause drift, false matches or rejection. A correction can make a route worse.

On KITTI Raw 2011_09_30_drive_0027_sync (1,106 scans), the approximate OXTS path was 691.87 m and the LiDAR estimate was 697.42 m. The XY RMS difference fell from 9.27 m to 2.09 m after one revisit. This was a development sequence. The comparison uses a local projection, the starting heading and matching indices without lever-arm correction. The 108-scan 2011_09_26_drive_0001_sync did not trigger closure. These are two examples, with no general accuracy or navigation guarantee. No moving SR18 field trial is claimed.

Independent hobby project by makephysical-netizen. MIT license. The ZIP includes the project's MIT-licensed point reader. No recordings, SDK or vendor binaries are included. [KITTI Raw source and terms](https://www.cvlibs.net/datasets/kitti/raw_data.php).
