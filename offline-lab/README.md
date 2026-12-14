# SR18 Offline Lab

**[Try the zone counter](https://makephysical-netizen.github.io/sr18-studio/offline-lab.html)** · [Download the full ZIP](https://github.com/makephysical-netizen/sr18-studio/releases/download/offline-lab-v0.1.0/SR18_Offline_Lab_0.1.0.zip) · [Get the Python wheel](https://github.com/makephysical-netizen/sr18-studio/releases/download/offline-lab-v0.1.0/sr18_offline_lab-0.1.0-py3-none-any.whl) · [Checksums](https://github.com/makephysical-netizen/sr18-studio/releases/tag/offline-lab-v0.1.0)

Can you tell whether an object crossed a zone if the track disappears halfway through? Try track E in the browser. Then try a known box, an intentionally bad mapping run or ten labelled point clouds. All these exercises work without a sensor.

I built this as a hobby project for working with LiDAR data. I am independent of Benewake. Everything here runs locally. The bundled inputs are synthetic.

## Start in one minute

Unzip the full kit, open a terminal in the folder that contains this README and run the following commands. You need Python 3.9 or later. On Windows you can substitute `py -3` for `python3`.

```sh
python3 -m sr18_lab demo my-run
python3 -m sr18_lab check-cuboids my-run/cuboids/sly.zip
```

Open `my-run/summary.json`. You should see **8 matched events, 3.0 m³, 10 labelled frames and a 15 ms offset**. The generated files include a pair of point clouds for a survey tool and a sample CVAT archive. The command never opens a port, talks to a sensor or fetches data. Choose a fresh output name for each run.

## Pick a task

| Question | Where to start | What to inspect |
| --- | --- | --- |
| Which visits count? | [Play the eight tracks](https://makephysical-netizen.github.io/sr18-studio/offline-lab.html) | `my-run/visits/events.csv` and `unknown.csv` |
| I have PCD files but no tracks. | [Build short track segments](#start-with-a-fixed-pcd-sequence) | Check which visits remain after removing a scan |
| Will ROS 2 replay the data? | [Build the Jazzy package](ros2/sr18_offline_lab/README.md) | Seven clouds, 280 IMU messages, a TF chain and a restart |
| What does an obstacle layer retain? | [Compare two Nav2 paths](ros2/sr18_offline_lab/README.md#compare-obstacle-observations) | A shared timeline of valid returns, gaps and missing sectors |
| Can a simulated sensor see the reference objects? | [Try Gazebo Harmonic](ros2/sr18_offline_lab/README.md#run-the-gazebo-exercise) | 18 rings, two simulated rates and five surfaces |
| Can I use PCD in GIS or a 3D tool? | [Local geometry exchange](guides/survey.md) | LAS, PLY, CSV, PCD and a GeoPackage in metres |
| Did the surface move? | [Volume and change](guides/survey.md#measure-a-known-box) | Coverage, missing cells, volume and an optional M3C2 check |
| Is my trajectory any good? | [Score a loop](guides/learning.md) | Two wall spans, per-pose errors and a failure case |
| Can I round-trip 3D boxes? | [CVAT exercise](guides/learning.md#round-trip-ten-labelled-frames) | Frame association, 4,030 ordered points and 112 corners |
| Can I trust a sensor transform? | [IMU and camera checks](guides/evidence.md) | Held-out errors, missing motion and clock offsets |
| What can I measure outdoors? | [Repeated observations and stem sections](guides/evidence.md#record-repeated-observations) | Observed distances, unknown trials and refused fits |

## Install the Python commands

The wheel contains the standard library tools and small fixtures. Get the ZIP for the separate ROS package, lesson files, optional examples and browser app. No package registry account is needed.

```sh
python3 -m venv .lab
.lab/bin/python -m pip install --no-index --no-deps ./sr18_offline_lab-0.1.0-py3-none-any.whl
.lab/bin/sr18-lab --version
.lab/bin/sr18-lab demo another-run
.lab/bin/python -m pip uninstall -y sr18-offline-lab
```

Use `.lab\Scripts\python.exe` and `.lab\Scripts\sr18-lab.exe` on Windows. If you have only the ZIP, running `python3 -m sr18_lab` from the extracted root works without installation. Run `python3 -m unittest discover -s tests` there to repeat the core tests. The examples that need additional tools say so in their guides.

## Count visits from a CSV

```sh
python3 -m sr18_lab zones my-run/tracks.csv visits-2 \
  --truth my-run/truth.csv --bounds -1 -1 1 1 --margin 0.10 --gap-ms 450
```

Start with existing anonymous **tracks** in one local frame. You supply the detections and their IDs. The columns are `time_ns,track,x_m,y_m,visible`. Use increasing integer nanoseconds within each ID. Repeat an identical observation if needed. Conflicting duplicates are refused. IDs start with a letter or digit and may contain ASCII letters, digits, underscores and hyphens, up to 32 characters. Leave both coordinates empty when `visible` is 0. Use 1 for an observed position.

Bounds are `xmin ymin xmax ymax` in metres. An observation inside the smaller rectangle starts a visit. An observation outside the larger rectangle ends it. The band in between retains an established state. At the start of a track, a position in that band is uncertain. A long gap, occlusion or jump across the zone without an interior sample cannot establish a crossing.

- `events.csv` reports the first observed sample of each transition. `bracket_ns` is the interval over which that transition could have occurred. `dwell_ns` sums observed inside intervals in the uninterrupted visit.
- `unknown.csv` records gaps. A visit that resumes inside can later have an `open_start` exit. Partial starts and ends are separate from observed entries and exits.
- `tracks.csv` accounts for every interval between the first and last sample of each track. Sum across tracks to get track time. This can exceed elapsed wall time.
- `--truth` compares track ID, exact observation time, event, edge and movement with independent labels. The supplied reference is for the default settings.

Import nanosecond columns as **text** in spreadsheet software. Browser inputs are limited to 4 MiB, 15,000 rows and 64 tracks. The Python CSV reader accepts up to one million track rows and 256 MiB. Split large jobs into independent sessions.

## Start with a fixed PCD sequence

Use the full ZIP for this separate example. The browser and the `zones` command take tracks. This example starts one step earlier and builds short anonymous tracks from point clouds taken at a fixed position.

Run in the extracted root with Python 3.9 or later. The `-S` option keeps this example independent of installed packages.

```sh
python3 -S -m examples.pcd_visits make fixed
python3 -S -m examples.pcd_visits run fixed/sequence.csv counted --axes local --unit m --height 0.3 1.2 --truth fixed/truth.csv
python3 -S -m examples.pcd_visits run fixed/gap.csv interrupted --axes local --unit m --height 0.3 1.2
```

Both runs use the same two moving patches. In the second, the scan that would show both entries is missing.

| Inspect | Full sequence | One missing scan |
| --- | ---: | ---: |
| Observed entries | 2 | 0 |
| Observed exits | 2 | 2 |
| Complete through visits | 2 | 0 |
| Segments already inside on first observation | 0 | 2 |
| Elapsed time between the scans on either side of the gap | 0 s | 0.4 s |

Open `offline-lab.html` from the ZIP and drop `counted/tracks.csv` on the map. Try `interrupted/tracks.csv` next. The second pair of exits has `open_start` in `visits/events.csv`. The example ends the old segments at the first missed observation. It starts new IDs when the patches reappear. It never fills a gap with an invented path.

### Use a short stationary recording

Put an ordered `sequence.csv` beside your PCD files. Each row needs a strictly increasing integer time in nanoseconds. Use source timestamps. List one or more clear background scans first. All frames must share the same fixed sensor pose, axes and units.

```csv
time_ns,role,file
200000000,empty,background.pcd
400000000,scan,frame-01.pcd
600000000,missing,
800000000,scan,frame-03.pcd
```

- Use `empty` for a reference with the area of interest empty and some background returns in the chosen height range. Use `scan` for observations and `missing` for a missing frame. Keep the filename blank only for `missing`. Use simple PCD filenames in the same folder. Nested paths and compressed PCD are unsupported.
- Give `--axes local` or `--axes ros` for coordinates already in the analysis frame. With `--axes sdk`, the local XYZ values are `(Y, -X, Z)`. Give `--unit m`, `cm` or `mm` for input coordinates. The height interval and `--bounds xmin ymin xmax ymax` are always in local metres. Pre-transform tilted or moving data into a fixed frame before using the example.
- The default zone spans −1 m to +1 m in X and Y. Set the same bounds, margin and gap in the browser if you change them. The example accepts up to 3,000 rows, 512 MiB of PCD data in total, 32 MiB per PCD and 100,000 segment rows. Check `fits_browser_limits` before importing.
- The detector subtracts occupied 10 cm XY cells in the height window, including the eight neighbours of each reference cell. It joins touching foreground cells, including diagonals. It keeps components of at least four cells that span no more than 12 cells on either axis. Each occupied cell has equal weight in the center.
- A link requires exactly one candidate in both directions within `0.10 m + speed × elapsed seconds`. The default `--speed` is 2 m/s and `--gap-ms` is 450. Even a unique match can be wrong. Clutter, sparse returns, a changed background, merged targets or sensor motion can split or swap segments. This example does not classify objects or estimate the number of people.
- Inspect `frames.csv` for rejected components, ambiguous links and lost segments. In `report.json`, `scene_gap_ns` sums intervals touching a missing frame or exceeding the gap threshold. Uncertainty within individual observed segments is accounted for separately in `visits/unknown.csv`. The two measures have different denominators. If no component is seen, `visits` is null and there is no visits directory. That outcome cannot confirm an empty area.

The supplied labels assume the clean sequence, the example's initial ID order and the default settings. To evaluate a different clip, establish independent event labels and align IDs first. Avoid collecting identifiable information.

## Record your own trial

Use the [blank study, reception and observation templates](recipes/README.md) to pair closed files with independent references, verify hashes and flag missing context. Keep populated records outside the code folder.

## Boundaries and feedback

Exit code 0 means the command completed. Read the report for per-item exclusions. Code 2 means invalid input or an I/O failure. Code 3 means a comparison missed its reference or a requested conclusion was withheld. The report is retained in that case. A completed exercise cannot establish physical accuracy, return modes, calibration or vehicle suitability.

See the [verification record](VERIFICATION.md), [licensing notes](NOTICE.txt) and [MIT licence](LICENSE). To [report an issue](https://github.com/makephysical-netizen/sr18-studio/issues), include the command, OS, Python or tool version and the smallest synthetic input that reproduces it. Please remove real recordings, locations, device identifiers and private paths.

