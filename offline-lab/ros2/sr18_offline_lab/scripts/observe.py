#!/usr/bin/env python3
"""Compare two stationary costmaps using the same synthetic inputs. No motion commands."""

import argparse
import csv
import json
import math
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path
import rclpy
from rclpy.qos import qos_profile_sensor_data
from ament_index_python.packages import get_package_prefix, get_package_share_directory
from geometry_msgs.msg import TransformStamped
from lifecycle_msgs.srv import ChangeState
from lifecycle_msgs.msg import Transition
from nav_msgs.msg import OccupancyGrid
from sensor_msgs.msg import LaserScan
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Header
from tf2_ros import StaticTransformBroadcaster

CLOUD = "/sr18_evaluation/cloud"
SCAN = "/sr18_evaluation/scan"
MODES = ("cloud", "scan")


def require(test, why):
    if not test:
        raise RuntimeError(why)


def launch(pkg, exe, args, log):
    path = Path(get_package_prefix(pkg)) / "lib" / pkg / exe
    return subprocess.Popen(
        [str(path), "--ros-args", *args],
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )


def halt(p):
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        if p.poll() is not None:
            break
        p.send_signal(sig)
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
    p.wait(timeout=4)


def angular_hits(distance, pitch):
    # Illustrative vertical angles, not a calibrated firing table. Pitch is positive up.
    heights = [0.30 + distance * math.tan(math.radians(pitch - 8 + 48 * i / 17)) for i in range(18)]
    return [z for z in heights if 0.05 <= z <= 0.10]


def pattern(condition, distance=1.25, pitch=0.0):
    if condition == "silence":
        return None
    if condition == "low_box":
        # Returns are already levelled. Missing angular coverage removes a ray.
        hits = angular_hits(distance, pitch)
        if not hits:
            return pattern("missing_sector", distance, pitch)
        rays = pattern("target", distance, pitch)
        return [(x, y, hits[0] - 0.30 if x == distance else z) for x, y, z in rays]
    if condition == "no_returns":
        return [(float("nan"),) * 3]
    points = []
    for i in range(-35, 36):
        a = math.radians(i * 0.5 + 0.11)
        if abs(i) <= 8 and condition == "missing_sector":
            continue
        front = distance if condition in ("target", "above", "floor") and abs(i) <= 5 else 4.5
        height = {"above": 0.75, "floor": 0.01}.get(condition, 0.18) if front == distance else 0.19
        points.append((front, math.tan(a) * front, height - 0.30))
    return points


def retention_trial(mode, maps, send, busy, occupancy):
    """Measure retention separately. Timer expiry does not resolve missing observations."""
    rows = []
    for d in (1.25, 2.25):
        for condition in ("silence", "no_returns", "missing_sector", "clear"):
            # Always establish an empty baseline before publishing two marks.
            maps.clear()
            for _ in range(2):
                send("clear", d)
                busy(0.20)
            require(maps and not occupancy(maps[-1][1], d), "dirty baseline")
            maps.clear()
            send("target", d)
            busy(0.20)
            start = send("target", d)
            busy(0.20)
            require(maps and occupancy(maps[-1][1], d), "target not marked")
            maps.clear()
            probe_start = time.monotonic_ns()
            for _ in range(6):
                send(condition, d)
                busy(0.20)
            timeline = [(t, occupancy(m, d)) for t, m in maps if t >= probe_start]
            require(len(timeline) >= 8, "too few map updates")
            first = next((t for t, value in timeline if not value), None)
            final = timeline[-1][1]
            cleared = condition == "clear"
            consistent = (not final) if mode == "expiry" or cleared else final and first is None
            if first is not None:
                consistent = consistent and all(not v for t, v in timeline if t >= first)
            if mode == "expiry":
                # A timer must not be mistaken for an instant clearing ray.
                consistent = consistent and first is not None and first - start >= 450_000_000
            rows.append(
                dict(
                    path=mode,
                    distance_m=d,
                    input=condition,
                    evidence="farther_returns" if cleared else "unknown",
                    maps=len(timeline),
                    final_marked=final,
                    first_unmarked_after_last_target_ms=round((first - start) / 1e6, 2)
                    if first
                    else None,
                    first_unmarked_after_probe_ms=round((first - probe_start) / 1e6, 2)
                    if first
                    else None,
                    observed_ms=round((timeline[-1][0] - probe_start) / 1e6, 2),
                    consistent=consistent,
                )
            )
    return rows


