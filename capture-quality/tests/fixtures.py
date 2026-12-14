"""Tiny synthetic binary fixtures for isolated parser tests. No real device data.
Schema names identify the tested fixed layouts. These fixtures omit ROS definition
text and are not general-purpose recordings for playback.
"""

import struct
import zlib


MAGIC = b"\x89MCAP0\r\n"


def bad(b):
    return b[:-1] + bytes([b[-1] ^ 1])


def pack(fmt, *values):
    return struct.pack("<" + fmt, *values)


def record(op, payload):
    return pack("BQ", op, len(payload)) + payload


def string(b):
    if isinstance(b, str):
        b = b.encode()
    return pack("I", len(b)) + b


class CDR:
    def __init__(self, ns, big=False, invalid=False):
        self.b = bytearray()
        self.order = ">" if big else "<"
        s, n = divmod(ns, 10**9)
        self.b += struct.pack(self.order + "iI", s, 10**9 if invalid else n)
        self.text("frame")

    def align(self, n):
        self.b += bytes(-len(self.b) % n)

    def word(self, n):
        self.align(4)
        self.b += struct.pack(self.order + "I", n)

    def text(self, s):
        b = s.encode() + b"\0"
        self.word(len(b))
        self.b.extend(b)

    def done(self):
        return (b"\0\0\0\0" if self.order == ">" else b"\0\1\0\0") + bytes(self.b)


def imu(ns, value=0.0, big=False, invalid=False):
    c = CDR(ns, big, invalid)
    c.align(8)
    v = [0.0] * 37
    v[13] = value
    c.b += struct.pack(c.order + "37d", *v)
    return c.done()


def points(
    ns,
    values=((1.0, 2.0, 3.0, 0.0), (2.0, 3.0, 4.0, 0.004)),
    big=False,
    padding=0,
    mismatch=False,
    missing=False,
    malformed=False,
    dense=True,
):
    c = CDR(ns, big)
    c.word(1)
    c.word(len(values))
    c.word(4)
    for i, name in enumerate(("y", "z" if not missing else "q", "x", "time")):
        c.text(name)
        c.word(99 if malformed else i * 4)
        c.b.append(7)
        c.word(1)
    c.b.append(int(big))
    c.word(16)
    c.word(16 * len(values) + padding + int(mismatch))
    data = b"".join(struct.pack(c.order + "ffff", y, z, x, t) for x, y, z, t in values) + bytes(
        padding
    )
    c.word(len(data))
    c.b += data
    c.b.append(int(dense))
    return c.done()


def diag(ns, pairs, name="SR18 receive-only"):
    c = CDR(ns)
    c.word(1)
    c.b.append(0)
    for text in [name, "ok", "placeholder"]:
        c.text(text)
    c.word(len(pairs))
    for k, v in pairs.items():
        c.text(k)
        c.text(str(v))
    return c.done()


def bag(
    messages,
    chunk=True,
    crc=True,
    damage="",
    compression="",
    prefix="/sr18",
    profile="ros2",
    schema=None,
):
    header = record(1, string(profile) + string("reader-fixture"))
    body = b""
    for i, (topic, kind) in enumerate(
        zip(
            (prefix + "/points", prefix + "/imu", "/diagnostics"),
            (
                "sensor_msgs/msg/PointCloud2",
                "sensor_msgs/msg/Imu",
                "diagnostic_msgs/msg/DiagnosticArray",
            ),
        ),
        1,
    ):
        body += record(3, pack("H", i) + string(schema or kind) + string("ros2msg") + string(b""))
        body += record(4, pack("HH", i, i) + string(topic) + string("cdr") + string(b""))
    for j, ns, content, *opt in messages:
        seq = opt[0] if opt else 0
        log = opt[1] if len(opt) > 1 else ns
        pub = opt[2] if len(opt) > 2 else log
        body += record(5, pack("HIQQ", j, seq, log, pub) + content)

    def checksum(data, name):
        return (zlib.crc32(data) ^ int(damage == name)) if crc else 0

    if chunk:
        compressed = body
        if compression == "zstd":
            import zstandard

            compressed = zstandard.ZstdCompressor().compress(body)
        if compression == "lz4":
            import lz4.frame

            compressed = lz4.frame.compress(body)
        body = record(
            6,
            pack("QQQI", 0, 0, len(body), checksum(body, "chunk"))
            + string(compression)
            + pack("Q", len(compressed))
            + compressed,
        )
    doc = MAGIC + header + body
    doc += record(15, pack("I", checksum(doc, "data")))
    tail = pack("BQQQ", 2, 20, 0, 0)
    return doc + tail + pack("I", checksum(tail, "summary")) + MAGIC


N = 10**9


def simple():
    return [(1, N, points(N)), (2, N, imu(N)), (2, N + 5000000, imu(N + 5000000))]


def observation(stamp, clouds, count, state="normal", crc=12, gaps=8):
    return dict(
        observed_ns=stamp,
        frames=clouds,
        imu_count=count,
        running=True,
        diagnostics=dict(device_state=state, fault_count=0, crc_drops=crc, imu_seq_gaps=gaps),
    )
