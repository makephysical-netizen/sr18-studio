import csv
with open("traffic.csv", newline="") as f:
    rows = list(csv.DictReader(f))
for a,b in zip(rows,rows[1:]):
    for lane in ("lane_1","lane_2"):
        if int(b[lane]) > int(a[lane]):
            print(b["time_s"],lane,b["last_speed_kmh"])
