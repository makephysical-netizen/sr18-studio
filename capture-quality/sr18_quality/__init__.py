"""SR18 Capture Quality. Python 3.9+, read-only and local by default."""

import hashlib
import json
import math
import os
from pathlib import Path
import stat
import struct

from .common import FormatError, Report
from .live import live as _analyze_live, observe, LOCAL
from .ros import mcap, DEFAULTS
from .wire import raw

__version__ = "0.1.0"


class Digest:
    def __init__(self, stream):
        self.f, self.sha, self.n = stream, hashlib.sha256(), 0

    def read(self, size):
        part = self.f.read(size)
        self.sha.update(part)
        self.n += len(part)
        return part


def _identity(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _run(kind, action):
    r = Report(kind)
    r.data["tool_version"] = __version__
    try:
        action(r)
    except (OSError, ValueError, struct.error, OverflowError, RecursionError) as e:
        r.data["complete"] = False
        code = (
            str(e)
            if isinstance(e, FormatError)
            else "input.io"
            if isinstance(e, OSError)
            else "input.format"
        )
        r.flag(code, "invalid")
    return r.finish()


def check_file(path, *, topics=DEFAULTS, imu_hz=200, cloud_hz=None):
    """Inspect a single finalized .raw or .mcap. Invalid files return complete=False."""
    p = Path(path)
    kind = p.suffix.lower().lstrip(".")
    if kind not in ("mcap", "raw"):
        kind = "other"

    def read(r):
        if kind == "other":
            raise FormatError("input.extension")
        initial = p.lstat()
        if not stat.S_ISREG(initial.st_mode) or p.is_symlink():
            raise FormatError("input.regular")
        fd = os.open(
            str(p),
            os.O_RDONLY
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0),
        )
        with os.fdopen(fd, "rb") as f:
            start = _identity(os.fstat(fd))
            if start != _identity(initial):
                raise FormatError("input.changed")
            stream = Digest(f)
            if kind == "raw":
                raw(stream, r)
            else:
                if (
                    len(topics) != 3
                    or len(set(topics)) != 3
                    or any(not t or len(t) > 1024 for t in topics)
                ):
                    raise FormatError("ros.options")
                if any(
                    hz is not None and not (math.isfinite(hz) and 0.01 <= hz <= 100000)
                    for hz in (imu_hz, cloud_hz)
                ):
                    raise FormatError("ros.options")
                mcap(stream, r, topics, imu_hz, cloud_hz)
            if (
                start != _identity(os.fstat(fd))
                or start != _identity(p.lstat())
                or stream.n != initial.st_size
            ):
                raise FormatError("input.changed")
            r.data.update(sha256=stream.sha.hexdigest(), bytes=stream.n)

    return _run(kind, read)


def check_live(seconds=10, url=LOCAL):
    """Sample the loopback service. Never open a serial port or change device state."""
    return check_snapshots(observe(url, seconds))


def check_snapshots(items):
    """Inspect a sequence of snapshots produced by sr18_quality.live.snapshot."""
    return _run("live", lambda r: _analyze_live(items, r))


def as_json(report):
    return json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
