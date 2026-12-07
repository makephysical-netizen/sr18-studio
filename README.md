# SR18 Studio

SR18 Studio is my personal project for exploring Benewake SR18 LiDAR scans on an Apple silicon Mac. The native viewer uses the Benewake SDK to view live point clouds, replay RAW and PCD recordings, and export frames as PCD or CSV.

**[Try the point cloud in your browser](https://makephysical-netizen.github.io/sr18-studio/)**. Drag to orbit, scrub through seven synthetic frames, or download the current frame as a binary PCD. The demo runs without hardware or an app install.

The macOS app is currently a local preview. A publicly downloadable installer is pending Developer ID signing, notarization, and redistribution clearance. Follow this repository for updates.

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

If you run into a problem or want support for a specific setup, [open an issue](https://github.com/makephysical-netizen/sr18-studio/issues/new/choose). Include the browser or Studio version, OS, input type, and the steps you tried. Remove local paths, device identifiers, and private capture details before sharing diagnostics.
