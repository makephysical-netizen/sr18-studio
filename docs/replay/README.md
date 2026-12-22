[Try Sequence Replay](https://makephysical-netizen.github.io/sr18-studio/replay/) · [Use your own recording](https://makephysical-netizen.github.io/sr18-studio/replay/guide.html)

**What changed in this area, and when?** Start with a moving cluster, switch between six application views and jump to each threshold crossing. Open a local PCD sequence, slow it down, rotate the view and export all frame results as JSON.

1. Extract sequence.zip and open index.html. No ROS, cloud service or sensor needed.
2. Choose Warehouse → Analyze all frames. Expect 40 frames, no gaps, one signal rise and one fall. Use the event menu to inspect both.
3. Select your mount, confirm the coordinate convention and open frames.csv together with the referenced PCDs. Choose a moving mount for vehicle data.
4. For a ROS 2 PointCloud2 MCAP recording, follow guide.html. Install the Python requirements from the extracted ZIP and run these commands with your environment active.

```sh
python verify.py
python convert.py recording.mcap --topic /velodyne_points --out replay-data
```

The optional converter requires Python 3.10–3.12, NumPy and mcap. The web code uses the same scalar PCD reader as Scan Check. The offline bundle also includes the project's [Point Cloud Roundtrip](https://github.com/makephysical-netizen/sr18-studio/tree/main/point-cloud-roundtrip) modules, their notices and license references. If running from the source tree, include that directory on PYTHONPATH and use its requirements.txt. Run the browser logic tests with Node.js 18+ and `node test.cjs`.

**Preview scope.** Six descriptive checks cover gate returns, bay signals, grid cells, measured span, lane returns and near returns. Threshold changes count signals, not people or vehicles. Gaps over 350 ms reset dwell. Mobile or uncertain mounting disables entry and dwell. No world-frame transformation, safety certification or hardware support is implied. Studio's local models are separate from this public kit.

Tested using 125 SR18 desk frames and 108 moving Velodyne frames from [KITTI raw](https://www.cvlibs.net/datasets/kitti/raw_data.php), drive 2011_09_26_drive_0001_sync. MCAP files were built for interoperability tests using the original point data and acquisition intervals. They were not native sensor recordings. No real recordings, private Studio files or vendor SDK are distributed.

Independent hobby project by makephysical-netizen. Replay code, guide and browser-generated example under MIT. See NOTICE.txt in the ZIP for the separate Roundtrip fixture terms.
