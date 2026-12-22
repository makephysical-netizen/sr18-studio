"""Loopback-only ROS 2 PointCloud2 monitor. No device commands or ROS publishing."""

import argparse
import os
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from cloud_stream import Stream, subscribe
from drawing import contains, gate as line_for, strip, templates
from site_setup import DEFAULT, Setup, inside, validate

ASSETS = {"/": "index.html", "/live.js": "live.js", "/live.css": "live.css"}
TYPE = "sensor_msgs/msg/PointCloud2"


class Checks:
    """Small, descriptive examples. A return is not an object detection."""

    def __init__(self, mode, profile=DEFAULT):
        self.profile = profile
        self.mode = mode

    def __call__(self, xyz, t):
        x, y, z = xyz.T
        v = self.profile
        lo, hi = v["z"]
        usable = (z + v["height"] >= lo) & (z + v["height"] <= hi)
        bay = inside(xyz, v["measurement"]) & usable
        gate = inside(xyz, v["people"]) & usable
        lane = inside(xyz, v["traffic"]) & usable
        rack = inside(xyz, v["warehouse"]) & usable
        d = np.hypot(x, y)
        danger = contains(xyz, v["danger"]) if v["danger"] else inside(xyz, v["safety"])
        roi = usable & danger & (d > 0.05)
        cells = np.floor(
            xyz[usable & inside(xyz, v["robotics"]) & (d > 0.05) & (d < 10), :2] * 5
        ).astype(np.int32)
        count = len(np.unique(cells[:, 0] * 128 + cells[:, 1]))
        n = int(bay.sum())
        apps = dict(
            robotics=f"{count} occupied 20 cm cells within 10 m",
            measurement=f"{n} zone returns · "
            + (f"X span {np.ptp(x[bay]):.3f} m" if n >= 10 else "Insufficient samples"),
            safety=(
                f"Nearest return {d[roi].min():.2f} m"
                if roi.any()
                else "No usable return"
            ),
            warehouse=f"{rack.sum()} bay returns",
            people=f"{gate.sum()} gate returns",
            traffic=f"{lane.sum()} lane returns",
        )
        if self.mode == "fixed":
            apps["people"] += f" · {(usable&strip(xyz,line_for(v))).sum()} on line"
            apps["traffic"] += f" · {(lane&(abs(x-v['roadGate'])<=.1)).sum()} on line"
            apps[
                "safety"
            ] += f" · {(usable&contains(xyz,v['perimeter'])).sum()} inside perimeter"
        if self.mode != "fixed":
            for k in ("warehouse", "people", "traffic", "safety"):
                apps[k] = "Fixed mount required"
        return dict(
            apps=apps, xy=xyz[:: max(1, (len(xyz) + 699) // 700), :2].round(3).tolist()
        )


class Manager:
    def __init__(self, node, engine):
        self.node = node
        self.engine = engine
        self.profile = DEFAULT
        self.sources = []
        self.probes = {}
        self.observed = {}
        self.probe_after = {}
        self.lock = threading.RLock()
        self.queue = queue.Queue(maxsize=4)
        self.topics = []
        self.active = self.sub = self.thread = None
        self.mode = None
        self.serial = 0
        self.guard = None
        self.graph = {}
        self.device = None
        self.transforms = {}
        self.ros_subs = []

    def diagnostics(self):
        from diagnostic_msgs.msg import DiagnosticArray
        from tf2_msgs.msg import TFMessage
        from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy

        q = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT)
        tq = QoSProfile(
            depth=10,
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        for typ, topic, fn, qos in [
            (DiagnosticArray, "/diagnostics", self.diag, q),
            (TFMessage, "/tf", self.dynamic_tf, q),
            (TFMessage, "/tf_static", self.static_tf, tq),
        ]:
            self.ros_subs.append(self.node.create_subscription(typ, topic, fn, qos))

    def diag(self, msg):
        keys = (
            "device_state",
            "fault_count",
            "crc_drops",
            "imu_seq_gaps",
            "pending_cloud_drops",
            "time_source",
        )
        for item in msg.status:
            if item.name == "sr18: driver":
                with self.lock:
                    self.device = time.monotonic(), {
                        v.key: v.value[:48] for v in item.values if v.key in keys
                    }

    def dynamic_tf(self, msg):
        self.track_tf(msg, False)

    def static_tf(self, msg):
        self.track_tf(msg, True)

    def track_tf(self, msg, static):
        with self.lock:
            for t in msg.transforms:
                if (
                    len(self.transforms) >= 512
                    and t.child_frame_id not in self.transforms
                ):
                    self.transforms.pop(next(iter(self.transforms)))
                self.transforms[t.child_frame_id] = (
                    static,
                    time.monotonic(),
                    t.header.frame_id[:128],
                    t.header.stamp.sec * 10**9 + t.header.stamp.nanosec,
                )

    def context(self, s, snap):
        now = time.monotonic()
        tf = self.transforms.get(s.frame)
        note = "No direct parent observed"
        if tf:
            static, seen, parent, stamp = tf
            sample = snap["sample"]
            stale = now - seen > 1.0 or (
                sample and abs(int(sample["stamp_ns"]) - stamp) > 1000000000
            )
            note = (
                parent
                + " · "
                + (
                    "static"
                    if static
                    else "stale / clock mismatch" if stale else "recent receipt"
                )
            )
        device = None
        if s.topic == "/sr18/points" and self.device and now - self.device[0] < 3.0:
            device = self.device[1]
        return dict(
            domain=os.getenv("ROS_DOMAIN_ID", "0"),
            qos=(
                "Reliable · volatile · depth 3"
                if s.reliable
                else "Best effort · volatile · depth 1"
            ),
            tf=note,
            device=device,
            **self.graph,
        )

    def configure(self, q):
        # Only the executor thread creates and destroys subscriptions.
        if q is not None:
            if not isinstance(q, dict) or q.get("mode") not in ("fixed", "vehicle"):
                raise ValueError("Choose a mount")
            if q.get("axes") is not True:
                raise ValueError("Confirm the input units, axes and mount")
            if q.get("expectedSession", self.serial) != self.serial:
                raise ValueError("Source changed. Reopen the editor.")
            mode = q["mode"]
            v = validate(q.get("profile", {}))
            factory = lambda: Setup(mode, v, self.engine)
            s = Stream(q.get("topic"), q.get("frame"), factory)
            s.scale = 0.001 if v["units"] == "mm" else 1.0
            factory()  # Validate native zones before touching the active source.

            if not isinstance(q.get("reliable", False), bool):
                raise ValueError("Invalid QoS")
            s.reliable = q.get("reliable", False)
            if self.node.count_publishers(s.topic) > 1:
                raise ValueError("Choose a topic with only one publisher")
        with self.lock:
            self.stop()
            self.serial += 1
            if q is not None:
                self.sub = subscribe(self.node, s)
                self.profile = v
                self.active = s
                self.mode = mode
                self.thread = threading.Thread(target=s.work, daemon=True)
                self.thread.start()

    def stop(self):
        if self.active is not None:
            self.active.stop()
            if self.sub is not None:
                self.node.destroy_subscription(self.sub)
            self.thread.join(2)
            self.active = self.sub = self.thread = None
        self.guard = None
        self.graph = {}
        self.mode = None

    def poll(self):
        try:
            task = self.queue.get_nowait()
        except queue.Empty:
            return
        with task["lock"]:
            if task.get("cancelled"):
                return
            try:
                q = task["q"]
                if q != {"stop": True} and not isinstance(q, dict):
                    raise ValueError("Invalid request")
                self.configure(None if q == {"stop": True} else q)
            except Exception as exc:
                task["error"] = (
                    str(exc)[:140]
                    if isinstance(exc, ValueError)
                    else "Subscription rejected"
                )
            finally:
                task["done"].set()

    def discover(self):
        from rclpy.qos import QoSProfile, ReliabilityPolicy
        from sensor_msgs.msg import PointCloud2

        now = time.monotonic()
        found = []
        for name in self.topics:
            endpoints = self.node.get_publishers_info_by_topic(name)
            if not endpoints:
                continue
            entry = dict(
                topic=name,
                count=len(endpoints),
                derived=any(
                    k in name.lower()
                    for k in ("obstacle", "replay", "/map", "filtered")
                ),
            )
            found.append(entry)
            if len(endpoints) != 1 or endpoints[0].topic_type != TYPE:
                continue
            e = endpoints[0]
            key = (name, bytes(e.endpoint_gid))
            entry.update(
                node=e.node_name,
                reliable=e.qos_profile.reliability == ReliabilityPolicy.RELIABLE,
            )
            seen = self.observed.get(key)
            if seen and now - seen[0] < 20:
                entry.update(frame=seen[1], fields=seen[2], age=round(now - seen[0], 1))
            active = self.active and self.active.topic == name
            if active:
                snap = self.active.snapshot()
                if snap["sample"]:
                    entry.update(
                        frame=self.active.frame,
                        fields=snap["sample"]["fields"],
                        age=snap["age_ms"] / 1000,
                    )
            if (
                not entry.get("frame")
                and now >= self.probe_after.get(key, 0)
                and key not in self.probes
                and len(self.probes) < 4
            ):

                def observe(m, k=key):
                    self.observed[k] = (
                        time.monotonic(),
                        m.header.frame_id[:128],
                        [f.name[:40] for f in m.fields[:32]],
                    )

                def callback(k):
                    def read(msg):
                        observe(msg, k)

                    return read

                qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
                self.probes[key] = (
                    now,
                    self.node.create_subscription(
                        PointCloud2, name, callback(key), qos
                    ),
                )
        for key, (started, sub) in list(self.probes.items()):
            if now - started > 3 or self.observed.get(key, (0,))[0] >= started:
                self.node.destroy_subscription(sub)
                self.probe_after[key] = now + 5
                del self.probes[key]
        self.observed = {k: v for k, v in self.observed.items() if now - v[0] < 30}
        self.probe_after = {k: v for k, v in self.probe_after.items() if v > now}
        self.sources = found

    def scan(self):
        topics = sorted(
            t for t, types in self.node.get_topic_names_and_types() if types == [TYPE]
        )
        with self.lock:
            self.topics = topics[:128]
            if hasattr(self.node, "get_publishers_info_by_topic") and self.ros_subs:
                self.discover()
            if self.active:
                s = self.active
                s.snapshot()
                info = self.node.get_publishers_info_by_topic(s.topic)
                self.graph = dict(publishers=len(info), compatibility="Unknown")
                if len(info) > 1 or any(i.topic_type != TYPE for i in info):
                    self.guard = "Ambiguous publishers. Select one PointCloud2 source."
                    if self.sub is not None:
                        self.node.destroy_subscription(self.sub)
                        self.sub = None
                    with s.lock:
                        s.reset(self.guard)
                else:
                    if self.sub is None:
                        self.guard = None
                        self.sub = subscribe(self.node, s)
                    if not info:
                        self.graph["compatibility"] = "No publisher discovered"
                    else:
                        from rclpy.qos import qos_check_compatible, QoSCompatibility

                        i = info[0]
                        s.publisher(bytes(i.endpoint_gid))
                        result, reason = qos_check_compatible(
                            i.qos_profile, self.sub.qos_profile
                        )
                        self.graph["compatibility"] = {
                            QoSCompatibility.OK: "Compatible",
                            QoSCompatibility.WARNING: "Uncertain",
                            QoSCompatibility.ERROR: "Incompatible QoS",
                        }[result]
                        if reason:
                            self.graph["qos_note"] = reason[:160]

    def status(self):
        with self.lock:
            sample = self.active.snapshot() if self.active else None
            if sample is not None:
                sample["context"] = self.context(self.active, sample)
            return dict(
                session=self.serial,
                mode=self.mode,
                topics=self.topics,
                profile=self.profile,
                sources=self.sources,
                defaults=DEFAULT,
                templates=templates(),
                engine="Studio" if self.engine != Checks else "Signal checks",
                stream=sample,
            )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def permitted(self):
        port = self.server.server_port
        return self.headers.get("Host", "") in (
            f"localhost:{port}",
            f"127.0.0.1:{port}",
        )

    def send(self, value, code=200, mime="application/json"):
        data = (
            value
            if isinstance(value, bytes)
            else json.dumps(value, allow_nan=False).encode()
        )
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.permitted():
            return self.send({}, 403)
        path = urlsplit(self.path).path
        if path == "/state":
            return self.send(self.server.manager.status())
        if path not in ASSETS:
            return self.send({}, 404)
        mime = {
            "/": "text/html",
            "/live.css": "text/css",
            "/live.js": "text/javascript",
        }[path]
        self.send(Path(__file__).with_name(ASSETS[path]).read_bytes(), mime=mime)

    def do_POST(self):
        if (
            not self.permitted()
            or self.headers.get("Origin") != "http://" + self.headers["Host"]
            or self.path != "/select"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 4096:
                raise ValueError()
            q = json.loads(self.rfile.read(size))
            task = dict(q=q, done=threading.Event(), lock=threading.Lock())
            self.server.manager.queue.put_nowait(task)
            if not task["done"].wait(4):
                with task["lock"]:
                    if not task["done"].is_set():
                        task["cancelled"] = True
                        return self.send(dict(error="Selection timed out"), 503)
            if "error" in task:
                return self.send(dict(error=task["error"]), 400)
            self.send(dict(ok=True))
        except (ValueError, queue.Full):
            self.send(dict(error="Invalid request or busy"), 400)


def main(engine=Checks):
    import rclpy

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=17620, type=int)
    parser.add_argument("--topic")
    parser.add_argument("--frame")
    parser.add_argument("--mode", choices=["fixed", "vehicle"], default="fixed")
    parser.add_argument("--reliable", action="store_true")
    args = parser.parse_args()
    if bool(args.topic) != bool(args.frame):
        parser.error("Provide both topic and frame")
    rclpy.init(args=[])
    node = rclpy.create_node("lidar_application_monitor", enable_rosout=False)
    mgr = Manager(node, engine)
    mgr.diagnostics()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.manager = mgr
    if args.topic:
        mgr.configure(
            dict(
                topic=args.topic,
                frame=args.frame,
                mode=args.mode,
                axes=True,
                reliable=args.reliable,
            )
        )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("Open http://127.0.0.1:" + str(args.port), flush=True)
    tick = 0.0
    try:
        while rclpy.ok():
            mgr.poll()
            if time.monotonic() >= tick:
                mgr.scan()
                tick = time.monotonic() + 0.5
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        server.shutdown()
        server.server_close()
        mgr.stop()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
