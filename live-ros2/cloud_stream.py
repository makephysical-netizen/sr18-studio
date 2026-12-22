"""Bounded ROS 2 PointCloud2 reader. No device access or ROS publishers."""

import argparse
from collections import Counter, deque
import json
import re
import resource
import threading
import time
import numpy as np


def check_topic(topic):
    if (
        not isinstance(topic, str)
        or len(topic) > 200
        or not re.fullmatch(r"(/[A-Za-z_][A-Za-z_0-9]*)+", topic)
    ):
        raise ValueError("Use a fully qualified ROS topic")
    return topic


def decode(m, scale=1.0):
    w, h, stride, row = m.width, m.height, m.point_step, m.row_step
    if w == 0 or h == 0:
        raise ValueError("Empty cloud")
    if (
        w < 1
        or h < 1
        or w * h > 500000
        or not 12 <= stride <= 512
        or row < w * stride
        or row * h != len(m.data)
        or row * h > 33554432
    ):
        raise ValueError("Invalid dimensions, stride or payload length")
    fields = {f.name: f for f in m.fields}
    if len(fields) != len(m.fields):
        raise ValueError("Duplicate field")
    cols = []
    used = set()
    for k in "xyz":
        f = fields.get(k)
        if f is None or f.count != 1 or f.datatype not in (7, 8):
            raise ValueError("Require scalar float32 or float64 XYZ")
        size = 4 if f.datatype == 7 else 8
        indices = set(range(f.offset, f.offset + size))
        if f.offset < 0 or f.offset + size > stride or used & indices:
            raise ValueError("Overlapping or invalid XYZ offsets")
        used.update(indices)
        dtype = (">" if m.is_bigendian else "<") + "f" + str(size)
        cols.append(
            np.ndarray(
                (h, w), dtype, buffer=m.data, offset=f.offset, strides=(row, stride)
            ).ravel()
        )
    points = np.column_stack(cols)
    if scale != 1.0:
        points = points * scale
    good = (
        np.isfinite(points).all(axis=1)
        & (np.abs(points) < 10000).all(axis=1)
        & np.any(points != 0, axis=1)
    )
    if good.sum() < 100 or good.mean() < 0.25:
        raise ValueError("Insufficient usable XYZ samples")
    return points[good].astype(np.float32, copy=False)


