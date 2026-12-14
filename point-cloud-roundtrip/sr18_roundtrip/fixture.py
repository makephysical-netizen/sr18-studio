"""Small deterministic scan sequence. No recorded points, calibration or SDK."""

from __future__ import annotations
import numpy as np
from .bundle import writer, export, restore, compare, cdr
from .points import Table, dtype, jline


def scans():
    # Deliberately simple geometry with a moving panel.
    ring = np.tile(np.arange(18), 96)
    column = np.repeat(np.arange(96), 18)
    theta = 2 * np.pi * column / 96
    up = np.linspace(-0.16, 0.27, 18)[ring]
    dt = dtype(
        [
            ("x", "f4"),
            ("y", "f4"),
            ("z", "f4"),
            ("intensity", "f4"),
            ("ring", "u2"),
            ("t", "u4"),
            ("channel", "u1"),
        ]
    )
    for i in range(7):
        frame = np.empty(len(ring), dt)
        distance = 3.2 + 0.3 * np.cos(6 * theta)
        panel = (column >= 5 + i) & (column < 15 + i)
        distance[panel] = 1.7 + i * 0.08
        frame["x"] = distance * np.cos(theta)
        frame["y"] = distance * np.sin(theta)
        frame["z"] = distance * np.tan(up)
        frame["ring"] = ring
        frame["channel"] = 17 - ring
        frame["intensity"] = np.where(panel, 230, 40 + ring * 5)
        frame["t"] = column * 2_000_000
        yield 1_735_689_600_123_456_789 + i * 200_000_000, Table(frame, len(frame))


def generate(path):
    with path.open("xb") as stream:
        w = writer(stream)
        schema = w.register_schema(cdr.MSG, "ros2msg", cdr.SCHEMA)
        cid = w.register_channel("/sr18/points", "cdr", schema)
        w.add_metadata(
            "synthetic",
            {"source": "sr18-roundtrip", "units": "metres", "clock": "artificial"},
        )
        for seq, (stamp, frame) in enumerate(scans()):
            w.add_message(
                channel_id=cid,
                sequence=seq,
                log_time=stamp + 205_000_000,
                publish_time=stamp + 201_000_000,
                data=cdr.encode(frame, stamp, "sr18"),
            )
        w.finish()


def demo(folder):
    source = folder / "example.mcap"
    generate(source)
    root = folder / "frames"
    root.mkdir()
    result = export(
        source, root, profile="sr18-ros", required="deskew-inputs,integer-time,channel"
    )
    proof = {"frames": result["frames"], "points": result["points"], "matches": []}
    for fmt in ("pcd", "csv"):
        output = folder / (fmt + ".mcap")
        restore(root, fmt, output)
        proof[fmt] = compare(source, output)
        proof["matches"].append(fmt)
    (folder / "proof.json").write_text(jline(proof), encoding="ascii")
    return proof