def trial(mode, log, retention=False):
    cfg = Path(get_package_share_directory("sr18_offline_lab")) / "config"
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    processes = []
    rclpy.init(args=[])
    node = rclpy.create_node("lab_costmap_check")
    try:
        maps = []
        scans = []
        sent = []
        _layer = node.create_subscription(
            OccupancyGrid, "/costmap", lambda m: maps.append((time.monotonic_ns(), m)), 10
        )
        _watch = node.create_subscription(
            LaserScan, SCAN, lambda m: scans.append(m.header.stamp), qos_profile_sensor_data
        )
        pub = node.create_publisher(point_cloud2.PointCloud2, CLOUD, 10)
        broadcaster = StaticTransformBroadcaster(node)
        frames = []
        for par, child, height in [("lab_map", "lab_base", 0.0), ("lab_base", "lab_sensor", 0.30)]:
            t = TransformStamped()
            t.header.frame_id = par
            t.header.stamp = node.get_clock().now().to_msg()
            t.child_frame_id = child
            t.transform.translation.z = height
            t.transform.rotation.w = 1.0
            frames.append(t)
        broadcaster.sendTransform(frames)
        require(
            not node.count_publishers("/costmap")
            and not node.count_publishers(SCAN)
            and node.count_publishers(CLOUD) <= 1,
            "use a clean test domain",
        )
        processes.append(
            launch(
                "nav2_costmap_2d",
                "nav2_costmap_2d",
                ["--params-file", str(cfg / (mode + ".yaml"))],
                log,
            )
        )
        if mode == "scan":
            processes.append(
                launch(
                    "pointcloud_to_laserscan",
                    "pointcloud_to_laserscan_node",
                    [
                        "--params-file",
                        str(cfg / "project.yaml"),
                        "-r",
                        "cloud_in:=" + CLOUD,
                        "-r",
                        "scan:=" + SCAN,
                    ],
                    log,
                )
            )

        def until(flag, timeout, what):
            end = time.monotonic() + timeout
            while not flag():
                require(all(p.poll() is None for p in processes), "a node stopped early")
                require(time.monotonic() < end, "timeout: " + what)
                rclpy.spin_once(node, timeout_sec=0.02)

        client = node.create_client(ChangeState, "/costmap/change_state")
        require(client.wait_for_service(timeout_sec=8.0), "no costmap lifecycle service")

        def state(v):
            req = ChangeState.Request()
            req.transition.id = v
            f = client.call_async(req)
            until(f.done, 12.0, "lifecycle")
            require(f.result().success, "lifecycle transition failed")

        state(Transition.TRANSITION_CONFIGURE)
        state(Transition.TRANSITION_ACTIVATE)
        until(lambda: pub.get_subscription_count() > 0, 7.0, "cloud subscriptions")

        def busy(d):
            stop = time.monotonic() + d
            until(lambda: time.monotonic() >= stop, d + 1.0, "observation")

        def send(label, d, pitch=0.0):
            points = pattern(label, d, pitch)
            start = time.monotonic_ns()
            if points is not None:
                stamp = node.get_clock().now().to_msg()
                sent.append(stamp)
                h = Header(frame_id="lab_sensor", stamp=stamp)
                pub.publish(point_cloud2.create_cloud_xyz32(h, points))
            return start

        for _ in range(3):
            send("clear", 1.25)
            busy(0.20)
        until(lambda: len(maps) > 0, 3.0, "map samples")
        if mode == "scan":
            require(scans, "projection never published")

        def occupancy(m, d):
            info = m.info
            require(
                m.header.frame_id == "lab_map"
                and info.width == info.height == 240
                and abs(info.resolution - 0.05) < 1e-6,
                "incorrect costmap",
            )

            def idx(a, zero):
                return int((a - zero) / info.resolution)

            x = idx(d, info.origin.position.x)
            y = idx(0.0, info.origin.position.y)
            return any(
                m.data[info.width * j + i] >= 99
                for j in range(y - 4, y + 5)
                for i in range(x - 3, x + 4)
            )

        if retention:
            rows = retention_trial(mode, maps, send, busy, occupancy)
            if mode == "scan":
                require(scans == sent, "projection timestamps changed")
            state(Transition.TRANSITION_DEACTIVATE)
            state(Transition.TRANSITION_CLEANUP)
            return dict(
                path=mode,
                rows=rows,
                sent=len(sent),
                scan_count=len(scans),
                consistent=all(r["consistent"] for r in rows),
            )
        rows = []
        for d, pitch in ((1.25, 0.0), (2.25, 0.0), (1.25, -4.0), (2.25, -4.0)):
            for label in (
                "clear",
                "target",
                "target",
                "silence",
                "no_returns",
                "missing_sector",
                "clear",
                "floor",
                "above",
                "transparent_proxy",
                "low_box",
                "clear",
                "target",
                "clear",
            ):
                maps.clear()
                start = send(label, d, pitch)
                busy(0.30 if label == "silence" else 0.20)
                observed = [(a, occupancy(m, d)) for a, m in maps if a >= start]
                require(len(observed) >= 1, "no map samples at " + label)
                final = observed[-1][1]
                first = next((a - start for a, v in observed if v == final), None)
                expected = {
                    "target": True,
                    "low_box": bool(angular_hits(d, pitch)),
                    "clear": False,
                    "above": False,
                    "floor": False,
                }.get(label)
                unknown = label in ("silence", "no_returns", "missing_sector")
                truth = (
                    "unknown"
                    if unknown
                    else (
                        "present"
                        if label in ("target", "transparent_proxy", "low_box")
                        else "absent"
                    )
                )
                result = (
                    ("stale" if final else "unobserved")
                    if unknown
                    else ("seen" if final else "miss")
                    if truth == "present"
                    else ("false_positive" if final else "clear")
                )
                rows.append(
                    dict(
                        path=mode,
                        step=len(rows),
                        distance_m=d,
                        pitch_deg=pitch,
                        input=label,
                        truth=truth,
                        outcome=result,
                        state="marked" if final else "clear",
                        maps=len(observed),
                        first_observed_ms=round(first / 1e6, 2),
                        expected_from_fixture=expected,
                        consistent=expected is None or final == expected,
                        low_hits=len(angular_hits(d, pitch)) if label == "low_box" else None,
                    )
                )
        if mode == "scan":
            require(
                len(scans) == len(sent) and scans == sent,
                "projection did not preserve the full timestamp sequence",
            )
        state(Transition.TRANSITION_DEACTIVATE)
        state(Transition.TRANSITION_CLEANUP)
        changes = {"mark": [], "clear": []}
        for before, after in zip(rows, rows[1:]):
            if before["state"] != after["state"] and after["input"] in (
                "target",
                "clear",
                "low_box",
            ):
                changes["clear" if after["input"] == "clear" else "mark"].append(
                    after["first_observed_ms"]
                )
        return dict(
            path=mode,
            rows=rows,
            sent=len(sent),
            scan_count=len(scans),
            outcomes={
                k: sum(r["outcome"] == k for r in rows)
                for k in sorted(set(r["outcome"] for r in rows))
            },
            observed_transition_ms=changes,
            consistent=all(r["consistent"] for r in rows),
        )
    finally:
        for p in reversed(processes):
            halt(p)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--path", choices=MODES + ("both", "retention"), default="both")
    p.add_argument("--csv", type=Path)
    args = p.parse_args()
    if (
        not os.getenv("ROS_DOMAIN_ID", "0").isdigit()
        or not 1 <= int(os.getenv("ROS_DOMAIN_ID", "0")) <= 101
    ):
        p.error("choose an unused ROS_DOMAIN_ID in 1..101")
    with tempfile.TemporaryFile(mode="w+") as log:
        try:
            if args.path == "retention":
                results = [trial(m, log, True) for m in ("cloud", "scan", "expiry")]
            else:
                results = [trial(m, log) for m in (MODES if args.path == "both" else (args.path,))]
        except Exception:
            log.seek(0)
            print(log.read()[-2300:])
            raise
    rows = [v for r in results for v in r["rows"]]
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    print(
        json.dumps(
            dict(
                schema="sr18.retention/1" if args.path == "retention" else "sr18.nav/1",
                synthetic=True,
                runs=results,
            ),
            allow_nan=False,
        )
    )
    require(
        all(r["consistent"] for r in results),
        "an unambiguous synthetic observation did not match the fixture",
    )


if __name__ == "__main__":
    main()
