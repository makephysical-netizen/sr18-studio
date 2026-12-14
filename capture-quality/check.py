"""Run from the extracted ZIP with python3 -ISB check.py --demo --out try-me."""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sr18_quality.cli import main

    sys.exit(main())
