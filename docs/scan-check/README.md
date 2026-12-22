Try [Scan Check](https://makephysical-netizen.github.io/sr18-studio/scan-check/) or [watch the 24-second walkthrough](https://makephysical-netizen.github.io/sr18-studio/scan-check/scan.mp4). This independent hobby project works without a sensor, ROS or an account.

1. Extract the ZIP completely and open index.html in a modern browser. Try the VLP-16 example. The 220–230 degree sector loses all 66 returns when you keep only Z within ±0.5 m.
2. Open your own PCD or CSV. Confirm units and a sensor-centered Z-up frame only if known. Drag a rectangle. Save HTML for review, JSON for replay and CSV for the 36 sectors. HTML includes a plot of your scan.
3. With Python 3.9+ and no dependencies, run these commands in the extracted folder.

```sh
python3 verify.py
python3 test_scan.py
python3 scan.py sample.pcd --unit m --centered --box 1 3 -0.4 0.4 -0.5 0.5
```

Expect 80 points with a median 3D distance of 2.930 m. To repeat a browser measurement, use the same input and run `python3 scan.py input.pcd --replay scan-check.json`. To check multiple captures, run `python3 scan.py --sequence frames.csv --unit m --centered` with adjacent PCD filenames and strictly increasing time in seconds under file,time_s. Each scan is analyzed separately.

File compatibility tested on 125 SR18 binary frames and five KUCL Velodyne VLP-16 ASCII scans. Scalar XYZ float32/64 PCD 0.7, ASCII or little-endian uncompressed binary, or plain numeric CSV with x,y,z headers. Limit 500,000 rows and 64 MiB per file. Analysis uses XYZ only. No driver, SDK, alignment or device certification. Missing returns are unknown. Do not infer physical obstruction or safe passage. Mobile hardware and independent usability review are pending.

Code under MIT. Example data and visualizations under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [KUCL v1.0](https://doi.org/10.5281/zenodo.2640062) by Jaehyeon Kang and Nakju Lett Doh, Korea University. Indoor scan 04 converted to PCD, plotted and summarized. See NOTICE.txt for changes. No SR18 recordings included.
