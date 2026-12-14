"""Command-line runner. No writing to input files or network calls for file checks."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from . import __version__, as_json, check_file, check_live
from .example import synthetic
from .live import LOCAL
from .report import VERDICTS, html_report, index, metrics, text_report
from .ros import DEFAULTS


def finalized(directory):
    """Select single-file, closed Studio archives. Never touch an open RAW stream."""
    for p in sorted(directory.iterdir()):
        if p.is_symlink() or not re.fullmatch(r"sr18-[A-Za-z0-9-]+(?:\.raw)?", p.name):
            continue
        if p.suffix == ".raw":
            marker = p.with_name(p.name + ".done")
            if p.is_file() and marker.is_file() and not marker.is_symlink():
                yield p
        elif p.is_dir():
            marker = p / "metadata.yaml"
            if marker.is_file() and not marker.is_symlink():
                bags = list(p.glob("*.mcap"))
                if len(bags) == 1 and bags[0].is_file() and not bags[0].is_symlink():
                    yield bags[0]


def write(dest, name, data):
    # dest belongs to this run. Replace only the index files written by this run.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf8", newline="\n", dir=dest, delete=False
    ) as tmp:
        tmp.write(data)
    os.replace(tmp.name, dest / name)


def display(d, title, lang):
    zh = lang == "zh"
    print(title, "·", VERDICTS[d["verdict"]][zh], flush=True)
    for name, value, _group in metrics(d, zh):
        print("  " + name + "  " + value)
    if d["findings"]:
        print("  " + ", ".join(d["findings"]))


def output(dest, entries, name, d, lang, demo):
    base = "%03d-%s" % (len(entries) + 1, d["kind"])
    for loc, alt in (("zh", "en"), ("en", "zh")):
        write(
            dest,
            base + "-" + loc + ".html",
            html_report(d, loc, base + "-" + alt + ".html", "index-" + loc + ".html", demo),
        )
    write(dest, base + ".txt", text_report(d, lang))
    write(dest, base + ".json", as_json(d))
    # Keep the index small even for a long library run.
    entries.append((base, name, dict(verdict=d["verdict"], sha256=d.get("sha256"))))
    for loc in ("en", "zh"):
        write(dest, "index-" + loc + ".html", index(entries, loc))
    if len(entries) == 1:
        write(
            dest,
            "index.html",
            html_report(
                d,
                lang,
                base + ("-zh.html" if lang == "en" else "-en.html"),
                "index-" + lang + ".html",
                demo,
            ),
        )
    else:
        write(dest, "index.html", index(entries, lang))


def runner(a, dest):
    entries, seen = [], set()
    status = serial = 0

    def submit(d, name):
        nonlocal status
        if not d["complete"]:
            status = 2
        elif a.strict and d["verdict"] == "review":
            status = max(status, 1)
        if a.json:
            print(json.dumps(d, ensure_ascii=False, allow_nan=False))
        else:
            if dest is not None:
                display(d, name, a.lang)
            else:
                print(name)
                print(text_report(d, a.lang))
        if dest:
            output(dest, entries, name, d, a.lang, a.demo)
            print(str(dest / "index.html"), flush=True)

    if a.demo:
        with tempfile.TemporaryDirectory() as tmp:
            demo = Path(tmp) / "synthetic.raw"
            demo.write_bytes(b"".join(synthetic()))
            d = check_file(demo)
            submit(d, "Synthetic / 合成")
    elif a.live:
        submit(check_live(a.seconds, a.url), "Live / 在线")
    else:

        def read(path):
            nonlocal serial
            serial += 1
            d = check_file(
                path, topics=(a.points, a.imu, a.diagnostics), imu_hz=a.imu_hz, cloud_hz=a.cloud_hz
            )
            title = "#%03d  %s" % (serial, d["kind"].upper())
            if a.names:
                title += "  " + "".join(c for c in path.name if c.isprintable())[:180]
            submit(d, title)
            return d

        if a.library:
            if a.watch and hasattr(os, "nice"):
                with contextlib.suppress(OSError):
                    os.nice(10)
            while True:
                for p in finalized(a.library):
                    st = p.lstat()
                    identity = p, st.st_ino, st.st_size, st.st_mtime_ns
                    if identity in seen:
                        continue
                    d = read(p)
                    if "input.changed" not in d["findings"]:
                        seen.add(identity)
                if not a.watch:
                    break
                time.sleep(3)
            if not seen:
                print(
                    "No finalized Studio recordings / 未发现已结束的 Studio 录制", file=sys.stderr
                )
                return 2
        else:
            for path in a.files:
                read(path)
    return status


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Inspect SR18 RAW, ROS 2 MCAP or live Studio snapshots locally."
    )
    options(p)
    return execute(p, p.parse_args(argv))


def options(p, *, default_url=LOCAL):
    """Register these options on a standalone parser or a Studio subcommand."""
    p.add_argument(
        "files", nargs="*", type=Path, help="finalized .raw or .mcap files in report order"
    )
    p.add_argument("--version", action="version", version=__version__)
    m = p.add_mutually_exclusive_group()
    m.add_argument(
        "--demo", action="store_true", help="artificial scan with 17 missing steps and one IMU gap"
    )
    m.add_argument(
        "--live", action="store_true", help="sample local Studio without changing the receiver"
    )
    m.add_argument(
        "--library",
        type=Path,
        help="scan finalized Studio .raw.done pairs and single-bag directories",
    )
    p.add_argument(
        "--watch", action="store_true", help="keep checking the library for new finalized files"
    )
    p.add_argument("--seconds", type=int, default=10, help="live interval (1–3600 s)")
    p.add_argument("--url", default=default_url, help="local Studio loopback URL")
    p.add_argument("--lang", choices=("en", "zh"), default="en")
    p.add_argument("--points", default=DEFAULTS[0], help="PointCloud2 topic")
    p.add_argument("--imu", default=DEFAULTS[1], help="Imu topic")
    p.add_argument("--diagnostics", default=DEFAULTS[2], help="DiagnosticArray topic")
    p.add_argument("--imu-hz", type=float, default=200, help="expected MCAP IMU rate (default 200)")
    p.add_argument(
        "--cloud-hz", type=float, help="expected MCAP frame rate (auto 5 or 10 by default)"
    )
    p.add_argument(
        "--strict", action="store_true", help="exit 1 on review findings, 2 on invalid input"
    )
    p.add_argument(
        "--names", action="store_true", help="include source basenames in the local index"
    )
    o = p.add_mutually_exclusive_group()
    o.add_argument("--out", type=Path, help="new directory for HTML, TXT and JSON")
    o.add_argument("--json", action="store_true", help="one JSON object per line on stdout")


def execute(p, a):
    if bool(a.files) == bool(a.live or a.library or a.demo):
        p.error("choose files OR --live OR --demo OR --library")
    if a.watch and not (a.library and a.out):
        p.error("--watch requires --library and --out")
    if a.library and (not a.library.is_dir() or a.library.is_symlink()):
        p.error("select a Studio recordings directory")
    if a.library and a.out and a.library.resolve() in (a.out.resolve(), *a.out.resolve().parents):
        p.error("keep report output outside the recordings library")
    if not 1 <= a.seconds <= 3600:
        p.error("choose 1 to 3600 seconds")
    try:
        if a.out:
            if any(
                a.out.resolve() == x.resolve() or x.resolve() in a.out.resolve().parents
                for x in a.files
            ):
                p.error("choose an output path separate from the source")
            a.out.mkdir(mode=0o700, parents=True, exist_ok=False)
        return runner(a, a.out)
    except FileExistsError:
        p.error("choose a new output directory / 请选择新目录")
    except (OSError, RuntimeError):
        p.error("cannot access the source or write the selected directory / 请检查读写权限")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