class Stream:
    """One pending frame. Stale state and in-flight output are invalidated on a break."""

    def __init__(self, topic, frame, make_processor, clock=time.monotonic):
        self.topic = check_topic(topic)
        if not isinstance(frame, str) or not re.fullmatch(
            r"[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,127}", frame
        ):
            raise ValueError("Specify a non-empty expected frame ID")
        self.frame = frame
        self.clock = clock
        self.make = make_processor
        self.lock = threading.RLock()
        self.start = clock()
        self.epoch = 0
        self.count = Counter()
        self.wait = threading.Event()
        self.pending = self.latest = self.last = self.stamp = self.gid = None
        self.delay = deque(maxlen=20000)
        self.ticks = deque(maxlen=2000)
        self.outputs = deque(maxlen=2000)
        self.reason = "Waiting for scans"
        self.worker_epoch = -1
        self.closed = False
        self.out_at = None
        self.down = None
        self.last_gap = None
        self.max_gap = 0.0
        self.max_recovery = 0.0
        self.history = deque(maxlen=24)
        self.endpoint = None
        self.reliable = False
        self.intervals = deque(maxlen=32)

    def event(self, reason):
        record = dict(
            elapsed_s=round(self.clock() - self.start, 3),
            reason=reason,
            segment=self.epoch + 1,
        )
        self.history.append(record)
        print(json.dumps(record), flush=True)

    def publisher(self, endpoint):
        with self.lock:
            if self.endpoint is not None and self.endpoint != endpoint:
                self.reset("Publisher changed")
                self.stamp = self.gid = None
            self.endpoint = endpoint

    def reset(self, reason):
        if self.last is not None or self.reason != reason:
            self.event(reason)
        if self.last is not None:
            self.epoch += 1
            self.count["breaks"] += 1
            self.down = self.last
        if self.pending is not None:
            self.count["flushed"] += 1
        self.latest = self.pending = self.last = self.out_at = None
        self.ticks.clear()
        self.outputs.clear()
        self.intervals.clear()
        self.reason = reason

    def expire(self, now):
        if self.last is not None and now - self.last > 1.0:
            self.reset("No fresh scans")

    def receive(self, m, gid=None):
        now = self.clock()
        stamp = m.header.stamp
        ns = stamp.sec * 1000000000 + stamp.nanosec
        with self.lock:
            if self.closed:
                return
            self.count["received"] += 1
            self.expire(now)
            if (
                m.header.frame_id != self.frame
                or ns <= 0
                or not 0 <= stamp.nanosec < 1000000000
            ):
                self.count["invalid_header"] += 1
                self.reset("Check frame ID and timestamp")
                return
            if self.gid is not None and gid != self.gid:
                self.reset("Publisher changed")
                self.stamp = None
            if self.stamp is not None and ns <= self.stamp:
                self.count["out_of_order"] += 1
                self.reset("Repeated or reversed clock")
                return
            if self.last is not None:
                self.max_gap = max(self.max_gap, now - self.last)
                dt = ns - self.stamp
                if len(self.intervals) >= 4 and dt > 1.6 * float(
                    np.median(self.intervals)
                ):
                    self.count["long_intervals"] += 1
                self.intervals.append(dt)
                if now - self.last > 0.65 or ns - self.stamp > 350000000:
                    self.count["gaps"] += 1
                    self.reset("Timestamp gap")
            self.gid, self.stamp, self.last = gid, ns, now
            self.ticks.append(now)
            if self.pending is not None:
                self.count["superseded"] += 1
            self.pending = (self.epoch, ns, now, m)
            self.wait.set()

    def process_one(self):
        with self.lock:
            job = self.pending
            self.pending = None
            self.wait.clear()
        if job is None:
            return
        epoch, ns, arrival, m = job
        try:
            a = decode(m, getattr(self, "scale", 1.0))
            if self.worker_epoch != epoch or ns - self.processed_ns > 350000000:
                self.processor = self.make()
                self.origin = ns
                if self.worker_epoch == epoch:
                    with self.lock:
                        self.count["processing_resets"] += 1
                self.worker_epoch = epoch
            self.processed_ns = ns
            result = self.processor(a, (ns - self.origin) / 1e9)
            json.dumps(result, allow_nan=False)
        except Exception as exc:
            with self.lock:
                self.count["rejected"] += 1
                if self.epoch == epoch:
                    self.reset(
                        str(exc)[:120]
                        if isinstance(exc, ValueError)
                        else "Processing failure"
                    )
            return
        now = self.clock()
        with self.lock:
            self.expire(now)
            if self.closed or epoch != self.epoch or now - arrival > 1.0:
                self.count["stale_output"] += 1
                return
            if self.down is not None:
                self.last_gap = now - self.down
                self.max_recovery = max(self.max_recovery, now - arrival)
                self.count["recoveries"] += 1
                self.event("Recovered")
                self.down = None
            self.out_at = arrival
            self.delay.append((now - arrival) * 1000)
            self.outputs.append(now)
            self.count["processed"] += 1
            self.latest = dict(
                stamp_ns=str(ns),
                points=len(a),
                discarded=m.width * m.height - len(a),
                fields=[f.name for f in m.fields][:40],
                stride=m.point_step,
                result=result,
            )
            self.reason = "Streaming"

    def snapshot(self):
        with self.lock:
            now = self.clock()
            self.expire(now)

            def rate(values):
                recent = [v for v in values if now - v <= 10.0]
                return (
                    round((len(recent) - 1) / max(0.001, recent[-1] - recent[0]), 2)
                    if len(recent) > 1
                    else 0.0
                )

            ok = self.out_at is not None and now - self.out_at <= 1.0
            return dict(
                topic=self.topic,
                frame=self.frame,
                epoch=self.epoch,
                elapsed_s=round(now - self.start, 3),
                history=list(self.history),
                status=(
                    self.reason if ok or self.latest is None else "Processing stalled"
                ),
                sample=self.latest if ok else None,
                counts=dict(self.count),
                input_hz=rate(self.ticks),
                output_hz=rate(self.outputs),
                age_ms=(
                    round((now - self.last) * 1000, 2)
                    if self.last is not None
                    else None
                ),
                p95_ms=(
                    round(float(np.percentile(self.delay, 95)), 3)
                    if self.delay
                    else None
                ),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                max_interval_s=round(self.max_gap, 3),
                last_gap_s=self.last_gap,
                max_recovery_s=self.max_recovery,
            )

    def work(self):
        while not self.closed:
            self.wait.wait(0.2)
            self.process_one()

    def stop(self):
        with self.lock:
            self.closed = True
            self.reset("Stopped")
            self.wait.set()


