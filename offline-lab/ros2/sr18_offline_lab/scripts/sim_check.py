#!/usr/bin/env python3
"""Start an isolated headless Gazebo world, bridge to Jazzy and verify simulated geometry."""

import argparse
import json
import math
import os
from pathlib import Path
import signal
import statistics
import struct
import subprocess
import tempfile
import time
import uuid

import rclpy
from ament_index_python.packages import get_package_share_directory
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2
from tf2_ros import Buffer, TransformListener

TOPIC = "/sr18_sim/lidar/points"


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def stamp(v):
    return v.sec * 1_000_000_000 + v.nanosec


def measure(msg, frequency):
    count = 3000 // frequency
    check((msg.width, msg.height) == (count, 18), "unexpected cloud size")
    check(
        msg.header.frame_id == "lab_lidar" and not msg.is_bigendian,
        "unexpected frame or endianness",
    )
    check(
        msg.row_step >= msg.width * msg.point_step and len(msg.data) == msg.height * msg.row_step,
        "invalid dimensions",
    )
    fields = {f.name: f for f in msg.fields}
    for name, kind in [("x", 7), ("y", 7), ("z", 7), ("ring", 4)]:
        f = fields[name]
        check(
            f.datatype == kind
            and f.count == 1
            and f.offset + (2 if kind == 4 else 4) <= msg.point_step,
            "unexpected field " + name,
        )
    marked = {}
    hits = [0] * 18
    no_return = 0
    max_el = max_az = 0.0
    for row in range(18):
        tilt = math.radians(-8 + 48 * row / 17)
        for col in range(count):
            o = msg.row_step * row + col * msg.point_step
            (r,) = struct.unpack_from("<H", msg.data, o + fields["ring"].offset)
            check(r == row, "ring does not match the vertical sample")
            x, y, z = (struct.unpack_from("<f", msg.data, o + fields[k].offset)[0] for k in "xyz")
            if not all(math.isfinite(v) for v in (x, y, z)):
                no_return += 1
                continue
            hits[r] += 1
            max_el = max(max_el, abs(math.atan2(z, math.hypot(x, y)) - tilt))
            max_az = max(
                max_az,
                abs(
                    math.remainder(
                        math.atan2(y, x) - (-math.pi + 2 * math.pi * col / count), 2 * math.pi
                    )
                ),
            )
            if row == 3 and col == count // 2:
                marked["wall"] = abs(x - 3.0)
            if row == 3 and col == count // 4:
                marked["side"] = abs(y + 4.0)
            if row == 3 and col == count // 2 + round(0.036667 * count):
                marked["post"] = abs(x - 1.4)
            if row == 0 and col == 0:
                # World to ramp-local Z on the top plane, centred at (-3,0,.55).
                marked["ramp"] = abs(
                    math.sin(0.25) * (x + 3) + math.cos(0.25) * (z + 1 - 0.55) - 0.04
                )
            if row == 0 and col == round(0.70 * count):
                marked["low_box"] = abs(y - 2.0)
    check(
        no_return and sum(hits) > 0 and sum(hits) + no_return == count * 18,
        "expected finite rays and unobserved directions",
    )
    check(max_el < 0.0005 and max_az < 0.0005, "azimuth or elevation differs from SDF")
    check(
        set(marked) == {"wall", "side", "post", "ramp", "low_box"} and max(marked.values()) <= 0.04,
        "simulated reference surface missing or over the 4 cm test tolerance " + str(marked),
    )
    return dict(
        surface_residual_m=marked,
        finite_per_ring=hits,
        no_return=no_return,
        max_elevation_error_rad=max_el,
        max_azimuth_error_rad=max_az,
        frame="lab_lidar",
    )


