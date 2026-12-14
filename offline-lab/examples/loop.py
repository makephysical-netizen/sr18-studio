#!/usr/bin/env python3
"""Synthetic loop and optional KISS-ICP exercise. Only generated rays enter the estimator. No real sensor needed."""

import argparse
import importlib.metadata
import json
import math
import statistics
import time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from planes import PlaneOdometry
from sr18_lab.common import csv_out, dump, fresh, need
from sr18_lab.exchange import write_pcd
from sr18_lab.trajectory import grade, POSE

# The enclosing room and three posts are static. The two paths start in the same frame.
ROOM = ((-5.0, -4.0, -1.0), (6.0, 6.5, 2.4))
POSTS = [
    ((3.7, -0.3, -1.0), (4.0, 0.4, 2.4)),
    ((-3.7, 2.0, -1.0), (-3.1, 2.6, 2.4)),
    ((0.6, 1.75, -1.0), (1.05, 2.1, 2.4)),
    ((-1.0, -2.0, -1.0), (-0.25, -1.3, 2.4)),
]


def path(t, trial):
    theta = 2 * math.pi * (t + 0.025 * math.sin(2 * math.pi * t))
    a, b = (2.4, 1.9) if trial == "A" else (2.22, 2.03)
    return np.array(
        [a * math.sin(theta), b * (1.0 - math.cos(theta)), 0.025 * math.sin(2.0 * theta)]
    ), theta


def directions(columns):
    a, h = np.meshgrid(
        np.linspace(-np.pi, np.pi, columns, endpoint=False), np.radians(np.linspace(-8.0, 40.0, 18))
    )
    return np.stack([np.cos(h) * np.cos(a), np.cos(h) * np.sin(a), np.sin(h)], axis=-1).reshape(
        (-1, 3)
    )


def scene(origin, yaw, rays, rng):
    # One instantaneous scan. No per-ray times or motion compensation are synthesized.
    direct = Rotation.from_euler("z", yaw).apply(rays)
    inv = 1.0 / np.where(np.abs(direct) < 1e-12, 1e-12, direct)
    low, high = ROOM
    reach = np.minimum.reduce(np.maximum((low - origin) * inv, (high - origin) * inv), axis=1)
    for low, high in POSTS:
        left = (low - origin) * inv
        right = (high - origin) * inv
        start = np.maximum.reduce(np.minimum(left, right), axis=1)
        stop = np.minimum.reduce(np.maximum(left, right), axis=1)
        reach = np.where((start > 0) & (stop >= start), np.minimum(reach, start), reach)
    need(float(reach.min()) > 0.1, "invalid ray intersection")
    return rays * (reach + rng.normal(0, 0.002, len(reach)))[:, None]


def row(t, x, r):
    return dict(zip(POSE, (t, *map(float, x), *map(float, r.as_quat()))))


def run(out, trial, seconds, columns, engine):
    versions = ["numpy", "scipy"]
    config = dict(algorithm=engine, max_iterations=15, distance_limit_m=0.28, robust_m=0.01)
    if engine == "planes":
        odom = PlaneOdometry()
    else:
        from kiss_icp.config import KISSConfig
        from kiss_icp.kiss_icp import KissICP

        versions.append("kiss-icp")
        cfg = KISSConfig()
        cfg.mapping.voxel_size = 0.15
        cfg.mapping.max_points_per_voxel = 15
        cfg.registration.max_num_threads = 2
        cfg.registration.max_num_iterations = 60
        cfg.data.deskew = False
        cfg.data.max_range = 20.0
        cfg.data.min_range = 0.10
        odom = KissICP(cfg)
        config = cfg.model_dump(mode="json")
    rng = np.random.default_rng({"A": 318, "B": 319}[trial])
    rays = directions(columns)
    delta_ns = 200_000_000
    truth = []
    estimated = []
    fragments = []
    times = []
    coverage = []
    total = time.perf_counter()
    for i in range(5 * seconds + 1):
        t = delta_ns * i
        pos, yaw = path(i / (5 * seconds), trial)
        xyz = scene(pos, yaw, rays, rng)
        truth.append(row(t, pos, Rotation.from_euler("z", yaw)))
        start = time.perf_counter()
        if engine == "planes":
            used = odom.register_frame(xyz)
        else:
            _, used = odom.register_frame(xyz, np.empty(0, dtype=np.float64))
        tm = time.perf_counter() - start
        times.append(tm)
        coverage.append(len(used))
        transform = odom.last_pose
        need(np.isfinite(transform).all() and len(used) > 50, "degenerate registration input")
        estimated.append(row(t, transform[:3, 3], Rotation.from_matrix(transform[:3, :3])))
        # Sample across time, never use the known path or wall position to build the map.
        if i % max(1, seconds // 6) == 0:
            fragments.append((xyz @ transform[:3, :3].T) + transform[:3, 3])
    elapsed = time.perf_counter() - total
    mapped = np.vstack(fragments)
    need(len(mapped) <= 200000, "reduce columns to fit the exercise")
    cost = dict(
        schema="sr18.loop/1",
        synthetic=True,
        seconds=seconds,
        trial=trial,
        frames=len(truth),
        rate_hz=5,
        columns=columns,
        rings=18,
        range_noise_sigma_m=0.002,
        minimum_registration_points=min(coverage),
        map_points=len(mapped),
        loop_elapsed_s=elapsed,
        median_registration_ms=1000.0 * statistics.median(times),
        registration_total_s=sum(times),
        pose_source=engine,
        deskew=False,
        versions={k: importlib.metadata.version(k) for k in versions},
    )
    if engine == "planes":
        cost["iteration_limit_frames"] = [
            i for i, v in enumerate(odom.quality, 1) if not v["converged"]
        ]
    with fresh(out) as d:
        csv_out(d / "reference.csv", POSE, truth)
        csv_out(d / "estimated.csv", POSE, estimated)
        write_pcd(d / "map.pcd", mapped)
        dump(d / "run.json", cost)
        dump(d / "settings.json", config)
        if engine == "planes":
            diagnostics = [
                dict(frame=i, time_ns=i * delta_ns, **v) for i, v in enumerate(odom.quality, 1)
            ]
            csv_out(d / "condition.csv", diagnostics[0].keys(), diagnostics)
        result = grade(
            d / "estimated.csv", d / "reference.csv", d / "evaluation", map_pcd=d / "map.pcd"
        )
    print(json.dumps(dict(run=cost, results=result), allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--trial", default="A", choices=["A", "B"])
    parser.add_argument("--seconds", default=30, type=int, choices=[30, 180])
    parser.add_argument("--columns", type=int, default=240, choices=[180, 240, 300])
    parser.add_argument("--engine", default="planes", choices=["planes", "kiss"])
    a = parser.parse_args()
    run(a.out, a.trial, a.seconds, a.columns, a.engine)
