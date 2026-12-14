"""Metric, local-only survey exchange. An explicit pose maps sensor points into the local frame."""

from dataclasses import dataclass
import math
from pathlib import Path
import sqlite3
import struct
from .common import csv_in, csv_out, digest, dump, fresh, local, name, need, number
from .pcd import read_pcd, LIMIT

XYZ = ("x", "y", "z")
CONTROL = ("id", "x", "y", "z", "local_x_m", "local_y_m", "local_z_m")
SCALES = {"m": 1.0, "cm": 0.01, "mm": 0.001}


@dataclass(frozen=True)
class Pose:
    axes: str = "local"
    unit: str = "m"
    translation: tuple = (0.0, 0.0, 0.0)
    rpy: tuple = (0.0, 0.0, 0.0)

    def __post_init__(self):
        need(
            self.axes in ("sdk", "ros", "local") and self.unit in SCALES,
            "supply known axes and units",
        )
        need(
            len(self.translation) == len(self.rpy) == 3, "expected translation and roll, pitch, yaw"
        )
        object.__setattr__(self, "translation", tuple(number(a) for a in self.translation))
        object.__setattr__(self, "rpy", tuple(number(a, limit=360) for a in self.rpy))

    @property
    def matrix(self):
        r, p, y = map(math.radians, self.rpy)
        a, b, c, d, e, f = (
            math.cos(r),
            math.sin(r),
            math.cos(p),
            math.sin(p),
            math.cos(y),
            math.sin(y),
        )
        # Rz(yaw) Ry(pitch) Rx(roll), column vectors.
        rotation = (
            (e * c, e * d * b - f * a, e * d * a + f * b),
            (f * c, f * d * b + e * a, f * d * a - e * b),
            (-d, c * b, c * a),
        )
        mat = []
        for i, (x, y, z) in enumerate(rotation):
            if self.axes == "sdk":
                x, y = -y, x
            mat.append(tuple(n * SCALES[self.unit] for n in (x, y, z)) + (self.translation[i],))
        return tuple(mat) + ((0.0, 0.0, 0.0, 1.0),)


def apply(mat, p):
    x, y, z = p
    return tuple(math.fsum((a * x, b * y, c * z, t)) for a, b, c, t in mat[:3])


def source(path, pose):
    p = local(path)
    before = digest(p)
    suffix = p.suffix.lower()
    if suffix == ".csv":
        values = csv_in(p, XYZ, 500000)
    elif suffix == ".pcd":
        values = read_pcd(local(p, LIMIT).read_bytes())
    else:
        raise ValueError("provide x,y,z CSV or scalar PCD")
    m = pose.matrix
    skipped = 0
    points = []
    for row in values:
        xyz = tuple(number(row[k]) for k in XYZ)
        if "distance_cm" in row:
            cm = number(row["distance_cm"], limit=65535)
            need(cm >= 0 and cm.is_integer(), "invalid distance_cm")
            if not cm:
                skipped += 1
                continue
        if xyz == (0, 0, 0) and pose.axes != "local":
            skipped += 1
            continue
        points.append(apply(m, xyz))
    need(points and digest(p) == before, "no usable points or input changed")
    return points, dict(
        source_sha256=before,
        frame=pose.axes,
        unit=pose.unit,
        skipped=skipped,
        local_from_input=m,
        points=len(points),
        retained="XYZ geometry in metres",
    )


def control_check(path, pose):
    result = []
    m = pose.matrix
    seen = set()
    for r in csv_in(path, CONTROL, 10000):
        code = name(r["id"])
        need(code not in seen, "repeated control identifier")
        seen.add(code)
        obs = apply(m, tuple(number(r[k]) for k in XYZ))
        ref = tuple(number(r["local_" + k + "_m"]) for k in XYZ)
        result.append(dict(id=code, x=obs[0], y=obs[1], z=obs[2], error_m=math.dist(obs, ref)))
    need(result, "empty control table")
    return dict(
        count=len(result),
        rms_m=math.sqrt(math.fsum(r["error_m"] ** 2 for r in result) / len(result)),
        maximum_m=max(r["error_m"] for r in result),
        points=result,
    )


