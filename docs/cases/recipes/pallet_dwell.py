"""Two staging bays, a passing load and an observation gap. Standard Python only.

Optional argument "gap" removes five readings. The CSV goes to stdout. Diagnostics go to stderr.
All observations are synthetic. Code MIT. See NOTICE.txt for data credits.
"""
import csv
import sqlite3
import sys


def sample():
    # Milliseconds keep the exact threshold comparisons independent of rounding.
    return [(t, int(1000 <= t < 8000), int(4000 <= t < 5500))
            for t in range(0, 10001, 100)]


def occupied(rows, minimum_ms, max_gap_ms=350):
    """Count uninterrupted stays. Each row is a simultaneous reading of A and B."""
    if minimum_ms < 0 or max_gap_ms <= 0 or not rows:
        raise ValueError("Invalid timer or empty recording")
    if any(y[0] <= x[0] for x, y in zip(rows, rows[1:])):
        raise ValueError("Expected distinct, increasing timestamps")
    db = sqlite3.connect(":memory:")
    try:
        db.execute("""CREATE TABLE observations (
            ms INTEGER PRIMARY KEY, a INTEGER NOT NULL CHECK(a IN (0,1)),
            b INTEGER NOT NULL CHECK(b IN (0,1)))""")
        db.executemany("INSERT INTO observations VALUES (?,?,?)", rows)
        # Whenever a bay is empty or observation breaks, a new run starts.
        return db.execute("""
          WITH samples AS (
            SELECT ms, 'A' bay, a present FROM observations
            UNION ALL SELECT ms, 'B', b FROM observations
          ), changes AS (
            SELECT *, lag(ms) OVER by_bay previous,
                      lag(present) OVER by_bay was_present
            FROM samples WINDOW by_bay AS (PARTITION BY bay ORDER BY ms)
          ), runs AS (
            SELECT *, max(CASE WHEN previous IS NULL OR was_present = 0
                              OR ms - previous > ? THEN ms END)
                      OVER (PARTITION BY bay ORDER BY ms) since_ms
            FROM changes
          )
          SELECT ms, sum(present AND ms - since_ms >= ?)
          FROM runs GROUP BY ms ORDER BY ms
        """, (max_gap_ms, minimum_ms)).fetchall()
    finally:
        db.close()


def main():
    if sys.argv[1:] not in ([], ["gap"]):
        raise SystemExit("Optional argument: gap")
    rows = sample()
    for minimum, expected in ((2000, 1), (500, 2)):
        values = occupied(rows, minimum)
        peak = max(n for _, n in values)
        assert (peak, dict(values)[5000], values[-1][1]) == (expected, expected, 0)
        print(f"{minimum} ms | peak {peak} | at end 0", file=sys.stderr)
    # No evidence between 4.2 and 4.8 s. The visible runs must start again.
    gap = [r for r in rows if not 4200 < r[0] < 4800]
    assert dict(occupied(gap, 500))[5000] == 0
    print("600 ms gap | 0 qualified stays at 5 s | occupancy unknown", file=sys.stderr)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s", "present_A", "present_B"])
    out.writerows((t / 1000, a, b) for t, a, b in (gap if sys.argv[1:] else rows))


if __name__ == "__main__":
    main()
