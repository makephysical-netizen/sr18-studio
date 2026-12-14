#!/usr/bin/env python3
"""Measure one PointCloud2 topic against recorded log time with ROS 2 Jazzy."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.serialization import deserialize_message
from rosbag2_interfaces.srv import Resume
import rosbag2_py
from sensor_msgs.msg import PointCloud2


def fingerprint(msg):
    header = msg.header
    shape = [
        header.stamp.sec,
        header.stamp.nanosec,
        header.frame_id,
        msg.height,
        msg.width,
        [[f.name, f.offset, f.datatype, f.count] for f in msg.fields],
        msg.is_bigendian,
        msg.point_step,
        msg.row_step,
        msg.is_dense,
    ]
    h = hashlib.sha256(json.dumps(shape, separators=(",", ":")).encode())
    h.update(msg.data)
    return h.hexdigest()


def expected(path, topic):
    reader = rosbag2_py.SequentialReader()
    reader.open(
        rosbag2_py.StorageOptions(uri=str(path), storage_id="mcap"),
        rosbag2_py.ConverterOptions("cdr", "cdr"),
    )
    types = {t.name: t.type for t in reader.get_all_topics_and_types()}
    if types.get(topic) != "sensor_msgs/msg/PointCloud2":
        raise ValueError(f"Select a PointCloud2 topic. Available topics: {types}")
    reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))
    result = []
    while reader.has_next():
        name, raw, log = reader.read_next()
        msg = deserialize_message(raw, PointCloud2)
        result.append((log, fingerprint(msg), msg.width * msg.height))
    if len(result) < 3 or result[-1][0] <= result[0][0]:
        raise ValueError("Timing needs three or more frames with distinct log times")
    return result


def measure(path, topic, rate, tolerance):
    recording = expected(path, topic)
    span = (recording[-1][0] - recording[0][0]) * 1e-9
    arrivals = []

    def receive(msg):
        arrivals.append((time.monotonic_ns(), fingerprint(msg)))

    node = rclpy.create_node("sr18_roundtrip_playback")
    qos = QoSProfile(depth=64, reliability=ReliabilityPolicy.BEST_EFFORT)
    sub = node.create_subscription(PointCloud2, topic, receive, qos)
    client = node.create_client(Resume, "/rosbag2_player/resume")
    proc = None
    try:
        if sub.get_publisher_count() or client.service_is_ready():
            raise RuntimeError(
                "A publisher or player is already active. Choose an unused ROS_DOMAIN_ID."
            )
        cmd = [
            "ros2",
            "bag",
            "play",
            str(path),
            "-s",
            "mcap",
            "--rate",
            str(rate),
            "--start-paused",
            "--disable-keyboard-controls",
            "--topics",
            topic,
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL
        )
        deadline = time.monotonic() + 18
        while not client.service_is_ready() or sub.get_publisher_count() != 1:
            if proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(
                    "The paused player did not expose exactly one publisher and a resume service"
                )
            rclpy.spin_once(node, timeout_sec=0.05)
        future = client.call_async(Resume.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        if not future.done() or future.result() is None:
            raise RuntimeError("Could not resume rosbag2")
        deadline = time.monotonic() + span / rate + 20
        while time.monotonic() < deadline and (
            proc.poll() is None or len(arrivals) < len(recording)
        ):
            rclpy.spin_once(node, timeout_sec=0.05)
        if proc.wait(timeout=3) != 0 or [v[1] for v in arrivals] != [
            v[1] for v in recording
        ]:
            raise RuntimeError(
                f"Missing, reordered or changed point messages ({len(arrivals)}/{len(recording)})"
            )
        elapsed = (arrivals[-1][0] - arrivals[0][0]) * 1e-9
        if elapsed <= 0:
            raise RuntimeError("Non-positive playback duration")
        speed = span / elapsed
        error = abs(speed / rate - 1) * 100
        return {
            "topic": topic,
            "frames": len(arrivals),
            "points": sum(v[2] for v in recording),
            "log_span_s": span,
            "elapsed_s": elapsed,
            "target_rate": rate,
            "measured_rate": speed,
            "error_percent": error,
            "tolerance_percent": tolerance,
            "match": True,
            "within_tolerance": error <= tolerance,
        }
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        node.destroy_node()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--topic", default="/sr18/points")
    p.add_argument("--rate", type=float, default=1.0)
    p.add_argument("--tolerance-percent", type=float, default=5.0)
    a = p.parse_args()
    if (
        not a.file.is_file()
        or a.file.suffix.lower() != ".mcap"
        or not (0 < a.rate <= 32 and 0 < a.tolerance_percent <= 100)
    ):
        p.error("Select an MCAP file, rate in (0,32] and percentage in (0,100]")
    if not re.fullmatch(r"/[A-Za-z_]\w*(?:/[A-Za-z_]\w*)*", a.topic, re.ASCII):
        p.error("Use an absolute topic name")
    if not os.environ.get("ROS_DOMAIN_ID") or os.environ.get("ROS_DOMAIN_ID") == "0":
        p.error("Set a dedicated, unused, nonzero ROS_DOMAIN_ID for this test")
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    rclpy.init(args=[])
    try:
        proof = measure(a.file.resolve(), a.topic, a.rate, a.tolerance_percent)
        print(json.dumps(proof))
        return 0 if proof["within_tolerance"] else 3
    finally:
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
