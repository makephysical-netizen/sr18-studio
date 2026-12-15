#!/usr/bin/env python3
"""Generate a synthetic ROS 2 MCAP, project its clouds and measure the resulting map."""

import argparse
import collections
from contextlib import ExitStack
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

import numpy as np
import rclpy
import rosbag2_py as bag
from ament_index_python.packages import get_package_prefix
from builtin_interfaces.msg import Time
from geometry_msgs.msg import PoseWithCovarianceStamped, TransformStamped
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.serialization import deserialize_message, serialize_message
from sensor_msgs.msg import PointCloud2, PointField, LaserScan
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster
import yaml

from room import (
    CELL,
    HEIGHT,
    SECONDS,
    beams,
    check_scan,
    cloud,
    path,
    pgm,
    require,
    score,
)

EPOCH = 1735689600000000000
POINTS, ODOM = "/sr18_room/points", "/sr18_room/odometry"
SCAN, MAP, POSE = "/sr18_room/scan", "/sr18_room/map", "/sr18_room/pose"
BASE, LASER, WORLD, LOCAL = "room_base", "room_laser", "room_map", "room_odom"
TOPICS = {
    POINTS: ("sensor_msgs/msg/PointCloud2", PointCloud2),
    ODOM: ("nav_msgs/msg/Odometry", Odometry),
}


def time_ns(m):
    return m.header.stamp.sec * 10**9 + m.header.stamp.nanosec


def storage(folder):
    return (
        bag.StorageOptions(uri=str(folder), storage_id="mcap"),
        bag.ConverterOptions("cdr", "cdr"),
    )


