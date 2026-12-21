# Six checks for a stationary LiDAR sequence

Run these six checks before interpreting a fixed LiDAR sequence. Use Python 3.9 or newer. No packages, sensor, account or ROS installation required.

Extract the complete ZIP, open index.html and run these commands in the extracted folder.

```sh
python3 test.py
python3 check.py sample my-results.csv
```

On Windows use `py -3` in place of `python3`. Compare your output with expected.csv. Choose a new output name for each run. In a source checkout, run `python3 example.py` then `python3 check.py example results.csv`.

## Bring your own frames

Create a directory containing distinct, single-frame PCD files and a UTF-8 frames.csv with one row per frame in time order.

```csv
file,time_s
a.pcd,0.0
b.pcd,0.2
```

Use strictly increasing frame timestamps in seconds relative to a common origin. Use the same sensor pose, axes and clock for all frames. XYZ must be in meters. Use scalar ASCII or uncompressed little-endian binary PCD with up to 200,000 points and 32 MiB per file. Run `python3 check.py my-folder output.csv`. No uploads. Keep sensitive recordings local.

The XY view uses +X right and +Y up. Distances for filtering are horizontal. Ignore returns below 0.05 m or above 100 m. Blank metrics indicate insufficient evidence. These example boxes use sensor coordinates. Inspect and adjust metrics() for your mounting pose before interpreting results. The 350 ms timeout assumes roughly 5 Hz. Video playback follows frame order at a fixed rate. Use the CSV for timing.

## Is the gate already cluttered?

Count returns inside 1 < x < 2, |y| < 0.4 and 0 < z < 1 m. A quiet gate may also be out of view. Confirm visibility with a labeled walk in each direction before counting people.

Gate returns rise from 0 to 77 at frame 10 and drop to 0 at frame 20.

## Check for close obstructions

Divide points within 0.5 m horizontal range by usable returns. A high share can come from mounting hardware, a nearby surface or the scene itself. Inspect the affected directions and compare empty and loaded bays before judging occupancy.

Near returns rise from 0% to 8.38% at frame 25.

## How stable is a stationary grid?

Project returns 1–6 m away and between −0.5 and 1 m in z onto a 20 cm grid. Divide intersection by union relative to frame zero. Repeat while stationary before trying a moving route with surveyed checkpoints. This measures grid repeatability, not localization accuracy.

Grid overlap drops to 90.476% when a panel appears.

## How repeatable is a depth reading?

Take the median x coordinate of returns inside 1 < x < 5, |y| < 0.4 and 0 < z < 1 m. Require ten points. Compare min and max across the clip. This is variation in a depth statistic. Absolute accuracy needs a reference, and volume needs a measured base.

Patch depth stays at 2.5 m. A median can hide a smaller foreground object.

## Can your timestamps support speed estimates?

Subtract consecutive host-synced frame timestamps in seconds and multiply by 1,000. The first frame has no interval. Verify the clock and track association before using a surveyed distance to estimate speed. Frame spacing alone cannot establish vehicle speed.

The largest interval is 600 ms at frame 35.

## Can static returns trigger a timer?

Count points inside 2 < x < 3, |y| < 0.4 and 0 < z < 1 m. Start the clock at ten returns and reset below ten or after a gap over 350 ms. The duration measures consecutive qualifying observations. Verify a background model and track identity before interpreting visits. For offline review only.

The timer reaches 6.8 s and resets at frame 35 after the gap.

Code, guides, generated sample files and synthetic videos in this kit use the MIT license. The scalar reader is adapted from SR18 Mount Planner. Independent hobby project by makephysical-netizen. No manufacturer endorsement.
