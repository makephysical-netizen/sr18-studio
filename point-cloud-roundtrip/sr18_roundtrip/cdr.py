"""Bounded CDR1 parser and writer for sensor_msgs/msg/PointCloud2."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import struct

import numpy as np

from .points import MAX_BYTES, MAX_COLUMNS, Table, dimensions, dtype, need

MSG = "sensor_msgs/msg/PointCloud2"
CODES = ("", "i1", "u1", "i2", "u2", "i4", "u4", "f4", "f8")
NS = 1_000_000_000
SCHEMA = b"""std_msgs/Header header
uint32 height
uint32 width
sensor_msgs/PointField[] fields
bool is_bigendian
uint32 point_step
uint32 row_step
uint8[] data
bool is_dense
================================================================================
MSG: std_msgs/Header
builtin_interfaces/Time stamp
string frame_id
================================================================================
MSG: builtin_interfaces/Time
int32 sec
uint32 nanosec
================================================================================
MSG: sensor_msgs/PointField
uint8 INT8=1
uint8 UINT8=2
uint8 INT16=3
uint8 UINT16=4
uint8 INT32=5
uint8 UINT32=6
uint8 FLOAT32=7
uint8 FLOAT64=8
string name
uint32 offset
uint8 datatype
uint32 count
"""


def b64(data):
    return base64.b64encode(data).decode("ascii")


def un64(encoded):
    return base64.b64decode(encoded, validate=True)


class Cursor:
    def __init__(self, data):
        need(
            data[:2] in (b"\0\0", b"\0\1") and len(data) >= 4,
            "Only CDR1 PointCloud2 is supported",
        )
        self.buf, self.pos = data, 4
        self.order = "<" if data[1] == 1 else ">"

    def number(self, fmt="I"):
        n = struct.calcsize(self.order + fmt)
        self.pos += -self.pos % n
        need(self.pos + n <= len(self.buf), "Short CDR header")
        x = struct.unpack_from(self.order + fmt, self.buf, self.pos)[0]
        self.pos += n
        return x

    def string(self):
        size = self.number()
        end = self.pos + size
        need(
            0 < size <= 4096 and end <= len(self.buf) and self.buf[end - 1] == 0,
            "Invalid CDR string",
        )
        raw = self.buf[self.pos : end - 1]
        self.pos = end
        need(b"\0" not in raw, "Embedded NUL in CDR string")
        return raw.decode("utf-8")


@dataclass
class Envelope:
    prefix: bytes
    suffix: bytes
    stamp: int
    frame_id: str
    width: int
    height: int
    fields: list
    offsets: list
    big: bool
    step: int
    stride: int

    @property
    def dense(self):
        return bool(self.suffix[0])

    @property
    def wire_dtype(self):
        packed = dtype(self.fields, ">" if self.big else "<")
        return np.dtype(
            dict(
                names=list(packed.names),
                formats=[packed[name] for name in packed.names],
                offsets=self.offsets,
                itemsize=self.step,
            )
        )

    def layout(self):
        return dict(
            frame_id=self.frame_id,
            point_step=self.step,
            fields=[
                [name, kind, off]
                for (name, kind), off in zip(self.fields, self.offsets)
            ],
            data_endian="big" if self.big else "little",
            cdr_endian="little" if self.prefix[1] else "big",
        )

    def _views(self, payload):
        dt = self.wire_dtype
        grid = np.ndarray(
            (self.height, self.width),
            dt,
            buffer=payload,
            strides=(self.stride, self.step),
        )
        rows = np.frombuffer(payload, dtype="u1").reshape(self.height, self.stride)
        body = rows[:, : self.width * self.step].reshape(
            self.height, self.width, self.step
        )
        extra = rows[:, self.width * self.step :]
        holes = np.ones(self.step, dtype=bool)
        for name in dt.names:
            item, offset = dt.fields[name][:2]
            holes[offset : offset + item.itemsize] = False
        return grid, body, holes, extra

    def extract(self, message):
        payload = memoryview(message)[
            len(self.prefix) : len(message) - len(self.suffix)
        ]
        grid, body, holes, extra = self._views(payload)
        out = np.empty(self.width * self.height, dtype(self.fields))
        for name in out.dtype.names:
            out[name] = grid[name].reshape(-1)
        gaps = body[:, :, holes].tobytes() if holes.any() else b""
        return Table(out, self.width, self.height), gaps + extra.tobytes()

    def rebuild(self, table, padding):
        need(
            (table.width, table.height, table.fields)
            == (self.width, self.height, self.fields),
            "Point table disagrees with the ROS message layout",
        )
        buf = bytearray(self.stride * self.height)
        grid, body, holes, extra = self._views(buf)
        for name in table.data.dtype.names:
            grid[name] = table.data[name].reshape(grid.shape)
        hole_count = int(holes.sum())
        n = hole_count * self.width * self.height
        need(n + extra.size == len(padding), "Invalid padding size")
        if n:
            body[:, :, holes] = np.frombuffer(padding[:n], "u1").reshape(
                self.height, self.width, hole_count
            )
        if extra.size:
            extra[:] = np.frombuffer(padding[n:], "u1").reshape(extra.shape)
        return self.prefix + buf + self.suffix


def parse(data, tail=None):
    """Read a message or a detached prefix and suffix. No data blob in the latter."""
    cur = Cursor(data)
    sec, ns = cur.number("i"), cur.number()
    need(ns < NS, "ROS stamp.nanosec is out of range")
    frame_id = cur.string()
    h, w, n = cur.number(), cur.number(), cur.number()
    need(0 < n <= MAX_COLUMNS, "Invalid PointCloud2 field count")
    fields, offsets = [], []
    for _ in range(n):
        name, offset, code, count = (
            cur.string(),
            cur.number(),
            cur.number("B"),
            cur.number(),
        )
        need(
            0 < code < len(CODES) and count == 1,
            f"Unsupported PointField type or count for {name}",
        )
        fields.append((name, CODES[code]))
        offsets.append(offset)
    packed = dtype(fields)
    big, step, stride, nbytes = (
        cur.number("B"),
        cur.number(),
        cur.number(),
        cur.number(),
    )
    dimensions(w, h, step)
    need(
        big in (0, 1) and stride >= w * step and h * stride == nbytes <= MAX_BYTES,
        "Invalid PointCloud2 row_step or data length",
    )
    occupied = set()
    for (name, _), off in zip(fields, offsets):
        end = off + packed[name].itemsize
        need(
            end <= step and not occupied.intersection(range(off, end)),
            f"Overlapping or out-of-bounds field: {name}",
        )
        occupied.update(range(off, end))
    if tail is None:
        tail = data[cur.pos + nbytes :]
    else:
        need(len(data) == cur.pos, "Unexpected data in the CDR prefix")
    need(
        1 <= len(tail) <= 4 and tail[0] in (0, 1),
        "Truncated PointCloud2 payload or invalid is_dense",
    )
    return Envelope(
        data[: cur.pos],
        tail,
        sec * NS + ns,
        frame_id,
        w,
        h,
        fields,
        offsets,
        bool(big),
        step,
        stride,
    )


def encode(table, stamp, frame_id, *, big=False, cdr_big=False, point_pad=0, row_pad=0):
    """Build a PointCloud2 without changing field values, order or units."""
    need(
        isinstance(stamp, int) and 0 <= stamp < (2**31) * NS,
        "Stamp outside non-negative ROS 2 Time range",
    )
    need(
        frame_id and "\0" not in frame_id and len(frame_id.encode()) < 4096,
        "Invalid frame_id",
    )
    step = table.data.dtype.itemsize + point_pad
    stride = step * table.width + row_pad
    dimensions(table.width, table.height, step)
    need(
        min(point_pad, row_pad) >= 0 and stride * table.height <= MAX_BYTES,
        "Invalid padding",
    )
    buf = bytearray(b"\0\0\0\0" if cdr_big else b"\0\1\0\0")
    order = ">" if cdr_big else "<"

    def u32(value):
        buf.extend(bytes(-len(buf) % 4))
        buf.extend(struct.pack(order + "I", value))

    def string(value):
        raw = value.encode("utf-8") + b"\0"
        u32(len(raw))
        buf.extend(raw)

    u32(stamp // NS)
    u32(stamp % NS)
    string(frame_id)
    u32(table.height)
    u32(table.width)
    u32(len(table.fields))
    for name, kind in table.fields:
        need(
            kind in CODES,
            f"{name} cannot be stored in a Jazzy PointField with type {kind}",
        )
        string(name)
        u32(table.data.dtype.fields[name][1])
        buf.append(CODES.index(kind))
        u32(1)
    buf.append(int(big))
    u32(step)
    u32(stride)
    u32(stride * table.height)
    dense = all(np.isfinite(table.data[k]).all() for k in "xyz")
    wrap = parse(bytes(buf), bytes([int(dense)]))
    return wrap.rebuild(
        table, bytes((point_pad * table.width + row_pad) * table.height)
    )
