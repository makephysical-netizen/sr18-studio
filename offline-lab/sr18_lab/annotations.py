"""A small, original Sly Point Cloud fixture for CVAT and a strict round-trip check."""

import itertools
import json
import math
import struct
import uuid
import zipfile
from .common import csv_out, csv_in, digest, dump, fresh, local, need, number, name, pairs
from .pcd import read_pcd

CLASSES = ("box", "ignore")
N = 10
COLUMNS = ("frame", "label", "x", "y", "z", "roll", "pitch", "yaw", "length", "width", "height")
FRAME = "frame_{:03d}.pcd"


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "urn:sr18:annotation-test:1:" + key))


def items():
    for i in range(N):
        yield (
            i,
            "box",
            (1.0 + i * 0.1, 0.5 - 0.1 * i, 0.45, 0.0, 0.0, 0.12 * i - 0.5, 0.7, 0.4, 0.9),
        )
        if i in [1, 4, 7, 9]:
            yield i, "ignore", (2.5, -1.0, 0.30, 0.0, 0.0, 0.4, 0.5, 0.5, 0.60)


def transform(p, box):
    x, y, z = p
    u, v, w, a, b, c, _, _, _ = box
    y, z = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
    x, z = x * math.cos(b) + z * math.sin(b), -x * math.sin(b) + z * math.cos(b)
    x, y = x * math.cos(c) - y * math.sin(c), x * math.sin(c) + y * math.cos(c)
    return (u + x, v + y, w + z)


def corners(box):
    return [
        transform([m * a for m, a in zip(sign, box[6:])], box)
        for sign in itertools.product([-0.5, 0.5], repeat=3)
    ]


def points(i):
    # Vary coordinate order by frame. The first point encodes the time slot.
    yield (0.0, i / 32.0, 0.0)
    for a in range(16):
        for b in range(12):
            yield (a / 4.0, (b - 6) / 4.0, 0.0)
    for k, _, box in items():
        if k == i:
            for j in range(3):
                for face in [-0.5, 0.5]:
                    for a, b in itertools.product([-0.5, -0.25, 0.0, 0.25, 0.5], repeat=2):
                        p = [a, b]
                        p.insert(j, face)
                        yield transform([x * y for x, y in zip(p, box[6:])], box)


def pcd(i):
    p = list(points(i))
    head = (
        "# Synthetic XYZ in local metres\nVERSION 0.7\nFIELDS x y z\n"
        "SIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\nWIDTH "
        + str(len(p))
        + "\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS "
        + str(len(p))
        + "\nDATA binary\n"
    )
    return head.encode("ascii") + b"".join(struct.pack("<fff", *v) for v in p)


def packed(z, key, obj):
    data = (
        obj
        if isinstance(obj, bytes)
        else json.dumps(obj, allow_nan=False, sort_keys=True).encode("utf8")
    )
    entry = zipfile.ZipInfo(key, (2026, 1, 1, 0, 0, 0))
    entry.external_attr = 0o100644 << 16
    z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)


def from_table(rows, clouds, dst):
    """Convert one controlled sequence. Frames numbered 0..9, one box per class per frame."""
    slots = [{} for _ in range(N)]
    for r in rows:
        need(str(r["frame"]) in set(map(str, range(N))), "expected frame index 0..9")
        slot = slots[int(r["frame"])]
        cls = name(r["label"])
        need(cls in CLASSES and cls not in slot, "unknown or repeated class in frame")
        values = tuple(number(r[key]) for key in COLUMNS[2:])
        need(
            max(abs(v) for v in values[3:6]) <= math.tau and min(values[6:]) > 0,
            "expected radians and positive dimensions",
        )
        need(values[3] == values[4] == 0, "this fixture supports yaw only")
        slot[cls] = values
    need(all("box" in r for r in slots), "expected a box in every frame")
    keymap = {n: {} for n in ("objects", "figures", "videos", "tags")}

    def make(kind, k):
        entries = keymap[kind]
        key = uid(kind + k)
        entries[key] = len(entries)
        return key

    with zipfile.ZipFile(dst, "x") as z:
        packed(
            z,
            "meta.json",
            dict(
                projectType="point_clouds",
                tags=[],
                classes=[
                    dict(
                        title=c,
                        shape="cuboid_3d",
                        color=["#0A827A", "#9CA3AF"][i],
                        id=i,
                        geometry_config={},
                    )
                    for i, c in enumerate(CLASSES)
                ],
            ),
        )
        for i, slot in enumerate(slots):
            f = FRAME.format(i)
            raw = clouds(i)
            need(0 < len(raw) < 2_000_000, "small lab frames only")
            header = raw.split(b"\nDATA ", 1)[0].splitlines()
            need(
                any(line.split() == [b"FIELDS", b"x", b"y", b"z"] for line in header),
                "export XYZ geometry only",
            )
            need(
                all(
                    all(math.isfinite(number(p[k])) for k in "xyz") and set(p) == set("xyz")
                    for p in read_pcd(raw)
                ),
                "invalid point",
            )
            packed(z, "ds0/pointcloud/" + f, raw)
            objects = []
            figures = []
            for c, box in sorted(slot.items()):
                obj = make("objects", f + c)
                objects.append(dict(key=obj, classTitle=c, tags=[], objects=[], figures=[]))
                geo = {
                    k: dict(zip("xyz", box[a : a + 3]))
                    for a, k in zip((0, 3, 6), ("position", "rotation", "dimensions"))
                }
                figures.append(
                    dict(
                        key=make("figures", f + c),
                        objectKey=obj,
                        geometryType="cuboid_3d",
                        geometry=geo,
                    )
                )
            packed(
                z,
                "ds0/ann/" + f + ".json",
                dict(
                    key=make("videos", f), description="", tags=[], objects=objects, figures=figures
                ),
            )
        packed(z, "key_id_map.json", keymap)


