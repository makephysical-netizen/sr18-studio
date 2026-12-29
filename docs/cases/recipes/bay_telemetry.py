"""Build a ThingsBoard telemetry preview from the two 10 Hz warehouse samples.

Python 3.10+ with the standard library. Offline only. No sensor or account needed.
Try: python3 bay_telemetry.py pallet_dwell-gap.csv --minimum-ms 500
To save JSON, redirect stdout to a new file. The epoch is arbitrary.
Code under MIT, examples under CC BY 4.0. See NOTICE.txt.
"""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re


START_MS = 1767225600000  # 2026-01-01 UTC. Synthetic time only.
STEP_MS = 100
END_MS = 10000
GAP_LIMIT_MS = 350
GRID = range(0, END_MS + 1, STEP_MS)


def read_csv(path):
    """Read the exercise's relative seconds, never infer a zero from a blank."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 32768:
        raise ValueError("Choose a small CSV from the exercise.")
    with path.open(encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src, strict=True)
        if next(rows, None) != ["time_s", "present_A", "present_B"]:
            raise ValueError("Expected time_s,present_A,present_B.")
        previous = -1
        samples = {}
        for line, row in enumerate(rows, 2):
            if len(row) != 3 or not re.fullmatch(r"[0-9]{1,2}(?:[.][0-9]{1,6})?", row[0]):
                raise ValueError(f"Row {line} needs relative seconds and two flags.")
            ms = Decimal(row[0]) * 1000
            if ms != int(ms) or int(ms) not in GRID or ms <= previous:
                raise ValueError(f"Row {line} must advance on the 0.1 s grid from 0 to 10 s.")
            if not all(flag in ("0", "1") for flag in row[1:]):
                raise ValueError(f"Use 0 or 1 in row {line}. Omit a missing frame entirely.")
            previous = int(ms)
            samples[previous] = (int(row[1]), int(row[2]))
    if not samples:
        raise ValueError("The exercise requires at least one observation.")
    return samples


def replay(samples, minimum_ms=500):
    """Emit a display update at each tick, including explicit missing ticks.

    One tick with no observation has no occupancy estimate. A gap longer
    than 350 ms between observations also restarts the demonstration timer.
    This assumes both flags come from the same frame. Do not use one bay's
    timestamp to infer freshness for a separate device.
    """
    if type(minimum_ms) is not int or not 0 < minimum_ms <= END_MS:
        raise ValueError("Use an integer minimum from 1 to 10000 ms.")
    if not samples or any(type(t) is not int or t not in GRID for t in samples):
        raise ValueError("Use at least one observation on the 100 ms grid.")
    since = [None, None]
    previous = None
    for ms in GRID:
        fresh = ms in samples
        states = ["UNKNOWN", "UNKNOWN"]
        label = "Unknown"
        if fresh:
            flags = samples[ms]
            if not isinstance(flags, (tuple, list)) or len(flags) != 2 or any(
                type(x) is not int or x not in (0, 1) for x in flags
            ):
                raise ValueError("Each observation needs two binary flags.")
            if previous is None or ms - previous > GAP_LIMIT_MS:
                since = [None, None]
            for i, flag in enumerate(flags):
                if not flag:
                    since[i] = None
                    states[i] = "NO_RETURN"
                else:
                    if since[i] is None:
                        since[i] = ms
                    states[i] = "QUALIFIED" if ms - since[i] >= minimum_ms else "WAITING"
            previous = ms
            label = str(states.count("QUALIFIED")) + " / 2"
        yield {
            "ts": START_MS + ms,
            "values": {
                "sim_observed": fresh,
                "sim_bay_a": states[0],
                "sim_bay_b": states[1],
                "sim_count_label": label,
            },
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--minimum-ms", type=int, default=500)
    args = parser.parse_args()
    try:
        packets = list(replay(read_csv(args.csv), args.minimum_ms))
    except (ValueError, InvalidOperation, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(packets, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
