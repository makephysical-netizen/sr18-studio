"""Summarize hand-labelled repeat observations. Keep missing trials separate from misses."""

import math
from collections import defaultdict
from .common import csv_in, csv_out, digest, dump, fresh, name, need, number

FIELDS = (
    "site",
    "condition",
    "device",
    "mount",
    "target",
    "range_m",
    "pitch_deg",
    "slope_deg",
    "trial",
    "truth",
    "observed",
    "reference_m",
    "measured_m",
)
GROUP = FIELDS[:8]
OUTPUT = GROUP + (
    "trials",
    "evaluable",
    "unknown",
    "seen",
    "misses",
    "clear",
    "false_positive",
    "measurements",
    "max_abs_error_m",
    "decision",
)


def analyze(file, out, repeats=3):
    need(type(repeats) == int and 1 <= repeats <= 1000, "invalid repeat count")
    groups = defaultdict(list)
    seen = set()
    for r in csv_in(file, FIELDS, 250000):
        key = tuple(name(r[k]) for k in GROUP[:5]) + tuple(number(r[k]) for k in GROUP[5:])
        need(key[5] > 0 and abs(key[6]) <= 180 and abs(key[7]) < 90, "invalid distance or angles")
        trial = name(r["trial"])
        need((key, trial) not in seen, "duplicate trial in group")
        seen.add((key, trial))
        truth = r["truth"]
        obs = r["observed"]
        need(
            truth in ("present", "absent") and obs in ("seen", "clear", "unknown"),
            "invalid observation",
        )
        if not r["measured_m"]:
            if r["reference_m"]:
                number(r["reference_m"])
            err = None
        else:
            need(
                truth == "present" and obs == "seen" and r["reference_m"],
                "measurement without an observed reference",
            )
            err = abs(number(r["reference_m"]) - number(r["measured_m"]))
        groups[key].append((truth, obs, err))
    need(groups, "no trials")
    result = []
    summaries = defaultdict(list)
    for key, rows in sorted(groups.items()):
        yes = sum(t == "present" and o == "seen" for t, o, _ in rows)
        miss = sum(t == "present" and o == "clear" for t, o, _ in rows)
        clear = sum(t == "absent" and o == "clear" for t, o, _ in rows)
        fp = sum(t == "absent" and o == "seen" for t, o, _ in rows)
        valid = yes + miss + fp + clear
        errors = [e for t, o, e in rows if e is not None]
        state = (
            "miss_or_false_positive"
            if miss + fp
            else "unknown"
            if valid != len(rows) or yes < repeats
            else "observed_at_sample"
        )
        row = dict(
            zip(
                OUTPUT,
                [
                    *key,
                    len(rows),
                    valid,
                    len(rows) - valid,
                    yes,
                    miss,
                    clear,
                    fp,
                    len(errors),
                    max(errors, default=None),
                    state,
                ],
            )
        )
        result.append(row)
        summaries[key[:5] + key[6:]].append(row)
    bands = []
    for key, rows in sorted(summaries.items()):
        ok = [r["range_m"] for r in rows if r["decision"] == "observed_at_sample"]
        bands.append(
            dict(
                zip(GROUP[:5] + GROUP[6:], key),
                nearest_confirmed_m=min(ok, default=None),
                observed_m=ok,
                unknown_m=[r["range_m"] for r in rows if r["decision"] == "unknown"],
                failed_m=[r["range_m"] for r in rows if r["decision"] == "miss_or_false_positive"],
            )
        )
    report = dict(
        schema="sr18.visibility/1",
        trials=len(seen),
        groups=len(groups),
        sha256=digest(file),
        conditions=bands,
        minimum_repeats=repeats,
        totals={k: sum(v[k] for v in result) for k in OUTPUT[8:-2]},
        note="Per-site sampled distances only. Unknown trials never count as clear. No interpolation, performance claim or control output.",
    )
    with fresh(out) as d:
        csv_out(d / "observations.csv", OUTPUT, result)
        dump(d / "report.json", report)
    return report


def fixture(out):
    rows = []
    for pitch in (0.0, -4.0):
        for condition, slope in (("flat", 0.0), ("ramp", 5.0), ("edge", 0.0)):
            for distance in (0.75, 1.25, 1.75, 2.25, 3.0):
                heights = [
                    0.30
                    + distance
                    * (
                        math.tan(math.radians(pitch - 8 + 48 * i / 17))
                        - math.tan(math.radians(slope))
                    )
                    for i in range(18)
                ]
                hit = any(0.05 <= z <= 0.10 for z in heights)
                for trial in range(4):
                    present = trial < 3
                    observed = (
                        "unknown"
                        if condition == "edge" and trial == 1 and distance < 2
                        else "seen"
                        if hit and present
                        else "clear"
                    )
                    rows.append(
                        dict(
                            zip(
                                FIELDS,
                                [
                                    "range",
                                    "%s" % condition,
                                    "ideal",
                                    "level" if pitch == 0 else "down",
                                    "low",
                                    distance,
                                    pitch,
                                    slope,
                                    "r" + str(trial),
                                    "present" if present else "absent",
                                    observed,
                                    distance if present else "",
                                    distance if observed == "seen" else "",
                                ],
                            )
                        )
                    )
    with fresh(out) as d:
        csv_out(d / "visibility.csv", FIELDS, rows)
        dump(
            d / "notes.json",
            dict(
                synthetic=True,
                models="Vertical plane through a 0.10 m front face. Uniform illustrative rays. 0.05 m cut.",
                edge="Manually removed observations. No vegetation or material response is modelled.",
                trials=120,
            ),
        )
