# SR18 Capture Quality

I use this offline Python tool to check a scan before I measure a region or try to align LiDAR and IMU data. It reads standard SR18 RAW and ROS 2 MCAP. The example runs on Python 3.9+ with no sensor, SDK, package install or network access.

[Open the example report](https://makephysical-netizen.github.io/sr18-studio/quality-report-en.html) · [中文示例](https://makephysical-netizen.github.io/sr18-studio/quality-report-zh.html) · [Guide](https://makephysical-netizen.github.io/sr18-studio/quality.html) · [Release ZIP with offline wheel](https://github.com/makephysical-netizen/sr18-studio/releases/download/capture-quality-v0.1.0/SR18_Capture_Quality_0.1.0.zip)

## Try a scan with a missing slice

Run from the repository root. Use a new output folder each time.

```sh
cd capture-quality
python3 -ISB check.py --demo --out demo
python3 -ISB verify.py
```

Open `demo/index.html`. In this synthetic scan, 17 azimuth steps are missing in a full turn. The point packets around the hole are consecutive. One IMU sequence gap appears. The number of CRC rejects at known packet boundaries is zero. The example shows why CRC alone cannot tell you that an area was covered.

## Check your own file

Finish recording first. Adjust the paths, topic names and expected rates to your recorder. Keep private inputs and results outside your checkout.

```sh
python3 -ISB check.py /path/to/scan.raw --out /path/to/report-raw
python3 -ISB check.py /path/to/scan.mcap --points /sr18/points --imu /sr18/imu --imu-hz 200 --out /path/to/report-mcap
```

- For a missing sector, compare azimuth, timestamp and sequence evidence. Angle coverage requires a recognized single-return RAW scan profile.
- For IMU gaps, check device sequence numbers when available. ROS message timing can reveal a long interval but cannot establish a wire-level loss on its own.
- For a timestamp jump, compare message headers, log times and publish times separately. A scan can begin before the available IMU history.
- For CRC errors, keep packet rejections, receiver counter changes and MCAP checksums separate. Events can overlap. Unavailable evidence remains unknown.

ROS 2 support covers CDR1 PointCloud2 and Imu with optional compatible diagnostics. Compressed chunks require the corresponding optional Python codec. See the [format and timing limits](https://makephysical-netizen.github.io/sr18-studio/quality.html). No uploads or hardware commands are needed.

## Integrate and test

```python
from sr18_quality import check_file

report = check_file("scan.mcap")
print(report["complete"], report["verdict"], report["findings"])
if report["complete"]:
    imu = report["groups"]["imu"]["values"]
    print(imu.get("long_intervals"))
```

`--json` emits one JSON object per input. With `--strict`, exit 1 requests review and 2 indicates invalid input. A limited report can still exit 0. Check `complete`, `verdict` and the evidence for your own task.

[RAW parser](sr18_quality/wire.py) · [MCAP reader](sr18_quality/container.py) · [ROS messages](sr18_quality/ros.py) · [Sequence and timing checks](sr18_quality/common.py) · [Tests](tests/test_quality.py) · [Expected JSON](example/expected.json) · [JSON Schema](https://makephysical-netizen.github.io/sr18-studio/quality-schema.json)

## 中文快速检查

从仓库根目录进入 `capture-quality`，运行 `python3 -ISB check.py --demo --lang zh --out demo-zh`，打开 `demo-zh/index.html`。合成样例有一圈少 17 步、1 次 IMU 跳号，已知包边界的 CRC 拒收为零。测距前请检查目标所在角度是否有覆盖，做融合前请核对扫描起止时间是否都有 IMU 数据。

将 `--demo` 换成已结束的 RAW 或 MCAP 文件路径，给 `--out` 指定新目录。缺少证据时保留未知。请勿将录制、诊断报告或个人标识提交到公开仓库。[完整中文指南](https://makephysical-netizen.github.io/sr18-studio/quality-zh.html)

This is an independent hobby project. Original code and documentation use [MIT](LICENSE). Original synthetic data and expected results use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [NOTICE.txt](NOTICE.txt) for attribution. Keep real recordings, reports, timestamps and device identifiers private.

