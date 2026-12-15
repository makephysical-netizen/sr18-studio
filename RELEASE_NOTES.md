# SR18 Studio release notes

## Room Map 0.1.0 · 2026-12-15

[Explore the maps](https://makephysical-netizen.github.io/sr18-studio/room-map.html) · [ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/room-map-v0.1.0/SR18_Room_Map_0.1.0.zip) · [Source, test record and reuse terms](room-map/README.md)

Measure opposing walls or inspect an 8-bit trinary PGM locally. Reproduce six synthetic runs with MCAP, pointcloud_to_laserscan, SLAM Toolbox and Nav2 Map Server on ROS 2 Jazzy. Four examples recovered both reference distances. Two withheld the measurement because wall evidence was incomplete. All 127,090 cells survived export and reload.

This is an offline exercise with simulated data. It does not test sensor modes, a physical room or robot navigation.

## Web tools · 2026-12-15

[Pick a task](https://makephysical-netizen.github.io/sr18-studio/start.html) · [Try Scan Gaps](https://makephysical-netizen.github.io/sr18-studio/scan-gaps.html)

Choose a task by input, host program or expected result. Explore missing scan angles with a probe and open a Capture Quality 0.1.0 RAW JSON file locally. The viewer keeps state and fault counts separate and labels unknown coverage. The downloaded summary omits file names, timestamps, IDs and point data.

This is a web update. The seven existing release archives and checksums are unchanged.

## Offline Lab 0.1.0

[Try the zone counter](https://makephysical-netizen.github.io/sr18-studio/offline-lab.html) · [Release and downloads](https://github.com/makephysical-netizen/sr18-studio/releases/tag/offline-lab-v0.1.0) · [Verification](https://makephysical-netizen.github.io/sr18-studio/offline-lab-guide.html#verification)

Use anonymous tracks to count visits, move metric point clouds among local tools, score two pose sequences and check 3D labels. The ZIP also includes source exercises for ROS 2 Jazzy, Gazebo Harmonic, Nav2 and desktop tools. The wheel covers the standard library commands and synthetic fixtures. Real sensor modes and application accuracy remain open.

## Mount Planner 0.1.0

[Interactive 360° map](https://makephysical-netizen.github.io/sr18-studio/mount-planner.html) · [Release and downloads](https://github.com/makephysical-netizen/sr18-studio/releases/tag/mount-planner-v0.1.0) · [Documentation](mount-planner/)

Test the geometry of a low box, raised edge, slope or chassis shadow. Compare a PCD with the model and export distance and sector tables. The offline app and Python module include a generator for six synthetic trials. The sample uses illustrative angles. A physical setup still needs a measured pose, verified angles and a reference target.

## Point Cloud Roundtrip 0.1.0

[Release and downloads](https://github.com/makephysical-netizen/sr18-studio/releases/tag/point-cloud-roundtrip-v0.1.0) · [Check a PCD header locally](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html)

Convert ROS 2 MCAP to PCD or CSV and verify the return path. The Python package includes field checks and a seven-scan demo. The ZIP adds typed PCD examples, tests and an optional ROS 2 Jazzy RViz2 source package. Keep the full frame bundle. The optional RAW bridge requires a separate authorized local decoder. This release does not include a macOS installer.

## SR18 Studio 1.6.4 preview

SR18 Studio is my independent hobby project for using the Benewake SR18 on macOS. These notes record changes in my local build.

The repository preview includes setup notes, a playback compatibility matrix, a synthetic seven-frame PCD generator, and an issue form.

## New in 1.6.4

- The file picker now accepts a RAW file, a single PCD, or a PCD sequence folder from **Open RAW / PCD…**. Each path was verified on Apple silicon.

## Language selection from 1.6.3

- The globe **Language** button beside **Diagnostics** opens the 22-language menu and **Follow System**.
- Simplified Chinese, German, and Arabic were tested during RAW replay. The frame position was preserved and the selected language persisted after relaunch.

## File exchange and playback baseline

These checks were run with Studio 1.6.2 and SR18_LIDAR_VIEW 2.2.3.

- PCD exchange was verified in both directions.
- RAW exchange was verified in both directions. The manufacturer Viewer played a 48-frame Studio recording, and Studio played a 26-frame live recording from the manufacturer Viewer.
- Both applications looped the tested sequences. Playback timing and speed differences are documented in [Compatibility](COMPATIBILITY.md).
