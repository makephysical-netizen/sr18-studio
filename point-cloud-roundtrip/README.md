# ROS 2 MCAP to PCD and CSV, with a way back

A point cloud can look fine in RViz2 and still be missing every point timestamp. This small Python tool checks what survived an export. It can also rebuild the original PointCloud2 messages from the exported points and a manifest.

[Download the ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/point-cloud-roundtrip-v0.1.0/SR18_Point_Cloud_Roundtrip_0.1.0.zip) · [Check a PCD header in your browser](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html) · [Release notes](https://github.com/makephysical-netizen/sr18-studio/releases/tag/point-cloud-roundtrip-v0.1.0)

I maintain this as a hobby project for working with Benewake SR18 LiDAR. The MCAP conversion works with other compatible scalar PointCloud2 layouts as well. The sensor-specific interpretations require a matching profile. No sensor, SDK, ROS installation or upload is required for the demo.

## Try it on seven synthetic scans

Use Python 3.9 or newer. On macOS or Linux, open a terminal in the extracted folder or this source directory.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python roundtrip.py demo -o demo
python examples/read_frame.py demo/example.mcap --profile sr18-ros
```

In Windows PowerShell, use `py -3 -m venv .venv` and `.venv\Scripts\Activate.ps1` for the first two steps. Package installation needs a package index or a local wheelhouse. The tools run offline after installation.

Look for **7 frames, 12,096 points and two MATCH lines**. Open `demo/proof.json` to see the logical stream hashes. The Python example prints the first and last point, three clocks and 1,710 nonzero offsets in the first frame. Use a new output name for each run.

Prefer a command on your PATH? In the activated environment, run `python -m pip install .` or install the [release wheel](https://github.com/makephysical-netizen/sr18-studio/releases/download/point-cloud-roundtrip-v0.1.0/sr18_point_cloud_roundtrip-0.1.0-py3-none-any.whl). Use `sr18-roundtrip` in place of `python roundtrip.py`. The ZIP also contains the ROS package, tests, examples and offline guide. There is no PyPI or apt release for this tool.

## Convert an MCAP file and verify both return paths

```sh
python roundtrip.py inspect demo/example.mcap --profile sr18-ros --require ring,point-time,frame
python roundtrip.py export demo/example.mcap -o frames --profile sr18-ros
python roundtrip.py restore frames --via pcd -o from-pcd.mcap
python roundtrip.py restore frames --via csv -o from-csv.mcap
python roundtrip.py compare demo/example.mcap from-pcd.mcap
python roundtrip.py compare demo/example.mcap from-csv.mcap
```

Replace `demo/example.mcap` with a single **ROS 2 MCAP** file. For another sensor, start with `inspect` and `export` without a profile. The default keeps numeric values, names, field types and order without guessing units. `--format pcd` or `--format csv` saves disk space. Add `--json` for structured output.

Keep these together when moving the bundle.

| File | What it carries |
| --- | --- |
| `pcd/*.pcd` or `csv/*.csv` | The actual point values for every frame. Restoration reads the selected format. |
| `manifest.jsonl` | One record per schema, channel, metadata entry or message. Includes original headers, frame ID, dimensions, fields and offsets, byte order, flags, clocks, checksums and CSV NaN exceptions. |
| `other.bin` | Other message bytes such as IMU, static TF and diagnostics, plus undeclared padding. This can contain sensitive information. |
| `report.json` | Counts, layouts, first and last clocks, warnings and integrity checks. |

Keep the original capture. `compare` checks message order, payload bytes, log and publish times, sequence numbers, topics, encodings, channel metadata, schemas and metadata records. The rebuilt container has fresh indexes, chunking, library ID and compression. Compare its messages rather than the two whole-file hashes. Checksums detect accidental edits. Only use trusted recordings and bundles.

## Start with a PCD or CSV

```sh
python examples/make_samples.py practice
python roundtrip.py inspect practice/studio.pcd --profile sr18-sdk
python roundtrip.py convert practice/studio.pcd -o sample.csv
python roundtrip.py convert sample.csv -o recovered.pcd
python roundtrip.py pack recovered.pcd --profile sr18-sdk --frame-id sr18 -o point-only.mcap
python roundtrip.py inspect point-only.mcap --profile sr18-ros --require integer-time,ring,channel,axes,frame
```

The practice files are artificial. The ZIP includes another ready-made copy under `samples/`. `convert` keeps the PCD viewpoint, dimensions and scalar types in `sample.csv.sr18.json`. Keep this small file next to the CSV. Studio's two known 11-column CSV headers also work directly. A spreadsheet can round long timestamps or strip a leading sign. Work from a copy.

`pack` accepts one or more PCD or CSV files in the order you give them. It requires increasing frame times. Declare `sr18-sdk` for SDK coordinates and `sr18-ros` for data already expressed in the SR18 ROS convention. Supply a known `--stamp-ns` for a single file with no absolute stamp. This only supplies a frame time. It cannot create point times.

The new bag contains the point topic only. The default topic is `/sr18/points`. Set `--topic /lidar/points` to change it. Log and publish times are assigned from the new header. Unavailable transforms, IMU and calibration cannot be inferred. Zero XYZ rows stay in the output unless you use `--drop-origin` on a compatible input. This can remove real points at the origin and flatten an organized scan.

## Reproduce a missing-field failure

```sh
python roundtrip.py inspect practice/xyzi.pcd --profile sr18-sdk --require point-time,channel,ring
```

Expect exit code **3** and the missing fields. A four-column XYZI file still works for geometry. For motion compensation, return to a recording that includes point time and laser IDs. The original `practice/viewer.pcd` includes channel and a floating-point timestamp. It needs an explicit SDK-to-ROS mapping to add an SR18 ring. `practice/studio.pcd` also includes exact split seconds and nanoseconds.

Use `--require deskew-inputs` on an SR18 ROS recording to check the point-side prerequisites. This checks the declared axes, a frame header, finite coordinates, no zero XYZ, usable changing time offsets and valid rings. Verify IMU coverage, clock synchronization, extrinsics and your algorithm's time unit separately. This tool does not deskew scans or certify mapping accuracy.

## What does each path preserve?

[Machine-readable field map](FIELD_MAP.csv)

| Starting point | Time and laser IDs | Coordinates and context |
| --- | --- | --- |
| MCAP → bundle → MCAP | Point fields, header stamp, log time, publish time and sequence are checked independently. | All declared scalar fields and original row layout return. Existing IMU, TF and other messages are kept. |
| Standalone XYZI | No per-point time, ring or channel. | XYZ and intensity only. Confirm scale and axes at the source. |
| Seven-field Viewer PCD | Binary64 seconds, channel and contamination. No split nanoseconds. | SDK axes when confirmed by the source. Absolute time precision is limited by the original double. |
| Extended Studio PCD | Timestamp, channel, split time, echo, contamination, distance and raw azimuth. | Packed XYZ and intensity. A ROS frame name and bag clocks require separate context. |
| PCD ↔ typed CSV | Integers remain integers. Float32 and Float64 use 9 and 17 significant digits. | The companion JSON describes the original layout and viewpoint. Already rounded input stays rounded. |
| Native Studio CSV → MCAP | Split time and channel are read directly. A relative `t` and ring can be derived. | The aliases `x_m/y_m/z_m` and `azimuth` normalize to `x/y/z` and `azimuth_raw`. |
| RAW via an external decoder | Uses the decoded device times and channel IDs. | This optional path produces a point-only bag. Keep RAW for packet diagnostics, IMU and later decoding. |

### Time and coordinate conventions

- **Four different clocks can matter.** MCAP log time controls the playback checks. Publish time, the ROS header stamp and the time within a scan can differ. In a separate Jazzy test, reading `topic, data, timestamp` into a three-argument writer via SQLite retained the points and ROS headers but replaced distinct publish times with the log time. Retain a full bundle for a message-level round trip.
- **SR18 ROS profile.** `time` means floating-point seconds relative to the header. `t` means unsigned 32-bit relative nanoseconds. `timestamp` means binary64 seconds in the source clock. The historical synthetic sample uses `--profile legacy-sample` for `time_offset` in seconds, with unspecified physical axes. Field names alone cannot establish another sensor's convention.
- **SR18 SDK profile.** When packing, `(x, y, z)` becomes `(y, -x, z)` in metres. Channel IDs run from 0 through 17 and `ring = 17 - channel`. The transform preserves row order. A separate ROS driver can order simultaneous points by ring or filter zero-distance rows. Compare by acquisition time and laser ID when row counts differ.
- **Precision.** Split seconds and nanoseconds take precedence over the redundant double. The integer seconds column is narrowed from uint64 to uint32 only after a range check for Jazzy. A float32 second offset can round by several nanoseconds. Precision lost before export cannot be recovered. A device time has no guaranteed UTC epoch.

## Optional RAW input

Use a trusted, separately installed `raw_replay` compatible with the Studio `--pcd-dir` interface. The executable must produce extended binary PCD files named `frame-000000.pcd`, `frame-000001.pcd` and so on. Check your usage rights. No vendor decoder, SDK, firmware or calibration is part of this release. If you do not have a compatible decoder, start with PCD or MCAP.

```sh
python roundtrip.py raw recording.raw --decoder /absolute/path/to/raw_replay --edges interior --drop-origin --frame-id sr18 -o decoded.mcap
python roundtrip.py export decoded.mcap --profile sr18-ros --require integer-time,channel,ring -o decoded-frames
```

`--edges interior` removes exactly the first and last decoded scans. It cannot repair gaps in the middle. `--edges keep` retains the edge scans. Allow space for temporary PCD files and the output. The command runs only the executable you explicitly specify. Verify the decoder's own diagnostics separately. No reverse conversion constructs original RAW bytes from points.

## ROS 2 Jazzy and RViz2

Use a separate terminal with ROS 2 Jazzy, RViz2 and MCAP storage installed. Pick an unused domain. Run from the same folder as your demo. For a quick view, open `rviz2 -d ros2/point-cloud.rviz` and run `ros2 bag play demo/example.mcap -s mcap --loop` in a second terminal with the same isolated environment. Only play trusted bags.

```sh
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=63
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
python3 ros2/check_playback.py demo/csv.mcap --rate 1
```

The check uses the ROS 2 reader and a real subscriber. It compares every cloud header, layout and point payload, then divides the recorded first-to-last log interval by monotonic arrival time. Default tolerance is 5%. A busy computer or very short clip can affect that figure. Try a longer file before attributing a timing error to the data.

For an installed launcher, build the small source package in a fresh workspace. The default view uses fixed frame `sr18` and topic `/sr18/points`.

```sh
root="$PWD"
mkdir -p view_ws/src
cp -R ros2 view_ws/src/sr18_roundtrip_rviz
cd view_ws
colcon build --packages-select sr18_roundtrip_rviz
source install/setup.bash
ros2 launch sr18_roundtrip_rviz view.launch.py bag:="$root/demo/example.mcap" rate:=0.5
```

Set `topic:=/lidar/points frame:=lidar` to match a different bag. Omitting `bag` opens the view without playback. The demonstration is point-only. RViz may warn about a missing TF tree while showing points in their own frame. Investigate a mismatched frame or a missing transform before using a world frame. No dummy transform is published.

## Supported inputs and boundaries

- ROS 2 MCAP with CDR1 PointCloud2, scalar numeric fields, distinct names and no overlapping storage. Both CDR and point byte orders, organized rows and nonzero padding are covered. Other message payloads remain opaque. Use one file at a time. Attachments, private extension records and split-bag directories are outside the supported contract.
- Uncompressed little-endian binary PCD 0.7 and the typed CSV layouts above. `x`, `y` and `z` must be floats. Names use letters, digits and underscores. Unsupported counts, ambiguous clocks, empty clouds and invalid dimensions require attention. The limits include four million points, 128 fields, 256 MiB per binary frame and 4,096 bytes per point.
- NaNs and infinities can be preserved. `--require finite` rejects non-finite XYZ. Keep files local. No automatic uploads or network services are involved.
- Exit codes are `0` for success, `2` for invalid input, unsupported layouts or unequal comparisons, and `3` for unmet field requirements or a playback rate outside tolerance. Use new output paths on a filesystem that supports hard links.
- Run `python -m unittest discover -s tests -v` for the offline regression suite. To report a problem, use the [issue tracker](https://github.com/makephysical-netizen/sr18-studio/issues) with the command, version, field layout and a tiny synthetic reproducer. Leave out real locations and recordings.

[PointCloud2](https://github.com/ros2/common_interfaces/blob/jazzy/sensor_msgs/msg/PointCloud2.msg) · [PointField](https://github.com/ros2/common_interfaces/blob/jazzy/sensor_msgs/msg/PointField.msg) · [ROS axes and units](https://www.ros.org/reps/rep-0103.html) · [PCD](https://pointclouds.org/documentation/tutorials/pcd_file_format.html) · [MCAP](https://mcap.dev/spec) · [rosbag2](https://github.com/ros2/rosbag2/tree/jazzy)

Original software and documentation are MIT licensed. The artificial scans and expected data use CC BY 4.0. See [NOTICE.txt](NOTICE.txt), [LICENSE](LICENSE) and [the interface license](APACHE-2.0.txt) for attribution and scope.
