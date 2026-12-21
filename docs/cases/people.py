import csv
with open("people.csv", newline="") as f:
    rows = list(csv.DictReader(f))
x = [float(r["position_m"]) for r in rows]
pairs = list(zip(x, x[1:]))
print(sum(a < 0 <= b for a,b in pairs),
      sum(a >= 0 > b for a,b in pairs))
