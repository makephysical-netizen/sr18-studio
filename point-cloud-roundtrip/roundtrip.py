#!/usr/bin/env python3
"""Run from the extracted folder, without installing this project."""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from sr18_roundtrip.cli import main
    except ModuleNotFoundError as error:
        raise SystemExit(
            f"Missing {error.name}. Run python -m pip install -r requirements.txt in a virtual environment."
        )
    sys.exit(main())
