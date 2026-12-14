# Bring your own evidence

These are blank, English templates. Copy them to a **private, non-synced folder** before editing. Record only where authorized. Keep raw files and capture notes local. Never commit a completed card or an unreviewed report with the code.

## Match a recording to its references

Use `record-template.csv`. Each row links one file to one trial. Place the card and its files in the same directory and use short local basenames. Select opaque run and trial IDs, not people, sites or serial numbers. Use a new run ID for each study.

1. For each trial, provide a `capture` and a `reference` row. Use a lowercase SHA-256 of each closed file. Examples of local hashing tools are `shasum -a 256` on macOS and `sha256sum` on Ubuntu.
2. Enter the same device alias, mount revision, axes convention, clock identifier and reference ID on all rows of that trial. Describe the axes, units, position of the sensor origin, reference instrument and uncertainty in the local evidence. A clock label does not establish synchronization.
3. Use integer nanoseconds in the stated time base. For a still reference file, use its applicability interval. Mark the review state as `unknown`, `local_only` or `review_requested`. No option grants permission to distribute.
4. Run `python3 examples/check_record.py /path/to/your/card.csv` in the lab root. A mismatch or missing role returns 3. An invalid card returns 2. There is no parsing of recordings or automatic assertion that a measurement is physically correct.

| Case | Additional roles | Independent evidence to retain |
| --- | --- | --- |
| `target` | None | Two independent trials at different measured distances from the same origin |
| `loop` | timing, pose | Two traversals, start and end references, two wall spans and separate pose truth if available |
| `low_box` | timing, events | Empty scene, insert, hold, remove, occlusion, distance and dimensions |
| `terrain` | timing | Surface type, measured slope, reference object, mounting angle and repeated observations |
| `receiver` | timing, quality | Exact transport, driver, mode readback, packet counts and evidence of a restored baseline |
| `imu` | timing, events, mount, calibration | Signed rotations and resets, static control and independent cloud directions |
| `camera` | timing, mount, calibration | Paired timestamps, allowed image area, intrinsics, transform direction and holdouts |
| `mount` | mount | Measured platform envelope, sensor pose, separate upright and inverted controls |
| `volume` or `repeat` | None | Same local datum, scale, independent volume or change value, missing-area mask |
| `warehouse` | mount | Separate unloaded and loaded states, beam height, openings, distance, bearing and occlusion |
| `orchard` | pose | Row control, height grid, independent cross-track reference, separate turns and missing plants |
| `stem` | None | Stem labels, local section heights, tape readings, view coverage and distance |
| `industry` | quality | One approved site and condition at a time, a static reference and pre-declared tolerances |
| `offline` | timing, pose, quality | An approved recording with a common clock, independent reference and explicit invalid intervals |

Each role appears at most once per trial. Use an index file as the role when several related observations are needed. The checker hashes only the card's named files. A matching index does not verify its contents. A second copy of a capture does not count as independent evidence. Keep an original, unmodified master and record any processing in your notes.

## Compare reception without guessing configuration

Use `receiver-template.csv` for a receive-only baseline and for separately authorized comparisons. Keep the measured driver version, exact adapter identity, firmware status and host details local. Record **elapsed** time, bytes, packet totals, CRC rejects, sequence gaps and angular gaps separately. Watch each stable condition for at least ten minutes and retain the quality report. A longer test is useful for infrequent faults. Mark an unknown or unavailable counter explicitly.

Receiving measurements does not prove that a configuration path exists. Confirm the specific unit, supported harness, interface levels, firmware, authorized tool, readback method and restoration procedure with the supplier before attempting a change. No command in this package configures a device.

Verify rate against independent readback, elapsed time and the number of angular samples per turn. Multi-return evaluation requires distinct ranges from the same firing in repeated complete sweeps. Packet counts alone cannot establish it. Repeat the original baseline after a verified restoration. Keep unrelated test environments separate.

## Repeated observations

`observation-template.csv` is the blank input for `python3 -m sr18_lab visibility`. See the [evidence guide](../guides/evidence.md). Use separate condition labels and reference tables for different targets, devices or applications. This common schema does not replace a dedicated, validated detector.

[Back to the lab](../README.md)

