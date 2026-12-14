"""Scalar, little-endian point tables. No inferred laser IDs or clocks."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAX_BYTES = 256 * 1024 * 1024
MAX_POINTS = 4_000_000
MAX_COLUMNS = 128
MAX_STEP = 4096
NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,95}")
TYPES = {"f4", "f8", "u1", "i1", "u2", "i2", "u4", "i4", "u8", "i8"}
IDENTITY = "0 0 0 1 0 0 0"
STUDIO = [
    ("x", "f4"),
    ("y", "f4"),
    ("z", "f4"),
    ("distance_cm", "u2"),
    ("intensity", "f4"),
    ("channel", "u1"),
    ("azimuth_raw", "u2"),
    ("echo", "u1"),
    ("contamination", "u1"),
    ("timestamp_s", "u8"),
    ("timestamp_ns", "u4"),
]
VIEWER = [
    ("x", "f4"),
    ("y", "f4"),
    ("z", "f4"),
    ("intensity", "f4"),
    ("timestamp", "f8"),
    ("channel", "u1"),
    ("contamination", "u1"),
]


def need(condition, message):
    if not condition:
        raise ValueError(message)


def jline(obj):
    return (
        json.dumps(obj, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    )


def safe_size(path: Path, limit: int = MAX_BYTES):
    need(
        not path.is_symlink() and path.is_file(),
        f"Expected a regular file: {path.name}",
    )
    size = path.stat().st_size
    need(size <= limit, f"Size limit exceeded: {path.name}")
    return size


def sha(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def dtype(fields, order="<"):
    need(
        isinstance(fields, (list, tuple)) and 0 < len(fields) <= MAX_COLUMNS,
        "Invalid number of fields",
    )
    names = set()
    spec = []
    for name, kind in fields:
        need(
            isinstance(name, str) and NAME.fullmatch(name) and name != "_",
            f"Unsupported field name: {name!r}",
        )
        need(name not in names, f"Duplicate field: {name}")
        need(kind in TYPES, f"Unsupported scalar type for {name}")
        spec.append((name, order + kind))
        names.add(name)
    return np.dtype(spec)


def fields_of(array):
    return [(key, array.dtype[key].str[1:]) for key in array.dtype.names]


def dimensions(width, height, step):
    need(
        type(width) is int
        and type(height) is int
        and 0 < width
        and 0 < height
        and width * height <= MAX_POINTS,
        "Invalid dimensions or empty frame",
    )
    need(
        0 < step <= MAX_STEP and width * height * step <= MAX_BYTES,
        "Frame exceeds size limit",
    )


def viewpoint(value):
    need(
        isinstance(value, str)
        and len(value) <= 512
        and re.fullmatch(r"[0-9eE+.\- ]+", value),
        "Invalid PCD VIEWPOINT",
    )
    vals = value.split()
    need(
        len(vals) == 7 and all(math.isfinite(float(v)) for v in vals),
        "Invalid PCD VIEWPOINT",
    )
    return value


@dataclass
class Table:
    data: np.ndarray
    width: int
    height: int = 1
    view: str = IDENTITY

    def __post_init__(self):
        dimensions(self.width, self.height, self.data.dtype.itemsize)
        need(
            self.data.shape == (self.width * self.height,),
            "Point count does not match WIDTH and HEIGHT",
        )
        need(
            self.data.dtype == dtype(self.fields),
            "Expected packed little-endian point fields",
        )
        viewpoint(self.view)
        need({"x", "y", "z"} <= set(self.data.dtype.names), "Missing x, y or z field")
        for key in "xyz":
            need(self.data.dtype[key].kind == "f", "Expected floating-point x, y and z")

    @property
    def fields(self):
        return fields_of(self.data)

    def schema(self):
        return {
            "fields": self.fields,
            "width": self.width,
            "height": self.height,
            "viewpoint": self.view,
        }

    def signature(self):
        return hashlib.sha256(self.data.tobytes()).hexdigest()


def write_pcd(path, table):
    fields = table.fields
    header = [
        "# .PCD v0.7",
        "VERSION 0.7",
        "FIELDS " + " ".join(n for n, _ in fields),
        "SIZE " + " ".join(k[1:] for _, k in fields),
        "TYPE " + " ".join(k[0].upper() for _, k in fields),
        "COUNT " + " ".join("1" for _ in fields),
        f"WIDTH {table.width}",
        f"HEIGHT {table.height}",
        "VIEWPOINT " + table.view,
        f"POINTS {len(table.data)}",
        "DATA binary",
    ]
    with path.open("xb") as f:
        f.write(("\n".join(header) + "\n").encode("ascii"))
        f.write(table.data.tobytes())


def read_pcd(path):
    size = safe_size(path, MAX_BYTES + 65536)
    head = {}
    with path.open("rb") as f:
        for _ in range(64):
            line = f.readline(16385)
            need(
                line.endswith(b"\n") and f.tell() <= 65536,
                "Truncated or oversized PCD header",
            )
            line = line.decode("ascii").strip()
            if not line or line.startswith("#"):
                continue
            key, *parts = line.split()
            need(
                key
                in {
                    "VERSION",
                    "FIELDS",
                    "SIZE",
                    "TYPE",
                    "COUNT",
                    "WIDTH",
                    "HEIGHT",
                    "VIEWPOINT",
                    "POINTS",
                    "DATA",
                }
                and key not in head,
                f"Unsupported or duplicate PCD header: {key}",
            )
            head[key] = parts
            if key == "DATA":
                break
        need(head.get("DATA") == ["binary"], "Expected uncompressed binary PCD 0.7")
        need(head.get("VERSION") in ([".7"], ["0.7"]), "Expected PCD 0.7")
        need(
            all(
                key in head
                for key in ("FIELDS", "SIZE", "TYPE", "WIDTH", "HEIGHT", "POINTS")
            ),
            "Missing PCD header",
        )
        n = len(head["FIELDS"])
        need(
            len(head["SIZE"]) == len(head["TYPE"]) == n,
            "Inconsistent PCD field lengths",
        )
        need(
            head.get("COUNT", ["1"] * n) == ["1"] * n,
            "Only scalar PCD fields are supported",
        )
        dt = dtype(
            [
                (name, kind.lower() + sz)
                for name, kind, sz in zip(head["FIELDS"], head["TYPE"], head["SIZE"])
            ]
        )
        need(
            all(len(head[k]) == 1 for k in ("WIDTH", "HEIGHT", "POINTS")),
            "Invalid PCD dimensions",
        )
        w, h, count = [int(head[key][0]) for key in ("WIDTH", "HEIGHT", "POINTS")]
        dimensions(w, h, dt.itemsize)
        need(
            count == w * h and size - f.tell() == count * dt.itemsize,
            "PCD payload length or POINTS mismatch",
        )
        view = " ".join(head["VIEWPOINT"]) if "VIEWPOINT" in head else IDENTITY
        return Table(np.frombuffer(f.read(), dt), w, h, view)


def write_csv(path, table):
    # Nine / seventeen significant digits cover finite binary32 / binary64.
    # Structured arrays keep integer columns out of the floating-point path.
    fmt = [{"f4": "%.9g", "f8": "%.17g"}.get(k, "%d") for _, k in table.fields]
    names = ",".join(table.data.dtype.names)
    with path.open("x", encoding="ascii", newline="") as f:
        np.savetxt(f, table.data, fmt=fmt, delimiter=",", header=names, comments="")


def nan_bits(table):
    # Only non-canonical NaN payloads need a patch for the textual CSV.
    patches = {}
    for key, kind in table.fields:
        if kind[0] != "f":
            continue
        col = table.data[key]
        bits = col.view("<u" + kind[1:])
        canonical = np.array(np.nan, dtype=col.dtype).view(bits.dtype).item()
        bad = np.flatnonzero(np.isnan(col) & (bits != canonical))
        if len(bad):
            need(len(bad) <= 65536, "Too many non-canonical NaNs for CSV. Use PCD.")
            patches[key] = [[int(i), int(bits[i])] for i in bad]
    return patches


def apply_nan_bits(table, patches):
    for key, edits in patches.items():
        col = table.data[key]
        need(col.dtype.kind == "f", "NaN patch on a non-float column")
        bits = col.view(f"<u{col.itemsize}")
        for i, raw in edits:
            need(0 <= i < len(col) and np.isnan(col[i]), "Invalid NaN patch location")
            bits[i] = raw
            need(np.isnan(col[i]), "CSV NaN patch would change a value")


def csv_meta(path):
    return path.with_name(path.name + ".sr18.json")


def read_csv(path, schema=None, patches=None):
    safe_size(path, MAX_BYTES * 6)
    if schema is None and csv_meta(path).exists():
        side = csv_meta(path)
        safe_size(side, 8 * 1024 * 1024)
        values = json.loads(side.read_text(encoding="ascii"))
        need(
            values["format"] == "sr18-table/1" and values["sha256"] == sha(path),
            "Stale CSV sidecar",
        )
        schema, patches = values["table"], values["nan_bits"]
    with path.open("rb") as f:
        raw = f.readline(16385)
        need(raw.endswith(b"\n"), "Missing CSV header")
        keys = raw.decode("utf-8-sig").strip().split(",")
        if schema is None:
            app = [k for k, _ in STUDIO]
            mac = [k + "_m" if k in "xyz" else k for k in app]
            cli = ["azimuth" if k == "azimuth_raw" else k for k in app]
            need(
                keys in (mac, cli, app),
                "CSV needs its .csv.sr18.json sidecar or a recognized 11-column SR18 Studio header",
            )
            fields = STUDIO
        else:
            fields = schema["fields"]
            need(
                keys == [k for k, _ in fields],
                "CSV header does not match the declared fields",
            )
        dt = dtype(fields)

        # Avoid silent integer wrapping or float-to-int truncation in loadtxt.
        def integer(k):
            bounds = np.iinfo(k)

            def parse(value):
                need(
                    re.fullmatch(rb"[+-]?[0-9]{1,20}", value) is not None,
                    "Invalid integer in CSV",
                )
                n = int(value)
                need(bounds.min <= n <= bounds.max, "Integer outside CSV field range")
                return n

            return parse

        conv = {i: integer(k) for i, (_, k) in enumerate(fields) if k[0] in "ui"}
        with np.errstate(over="raise", invalid="raise"):
            data = np.loadtxt(
                f,
                delimiter=",",
                dtype=dt,
                ndmin=1,
                converters=conv,
                comments=None,
                encoding="bytes",
                max_rows=MAX_POINTS + 1,
            )
        if schema is None:
            table = Table(data, len(data))
        else:
            table = Table(data, schema["width"], schema["height"], schema["viewpoint"])
        if patches:
            apply_nan_bits(table, patches)
        return table


def load_file(path):
    ext = path.suffix.lower()
    if ext == ".pcd":
        return read_pcd(path)
    if ext == ".csv":
        return read_csv(path)
    if ext == ".raw":
        raise ValueError(
            "RAW needs an authorized decoder. Export extended PCD or a ROS 2 bag before conversion."
        )
    raise ValueError("Expected .pcd or .csv")


def write_table_csv(path, table):
    patches = nan_bits(table)
    write_csv(path, table)
    content = jline(
        dict(
            format="sr18-table/1",
            table=table.schema(),
            sha256=sha(path),
            nan_bits=patches,
        )
    )
    with csv_meta(path).open("x", encoding="ascii") as f:
        f.write(content)
