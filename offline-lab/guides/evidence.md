# What can these observations establish?

All examples run in the lab root after `python3 -m sr18_lab demo my-run`. They exercise arithmetic, reporting and refusal rules. The simulated motion, projections and geometry are independent examples. Do not fuse them into a sensor recording.

## Compare signed gyro motion

```sh
python3 -m sr18_lab motion my-run/motion/imu.csv motion-result \
  --markers my-run/motion/markers.csv --rpy 0 0 0
```

The IMU columns are `time_ns,ax,ay,az,wx,wy,wz` in nanoseconds, m/s² and rad/s. Begin at rest for at least 0.5 seconds. Apply the known IMU-to-reference rotation with `--rpy` in degrees, roll then pitch then yaw. The tool estimates a constant initial gyro bias, writes the transformed samples and flags non-increasing times or gaps. The default gap limit is 12 ms. Set it for your own sample interval.

The optional markers use `start_ns,end_ns,axis,reference_deg,split`. They describe non-overlapping signed changes about one axis (`x`, `y` or `z`) from an **independent** observation. Mark both signs on all three axes twice, once as `fit` and again as `holdout`. Leave enough data at each end for the time search. Record intervals with changing rates. An entire motion bracketed by long stops often tells you little about timing.

The program integrates each rate over candidate intervals. It adds each trial offset to reference times and picks the smallest vector error on the fit set. The grid is 1 ms and the default range is ±40 ms. Review `offsets.csv` and `residuals.csv`. Flat or boundary minima, a missing sign, a gap, or excessive held-out error block acceptance. The synthetic input uses analytic gyro intervals with a +15 ms offset and constant rest acceleration as a separate control. The first 0.5 seconds supply a rest check only.

No marker file gives a trace and a limited report with exit code 3. The script cannot determine the position of the IMU, absolute clock synchronization or a real sensor's axis convention. Those require independent evidence.

## Check an existing camera transform

```sh
python3 -m sr18_lab project my-run/projection/pairs.csv \
  my-run/projection/camera.json projected
```

Use rectified pinhole observations only. `camera_from_lidar` maps LiDAR points into the camera frame with X right, Y down and Z forward. Rotation is a right-handed 3 × 3 matrix, translation is in metres and the camera-minus-LiDAR clock offset is in nanoseconds. Pair measurements using an independent clock source before running this check.

Follow the exact header of `pairs.csv`. Use a distinct frame ID for each timestamp pair. Split whole frames into `reference` and `holdout` groups. Both must include static and moving observations. Each group needs at least three paired observations. A blank pixel pair means the reference point is outside the image. An in-frame prediction then triggers an overlap mismatch.

Review `mask.csv` before looking at `overlay.svg`. The overlay combines the first 5,000 paired projections across frames. White circles show reference pixels, green dots show projected pixels and orange lines show discrepancies. The default maximums are 3 ms and 2 pixels. These are teaching thresholds. The script does not solve camera parameters, correct distortion or model occlusion.

## Record repeated observations

```sh
python3 -m sr18_lab visibility my-run/visibility/visibility.csv repeat-check --repeats 3
```

Use one row for each independently labelled observation. The grouping key includes site, condition, device, mount, target, range, pitch and slope. Give every trial in a group a unique anonymous ID. Store `present` or `absent` for truth and `seen`, `clear` or `unknown` for the observation. A measured dimension requires a detected target and a reference dimension.

For example, keep a level test and a slope test separate. Record a dropped frame as unknown. Report a miss only if an evaluable observation said clear when the target was present. Use the sampled distances in the report. Gaps between them can hide blind bands. The example's edge condition removes observations by design and cannot establish performance in vegetation.

The same observation table can distinguish unloaded from loaded targets or two conditions at a single work site. Set the dimension and tolerance independently, use a separate control and record obscured regions. It cannot infer pallet openings, crop rows, dust performance, a moving platform's pose or suitability for a task.

## Fit a stem section

```sh
python3 -m sr18_lab sections my-run/sections/points.csv my-run/sections/tape.csv stems
```

Begin with separately identified, vertical stems and a local vertical datum. Give each tree its own measured section height, tape diameter and range. The synthetic 1.3 m height is just one example. The default slice has a half-width of 25 mm. Retain the selected points and the tape record together.

The program fits a circle on unique horizontal coordinates, then checks conditioning, radius, observed arc, angular sectors and radial residuals. It needs at least 12 unique points, a 150° arc, ten occupied 15° sectors, a radius from 0.02 to 1 m and RMS residual no greater than 8 mm or 5% of radius, whichever is smaller. Review short arcs, noncircular sections and missing points separately. With the supplied data, T1 and T2 fit. Four other cases are refused. The measurement CSV rounds displayed values to nine decimal places for reproducible comparisons. The reported digits do not imply measurement accuracy. These heuristics require validation against real measurements before field use.

[Back to the lab](../README.md) · [Verification](../VERIFICATION.md)

