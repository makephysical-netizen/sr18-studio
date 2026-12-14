# From a PCD to a measured surface

Start in the lab root. If you have no sensor data, `python3 -m sr18_lab demo my-run` creates local coordinates, six independent controls and two small surfaces. Keep the entire run directory together.

## Know your frame

Use `exchange` for XYZ geometry. If you need timestamps, rings, intensity or message layout later, keep the original and use [Point Cloud Roundtrip](https://makephysical-netizen.github.io/sr18-studio/point-cloud-roundtrip.html) for the message-preserving workflow.

```sh
python3 -m sr18_lab exchange my-run/local-input.csv check-local \
  --axes local --unit mm --rpy 0 0 90 --translate 3 4 1 \
  --controls my-run/controls.csv
```

For this sample only, the input is in millimetres, yaw is 90 degrees and the offset is (3, 4, 1) metres. Check `check-local/report.json` for the transformation matrix, control residuals, discarded points, quantization and file hashes.

1. Use a scalar ASCII or uncompressed binary PCD, or a CSV with the exact header `x,y,z`. The reader requires finite coordinates, at most 200,000 retained points and a PCD under 32 MiB. Split larger inputs first.
2. Declare the source. `--axes sdk` maps to `(y, -x, z)` for the matching SR18 convention. `ros` and `local` retain XYZ. Origin triples in sensor frames and zero `distance_cm` returns are omitted. A local origin can be a valid control. Never infer axes from a file extension.
3. Declare `--unit m`, `cm` or `mm`. The transform uses metres and column vectors. Apply roll about X, pitch about Y, yaw about Z, then translation. Give controls as `id,x,y,z,local_x_m,local_y_m,local_z_m`. Use independent target values. The program evaluates the pose you supply.
4. Keep the project local. The GeoPackage uses undefined Cartesian SRS −1 for its features. It contains the required geographic definitions as unused records. There is no EPSG claim, scale adjustment or global registration. A missing ellipsoid warning is expected in some GIS tools. Do not assign a geographic CRS without a survey basis.

## Open the same geometry

- **PDAL** reads `check-local/local.las`. Try `pdal info --summary check-local/local.las`. Inspect point count, bounds, scale and offsets. The default LAS 1.2 format 0 coordinate step is 0.0001 m. Unavailable attributes are zero. Zero return numbers have no return-mode meaning.
- **QGIS** opens `check-local/local.gpkg` as a vector layer. Open the attribute table to compare `x_m`, `y_m` and `z_m`. Load `my-run/occluded-0.25/coverage.gpkg` separately. Style by `status` before plotting `dz_m`. An empty difference is unknown.
- **CloudCompare** can import `check-local/local.ply`. Accept the XYZ mapping. The PLY route works in builds without a LAS reader. Check the six coordinates before processing larger data.
- **Blender** can import the PLY as a mesh of vertices. For visible dots, open a fresh, empty scene at one metre per unit. Run the optional script with a local Blender executable. The script adds a mesh and instanced markers with a display radius of 18 mm. It does not clear or save your scene. The example is static.

```sh
blender --background --factory-startup --offline-mode --disable-autoexec \
  --python-exit-code 1 --python examples/blender_cloud.py -- check-local/local.ply
```

For interactive viewing, start Blender on a fresh scene without `--background`. The default cube may cover part of a cloud. Hide it in the Outliner, select the new Lab object and use View → Frame Selected. The script intentionally accepts only the small binary XYZ PLY variant written here.

## Measure a known box

The synthetic support is 4 × 3 m. A 2 × 2 m patch is 0.75 m above the reference. Its added volume is **3 m³**. The scene is registered and has a single height per surface except in the negative cases.

```sh
python3 -m sr18_lab surfaces my-run/surfaces/base.csv my-run/surfaces/current.csv box-run \
  --bounds 0 0 4 3 --step .25 --spread .02 --noise .005 --registered --single-surface
```

Use a new output folder and change `--step` to `.5` for the second grid. `--spread` is the largest permitted vertical range within a cell in either scan. `--noise` is the magnitude threshold for the change label. All dimensions are in metres. A noise threshold does not subtract small contributions from the arithmetic volume.

- Bounds include the lower edges and exclude the upper edges. Columns advance in X and rows in Y. Each paired cell uses the difference between the two mean heights. Added and removed quantities are positive magnitudes. Net is added minus removed.
- The registration and single-surface options are declarations by the caller. Withhold either if unsure. A missing cell, excessive vertical spread or a missing declaration suppresses the total and returns code 3. Inspect `grid.csv` and `coverage.gpkg` even on refusal.
- With a step of 0.25 m, expect 192 cells. At 0.50 m, expect 48 cells. `occluded.csv` is missing 0.25 m². `layers.csv` adds a second height. Neither supports a full volume.

### Check in CloudCompare

Open `base.ply` and `current.ply` from the same output directory. Select both clouds and use **Tools → Volume → Compute 2.5D volume**. Set Ground to base, Ceil to current, projection to Z, average height and leave empty cells empty. Set the step **before** editing the grid.

| Step | Edit grid center X, Y | Width X, Y between outer cell centers | Check size | Surface | Volume |
| --- | --- | --- | --- | --- | --- |
| 0.25 m | 2, 1.5 | 3.75, 2.75 | 16 × 12 | 12.000 m² | 3.000 m³ |
| 0.50 m | 2, 1.5 | 3.50, 2.50 | 8 × 6 | 12.000 m² | 3.000 m³ |

Use **Update** and check both area and volume. On the tested version the automatic bounds returned the correct volume with a larger area. In the occluded example the tool still reports a partial total. Our check refuses to extrapolate. The distinction matters when comparing two scans.

## Check signed changes

```sh
python3 -m venv .change-env
.change-env/bin/python -m pip install "py4dgeo==1.2.1"
PYTHONPATH=. .change-env/bin/python examples/change.py change-run
```

The script generates horizontal surfaces and runs [py4dgeo M3C2](https://py4dgeo.readthedocs.io/en/latest/m3c2.html). It uses the known upward normal, a 0.24 m cylinder radius, a 0.24 m half-length along the normal and a 0.001 m assumed registration error. A small probe checks the cylinder in both directions. It includes the test point 0.18 m along the normal and excludes the ones 0.27 m along it and 0.26 m off axis. With py4dgeo 1.2.1, setting the half-length below the radius can still include points outside that shorter interval.

Open `change-run/change-map.svg` in a browser. Each panel covers 4 m by 3 m and uses the same local axes. The repeated surface should show no resolved change. The second panel shows a 30 mm rise and a 10 mm fall. In the third, 60 core points lack support. The white strip excludes the step edge. Use `differences.csv` for individual estimates and `report.json` for the parameters. The third-party library may create a log in the current directory. Real surfaces need their own normals, registration checks and noise measurements.

See the [CloudCompare volume guide](https://www.cloudcompare.org/doc/wiki/index.php?title=2.5D_Volume), [GeoPackage specification](https://www.geopackage.org/spec/) and [lab verification](../VERIFICATION.md).

