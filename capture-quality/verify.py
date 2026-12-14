"""Check internal hashes, the deterministic example and the offline regression suite."""

from pathlib import Path
import argparse
import hashlib
import json
import sys
import tempfile
import unittest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lang", choices=("en", "zh"), default="en")
    zh = p.parse_args().lang == "zh"
    base = Path(__file__).resolve().parent
    sys.dont_write_bytecode = True
    manifest = (base / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
    covered = set()
    for line in manifest:
        expected, name = line.split("  ", 1)
        path = base / name
        if (
            not path.is_file()
            or path.is_symlink()
            or base not in path.resolve().parents
            or name in covered
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise SystemExit("Checksum mismatch / 校验不符")
        covered.add(name)
    required = {
        p.relative_to(base).as_posix()
        for sub in ("sr18_quality", "tests")
        for p in (base / sub).rglob("*.py")
    }
    required.update(("verify.py", "check.py", "example/expected.json", "LICENSE", "NOTICE.txt"))
    if not manifest or not required.issubset(covered):
        raise SystemExit("Unexpected package contents / 包内容异常")
    sys.path.insert(0, str(base))
    from sr18_quality import check_file
    from sr18_quality.example import synthetic

    with tempfile.TemporaryDirectory() as temp:
        f = Path(temp) / "demo.raw"
        f.write_bytes(b"".join(synthetic()))
        report = check_file(f)
        expected = json.loads((base / "example/expected.json").read_text(encoding="utf8"))
        if json.loads(json.dumps(report)) != expected:
            raise SystemExit("Synthetic result changed / 合成结果不符")
    suite = unittest.defaultTestLoader.discover(str(base / "tests"), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if result.testsRun < 50 or not result.wasSuccessful():
        return 1
    print(
        (
            "通过。包内摘要一致，合成例子有 17 步缺失、1 次 IMU 跳号、0 次边界 CRC 拒收。"
            if zh
            else "PASS. Matching hashes and example with 17 missing steps, 1 IMU gap and 0 boundary CRC rejects."
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
