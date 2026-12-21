"""Create a small artificial sequence with a timing gap and a moving panel."""
from pathlib import Path
import csv


def write(folder):
    folder.mkdir()
    with (folder/'frames.csv').open('w', newline='') as f:
        table = csv.writer(f)
        table.writerow(['file', 'time_s'])
        for i in range(50):
            t = i*.2 + (.4 if i >= 35 else 0)
            name = f'{i:03}.pcd'
            table.writerow([name, round(t, 2)])
            pts = [(2.5, j/20, k/10) for j in range(-7,8) for k in range(1,9)]
            pts += [(j/5, sign*1.25, .4) for sign in (1,-1) for j in range(-9,13)]
            if 10 <= i < 20:
                pts += [(1.5, j/20, k/10) for j in range(-5,6) for k in range(1,8)]
            if i >= 25:
                pts += [(.35, j/50, .2) for j in range(-7,8)]
            with (folder/name).open('w', encoding='ascii') as pc:
                pc.write(f'VERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nWIDTH {len(pts)}\nHEIGHT 1\nPOINTS {len(pts)}\nDATA ascii\n')
                for point in pts:
                    print(*point,file=pc)


if __name__ == '__main__':
    write(Path('example'))
