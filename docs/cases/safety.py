import csv
with open("safety.csv", newline="") as f:
    rows = list(csv.DictReader(f))
start = None
for r in rows:
    t = float(r["time_s"])
    if r["inside"] == "0":
        start = None
    elif start is None:
        start, fired = t, False
    elif not fired and t-start >= 3:
        print(t)
        fired = True