def generate(folder, hz, plain, drift):
    writer = bag.SequentialWriter()
    writer.open(*storage(folder))
    for j, (name, (typename, _)) in enumerate(TOPICS.items(), start=1):
        writer.create_topic(
            bag.TopicMetadata(
                id=j, name=name, type=typename, serialization_format="cdr"
            )
        )
    digest = {}
    for i, pose in enumerate(path(hz)):
        t = EPOCH + i * (10**9 // hz)
        stamp = Time(sec=t // 10**9, nanosec=t % 10**9)
        odom = Odometry()
        odom.header.stamp = stamp
        odom.header.frame_id = LOCAL
        odom.child_frame_id = BASE
        x, y, yaw = pose
        odom.pose.pose.position.x = x + drift * i / (hz * SECONDS)
        odom.pose.pose.position.y = y
        odom.pose.pose.orientation.z = math.sin(yaw / 2)
        odom.pose.pose.orientation.w = math.cos(yaw / 2)
        xyz, _ = cloud(pose, hz, plain)
        msg = PointCloud2()
        msg.header.stamp = stamp
        msg.header.frame_id = LASER
        msg.height, msg.width = 1, len(xyz)
        msg.is_bigendian = False
        msg.is_dense = True
        msg.fields = [
            PointField(name=c, offset=j * 4, datatype=PointField.FLOAT32, count=1)
            for j, c in enumerate("xyz")
        ]
        msg.point_step = 12
        msg.row_step = 12 * len(xyz)
        msg.data = xyz.tobytes()
        for name, sample in ((ODOM, odom), (POINTS, msg)):
            cdr = serialize_message(sample)
            digest[t, name] = hashlib.sha256(cdr).digest()
            writer.write(name, cdr, t)
    del writer
    return digest


def readback(folder, hz, digest):
    reader = bag.SequentialReader()
    reader.open(*storage(folder))
    found = {}
    while reader.has_next():
        name, data, t = reader.read_next()
        require(
            (t, name) in digest and name not in found.get(t, {}),
            "Unexpected or duplicate message.",
        )
        require(
            hashlib.sha256(data).digest() == digest[t, name],
            "MCAP changed a CDR payload.",
        )
        msg = deserialize_message(data, TOPICS[name][1])
        require(time_ns(msg) == t, "Bag time differs from the header.")
        found.setdefault(t, {})[name] = msg
    expected = [EPOCH + i * (10**9 // hz) for i in range(hz * SECONDS + 1)]
    require(
        sorted(found) == expected
        and all(v.keys() == TOPICS.keys() for v in found.values()),
        "Unpaired stamps or incomplete input.",
    )
    return [(t, found[t][ODOM], found[t][POINTS]) for t in expected]


def params(out, hz):
    geometry = dict(
        min_height=-0.15,
        max_height=0.35,
        range_min=0.20,
        range_max=20.0,
        angle_min=-math.pi,
        angle_max=math.pi - 1e-6,
        angle_increment=math.tau / beams(hz),
        scan_time=1.0 / hz,
        use_inf=True,
        queue_size=8,
    )
    mapping = dict(
        mode="mapping",
        odom_frame=LOCAL,
        map_frame=WORLD,
        base_frame=BASE,
        scan_topic=SCAN,
        map_name=MAP,
        use_map_saver=False,
        enable_interactive_mode=False,
        resolution=CELL,
        map_update_interval=0.25,
        throttle_scans=1,
        minimum_time_interval=0.01,
        minimum_travel_distance=0.01,
        minimum_travel_heading=0.01,
        min_laser_range=0.2,
        max_laser_range=20.0,
        tf_buffer_duration=30.0,
        transform_timeout=0.5,
        transform_publish_period=0.05,
        do_loop_closing=True,
        solver_plugin="solver_plugins::CeresSolver",
    )
    for fname, data in (("project", geometry), ("mapper", mapping)):
        with (out / (fname + ".yaml")).open("x") as f:
            yaml.safe_dump({"/**": {"ros__parameters": data}}, f)


def child(package, executable, params_path, args, log):
    exe = Path(get_package_prefix(package)) / "lib" / package / executable
    return subprocess.Popen(
        [str(exe), "--ros-args", "--params-file", str(params_path), *args],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def stop(process):
    if process.poll() is not None:
        return
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        process.send_signal(sig)
        try:
            process.wait(timeout=4)
            return
        except subprocess.TimeoutExpired:
            continue


def transform(odom):
    msg = TransformStamped()
    msg.header = odom.header
    msg.child_frame_id = odom.child_frame_id
    msg.transform.translation.x = odom.pose.pose.position.x
    msg.transform.translation.y = odom.pose.pose.position.y
    msg.transform.rotation = odom.pose.pose.orientation
    return msg


def run(node, out, hz, pairs, stack, plain, drift):
    params(out, hz)
    scans, poses, maps = [], [], collections.deque(maxlen=3)
    node.create_subscription(
        LaserScan, SCAN, lambda msg: scans.append(msg), qos_profile_sensor_data
    )
    node.create_subscription(
        PoseWithCovarianceStamped, POSE, lambda msg: poses.append(msg), 30
    )
    node.create_subscription(
        OccupancyGrid,
        MAP,
        lambda msg: maps.append(msg),
        QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL),
    )
    processes = []

    def wait(flag, seconds, item):
        limit = time.monotonic() + seconds
        while not flag():
            require(
                time.monotonic() < limit,
                "Timeout waiting for " + item + ". Check nodes.log.",
            )
            require(
                all(p.poll() is None for p in processes),
                "Child node stopped. Check nodes.log.",
            )
            rclpy.spin_once(node, timeout_sec=0.01)

    def settle(seconds):
        finish = time.monotonic() + seconds
        wait(lambda: time.monotonic() >= finish, seconds + 1, "discovery")

    settle(0.85)
    require(
        not any(
            node.count_publishers(t)
            for t in (SCAN, MAP, POSE, POINTS, "/tf", "/tf_static", "/clock")
        )
        and "slam_toolbox" not in node.get_node_names(),
        "Use an unused local ROS domain.",
    )
    broadcaster = TransformBroadcaster(node)
    fixed = StaticTransformBroadcaster(node)
    pub = node.create_publisher(PointCloud2, POINTS, 10)
    log = stack.enter_context((out / "nodes.log").open("xb"))
    for pkg, exe, cfg, args in (
        (
            "pointcloud_to_laserscan",
            "pointcloud_to_laserscan_node",
            "project",
            ["-r", "cloud_in:=" + POINTS, "-r", "scan:=" + SCAN],
        ),
        ("slam_toolbox", "sync_slam_toolbox_node", "mapper", ["-r", "pose:=" + POSE]),
    ):
        p = child(pkg, exe, out / (cfg + ".yaml"), args, log)
        processes.append(p)
        stack.callback(stop, p)
    client = node.create_client(ChangeState, "/slam_toolbox/change_state")
    wait(client.service_is_ready, 12, "mapper lifecycle service")
    for state in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
        req = ChangeState.Request()
        req.transition.id = state
        future = client.call_async(req)
        wait(future.done, 15, "mapper lifecycle transition")
        require(future.result().success, "Mapper failed to configure or activate.")
    mounting = TransformStamped()
    mounting.header.frame_id = BASE
    mounting.header.stamp = pairs[0][1].header.stamp
    mounting.child_frame_id = LASER
    mounting.transform.translation.z = HEIGHT
    mounting.transform.rotation.w = 1.0
    fixed.sendTransform(mounting)
    wait(
        lambda: pub.get_subscription_count() >= 1
        and node.count_subscribers(SCAN) >= 2
        and node.count_publishers(POSE) == 1
        and node.count_publishers(MAP) == 1,
        10,
        "point, scan, mapper and map connections",
    )
    settle(0.45)
    reference = list(path(hz))
    max_error = 0.0
    started = time.monotonic()
    for i, (t, odom, msg) in enumerate(pairs):
        require(
            msg.header.frame_id == LASER
            and msg.width == beams(hz) * 18
            and odom.header.frame_id == LOCAL
            and odom.child_frame_id == BASE,
            "Input frame changed.",
        )
        wait(lambda: time.monotonic() >= started + i / hz, 1.5, "replay time")
        broadcaster.sendTransform(transform(odom))
        pub.publish(msg)
        wait(lambda: len(scans) > i, 4, f"projected scan {i}")
        scan = scans[i]
        require(
            time_ns(scan) == t
            and scan.header.frame_id == LASER
            and abs(scan.scan_time - 1 / hz) < 1e-6
            and abs(scan.angle_increment - math.tau / beams(hz)) < 1e-7,
            "Scan metadata changed.",
        )
        _, expected = cloud(reference[i], hz, plain)
        max_error = max(max_error, check_scan(scan.ranges, expected))
    elapsed = time.monotonic() - started
    wait(
        lambda: poses and time_ns(poses[-1]) == pairs[-1][0],
        7,
        f"last pose ({len(poses)} seen)",
    )
    # Require a fresh map after the final pose. A timer alone can return stale cells.
    maps.clear()
    wait(lambda: maps and time_ns(maps[-1]) == pairs[-1][0], 6, "final stamped grid")
    require(
        maps and maps[-1].header.frame_id == WORLD and len(scans) == len(pairs),
        "Missing map or extra scans.",
    )
    stamps = [time_ns(z) for z in poses]
    index = {p[0]: i for i, p in enumerate(pairs)}
    missing = [i for stamp, i in index.items() if stamp not in set(stamps)]
    require(
        stamps == sorted(set(stamps))
        and all(t in index for t in stamps)
        and all(0 < i < 6 for i in missing)
        and len(poses) >= len(pairs) * 0.9,
        "Sparse or inconsistent pose stream.",
    )
    grid = maps[-1]
    require(
        abs(grid.info.resolution - CELL) < 1e-7
        and abs(grid.info.origin.orientation.w - 1) < 1e-6
        and max(abs(getattr(grid.info.origin.orientation, k)) for k in "xyz") < 1e-6
        and abs(grid.info.origin.position.z) < 1e-6,
        "Unexpected map scale or orientation.",
    )
    values = np.asarray(grid.data).reshape(grid.info.height, grid.info.width)
    require(np.isin(values, [-1, 0, 100]).all(), "Expected a trinary map.")
    (out / "room.pgm").write_bytes(pgm(values))
    np.save(out / "occupancy.npy", values, allow_pickle=False)
    p = grid.info.origin.position
    with (out / "room.yaml").open("x") as f:
        yaml.safe_dump(
            {
                "image": "room.pgm",
                "resolution": float(grid.info.resolution),
                "origin": [p.x, p.y, 0.0],
                "negate": 0,
                "occupied_thresh": 0.65,
                "free_thresh": 0.196,
                "mode": "trinary",
            },
            f,
        )
    mapped_errors, odom_errors = [], []
    with (out / "poses.csv").open("x", newline="") as f:
        rows = csv.writer(f)
        rows.writerow(
            [
                "time_ns",
                "x_m",
                "y_m",
                "reference_x_m",
                "reference_y_m",
                "odometry_x_m",
                "odometry_y_m",
            ]
        )
        for m in poses:
            i = index[time_ns(m)]
            x, y, _ = reference[i]
            mapped, original = m.pose.pose.position, pairs[i][1].pose.pose.position
            rows.writerow(
                [time_ns(m), mapped.x, mapped.y, x, y, original.x, original.y]
            )
            mapped_errors.append(math.hypot(mapped.x - x, mapped.y - y))
            odom_errors.append(math.hypot(original.x - x, original.y - y))

    def rmse(errors):
        return math.sqrt(sum(e**2 for e in errors) / len(errors))

    try:
        stats = score(values, grid.info.resolution)
    except ValueError as problem:
        stats = dict(passed=False, measurement_error=str(problem))
    return dict(
        synthetic=True,
        final_grid_time_ns=time_ns(grid),
        origin_xy_m=[p.x, p.y],
        pose_indices_missing=missing,
        added_odometry_x_drift_m=drift,
        odometry_rmse_m=rmse(odom_errors),
        mapped_rmse_m=rmse(mapped_errors),
        mapped_end_error_m=mapped_errors[-1],
        plain=plain,
        hz=hz,
        frame=WORLD,
        point_clouds=len(pairs),
        points=pairs[0][2].width * len(pairs),
        projected_scans=len(scans),
        poses=len(poses),
        matched_cdr_payloads=len(pairs) * 2,
        checked_ranges=beams(hz) * len(scans),
        max_projection_error_m=max_error,
        elapsed_s=elapsed,
        cell_m=float(grid.info.resolution),
        grid=[grid.info.width, grid.info.height],
        **stats,
    )


def require_local():
    require(
        os.getenv("ROS_DISTRO") == "jazzy"
        and os.getenv("ROS_AUTOMATIC_DISCOVERY_RANGE") == "LOCALHOST"
        and not os.getenv("ROS_STATIC_PEERS")
        and not os.getenv("ROS_DISCOVERY_SERVER")
        and 1 <= int(os.getenv("ROS_DOMAIN_ID", "0")) <= 101,
        "Use Jazzy on an unused local ROS domain (1-101) without external peers.",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hz", type=int, choices=(5, 10), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--plain",
        action="store_true",
        help="Test the rectangular boundary case without alcoves.",
    )
    ap.add_argument(
        "--drift",
        action="store_true",
        help="Add a linear 0.12 m X drift to generated odometry only.",
    )
    args = ap.parse_args()
    require_local()
    drift = 0.12 if args.drift else 0.0
    folder = args.out.resolve()
    folder.mkdir()
    digest = generate(folder / "input", args.hz, args.plain, drift)
    pairs = readback(folder / "input", args.hz, digest)
    rclpy.init(args=[])
    try:
        with ExitStack() as stack:
            node = rclpy.create_node("sr18_room_check")
            stack.callback(node.destroy_node)
            stats = run(node, folder, args.hz, pairs, stack, args.plain, drift)
            text = json.dumps(stats, sort_keys=True, indent=2, allow_nan=False)
            (folder / "result.json").write_text(text + "\n")
            print(text)
            require(
                stats["passed"],
                stats.get(
                    "measurement_error",
                    "Missing edge or size outside the example tolerance.",
                ),
            )
    finally:
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as problem:
        raise SystemExit(str(problem)) from problem