def generate(out):
    with fresh(out) as d:
        csv_out(d / "boxes.csv", COLUMNS, (dict(zip(COLUMNS, (i, c, *b))) for i, c, b in items()))
        with zipfile.ZipFile(d / "frames.zip", "x") as z:
            for i in range(N):
                packed(z, FRAME.format(i), pcd(i))
        from_table(csv_in(d / "boxes.csv", COLUMNS, 2 * N), pcd, d / "sly.zip")
        r = verify(d / "sly.zip")
        dump(d / "expected.json", r)
    return r


def verify(path, *, labels_only=False):
    """Compare frame association by basename, not by ZIP member order or internal object IDs."""
    source = local(path, 25 * 1024**2)
    with zipfile.ZipFile(source) as z:
        names = z.namelist()
        need(
            len(names) == len(set(names)) <= 80
            and sum(q.file_size for q in z.infolist()) <= 22_000_000,
            "oversize or duplicate members",
        )

        def read(k):
            need(k in names and z.getinfo(k).file_size <= 2_000_000, "missing or oversized " + k)
            return z.read(k)

        def js(k):
            data = json.loads(read(k), object_pairs_hook=pairs)
            json.dumps(data, allow_nan=False)
            return data

        meta = js("meta.json")
        need(
            meta["projectType"] == "point_clouds"
            and len(meta["classes"]) == len(CLASSES)
            and {a["title"]: a["shape"] for a in meta["classes"]}
            == dict.fromkeys(CLASSES, "cuboid_3d"),
            "class map changed",
        )
        anns = {f"ds0/ann/{FRAME.format(i)}.json" for i in range(N)}
        media = {f"ds0/pointcloud/{FRAME.format(i)}" for i in range(N)}
        need(
            {k for k in names if "/ann/" in k and not k.endswith("/")} == anns,
            "unexpected annotation sequence",
        )
        matches = {k for k in names if k.lower().endswith(".pcd")}
        need(
            matches == media or not matches and labels_only,
            "expected ten PCD frames, export with media",
        )
        truth = {(i, c): box for i, c, box in items()}
        point_error = corner_error = 0.0
        count = 0
        observed = set()
        for i in range(N):
            f = FRAME.format(i)
            if matches:
                actual = list(read_pcd(read("ds0/pointcloud/" + f)))
                ideal = list(read_pcd(pcd(i)))
                need(len(ideal) == len(actual), "point count changed")
                for a, b in zip(actual, ideal):
                    residual = math.dist([number(a[k]) for k in "xyz"], [b[k] for k in "xyz"])
                    need(residual <= 1e-6, "point order or XYZ changed in " + f)
                    point_error = max(point_error, residual)
                count += len(ideal)
            data = js("ds0/ann/" + f + ".json")
            labels = {r["key"]: r["classTitle"] for r in data["objects"]}
            need(
                len(labels) == len(data["objects"]) == len(data["figures"]),
                "check object identities",
            )
            for row in data["figures"]:
                cls = labels.pop(row["objectKey"])
                need(
                    row["geometryType"] == "cuboid_3d"
                    and (i, cls) in truth
                    and (i, cls) not in observed,
                    "unexpected box or class",
                )
                observed.add((i, cls))
                box = tuple(
                    number(row["geometry"][key][a])
                    for key in ("position", "rotation", "dimensions")
                    for a in "xyz"
                )
                need(min(box[6:]) > 0, "invalid dimensions")
                error = max(map(math.dist, corners(box), corners(truth[(i, cls)])))
                need(error <= 1e-5, "corners moved in " + f)
                corner_error = max(corner_error, error)
        need(observed == set(truth), "missing labels")
    return dict(
        schema="sr18.cuboids/1",
        synthetic=True,
        labels_version=1,
        frames=N,
        reference_frame="local metres, yaw in radians, right-handed Z up",
        labels={c: sum(label == c for i, label in observed) for c in CLASSES},
        corners=8 * len(truth),
        points=count if matches else None,
        point_order_checked=bool(matches),
        max_point_error_m=point_error if matches else None,
        max_corner_error_m=corner_error,
        sha256=digest(source),
    )
