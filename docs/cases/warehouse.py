import csv
with open("warehouse.csv", newline="") as f:
    rows = list(csv.DictReader(f))
for bay in "AB":
    start = None
    for r in rows[:51]:
        t = float(r["time_s"])
        if r["present_" + bay] == "0":
            start = None
        elif start is None:
            start = t
    print(bay, start is not None and t-start >= 2)
