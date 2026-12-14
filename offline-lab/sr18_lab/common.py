"""Small, shared file and numeric checks for untrusted local data."""

import csv
import hashlib
import json
import math
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

MAX_TIME_NS = 2**63 - 1
CODE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}")


def need(test, msg):
    if not test:
        raise ValueError(msg)


def number(x, field="coordinate", limit=1e7):
    need(type(x) in (int, float, str) and not isinstance(x, bool), "invalid " + field)
    if isinstance(x, str):
        need(
            re.fullmatch(r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?", x),
            "non-numeric " + field,
        )
    try:
        n = float(x)
    except (ValueError, OverflowError):
        raise ValueError("out of range " + field) from None
    need(math.isfinite(n) and abs(n) <= limit, "out of range " + field)
    return n


def nanoseconds(x):
    need(
        type(x) in (int, str)
        and re.fullmatch(r"(?:0|[1-9][0-9]{0,18})", str(x))
        and int(x) <= MAX_TIME_NS,
        "expected integer time_ns",
    )
    return int(x)


def name(x):
    need(isinstance(x, str) and CODE.fullmatch(x), "use short anonymous track or point IDs")
    return x


def digest(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def local(p, limit=256 * 1024**2):
    p = Path(p)
    st = p.lstat()
    need(
        stat.S_ISREG(st.st_mode) and 0 < st.st_size <= limit,
        "expected a nonempty, unlinked regular file within the size limit",
    )
    return p


def csv_in(p, fields, maximum=1_000_000):
    with local(p).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        need(next(reader, []) == list(fields), "expected the CSV header " + ",".join(fields))
        for n, row in enumerate(reader, 1):
            need(n <= maximum and len(row) == len(fields), f"invalid CSV or row limit at row {n}")
            yield dict(zip(fields, row))


def csv_out(path, keys, rows):
    with Path(path).open("x", encoding="utf-8", newline="") as f:
        z = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        z.writeheader()
        z.writerows(rows)


def dump(p, value):
    with Path(p).open("x", encoding="utf-8") as f:
        json.dump(value, f, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")


def pairs(items):
    x = dict(items)
    need(len(items) == len(x), "duplicate JSON keys")
    return x


def json_in(path):
    z = json.loads(local(path, 2_000_000).read_text(encoding="utf-8-sig"), object_pairs_hook=pairs)
    json.dumps(z, allow_nan=False)
    return z


@contextmanager
def fresh(path):
    path = Path(path)
    if os.path.lexists(path):
        raise FileExistsError("choose a new output directory")
    with tempfile.TemporaryDirectory(prefix=".lab-", dir=path.parent) as tmp:
        work = Path(tmp) / "result"
        work.mkdir(mode=0o700)
        yield work
        if os.path.lexists(path):
            raise FileExistsError("output appeared during analysis")
        work.rename(path)