def inspect(hz):
    rclpy.init(args=[])
    node = rclpy.create_node("sr18_simulated_observer")
    buffer = Buffer()
    listener = TransformListener(buffer, node)
    arrivals = []
    clocks = []
    metrics = []

    def receive(m):
        arrivals.append(stamp(m.header.stamp))
        metrics.append(measure(m, hz))

    subs = [
        node.create_subscription(PointCloud2, TOPIC, receive, qos_profile_sensor_data),
        node.create_subscription(
            Clock, "/clock", lambda m: clocks.append(stamp(m.clock)), qos_profile_sensor_data
        ),
    ]
    try:
        limit = time.monotonic() + 55
        while (
            len(arrivals) < 9
            or not clocks
            or not buffer.can_transform("lab_world", "lab_lidar", Time())
        ):
            if time.monotonic() >= limit:
                raise RuntimeError(
                    f"bridge timeout with {len(arrivals)} clouds and {len(clocks)} clock messages"
                )
            rclpy.spin_once(node, timeout_sec=0.1)
        tf = buffer.lookup_transform("lab_world", "lab_lidar", Time())
        t = tf.transform.translation
        check(
            abs(t.z - 1) + abs(t.x) + abs(t.y) < 1e-7 and tf.transform.rotation.w == 1.0,
            "incorrect simulated TF",
        )
        check(
            all(a < b for a, b in zip(arrivals, arrivals[1:]))
            and all(a <= b for a, b in zip(clocks, clocks[1:])),
            "nonmonotonic time",
        )
        periods = [b - a for a, b in zip(arrivals, arrivals[1:])]
        check(
            max(abs(v - 1_000_000_000 / hz) for v in periods) <= 3_000_000,
            "unexpected simulated rate or skipped frame",
        )
        check(
            abs(clocks[-1] - arrivals[-1]) <= 500_000_000,
            "simulated clock does not overlap cloud time",
        )
        return dict(
            schema="sr18.simulator/1",
            synthetic=True,
            calibrated=False,
            hardware_mode_verified=False,
            rate_hz=hz,
            simulated_period_ns=periods,
            frames=len(arrivals),
            slots=18 * (3000 // hz),
            rings=18,
            columns=3000 // hz,
            first_cloud_ns=arrivals[0],
            last_cloud_ns=arrivals[-1],
            clock_samples=len(clocks),
            height_m=t.z,
            measured_sim_hz=1e9 / statistics.median(periods),
            last=metrics[-1],
            maximum_residual_m=max(max(v["surface_residual_m"].values()) for v in metrics),
        )
    finally:
        listener.unregister()
        for sub in subs:
            node.destroy_subscription(sub)
        node.destroy_node()
        rclpy.shutdown()


def stop(group):
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(group.pid, sig)
        except ProcessLookupError:
            break
        try:
            group.wait(timeout=4)
        except subprocess.TimeoutExpired:
            continue
        try:
            os.killpg(group.pid, 0)
        except ProcessLookupError:
            break
    group.wait(timeout=4)


def has_publisher():
    # A waiting RViz / echo subscriber alone does not occupy a topic.
    import rclpy
    from rclpy.signals import SignalHandlerOptions
    import time

    ctx = rclpy.Context()
    rclpy.init(args=[], context=ctx, signal_handler_options=SignalHandlerOptions.NO)
    n = rclpy.create_node("sr18_lab_preflight", context=ctx)
    try:
        time.sleep(1.25)
        return bool(n.count_publishers("/sr18_sim/lidar/points") or n.count_publishers("/clock"))
    finally:
        n.destroy_node()
        ctx.shutdown()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hz", type=int, choices=(5, 10), default=5)
    args = p.parse_args()
    if (
        not os.environ.get("ROS_DOMAIN_ID", "0").isdigit()
        or not 1 <= int(os.environ.get("ROS_DOMAIN_ID", "0")) <= 101
    ):
        p.error("choose an unused ROS_DOMAIN_ID from 1 to 101")
    root = Path(get_package_share_directory("sr18_offline_lab"))
    env = dict(
        GZ_PARTITION="offline_" + uuid.uuid4().hex,
        GZ_IP="127.0.0.1",
        ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST",
    )
    os.environ.update(env)
    check(not has_publisher(), "use a clean ROS_DOMAIN_ID")
    programs = [
        ["gz", "sim", "-r", "-s", "-v", "2", str(root / "worlds" / f"sr18_{args.hz}.sdf")],
        [
            "ros2",
            "run",
            "ros_gz_bridge",
            "parameter_bridge",
            TOPIC + "@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked",
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
        ],
        [
            "ros2",
            "run",
            "tf2_ros",
            "static_transform_publisher",
            "--z",
            "1",
            "--frame-id",
            "lab_world",
            "--child-frame-id",
            "lab_lidar",
        ],
    ]
    with tempfile.TemporaryFile(mode="w+") as log:
        children = []
        try:
            for args1 in programs:
                children.append(
                    subprocess.Popen(
                        args1,
                        stdout=log,
                        stderr=log,
                        stdin=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                )
            result = inspect(args.hz)
            check(all(p.poll() is None for p in children), "a simulation process exited early")
            print(json.dumps(result, allow_nan=False))
        except Exception:
            log.seek(0)
            print(log.read()[-2200:])
            raise
        finally:
            for child in reversed(children):
                stop(child)


if __name__ == "__main__":
    main()
