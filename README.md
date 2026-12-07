# SR18 Studio

SR18 Studio is my independent hobby project for exploring the Benewake SR18 on macOS. I use the Benewake SR18 SDK to receive sensor data, view 3D point clouds, replay recordings, and export point data.

Here I share setup notes, what I tested, and a synthetic playback sample you can generate with Python alone. The Studio steps use a local macOS review build. See [Benewake SR18](https://github.com/BenewakeTechnology/SR18) for the sensor specification and upstream SDK resources.

## First point cloud

Python 3.9 or later can create the sample without a sensor or any Python package dependencies.

```sh
python3 examples/make_pcd_timing_sample.py timing-sample
```

The command prints the frame and point counts and creates seven `.pcd` files plus `frame-times.txt` in the new folder. Use a new folder name for another run.

In SR18 Studio 1.6.4 on an Apple silicon Mac, choose **Open RAW / PCD…**, select the `timing-sample` folder itself, and click **Open**. The app should show **7** frames and **10,800** points in the current frame. Drag to orbit the cloud. Use **Next** to step or press **Play** to reach **7 / 7**. Enable **Loop** to return to frame 1 after frame 7. Use the same picker for an individual RAW or PCD file.

For scripted checks, you can launch Studio with the sample folder from the same Terminal directory. This command assumes Studio is installed in your user Applications folder.

```sh
open -n -a "$HOME/Applications/SR18 Studio.app" --args --pcd "$PWD/timing-sample"
```

The expected first-to-last duration is 9.6 seconds at 1×, 4.8 seconds at 2×, and 2.4 seconds at 4×, before app rendering and observation overhead. The filenames, file modification times, first point timestamps, and Studio timing manifest encode the same 1.2- and 2.0-second intervals.

## Choose a language

Click the globe **Language** button beside **Diagnostics**. The menu lists 22 languages by their native names and includes **Follow System**. You can also use **Language** in the macOS menu bar. Studio applies the selection immediately and remembers it. Some advanced diagnostics and device messages use English fallback.

## Connect a sensor

On an Apple silicon Mac with SR18 Studio installed, connect the SR18 data adapter, select it under **Data RX**, keep **Listen only · no commands** selected, and choose **Connect and Listen**. Select **Diagnostics** if the adapter appears but no points or telemetry arrive. Recordings describe the data received by the app.

## Compatibility

Two-way RAW and PCD exchange was verified with Studio 1.6.2 and SR18_LIDAR_VIEW 2.2.3 in Parallels Windows 11 ARM. See [Compatibility](COMPATIBILITY.md) for the versions tested, reproduction steps, and playback speed differences.

## Share a result

If you try the sample or your own SR18, you can share what happened in an issue. Include the Studio and macOS versions, input type, and steps to reproduce. Diagnostic excerpts are helpful after removing local paths, device identifiers, and any capture details you wish to keep private.