def subscribe(node, stream):
    from sensor_msgs.msg import PointCloud2
    from rclpy.qos import (
        QoSProfile,
        ReliabilityPolicy,
        DurabilityPolicy,
        LivelinessPolicy,
    )

    qos = QoSProfile(
        depth=3 if stream.reliable else 1,
        reliability=(
            ReliabilityPolicy.RELIABLE
            if stream.reliable
            else ReliabilityPolicy.BEST_EFFORT
        ),
        durability=DurabilityPolicy.VOLATILE,
        liveliness=LivelinessPolicy.AUTOMATIC,
    )

    def receive(msg, info):
        # Jazzy can omit publisher_gid. Resolve the endpoint before accepting
        # the first sample after a change, not on a later graph polling tick.
        endpoints = node.get_publishers_info_by_topic(stream.topic)
        if (
            len(endpoints) != 1
            or endpoints[0].topic_type != "sensor_msgs/msg/PointCloud2"
        ):
            with stream.lock:
                stream.count["unverified_source"] += 1
                stream.reset("Waiting for a single verified PointCloud2 publisher")
            return
        endpoint = bytes(endpoints[0].endpoint_gid)
        stream.publisher(endpoint)
        raw = (
            info.get("publisher_gid")
            if isinstance(info, dict)
            else getattr(info, "publisher_gid", None)
        )
        if raw is not None and len(raw) and bytes(raw) != endpoint:
            with stream.lock:
                stream.count["unverified_source"] += 1
                stream.reset("Source changed while receiving")
            return
        stream.receive(msg, endpoint)

    return node.create_subscription(PointCloud2, stream.topic, receive, qos)


def run(stream, seconds):
    import rclpy

    rclpy.init(args=[])
    node = rclpy.create_node("lidar_stream_check", enable_rosout=False)
    subscribe(node, stream)
    thread = threading.Thread(target=stream.work, daemon=True)
    thread.start()
    next_report = time.monotonic() + 1
    try:
        while rclpy.ok() and not stream.closed:
            rclpy.spin_once(node, timeout_sec=0.1)
            now = time.monotonic()
            if now >= next_report:
                s = stream.snapshot()
                if s["sample"]:
                    s["sample"] = {
                        k: v for k, v in s["sample"].items() if k != "result"
                    }
                print(json.dumps(s), flush=True)
                next_report = now + 1
            if seconds and now - stream.start >= seconds:
                break
    finally:
        stream.stop()
        thread.join(2)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--topic", required=True)
    p.add_argument("--frame", required=True)
    p.add_argument("--seconds", type=float, default=0)
    p.add_argument("--reliable", action="store_true")
    args = p.parse_args()
    stream = Stream(args.topic, args.frame, lambda: lambda xyz, t: None)
    stream.reliable = args.reliable
    run(stream, args.seconds)
