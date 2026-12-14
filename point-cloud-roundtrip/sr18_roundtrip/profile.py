"""Explicit SR18 interpretation. The default reports only what the bytes say."""

from __future__ import annotations
import numpy as np
from .points import Table, dtype, need, IDENTITY
from .cdr import NS

PROFILES = ("unknown", "sr18-ros", "sr18-sdk", "legacy-sample")
CAPS = {
    "xyz",
    "intensity",
    "point-time",
    "integer-time",
    "offset",
    "channel",
    "ring",
    "frame",
    "axes",
    "finite",
    "no-origin",
    "deskew-inputs",
}
SDK = "sr18-sdk"
ROS = "sr18-ros"


def time_column(table, profile, stamp=None):
    """Return column, integer representation flag, absolute flag and ns values."""
    a = table.data
    keys = set(a.dtype.names)
    if profile == "unknown":
        return None, False, False, None

    def absolute():
        x = a["timestamp"]
        need(
            x.dtype.str[1:] == "f8"
            and np.isfinite(x).all()
            and (x >= 0).all()
            and (x < 2**32).all(),
            "Invalid timestamp. Expected non-negative binary64 seconds.",
        )
        secs = np.floor(x).astype("i8")
        return secs * NS + np.rint((x - secs) * NS).astype("i8")

    def validate_t():
        need(a["t"].dtype.str[1:] == "u4", "Expected uint32 t in relative nanoseconds")
        return a["t"].astype("i8")

    split = {"timestamp_s", "timestamp_ns"}
    if profile == "legacy-sample":
        candidates = ["time_offset"] if "time_offset" in keys else []
    else:
        candidates = sorted(
            keys.intersection({"t", "timestamp", "time", "time_offset"})
        )
        need(
            "time_offset" not in candidates,
            "time_offset needs an explicit legacy-sample profile",
        )
        if split.intersection(keys):
            need(split <= keys, "Incomplete timestamp_s and timestamp_ns pair")
            sec, ns = a["timestamp_s"], a["timestamp_ns"]
            need(
                sec.dtype.kind in "iu"
                and ns.dtype.kind in "iu"
                and ((sec >= 0) & (sec < 2**32) & (ns >= 0) & (ns < NS)).all(),
                "Invalid split timestamp",
            )
            t = sec.astype("i8") * NS + ns.astype("i8")
            if "timestamp" in keys:
                delta = np.abs(absolute() - t)
                tolerance = np.ceil(np.spacing(a["timestamp"]) * NS) + 1
                need(
                    (delta <= tolerance).all(),
                    "timestamp conflicts with timestamp_s + timestamp_ns",
                )
            if "t" in keys:
                need(
                    np.array_equal(
                        validate_t(), t - (stamp if stamp is not None else t[0])
                    ),
                    "t conflicts with the split timestamp",
                )
            need("time" not in keys, "Ambiguous time and split timestamp fields")
            return "timestamp_s + timestamp_ns", True, True, t
        if set(candidates) == {"t", "timestamp"}:
            t = absolute()
            offset = validate_t()
            need(
                np.array_equal(offset, t - (stamp if stamp is not None else t[0])),
                "t conflicts with timestamp",
            )
            # A rounded binary64 source stays a floating-point source.
            return "timestamp + t", False, True, t
    if not candidates:
        return None, False, False, None
    need(
        len(candidates) == 1,
        "Ambiguous point times. Select a source layout before using these values.",
    )
    key = candidates[0]
    if key == "timestamp":
        return key, False, True, absolute()
    if key == "t":
        return key, True, False, validate_t()
    v = a[key]
    need(
        v.dtype.kind == "f"
        and np.isfinite(v).all()
        and (v >= 0).all()
        and (v <= 60).all(),
        f"Expected finite, relative seconds in {key}, within one minute",
    )
    return key, False, False, np.rint(v.astype("f8") * NS).astype("i8")


