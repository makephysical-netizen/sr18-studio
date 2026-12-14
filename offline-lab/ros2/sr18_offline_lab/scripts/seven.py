#!/usr/bin/env python3
"""Generate a synthetic MCAP, play it twice, verify both streams and the TF chain."""

import argparse
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.serialization import serialize_message, deserialize_message
from rclpy.time import Time
from rosbag2_interfaces.srv import Resume
import rosbag2_py
from sensor_msgs.msg import PointCloud2, PointField, Imu
from geometry_msgs.msg import TransformStamped
from tf2_ros import Buffer, StaticTransformBroadcaster, TransformListener

T0 = 1735689600123456789
PTS = "/sr18_lab/points"
IMU = "/sr18_lab/imu"
TYPES = {PTS: PointCloud2, IMU: Imu}
FMT = struct.Struct("<ffffHBI")


def require(ok, s):
    if not ok:
        raise RuntimeError(s)


def packet(frame, index, t):
    msg = frame()
    msg.header.stamp.sec, msg.header.stamp.nanosec = divmod(t, 1_000_000_000)
    if frame == Imu:
        msg.header.frame_id = "lab_imu"
        msg.orientation_covariance[0] = -1.0
        msg.linear_acceleration.z = 9.80665
        return msg
    msg.header.frame_id = "lab_lidar"
    msg.height = 1
    msg.width = 1728
    msg.is_dense = True
    msg.is_bigendian = False
    msg.fields = [
        PointField(name=k, offset=o, datatype=v, count=1)
        for k, o, v in [
            ("x", 0, 7),
            ("y", 4, 7),
            ("z", 8, 7),
            ("intensity", 12, 7),
            ("ring", 16, 4),
            ("channel", 18, 2),
            ("t", 19, 6),
        ]
    ]
    buf = bytearray()
    for col in range(96):
        a = 2 * math.pi * col / 96
        d = 1.7 + index * 0.08 if index + 5 <= col < index + 15 else 3.2 + 0.3 * math.cos(6 * a)
        for ring in range(18):
            elev = -0.16 + ring * 0.43 / 17
            buf += FMT.pack(
                d * math.cos(a),
                d * math.sin(a),
                d * math.tan(elev),
                40 + 5 * ring,
                ring,
                17 - ring,
                col * 2_000_000,
            )
    msg.point_step = FMT.size
    msg.row_step = len(buf)
    msg.data = bytes(buf)
    return msg


