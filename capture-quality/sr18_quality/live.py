"""Read only the local Studio state. No discovery, credentials, redirects or writes."""

import http.client
import ipaddress
import json
import time
from urllib.parse import urlsplit

from .common import COUNTERS, Diagnostics, FormatError, number, window

LOCAL = "http://127.0.0.1:17618"


def endpoint(url):
    try:
        a = urlsplit(url)
        if (
            a.scheme == "http"
            and not (
                a.username
                or a.password
                or "@" in a.netloc
                or a.query
                or a.fragment
                or "%" in a.netloc
            )
            and a.path in ("", "/")
        ):
            addr = ipaddress.ip_address("127.0.0.1" if a.hostname == "localhost" else a.hostname)
            if addr.is_loopback and a.port != 0:
                return str(addr), a.port or 80
    except (ValueError, TypeError):
        pass
    raise FormatError("live.url")


def sample(url):
    conn = http.client.HTTPConnection(*endpoint(url), timeout=4)
    try:
        conn.request("GET", "/api/state", headers={"Accept": "application/json"})
        reply = conn.getresponse()
        if reply.status != 200:
            raise FormatError("live.http")
        buf = reply.read(1048577)
        if len(buf) > 1048576:
            raise FormatError("live.size")
        return snapshot(json.loads(buf), time.time_ns())
    except (OSError, http.client.HTTPException):
        raise FormatError("live.http") from None
    finally:
        conn.close()


def snapshot(payload, stamp):
    if not isinstance(payload, dict) or not isinstance(payload.get("live"), dict):
        raise FormatError("live.format")
    live = payload["live"]
    diag = live.get("diagnostic") or {}
    if not isinstance(diag, dict):
        raise FormatError("live.format")
    fields = COUNTERS + (
        "time_source",
        "device_state",
        "last_device_state",
        "fault_count",
        "fault_codes_in_last_report",
        "fault_code",
        "fault_code_decimal",
    )
    d = {k: diag[k] for k in fields if k in diag and type(diag[k]) in (str, int)}
    d["usb_overruns"] = number(live.get("usb_overruns"))
    out = dict(
        observed_ns=stamp,
        frames=number(live.get("frames")),
        imu_count=number(live.get("imu_count")),
        last_points=number(live.get("points")),
        diagnostics=d,
        running=payload.get("receiver_running") is True,
    )
    samples = live.get("imu")
    tail = samples[-1] if isinstance(samples, list) and samples else None
    imu_time = tail.get("stamp") if isinstance(tail, dict) else None
    for key, value in (("cloud", live.get("stamp")), ("imu", imu_time)):
        if isinstance(value, str) and len(value) < 25 and value.count(".") == 1:
            a, b = value.split(".")
            if len(b) == 9 and a.lstrip("-").isdigit() and b.isdigit():
                out[key + "_stamp"] = int(a) * 1000000000 + int(b)
    return out


def observe(url, seconds):
    if not 1 <= seconds <= 3600:
        raise FormatError("live.seconds")
    first = sample(url)
    start = time.monotonic()
    yield first
    # Measure the actual observation window, even if a remote tunnel is slow.
    end = start + seconds
    target = start
    while True:
        target = min(end, target + 1)
        time.sleep(max(0, target - time.monotonic()))
        item = sample(url)
        now = time.monotonic()
        yield item
        if now >= end:
            break
        if now - target > 1:
            target = now - 1


def live(items, r):
    diag = Diagnostics(r, "studio.live.diagnostic", "observer_ns")
    first = last = None
    resets = set()
    anomalies = {"imu": 0, "cloud": 0}
    for s in items:
        if (
            not isinstance(s, dict)
            or type(s.get("observed_ns")) is not int
            or not isinstance(s.get("diagnostics"), dict)
        ):
            raise FormatError("live.format")
        if not s.get("running"):
            r.flag("live.off")
        diag.add(s["observed_ns"], s["diagnostics"])
        if first is None:
            first = s
        for key, field in (("cloud", "frames"), ("imu", "imu_count")):
            count = number(s.get(field))
            if count is None or (last and count < (number(last.get(field)) or 0)):
                resets.add(key)
            if last:
                a, b = last.get(key + "_stamp"), s.get(key + "_stamp")
                if (
                    type(a) is int
                    and type(b) is int
                    and count is not None
                    and (count > (number(last.get(field)) or 0))
                    and b <= a
                ):
                    anomalies[key] += 1
                    r.flag(key + ".time")
                    r.event(key + ".sampled_time", key, s["observed_ns"], previous=a, current=b)
        last = s
    if not last:
        raise FormatError("live.format")
    for key, field in (("cloud", "frames"), ("imu", "imu_count")):
        start, end = number(first.get(field)), number(last.get(field))
        n = None if key in resets or diag.bad_order or diag.samples < 2 else end - start
        if n is None:
            r.flag("live.unknown", "limited")
        elif not n:
            r.flag(key + ".missing")
            if key == "cloud" and (
                diag.device.state in ("normal", "standby", "shutdown", "warning")
                or number(last.get("imu_count"))
            ):
                r.flag("cloud.telemetry")
        r.put(
            key,
            window(
                "studio.live." + field,
                "observer_ns",
                first["observed_ns"],
                last["observed_ns"],
                count=n,
                first_counter=start,
                last_counter=end,
                sequence=None,
                sampled_nonincreasing=anomalies[key],
                first_seen_header_ns=first.get(key + "_stamp"),
                last_seen_header_ns=last.get(key + "_stamp"),
                latest_points=number(last.get("last_points")) if key == "cloud" else None,
            ),
        )
    diag.save()
    ns = last["observed_ns"] - first["observed_ns"]
    r.groups["receiver"]["values"]["observed_seconds"] = (
        round(ns / 1e9, 6) if not diag.bad_order and diag.samples > 1 else None
    )
    r.flag("live.sampled", "limited")
    r.flag("angles.unknown", "limited")
