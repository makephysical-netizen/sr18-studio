# Can a good-looking map be wrong?

## Score a loop

Try a three-minute synthetic trajectory from the included lesson. You need no mapping libraries for this part. The estimate was generated with the plane example. The reference comes from the analytic path. We never fit a transform to the reference when scoring.

```sh
python3 -m sr18_lab grade lesson/estimated.csv lesson/reference.csv score-a
```

Compare `score-a/score.json` with `lesson/expected.json`. Use 1e-9 as an absolute tolerance for this fixed-input numerical comparison. File digests assume the supplied LF line endings. Compare 901 poses, 896 one-second relative pairs, position APE RMSE of about 0.006176 m and position RPE RMSE of about 0.000174 m. The per-pose values are in `score-a/residuals.csv`.

- Both files must use `time_ns,x_m,y_m,z_m,qx,qy,qz,qw`. Poses map sensor coordinates into one common fixed frame. Supply unit quaternions in XYZW order and monotonically increasing integer nanoseconds.
- Each timestamp must match exactly. Choose `--lag-ns` for relative pose errors. Pairs without an exact time difference are excluded from RPE. The program stops if there are no such pairs.
- Absolute pose error compares the estimate and reference at one timestamp. Relative pose error compares the two rigid displacements across a lag. Translation uses the Euclidean norm in metres. Rotation uses the shortest angular difference in degrees. There is no scale fitting, interpolation or automatic time shift.
- Only use APE and RPE with an independent reference in a known common frame. A small start-to-end displacement does not establish that the intermediate poses are correct.

## Make the data and map yourself

The following POSIX commands set up a separate optional environment. Run them in the lab root. The fixed scoring exercise above remains available if a package has no binary for your machine.

```sh
python3 -m venv .loop-env
.loop-env/bin/python -m pip install numpy scipy
PYTHONPATH=. .loop-env/bin/python examples/loop.py warmup --seconds 30
PYTHONPATH=. .loop-env/bin/python examples/loop.py loop-a --seconds 180 --trial A
PYTHONPATH=. .loop-env/bin/python examples/loop.py loop-b --seconds 180 --trial B
```

Start with the 151-frame warm-up. Open `warmup/map.pcd` and compare the two wall spans in `warmup/evaluation/score.json` with 11.0 m and 10.5 m. The software looks only near these reference walls. Inspect the whole trajectory as well. This measurement can look good even for a bad map. Do not use the `--lab-map` option outside the generated room.

The two longer runs have slightly different routes and independent noise seeds. They use 18 illustrative elevation angles, 240 columns and instantaneous scans at 5 Hz. This sampling grid was chosen for the exercise. There is no per-ray timing, calibrated beam table, real IMU or motion compensation. Nothing here measures physical hardware.

`run.json` gives the local elapsed time and the registration cost. `settings.json` gives the algorithm settings. `condition.csv` in the plane example records retained correspondences, iterations, conditioning and convergence for each update. Review rows with `converged=False`. These poses remain in the score. The small teaching implementation uses organized input and local normals. It is specific to this scene.

## Keep a failing run

```sh
.loop-env/bin/python -m pip install "kiss-icp==1.3.0"
PYTHONPATH=. .loop-env/bin/python examples/loop.py comparison --seconds 180 --trial A --engine kiss
```

This runs [KISS-ICP](https://github.com/PRBonn/kiss-icp) with separate settings and the same generated observations. The slow, regularly spaced sweeps can give a large orientation error on this fixture. In one run the two wall spans looked close, yet positional APE was almost 3 m. Keep that outcome for the lesson. These settings and this room cannot rank algorithms for a real mobile platform.

To share a result with a colleague, send the synthetic estimate, reference, algorithm settings and score. Ask them to score the same inputs, then compare both file hashes, pose count, pair count, errors, Python version and elapsed time. Regenerating a map with another library version is a separate test.

## Round-trip ten labelled frames

1. Run `python3 -m sr18_lab make cuboids boxes`. Inspect `boxes/boxes.csv`. Frames run from `frame_000.pcd` to `frame_009.pcd`. The label set contains `box` and `ignore` as cuboids. The latter is a separate class, not an automatic exclusion flag.
2. Use the 3D point cloud workflow in [CVAT](https://docs.cvat.ai/docs/annotation/manual-annotation/modes/3d-object-annotation/). Create a local task with those two classes and the ten PCD files in `frames.zip` in lexical order. Extract the PCD files first if the task creation dialog needs individual inputs.
3. Import `boxes/sly.zip` as **Sly Point Cloud Format 1.0** annotations for the task. Export the same format **with media** to a new ZIP. Keep the original name of each frame. CVAT may change the order of ZIP members or allocate new internal keys.
4. Run `python3 -m sr18_lab check-cuboids exported.zip`. Expect ten box labels, four ignore labels, 112 ordered corners and 4,030 ordered XYZ points. A labels-only export requires `--labels-only`. Its result explicitly omits the point check.

The fixture uses local metres, right-handed Z up and yaw in radians. A box is given by center, roll, pitch, yaw, length, width and height. The small converter accepts only yaw rotations, one box and at most one ignore cuboid per frame. To repack a working copy, put the ten XYZ-only PCD files in `frames` and run `python3 -m sr18_lab pack-cuboids boxes/boxes.csv frames repacked`. This is a narrow format exercise. The built-in verifier always compares with the original synthetic scene.

The verification used the actual CVAT backend import and export functions with a disposable test database. The web upload workflow may vary by installation. Treat exports from real tasks as private. They can contain contributor details.

[Back to the lab](../README.md) · [Verification](../VERIFICATION.md)

