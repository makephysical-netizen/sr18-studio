import csv
with open("robotics.csv", newline="") as f:
    rows = list(csv.DictReader(f))
from math import hypot
def error(r):
    return hypot(float(r["x_m"])-float(r["estimated_x_m"]),
                 float(r["y_m"])-float(r["estimated_y_m"]))
print(round(error(rows[-1]),2), round(max(map(error,rows)),2))
