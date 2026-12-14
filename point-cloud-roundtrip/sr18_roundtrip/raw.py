"""Optional bridge to a separately installed, user-selected RAW decoder."""

from __future__ import annotations
import os
import subprocess
from . import bundle
from .points import need


def decode(args, root, dest):
    decoder = args.decoder
    need(
        args.input.suffix.lower() == ".raw" and args.input.is_file(),
        "Select a local .raw recording",
    )
    need(
        decoder.is_absolute() and decoder.is_file() and os.access(decoder, os.X_OK),
        "Supply the absolute path of a trusted raw_replay executable you are authorized to run",
    )
    folder = root / "decoded"
    # No shell, path search, downloaded decoder or embedded calibration.
    proc = subprocess.run(
        [
            str(decoder.resolve()),
            str(args.input.resolve()),
            "--pcd-dir",
            str(folder.resolve()),
        ],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    need(
        proc.returncode == 0 and folder.is_dir() and not folder.is_symlink(),
        "RAW decoding failed. Check permissions and raw_replay --pcd-dir support.",
    )
    paths = sorted(folder.glob("frame-*.pcd"))
    need(
        paths
        and all(
            f.name == f"frame-{i:06d}.pcd" and not f.is_symlink()
            for i, f in enumerate(paths)
        ),
        "Expected a contiguous frame-000000.pcd sequence",
    )
    skipped = 0
    if args.edges == "interior":
        need(
            len(paths) > 2,
            "No interior frame. Keep both edges or use a longer recording.",
        )
        paths = paths[1:-1]
        skipped = 2
    result = bundle.pack(
        paths,
        dest,
        "sr18-sdk",
        args.frame_id,
        args.topic,
        drop_origin=args.drop_origin,
        required=args.require,
        decoded=True,
        skipped=skipped,
    )
    return result
