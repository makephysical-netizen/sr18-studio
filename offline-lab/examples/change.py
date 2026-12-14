#!/usr/bin/env python3
"""Use py4dgeo M3C2 on the registered, synthetic horizontal surfaces only."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import py4dgeo as pg
from sr18_lab.common import csv_out, dump, fresh, need
from sr18_lab.surfaces import fixture


RADIUS = 0.24
HALF_LENGTH = 0.24
UP = np.array([[0.0, 0.0, 1.0]])


def compare(before, after, core):
    model = pg.M3C2(
        epochs=(pg.Epoch(before.copy()), pg.Epoch(after.copy())),
        corepoints=core.copy(),
        corepoint_normals=UP.copy(),
        cyl_radius=RADIUS,
        max_distance=HALF_LENGTH,
        registration_error=0.001,
    )
    return model.run()


def check_cylinder():
    """Test both ends of the search cylinder before evaluating a surface."""
    base = np.array([[0, 0, 0], [0.01, 0, 0], [-0.01, 0, 0], [0, 0.01, 0]], dtype=float)
    for sign in (-1, 1):
        extra = [[0, 0, sign * 0.18], [0.04, 0, sign * 0.27], [0.26, 0, sign * 0.02]]
        dist, unc = compare(base, np.vstack((base, extra)), np.zeros((1, 3)))
        need(
            unc["num_samples1"][0] == 4
            and unc["num_samples2"][0] == 5
            and abs(dist[0] - sign * 0.036) < 1e-10,
            "unexpected cylinder support or sign, check the py4dgeo version",
        )


def change_map(rows):
    """A static map for this 4 m by 3 m fixture. No external files or JavaScript."""
    colors = {"rise": "#008069", "fall": "#b45422", "unresolved": "#b9cbd6", "unknown": "#354051"}
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 420" role="img">',
        "<title>Signed surface differences in a synthetic 4 m by 3 m patch</title>",
        "<desc>From left to right: repeat scan, known steps, and a gap. The white strip is excluded. "
        "Each plotted core point represents a location on a 0.125 m grid.</desc>",
        '<rect width="1000" height="420" fill="white"/>',
        '<g font-family="sans-serif" fill="#1e3740" font-size="14">',
        '<text x="30" y="34" font-size="22" font-weight="bold">Surface change along +Z</text>',
        '<text x="970" y="32" text-anchor="end">Synthetic data · local metres</text>',
    ]
    headings = {"repeat": "Repeat scan", "moved": "Known steps", "missing": "Coverage gap"}
    for i, (case, title) in enumerate(headings.items()):
        left = 45 + 331 * i
        svg.append(f'<g id="{case}" transform="translate({left},90)">')
        svg.append(f'<text y="-18" font-weight="bold">{title}</text>')
        for row in rows:
            if row["case"] != case:
                continue
            x = row["x_m"] * 72 - 4.5
            y = (3 - row["y_m"]) * 72 - 4.5
            state = row["result"]
            svg.append(
                f'<rect x="{x:g}" y="{y:g}" width="9" height="9" fill="{colors[state]}" '
                f'data-result="{state}"/>'
            )
        svg.append('<rect width="288" height="216" fill="none" stroke="#647780"/>')
        for k in range(5):
            svg.append(f'<text x="{72 * k}" y="236" text-anchor="middle">{k}</text>')
        for k in range(4):
            svg.append(f'<text x="-11" y="{221 - 72 * k}" text-anchor="end">{k}</text>')
        svg.append("</g>")
    for i, (key, label) in enumerate(
        zip(colors, ["Rise (+30 mm)", "Fall (-10 mm)", "Unresolved", "Unknown"])
    ):
        x = 46 + 221 * i
        svg.append(f'<rect x="{x}" y="354" width="14" height="14" fill="{colors[key]}"/>')
        svg.append(f'<text x="{x + 23}" y="367">{label}</text>')
    svg.append(
        '<text x="46" y="397">White band = excluded edge. X increases right, Y increases up. Each grid interval is 0.125 m.</text>'
    )
    svg.append("</g></svg>")
    return "\n".join(svg) + "\n"


def run(out):
    check_cylinder()
    with TemporaryDirectory() as root:
        parts = Path(root) / "input"
        fixture(parts)

        def read(k):
            return np.loadtxt(parts / (k + ".csv"), delimiter=",", skiprows=1)

        before = read("base")
        # Reference plane is known. Avoid the step edges when checking sign and magnitude.
        mask = np.abs(before[:, 0] - 2.0) > 0.25
        core = before[mask].copy()
        rows = []
        results = {}
        for variant in ("repeat", "moved", "missing"):
            data = read("moved" if variant == "missing" else variant)
            if variant == "missing":
                data = data[
                    (data[:, 0] < 0.5)
                    | (data[:, 0] > 1.5)
                    | (data[:, 1] < 1.0)
                    | (data[:, 1] > 2.0)
                ]
            dist, unc = compare(before, data, core)
            expected = (
                np.zeros(len(core))
                if variant == "repeat"
                else np.where(core[:, 0] < 2.0, 0.03, -0.01)
            )
            valid = (
                np.isfinite(dist)
                & np.isfinite(unc["lodetection"])
                & (unc["num_samples1"] >= 4)
                & (unc["num_samples2"] >= 4)
            )
            count = int(np.count_nonzero(valid))
            significant = valid & (np.abs(dist) > np.maximum(0.005, unc["lodetection"]))
            err = float(np.max(np.abs(dist[valid] - expected[valid])))
            need(err < (0.00201 if variant == "repeat" else 1.0e-6), "unexpected signed difference")
            need(
                int(np.count_nonzero(significant)) == (0 if variant == "repeat" else count),
                "unresolved distances or false change",
            )
            need((count < len(core)) == (variant == "missing"), "unexpected coverage")
            for (x, y, _), d, ref, u, v, s in zip(core, dist, expected, unc, valid, significant):
                rows.append(
                    dict(
                        case=variant,
                        x_m=x,
                        y_m=y,
                        expected_m=ref,
                        measured_m=d if v else None,
                        limit_m=u["lodetection"] if v else None,
                        n_a=u["num_samples1"],
                        n_b=u["num_samples2"],
                        result="unknown"
                        if not v
                        else "unresolved"
                        if not s
                        else "rise"
                        if d > 0
                        else "fall",
                    )
                )
            results[variant] = dict(
                core=len(core),
                usable=count,
                missing=len(core) - count,
                max_abs_error_m=err,
                rises=int(np.count_nonzero(significant & (dist > 0))),
                falls=int(np.count_nonzero(significant & (dist < 0))),
            )
        report = dict(
            schema="sr18.change/1",
            synthetic=True,
            py4dgeo=pg.__version__,
            cases=results,
            cylinder_radius_m=RADIUS,
            cylinder_half_length_m=HALF_LENGTH,
            cylinder_check="passed",
            map="change-map.svg",
            assumed_registration_error_m=0.001,
            normal=[0, 0, 1],
            minimum_magnitude_m=0.005,
            minimum_points=4,
            excluded="within 0.25 m of the discontinuity",
        )
        with fresh(out) as d:
            csv_out(d / "differences.csv", rows[0], rows)
            (d / "change-map.svg").write_text(change_map(rows), encoding="utf-8")
            dump(d / "report.json", report)
        print(json.dumps(report))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
