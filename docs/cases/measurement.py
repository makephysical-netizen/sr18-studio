import csv
with open("measurement.csv", newline="") as f:
    rows = list(csv.DictReader(f))
from math import pi
def volume(r):
    radius = float(r["radius_m"])
    return pi * radius**2 * float(r["height_m"]) / 3
print(round(volume(rows[-1])-volume(rows[0]),2))