def summarize(table, profile="unknown", stamp=None, frame_id=""):
    need(profile in PROFILES, "Unknown sensor profile")
    a = table.data
    keys = set(a.dtype.names)
    caps = {"xyz"}
    why = []
    details = {}
    finite = np.logical_and.reduce([np.isfinite(a[name]) for name in "xyz"])
    origin = np.logical_and.reduce([a[name] == 0 for name in "xyz"])
    details["nonfinite_xyz"] = int((~finite).sum())
    details["origin_points"] = int(origin.sum())
    if finite.all():
        caps.add("finite")
    else:
        why.append("Non-finite XYZ present")
    if not origin.any():
        caps.add("no-origin")
    else:
        why.append("Zero XYZ retained. Confirm no-return semantics before filtering.")
    if "intensity" in keys:
        caps.add("intensity")
    if frame_id and stamp is not None:
        caps.add("frame")
    else:
        why.append("No complete ROS header (frame_id and stamp)")
    if profile in (ROS, SDK):
        caps.add("axes")
    else:
        why.append(
            "Axis convention unknown. A frame name alone does not establish the axes."
        )
    for field in ("channel", "ring"):
        if field not in keys:
            why.append(f"Missing {field}")
            continue
        vals = a[field]
        if profile == "unknown":
            why.append(f"{field} preserved with no sensor interpretation")
        elif vals.dtype.kind in "ui" and ((vals >= 0) & (vals < 18)).all():
            caps.add(field)
            details[field + "_ids"] = [int(i) for i in np.unique(vals)]
        else:
            why.append(f"Invalid {field} for the SR18 (expected integer IDs 0..17)")
    if {"channel", "ring"} <= caps and not np.array_equal(a["channel"], 17 - a["ring"]):
        why.append("channel and ring disagree (expected ring = 17 - channel)")
        caps.difference_update({"channel", "ring"})
    try:
        name, integer, absolute, t = time_column(table, profile, stamp)
    except ValueError as e:
        name, t = None, None
        why.append(str(e))
    details["time_source"] = name
    if t is None:
        why.append(
            "No verified point-time field (t, time, timestamp or split seconds/nanoseconds)"
        )
    else:
        dt = t - (stamp if stamp is not None else t[0]) if absolute else t
        details.update(
            time_kind="absolute" if absolute else "relative",
            first_time_ns=int(t[0]),
            last_time_ns=int(t[-1]),
            nonzero_offsets=int((dt != 0).sum()),
            backward_steps=int((np.diff(t) < 0).sum()),
            span_ns=int(t.max() - t.min()),
        )
        if np.any(np.diff(t) < 0) or np.any(dt < 0):
            why.append("Point time regresses or precedes the scan header")
        elif dt[0] != 0:
            why.append("First point does not coincide with the scan header")
        elif t.max() == t.min():
            why.append("Constant point time cannot describe scan motion")
        else:
            caps.update({"point-time", "offset"})
            if integer:
                caps.add("integer-time")
            else:
                why.append("Floating-point time can round sub-second offsets")
    if {
        "axes",
        "frame",
        "finite",
        "no-origin",
        "ring",
        "point-time",
        "offset",
    } <= caps and profile == ROS:
        caps.add("deskew-inputs")
    details.update(
        profile=profile,
        points=len(a),
        fields=[k for k, _ in table.fields],
        capabilities=sorted(caps),
        warnings=why,
        frame_id=frame_id or None,
        stamp_ns=stamp,
    )
    return details


def to_ros(table, profile, stamp=None, drop_origin=False):
    """Apply the declared axis convention once, retaining every source column."""
    need(profile in (ROS, SDK), "pack requires --profile sr18-sdk or sr18-ros")
    need(
        [float(x) for x in table.view.split()] == [float(x) for x in IDENTITY.split()],
        "Non-identity VIEWPOINT needs an explicit transform. Use convert to preserve it.",
    )
    changes = []
    if drop_origin:
        mask = np.logical_or.reduce([table.data[name] != 0 for name in "xyz"])
        if not mask.all():
            need(mask.any(), "No points left after dropping zero XYZ")
            need(
                not {"time", "t", "time_offset"}.intersection(table.data.dtype.names),
                "Dropping an origin may change the anchor for relative time",
            )
            changes.append(
                f"Removed {int((~mask).sum())} zero-XYZ points and flattened the table"
            )
            table = Table(table.data[mask], int(mask.sum()))
    a = table.data
    keys = set(a.dtype.names)
    summary = summarize(table, profile, stamp)
    for key in ("channel", "ring"):
        if key in keys:
            need(
                key in summary["capabilities"],
                f"Invalid {key} or inconsistent channel and ring",
            )
    name, integer, absolute, t = time_column(table, profile, stamp)
    fields = []
    for n, k in table.fields:
        if n == "timestamp_s" and k == "u8":
            need(
                (a[n] <= np.iinfo("u4").max).all(), "timestamp_s would overflow uint32"
            )
            k = "u4"
            changes.append(
                "Narrowed timestamp_s from uint64 to uint32 after checking every value"
            )
        fields.append((n, k))
    if "channel" in keys and "ring" not in keys:
        fields.append(("ring", "u2"))
        changes.append("Derived ring = 17 - channel")
    if absolute:
        need(
            stamp is None or stamp == int(t[0]),
            "Explicit stamp conflicts with the first point",
        )
        stamp = int(t[0])
        if "t" not in keys:
            fields.append(("t", "u4"))
            changes.append(
                "Derived t from the first point in integer nanoseconds"
                if integer
                else "Derived t by rounding binary64 seconds to nanoseconds. Original precision is unchanged."
            )
    else:
        need(
            stamp is not None,
            "Missing absolute time. Supply a known --stamp-ns for a single frame.",
        )
        changes.append("Used the supplied header stamp")
    if t is not None:
        rel = t - stamp if absolute else t
        need(
            rel[0] == 0 and (np.diff(rel) >= 0).all() and rel.max() < 2**32,
            "Regressing, unanchored or overflowing point offsets",
        )
    result = np.empty(len(a), dtype(fields))
    for n in a.dtype.names:
        result[n] = a[n]
    if "channel" in keys and "ring" not in keys:
        result["ring"] = 17 - a["channel"]
    if absolute and "t" not in keys:
        result["t"] = rel
    if profile == SDK:
        need(
            a["x"].dtype == a["y"].dtype, "Axis conversion needs matching x and y types"
        )
        result["x"] = a["y"]
        result["y"] = -a["x"]
        changes.append("Rotated SDK axes to ROS metres: (y, -x, z)")
    return Table(result, table.width, table.height), stamp, changes
