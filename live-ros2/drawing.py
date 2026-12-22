"""Planar editing rules in metres. Templates only change geometry for one task."""

import math
import numpy as np

OUTER = [[-3, -2], [3, -2], [3, 2.9], [-3, 2.9]]
SHAPES = dict(countLine=None, roadGate=0, perimeter=OUTER, danger=None)


def templates():
    return [
        [
            "people",
            "Office doorway",
            "Centre the line across the door. Walk in and back once. Expect one entry and one exit.",
            dict(people=[1, -1, 3, 1], countLine=[2, -1, 2, 1]),
        ],
        [
            "people",
            "Wide lobby",
            "Cover both edges of the walkway. Check two separate crossings in each direction.",
            dict(people=[0.6, -3, 4, 3], countLine=[2.4, -3, 2.4, 3]),
        ],
        [
            "warehouse",
            "Pallet bay",
            "Align the rectangle with one pallet footprint. Compare empty and loaded observations.",
            dict(warehouse=[1.5, -0.6, 2.7, 0.6]),
        ],
        [
            "warehouse",
            "Rack face",
            "Keep the aisle clear. Confirm that an empty rack does not show as occupied.",
            dict(warehouse=[-1.5, -3.5, -0.5, -2.6]),
        ],
        [
            "robotics",
            "Corridor",
            "Align +X with travel. Include both walls and check a known obstacle. Choose Moving for odometry.",
            dict(robotics=[-2, -2, 9, 2]),
        ],
        [
            "robotics",
            "Room mapping",
            "Include corners on both sides. Verify a known wall distance before moving.",
            dict(robotics=[-8, -8, 8, 8]),
        ],
        [
            "measurement",
            "Parcel bench",
            "Align X with the parcel. Exclude the table with the height band and compare against a ruler.",
            dict(measurement=[0.5, -0.6, 2, 0.6]),
        ],
        [
            "measurement",
            "Bulk material",
            "Cover the pile footprint. Compare the visible X span at two fill levels. This check does not estimate volume.",
            dict(measurement=[1, -3, 7, 3]),
        ],
        [
            "traffic",
            "Two-lane road",
            "Align +X with the road. Each lane is 3.5 m wide. Check one pass each way.",
            dict(traffic=[-16, 3, 16, 10], roadGate=0),
        ],
        [
            "traffic",
            "Driveway",
            "Use two 2.8 m lanes and check the offset line against the entrance. Verify slow passes.",
            dict(traffic=[-12, 1, 12, 6.6], roadGate=2),
        ],
        [
            "safety",
            "Machine cell",
            "Mark the perimeter and the inner exclusion area. Test with a simulated crossing only.",
            dict(
                perimeter=[[-3, -3], [3, -3], [3, 3], [-3, 3]],
                safety=[1, -1, 2.5, 1],
                danger=[[1, -1], [2.5, -1], [2.5, 1], [1, 1]],
            ),
        ],
        [
            "safety",
            "Loading dock",
            "Trace the dock edge and keep the access route visible. Check the two boundaries separately.",
            dict(
                perimeter=[[-2, -4], [4, -4], [4, 4], [-2, 4]],
                safety=[1, -3, 3, 3],
                danger=[[1, -3], [3, -3], [3, 3], [2, 3], [2, 0], [1, 0]],
            ),
        ],
    ]


def rectangle(b):
    x, y, u, v = b
    return [[x, y], [u, y], [u, v], [x, v]]


def gate(v):
    x, y, u, w = v["people"]
    return v["countLine"] or [(x + u) / 2, y, (x + u) / 2, w]


def turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def fence(poly):
    if not isinstance(poly, list) or not 3 <= len(poly) <= 12:
        raise ValueError("Use 3–12 corners per fence.")
    for p in poly:
        if (
            not isinstance(p, list)
            or len(p) != 2
            or not all(type(n) in (int, float) and -7 <= n <= 7 for n in p)
            or math.hypot(*p) > 7
        ):
            raise ValueError("Keep all fence corners within 7 m of the sensor.")
    edges = list(zip(poly, poly[1:] + poly[:1]))
    if abs(sum(turn([0, 0], a, b) for a, b in edges)) < 0.5:
        raise ValueError("A fence must cover at least 0.25 m².")
    for i, (a, b) in enumerate(edges):
        if math.dist(a, b) < 0.15 or abs(turn(poly[i - 1], a, b)) < 1e-6:
            raise ValueError("Remove short, repeated or collinear fence edges.")
        for j, (c, d) in enumerate(edges[:i]):
            if i - j == 1 or (i == len(edges) - 1 and j == 0):
                continue
            if (
                turn(a, b, c) * turn(a, b, d) <= 0
                and turn(c, d, a) * turn(c, d, b) <= 0
                and all(
                    max(a[k], b[k]) >= min(c[k], d[k])
                    and max(c[k], d[k]) >= min(a[k], b[k])
                    for k in [0, 1]
                )
            ):
                raise ValueError("Fence edges cannot cross.")


def validate_shapes(v):
    line = gate(v) if v["countLine"] is None else v["countLine"]
    if (
        not isinstance(line, list)
        or len(line) != 4
        or not all(type(x) in (float, int) and -7 <= x <= 7 for x in line)
        or math.dist(line[:2], line[2:]) < 0.5
    ):
        raise ValueError("Draw a line at least 0.5 m long inside the ±7 m grid.")
    g = v["roadGate"]
    if type(g) not in (float, int) or not abs(g) <= min(10, v["traffic"][2] - 5):
        raise ValueError("Keep the traffic gate within ±10 m and 5 m from each end.")
    fence(v["perimeter"])
    if v["danger"] is not None:
        fence(v["danger"])
    else:
        fence(rectangle(v["safety"]))


def contains(a, poly):
    x, y = a[:, :2].T
    result = np.zeros(len(x), bool)
    on = np.zeros(len(x), bool)
    for (u, v), (w, z) in zip(poly, poly[1:] + poly[:1]):
        if z != v:
            result ^= ((v > y) != (z > y)) & (x < (w - u) * (y - v) / (z - v) + u)
        on |= (
            (abs((x - u) * (z - v) - (y - v) * (w - u)) < 1e-6)
            & (x >= min(u, w))
            & (x <= max(u, w))
            & (y >= min(v, z))
            & (y <= max(v, z))
        )
    return result | on


def strip(a, line):
    x, y, u, w = line
    d = np.array([u - x, w - y])
    q = a[:, :2] - [x, y]
    along = q @ d
    return (
        (along >= 0)
        & (along <= d @ d)
        & (abs(q[:, 0] * d[1] - q[:, 1] * d[0]) <= 0.1 * np.linalg.norm(d))
    )
