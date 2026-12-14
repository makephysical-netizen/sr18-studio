#!/usr/bin/env python3
"""Check file identity and missing context in one local study. No uploads or device access."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import stat
import sys

HEADER = "run,case,trial,role,file,sha256,device,mount,axes,clock,start_ns,end_ns,reference,rights".split(
    ","
)
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}")
BASENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,126}")
CASES = {
    "target",
    "loop",
    "low_box",
    "terrain",
    "mount",
    "camera",
    "imu",
    "receiver",
    "volume",
    "repeat",
    "warehouse",
    "orchard",
    "stem",
    "industry",
    "offline",
}
ROLES = {"capture", "reference", "events", "pose", "timing", "quality", "mount", "calibration"}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def regular(p):
    a = p.lstat()
    require(stat.S_ISREG(a.st_mode) and a.st_size > 0, "expected a nonempty regular file")
    return a


def fingerprint(p):
    old = regular(p)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    current = regular(p)
    require(
        (old.st_ino, old.st_size, old.st_mtime_ns)
        == (current.st_ino, current.st_size, current.st_mtime_ns),
        "file changed while reading",
    )
    return h.hexdigest()


def verify(card):
    require(regular(card).st_size < 2_000_000, "card too large")
    with card.open(encoding="utf-8-sig", newline="") as f:
        it = csv.reader(f, strict=True)
        require(next(it, []) == HEADER, "use the original record header")
        rows = []
        for line in it:
            require(len(line) == len(HEADER) and len(rows) < 512, "row width or file limit")
            rows.append(dict(zip(HEADER, line)))
    require(rows, "blank card")
    ids = set()
    fingerprints = set()
    context = {}
    roles = {}
    issues = []
    verified = 0
    for k, row in enumerate(rows, 2):
        run, case, trial, role = (row[x] for x in HEADER[:4])
        for name in ("run", "trial", "device", "mount", "axes", "clock", "reference"):
            require(TOKEN.fullmatch(row[name]), f"use anonymous IDs at row {k}")
        require(case in CASES and role in ROLES, f"unknown case or role at row {k}")
        require(
            row["rights"] in ("local_only", "unknown", "review_requested"),
            f"unknown review status at row {k}",
        )
        require(
            BASENAME.fullmatch(row["file"]) and ".." not in row["file"],
            f"use one local basename at row {k}",
        )
        require(re.fullmatch("[0-9a-f]{64}", row["sha256"]), f"invalid SHA-256 at row {k}")
        key = (run, case, trial)
        identity = (key, role)
        require(identity not in ids, "one file per role per trial")
        ids.add(identity)
        roles.setdefault(key, set()).add(role)
        values = [row[n] for n in ("device", "mount", "axes", "clock", "reference")]
        require(values == context.setdefault(key, values), "inconsistent trial context")
        require(
            all(re.fullmatch(r"0|[1-9][0-9]{0,18}", row[m]) for m in ("start_ns", "end_ns")),
            "integer nanoseconds required",
        )
        require(0 <= int(row["start_ns"]) < int(row["end_ns"]) < 2**63, "invalid time interval")
        if "unknown" in values:
            issues.append([k, "missing_context"])
        if row["rights"] == "unknown":
            issues.append([k, "check_local_permission"])
        path = card.parent / row["file"]
        got = fingerprint(path)
        if got != row["sha256"]:
            issues.append([k, "digest_mismatch"])
        else:
            verified += 1
        if role == "capture":
            if got in fingerprints:
                issues.append([k, "reused_capture"])
            fingerprints.add(got)
    for key, observed in roles.items():
        expected = {"capture", "reference"}
        if key[1] in ("loop", "low_box", "terrain", "imu", "camera", "receiver", "offline"):
            expected.add("timing")
        if key[1] in ("low_box", "imu"):
            expected.add("events")
        if key[1] in ("imu", "mount", "camera", "warehouse"):
            expected.add("mount")
        if key[1] in ("camera", "imu"):
            expected.add("calibration")
        if key[1] in ("loop", "orchard", "offline"):
            expected.add("pose")
        if key[1] in ("receiver", "offline", "industry"):
            expected.add("quality")
        for missing in sorted(expected - observed):
            issues.append([list(key), "missing_" + missing])
    return dict(
        schema="sr18.offline-record/1",
        files=len(rows),
        verified=verified,
        trials=len(roles),
        issues=issues,
        complete_metadata=not issues,
        physical_evidence_checked=False,
        publication_authorized=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.card)
    except (csv.Error, OSError, ValueError) as err:
        print("record: " + str(err), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["complete_metadata"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