def extent(points):
    return [(min(v), max(v)) for v in zip(*points)]


def write_las(path, pts, scale=0.0001):
    """Uncompressed LAS 1.2 format 0. No EPSG, intensity, dates or return order inferred."""
    need(1e-9 <= scale <= 1 and 0 < len(pts) < 2**32, "LAS precision or point count")
    offsets = [(lo + hi) / 2 for lo, hi in extent(pts)]
    head = bytearray(227)
    struct.pack_into("<4s", head, 0, b"LASF")
    struct.pack_into("<2B32s32s", head, 24, 1, 2, b"LOCAL XYZ", b"SR18 Offline Lab")
    struct.pack_into("<HIIBHI5I", head, 94, 227, 227, 0, 0, 20, len(pts), 0, 0, 0, 0, 0)
    struct.pack_into("<6d", head, 131, scale, scale, scale, *offsets)
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    maximum = 0.0
    with Path(path).open("xb") as f:
        f.write(head)
        for p in pts:
            q = [round((x - t) / scale) for x, t in zip(p, offsets)]
            need(
                all(-2147483648 <= n < 2147483648 for n in q),
                "LAS integer overflow, reduce extent or precision",
            )
            f.write(struct.pack("<iiiHBBbBH", *q, 0, 0, 0, 0, 0, 0))
            out = [n * scale + a for n, a in zip(q, offsets)]
            for i, x in enumerate(out):
                lo[i] = min(lo[i], x)
                hi[i] = max(hi[i], x)
            maximum = max(maximum, math.dist(p, out))
        f.seek(179)
        f.write(struct.pack("<6d", hi[0], lo[0], hi[1], lo[1], hi[2], lo[2]))
    return dict(
        version="1.2",
        format=0,
        step_m=scale,
        max_roundtrip_m=maximum,
        coordinate_reference_system=None,
        attributes="unavailable fields set to zero",
    )


def write_ply(path, points):
    """PLY is a portable option for builds of CloudCompare without a LAS plugin."""
    head = (
        "ply\nformat binary_little_endian 1.0\ncomment Local metres\n"
        "element vertex "
        + str(len(points))
        + "\nproperty double x\nproperty double y\nproperty double z\nend_header\n"
    )
    with Path(path).open("xb") as f:
        f.write(head.encode("ascii"))
        for pt in points:
            f.write(struct.pack("<3d", *pt))


def write_pcd(path, points):
    head = (
        "# Local coordinates, metres. Geometry only.\nVERSION 0.7\nFIELDS x y z\n"
        "SIZE 8 8 8\nTYPE F F F\nCOUNT 1 1 1\nWIDTH "
        + str(len(points))
        + "\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS "
        + str(len(points))
        + "\nDATA binary\n"
    )
    with Path(path).open("xb") as f:
        f.write(head.encode("ascii"))
        for pt in points:
            f.write(struct.pack("<3d", *pt))


WGS = 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]'


