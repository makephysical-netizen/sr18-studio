"""Scalar PCD input adapted from SR18 Mount Planner 0.1.0 under MIT."""

import struct, re, io

LIMIT = 32 * 1024 * 1024
FORMATS = {
    "F4": "f",
    "F8": "d",
    "U1": "B",
    "U2": "H",
    "U4": "I",
    "U8": "Q",
    "I1": "b",
    "I2": "h",
    "I4": "i",
    "I8": "q",
}
COLUMNS = {"intensity", "x", "y", "z", "ring", "channel", "distance_cm", "azimuth_raw"}


def read_pcd(data):
    """Read one bounded, scalar PCD frame. No coordinate system is inferred."""
    if len(data) > LIMIT:
        raise ValueError("Choose a PCD under 32 MiB")
    f = io.BytesIO(data)
    hdr = {}
    while True:
        line = f.readline(8193)
        if not line or len(line) > 8192 or f.tell() > 65536 or not line.endswith(b"\n"):
            raise ValueError("Incomplete or oversized PCD header")
        line = line.decode("ascii").strip()
        if not line or line.startswith("#"):
            continue
        key, *args = line.split()
        if key in hdr or not args:
            raise ValueError("Ambiguous PCD header")
        hdr[key] = args
        if key == "DATA":
            break

    def natural(s):
        if not re.fullmatch(r"[0-9]{1,8}", s):
            raise ValueError("Invalid PCD header number")
        return int(s)

    def scalar(key):
        if len(hdr.get(key, [])) != 1:
            raise ValueError("Missing or invalid " + key)
        return natural(hdr[key][0])

    names = hdr.get("FIELDS", [])
    n = scalar("POINTS")
    if (
        not 1 <= n <= 200000
        or n != scalar("WIDTH") * scalar("HEIGHT")
        or len(set(names)) != len(names)
        or len(names) > 48
        or not {"x", "y", "z"} <= set(names)
        or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in names)
    ):
        raise ValueError("Check PCD dimensions and unique x, y, z fields")
    if ("COUNT" in hdr and hdr["COUNT"] != ["1"] * len(names)) or any(
        len(hdr.get(k, [])) != len(names) for k in ("SIZE", "TYPE")
    ):
        raise ValueError("Only scalar fields with matching SIZE and TYPE are supported")
    fmt = [FORMATS.get(a + b) for a, b in zip(hdr["TYPE"], hdr["SIZE"])]
    if None in fmt:
        raise ValueError("Unknown PCD type")
    for name, ty in zip(names, hdr["TYPE"]):
        if name in ("x", "y", "z") and ty != "F":
            raise ValueError("XYZ fields must use floating point")
    layout = struct.Struct("<" + "".join(fmt))
    if layout.size * n > LIMIT:
        raise ValueError("Decoded frame exceeds 32 MiB")
    keep = [(i, k) for i, k in enumerate(names) if k in COLUMNS]
    if hdr["DATA"] == ["binary"]:
        body = f.read()
        if len(body) != n * layout.size:
            raise ValueError("PCD binary length mismatch")
        for row in layout.iter_unpack(body):
            yield {k: row[i] for i, k in keep}
    elif hdr["DATA"] == ["ascii"]:
        count = 0
        for line in f:
            parts = line.decode("ascii").split()
            if not parts:
                continue
            count += 1
            if count > n or len(parts) != len(names) or len(line) > 8192:
                raise ValueError("Check PCD ASCII row length")
            values = []
            for v, ty in zip(parts, fmt):
                if "_" in v or len(v) > 64:
                    raise ValueError("Malformed ASCII value")
                values.append(float(v) if ty in "fd" else int(v))
            try:
                row = layout.unpack(layout.pack(*values))
            except (OverflowError, struct.error) as ex:
                raise ValueError("Value outside PCD scalar range") from ex
            yield {k: row[i] for i, k in keep}
        if count != n:
            raise ValueError("PCD ASCII length mismatch")
    else:
        raise ValueError("Use binary or ASCII PCD without compression")