def generate(folder):
    writer = rosbag2_py.SequentialWriter()
    writer.open(
        rosbag2_py.StorageOptions(uri=str(folder), storage_id="mcap"),
        rosbag2_py.ConverterOptions("cdr", "cdr"),
    )
    for k, (topic, typ) in enumerate(TYPES.items()):
        writer.create_topic(
            rosbag2_py.TopicMetadata(
                id=k + 1,
                name=topic,
                type="sensor_msgs/msg/" + typ.__name__,
                serialization_format="cdr",
            )
        )
    hashes = {t: [] for t in TYPES}
    for i in range(280):
        t = T0 + 5_000_000 * i
        for k, typ in TYPES.items():
            if k == PTS and i % 40:
                continue
            data = serialize_message(packet(typ, i // 40, t))
            hashes[k].append(bytes(data))
            writer.write(k, data, t)
    del writer
    return hashes


def check_disk(folder, expected):
    rd = rosbag2_py.SequentialReader()
    rd.open(
        rosbag2_py.StorageOptions(uri=str(folder), storage_id="mcap"),
        rosbag2_py.ConverterOptions("cdr", "cdr"),
    )
    out = {k: [] for k in TYPES}
    while rd.has_next():
        k, data, t = rd.read_next()
        m = deserialize_message(data, TYPES[k])
        require(
            t == T0 + len(out[k]) * (200_000_000 if k == PTS else 5_000_000),
            "incorrect record time",
        )
        require(t == m.header.stamp.sec * 10**9 + m.header.stamp.nanosec, "incorrect header time")
        out[k].append(bytes(data))
    require(out == expected, "MCAP did not preserve CDR bytes")


def fixture_tf(node, parent, child, z):
    tf = TransformStamped()
    tf.header.stamp = node.get_clock().now().to_msg()
    tf.header.frame_id = parent
    tf.child_frame_id = child
    tf.transform.rotation.w = 1.0
    tf.transform.translation.z = z
    return tf


def spin(node, predicate, seconds, reason, proc=None):
    end = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() > end or (proc and proc.poll() not in (None, 0)):
            raise RuntimeError(reason)
        rclpy.spin_once(node, timeout_sec=0.02)


def play(folder, expected, iteration):
    node = rclpy.create_node("sr18_lab_listener_" + str(iteration))
    samples = {k: [] for k in TYPES}
    arrivals = []

    def observe(k, data):
        msg = deserialize_message(data, TYPES[k])
        index = len(samples[k])
        require(index < len(expected[k]), "unexpected publisher or duplicate frame")
        stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
        require(
            stamp == T0 + index * (200_000_000 if k == PTS else 5_000_000),
            "timestamp or sequence mismatch",
        )
        if k == PTS:
            require(
                msg.width == 1728
                and msg.height == 1
                and msg.point_step == FMT.size
                and msg.row_step == len(msg.data),
                "bad layout",
            )
            require(
                [f.name for f in msg.fields]
                == ["x", "y", "z", "intensity", "ring", "channel", "t"],
                "lost fields",
            )
            for i, (*_, ring, channel, offset) in enumerate(FMT.iter_unpack(msg.data)):
                require(
                    ring == i % 18 and channel == 17 - ring and offset == (i // 18) * 2_000_000,
                    "point metadata mismatch",
                )
            arrivals.append(time.monotonic_ns())
        require(msg == packet(TYPES[k], index, stamp), "message fields differ")
        samples[k].append(bytes(data))

    qos = QoSProfile(depth=512, reliability=ReliabilityPolicy.BEST_EFFORT)
    subs = [
        node.create_subscription(typ, k, lambda m, key=k: observe(key, m), qos, raw=True)
        for k, typ in TYPES.items()
    ]
    client = node.create_client(Resume, "/rosbag2_player/resume")
    buffer = Buffer()
    listener = TransformListener(buffer, node)
    proc = None
    try:
        broadcaster = StaticTransformBroadcaster(node)
        broadcaster.sendTransform(
            [
                fixture_tf(node, "lab_base", "lab_lidar", 0.45),
                fixture_tf(node, "lab_lidar", "lab_imu", 0.02),
            ]
        )
        spin(
            node,
            lambda: buffer.can_transform("lab_base", "lab_imu", Time()),
            5,
            "missing static TF",
        )
        tf = buffer.lookup_transform("lab_base", "lab_imu", Time())
        t = tf.transform.translation
        require(
            abs(t.x) + abs(t.y) + abs(t.z - 0.47) < 1e-10 and tf.transform.rotation.w == 1.0,
            "bad transform chain",
        )
        require(
            not any(s.get_publisher_count() for s in subs) and not client.service_is_ready(),
            "use a free ROS_DOMAIN_ID",
        )
        cmd = [
            "ros2",
            "bag",
            "play",
            str(folder),
            "-s",
            "mcap",
            "--start-paused",
            "--disable-keyboard-controls",
            "--read-ahead-queue-size",
            "500",
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True
        )
        spin(
            node,
            lambda: client.service_is_ready() and all(s.get_publisher_count() == 1 for s in subs),
            16,
            "incomplete player discovery",
            proc,
        )
        future = client.call_async(Resume.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        require(future.done() and future.result() is not None, "resume failed")
        spin(
            node,
            lambda: proc.poll() is not None
            and all(len(samples[k]) >= len(expected[k]) for k in TYPES),
            14,
            "incomplete replay",
            proc,
        )
        require(proc.wait() == 0, "bag player did not exit cleanly")
        identical = {k: sum(a == b for a, b in zip(samples[k], expected[k])) for k in TYPES}
        require(
            all(len(samples[k]) == len(expected[k]) for k in TYPES), "inconsistent message totals"
        )
        aligned = {}
        for k in TYPES:
            extra = []
            for original, received in zip(expected[k], samples[k]):
                padding = bytes(-len(original) % 4)
                require(
                    received == original or received == original + padding,
                    "received bytes changed beyond zero alignment padding",
                )
                extra.append(len(received) - len(original))
            aligned[k] = dict(
                messages=len(extra), with_padding=sum(n != 0 for n in extra), bytes_added=sum(extra)
            )
        span = (arrivals[-1] - arrivals[0]) * 1e-9
        return dict(
            restart_index=iteration,
            clouds=7,
            points=12096,
            imu=280,
            channels=18,
            tf_height_m=t.z,
            cloud_header_span_s=1.2,
            arrival_span_s=round(span, 6),
            alignment=aligned,
            raw_cdr_identical_for_all=samples == expected,
            raw_cdr_identical=identical,
            all_fields_and_point_bytes_match=True,
        )
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        listener.unregister()
        node.destroy_node()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--keep",
        type=Path,
        help="Optional new output folder for the generated MCAP. Synthetic TF is broadcast during playback.",
    )
    opt = p.parse_args()
    if opt.keep and os.path.lexists(opt.keep):
        p.error("choose a new bag directory")
    if (
        not os.environ.get("ROS_DOMAIN_ID", "0").isdigit()
        or not 1 <= int(os.environ.get("ROS_DOMAIN_ID", "0")) <= 101
    ):
        p.error("set a dedicated nonzero ROS_DOMAIN_ID between 1 and 101")
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    with tempfile.TemporaryDirectory(prefix="sr18-demo-") as d:
        target = opt.keep.resolve() if opt.keep else Path(d) / "sample"
        hashes = generate(target)
        check_disk(target, hashes)
        runs = []
        for i in range(2):
            rclpy.init(args=[])
            try:
                runs.append(play(target, hashes, i))
            finally:
                rclpy.shutdown()
    require(not Path(d).exists(), "temporary directory remains")
    print(
        json.dumps(
            dict(
                schema="sr18.seven/1",
                synthetic=True,
                runs=runs,
                temporary_files_removed=True,
                kept_mcap=bool(opt.keep),
                tf_source="synthetic broadcaster",
            )
        )
    )


if __name__ == "__main__":
    main()