def package(path, pts=None, cells=None):
    """The compulsory geographic SRS rows are never used for the measured layers."""
    need((pts is None) != (cells is None), "one layer per file")
    with Path(path).open("xb"):
        pass
    db = sqlite3.connect(str(path))
    try:
        db.executescript("""
        PRAGMA application_id=1196444487;
        PRAGMA user_version=10300;
        PRAGMA foreign_keys=ON;
        CREATE TABLE gpkg_spatial_ref_sys(srs_name TEXT NOT NULL,srs_id INTEGER NOT NULL PRIMARY KEY,
          organization TEXT NOT NULL,organization_coordsys_id INTEGER NOT NULL,definition TEXT NOT NULL,description TEXT);
        CREATE TABLE gpkg_contents(table_name TEXT NOT NULL PRIMARY KEY,data_type TEXT NOT NULL,
          identifier TEXT UNIQUE,description TEXT DEFAULT '',last_change DATETIME NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
          min_x DOUBLE,min_y DOUBLE,max_x DOUBLE,max_y DOUBLE,srs_id INTEGER REFERENCES gpkg_spatial_ref_sys(srs_id));
        CREATE TABLE gpkg_geometry_columns(table_name TEXT NOT NULL REFERENCES gpkg_contents(table_name),
          column_name TEXT NOT NULL,geometry_type_name TEXT NOT NULL,srs_id INTEGER NOT NULL REFERENCES gpkg_spatial_ref_sys(srs_id),
          z TINYINT NOT NULL,m TINYINT NOT NULL,PRIMARY KEY(table_name,column_name), UNIQUE(table_name));
        """)
        db.executemany(
            "INSERT INTO gpkg_spatial_ref_sys VALUES(?,?,?,?,?,?)",
            [
                ("Undefined Cartesian SRS", -1, "NONE", -1, "undefined", "Local axes in metres"),
                ("Undefined geographic SRS", 0, "NONE", 0, "undefined", "Unused"),
                ("WGS 84 geodetic", 4326, "EPSG", 4326, WGS, "Unused"),
            ],
        )
        layer, kind, has_z = (
            ("local_xyz", "POINT", 1) if pts is not None else ("coverage", "POLYGON", 0)
        )
        prefix = struct.pack("<2sBBiB", b"GP", 0, 1, -1, 1)
        if pts is not None:
            bounds = extent(pts)
            db.execute(
                "CREATE TABLE local_xyz(fid INTEGER PRIMARY KEY,geom POINT NOT NULL,x_m REAL,y_m REAL,z_m REAL)"
            )
            db.executemany(
                "INSERT INTO local_xyz(geom,x_m,y_m,z_m) VALUES(?,?,?,?)",
                [(prefix + struct.pack("<I3d", 1001, *p), *p) for p in pts],
            )
        else:
            db.execute(
                "CREATE TABLE coverage(fid INTEGER PRIMARY KEY,geom POLYGON NOT NULL,col_id INTEGER,row_id INTEGER,status TEXT,dz_m REAL,count_a INTEGER,count_b INTEGER)"
            )
            bounds = [
                (min(v[k] for v in cells), max(v[k] + v["step_m"] for v in cells))
                for k in ("xmin_m", "ymin_m")
            ]

            def rows():
                for v in cells:
                    x, y, d = v["xmin_m"], v["ymin_m"], v["step_m"]
                    geom = prefix + struct.pack(
                        "<3I10d", 3, 1, 5, x, y, x + d, y, x + d, y + d, x, y + d, x, y
                    )
                    yield (
                        geom,
                        v["column"],
                        v["row"],
                        v["status"],
                        v["delta_m"],
                        v["count_a"],
                        v["count_b"],
                    )

            db.executemany(
                "INSERT INTO coverage(geom,col_id,row_id,status,dz_m,count_a,count_b) VALUES(?,?,?,?,?,?,?)",
                rows(),
            )
        db.execute(
            "INSERT INTO gpkg_contents(table_name,data_type,identifier,min_x,min_y,max_x,max_y,srs_id) VALUES(?, 'features',?,?,?,?,?,-1)",
            (layer, layer, bounds[0][0], bounds[1][0], bounds[0][1], bounds[1][1]),
        )
        db.execute(
            "INSERT INTO gpkg_geometry_columns VALUES(?,'geom',?,-1,?,0)", (layer, kind, has_z)
        )
        db.commit()
        need(
            db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            and not db.execute("PRAGMA foreign_key_check").fetchone(),
            "invalid GeoPackage",
        )
    finally:
        db.close()


def exchange(file, out, pose, control=None, precision=0.0001):
    pts, meta = source(file, pose)
    need(len(pts) <= 200000, "split large exports into sets of 200000 points or fewer")
    report = dict(
        schema="sr18.exchange/1",
        **meta,
        axis_order="local x y z, metres",
        srs_id=-1,
        epsg=None,
        registration="explicit transform supplied by the caller",
        control=control_check(control, pose) if control is not None else None,
    )
    with fresh(out) as d:
        write_ply(d / "local.ply", pts)
        write_pcd(d / "local.pcd", pts)
        csv_out(d / "local.csv", XYZ, (dict(zip(XYZ, p)) for p in pts))
        report["las"] = write_las(d / "local.las", pts, precision)
        package(d / "local.gpkg", pts=pts)
        report["files"] = {q.name: digest(q) for q in sorted(d.iterdir())}
        dump(d / "report.json", report)
    return report
