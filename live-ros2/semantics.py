"""Local, bounded geometric hypotheses. Scores are evidence tiers, never probabilities."""

from collections import deque
import math
import numpy as np
from drawing import rectangle


def rounded(a):
    return np.asarray(a, dtype=float).round(2).tolist()


def object_hint(name, reason, outline, path=(), tier="Limited"):
    return dict(
        label=name,
        basis=reason,
        outline=rounded(outline),
        path=rounded(path),
        strength=tier,
    )


def cells(p):
    return np.floor(p[:, 0] * 4).astype(int) * 512 + np.floor(p[:, 1] * 4).astype(int)


def structures(a):
    # Local wall coordinates. Search bins for a gap, repeated levels and opposing faces.
    a = a[(np.hypot(a[:, 0], a[:, 1]) < 9) & (a[:, 2] > 0.15) & (a[:, 2] < 2.7)]
    hits = {}
    if len(a) < 45:
        return hits
    a = a[:: max(1, len(a) // 5000)]
    for angle in range(0, 180, 15):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        rot = np.array([[c, -s], [s, c]])
        xy = a[:, :2] @ rot
        bins = np.floor(xy[:, 1] * 4).astype(int)
        walls = []
        for idx in np.argsort(np.bincount(bins + 40))[-8:] - 40:
            mask = bins == idx
            if mask.sum() < 28:
                continue
            x = xy[mask, 0]
            z = a[mask, 2]
            if np.ptp(z) < 0.75:
                continue
            y = float(np.median(xy[mask, 1]))
            grid = np.unique(np.floor(x * 5).astype(int))
            if len(grid) < 8:
                continue
            lo, hi = grid[0] / 5, (grid[-1] + 1) / 5

            def poly(x1, y1, x2, y2):
                return np.asarray(rectangle([x1, y1, x2, y2])) @ rot.T

            # Reject thin lines and slanted clutter with no upright support.
            levels = np.floor(z * 5).astype(int)
            col = np.floor(x * 5).astype(int)
            vertical = np.unique(col * 64 + levels) // 64
            if len(vertical) < len(grid) * 1.65:
                continue
            for j in np.where((np.diff(grid) >= 5) & (np.diff(grid) <= 11))[0]:
                l, r = (grid[j] + 1) / 5, grid[j + 1] / 5
                if (
                    j < 3
                    or len(grid) - j < 5
                    or grid[j] - grid[j - 3] > 4
                    or grid[j + 4] - grid[j + 1] > 4
                ):
                    continue
                if (
                    min(
                        np.ptp(z[(x >= l - 0.65) & (x < l)]),
                        np.ptp(z[(x >= r) & (x < r + 0.65)]),
                    )
                    < 0.65
                ):
                    continue
                if abs(y) < 0.8 or np.linalg.norm([(l + r) / 2, y]) > 5.5:
                    continue
                gate = rounded(np.array([[l, y], [r, y]]) @ rot.T)
                hits.setdefault(
                    "door",
                    dict(
                        **object_hint(
                            "Doorway",
                            f"{r-l:.1f} m gap between upright wall segments",
                            poly(l, y - 0.45, r, y + 0.45),
                        ),
                        gate=gate,
                    ),
                )
            if len(grid) < 0.75 * (grid[-1] - grid[0] + 1):
                continue
            walls.append((lo, hi, y))
            # Shelf-like levels need horizontal runs, gaps vertically and upright ends.
            if 1.2 <= hi - lo <= 5.5:
                n = np.bincount(np.unique(levels * 160 + col + 75) // 160)
                ledges = np.flatnonzero(n >= 0.68 * len(grid))
                if (
                    3 <= len(ledges) <= 6
                    and np.sum(np.diff(ledges) >= 2) >= 2
                    and np.ptp(ledges) >= 4
                ):
                    sides = [z[x < lo + 0.35], z[x > hi - 0.35]]
                    if all(len(q) > 4 and np.ptp(q) > 0.8 for q in sides):
                        hits.setdefault(
                            "rack",
                            object_hint(
                                "Rack",
                                f"{len(ledges)} horizontal bands with upright ends over {hi-lo:.1f} m",
                                poly(lo, y - 0.36, hi, y + 0.36),
                            ),
                        )
        for l, h, y in walls:
            for ll, hh, yy in walls:
                u, v = max(ll, l), min(h, hh)
                if not (1.1 <= yy - y <= 4.5 and v - u >= 2.6):
                    continue
                interior = (
                    (xy[:, 0] > u)
                    & (xy[:, 0] < v)
                    & (xy[:, 1] > y + 0.28)
                    & (xy[:, 1] < yy - 0.28)
                )
                if interior.sum() > max(8, 0.025 * len(xy)):
                    continue
                if "aisle" not in hits or hits["aisle"]["length"] < v - u:
                    hits["aisle"] = dict(
                        **object_hint(
                            "Aisle",
                            f"Parallel faces {yy-y:.1f} m apart over {v-u:.1f} m",
                            poly(u, y, v, yy),
                        ),
                        length=round(v - u, 2),
                    )
    return hits


def clusters(a):
    if len(a) < 10:
        return []
    if len(a) > 6000:
        a = a[:: math.ceil(len(a) / 6000)]
    ids = cells(a)
    order = ids.argsort()
    keys, start = np.unique(ids[order], return_index=True)
    if len(keys) > 950:
        return []
    groups = dict(zip(keys, np.split(order, start[1:])))
    out = []
    while groups:
        k, head = groups.popitem()
        stack = [k]
        chunks = [head]
        while stack:
            i = stack.pop()
            for off in (-513, -512, -511, -1, 1, 511, 512, 513):
                j = i + off
                if j in groups:
                    stack.append(j)
                    chunks.append(groups.pop(j))
        if len(chunks) < 2:
            continue
        pts = a[np.concatenate(chunks)]
        if len(pts) < 10:
            continue
        lo, hi = pts.min(0), pts.max(0)
        dx, dy, dz = hi - lo
        if dz < 0.58 or hi[2] < 1 or hi[2] > 3.3:
            continue
        if 0.18 <= max(dx, dy) <= 1.03 and hi[2] < 2.35 and lo[2] < 1.05:
            kind = "person"
        elif 2.2 <= max(dx, dy) <= 8.5 and 0.65 <= min(dx, dy) <= 3.1:
            kind = "vehicle"
        else:
            continue
        out.append(
            (kind, (lo[:2] + hi[:2]) / 2, rounded([*lo[:2], *hi[:2]]), float(dz))
        )
    return out[:32]


def expanded(p, margin):
    q = np.array(p)
    return rounded([*(q.min(0) - margin), *(q.max(0) + margin)])


class Scene:
    def __init__(self, mode, profile):
        self.mode = mode
        self.v = profile
        self.last = None
        self.scans = deque(maxlen=8)
        self.background = None
        self.fixed = {}
        self.votes = deque(maxlen=4)
        self.tracks = []
        self.recent = {}
        self.tick = 0
        self.poses = deque(maxlen=12)

    def update(self, a, t, pose=None):
        if self.last is not None and not 0 < t - self.last <= 0.36:
            self.__init__(self.mode, self.v)
        self.last = t
        if self.mode != "fixed":
            if not pose or not pose.get("valid"):
                self.poses.clear()
                return dict(
                    items=[], plans={}, status="Moving sensor · no validated ego motion"
                )
            self.poses.append(pose["xy_m"])
            if len(self.poses) < 4:
                return dict(items=[], plans={}, status="Collecting sensor path")
            yaw = pose["yaw_rad"]
            c, s = math.cos(yaw), math.sin(yaw)
            path = (np.array(self.poses) - self.poses[-1]) @ np.array([[c, -s], [s, c]])
            hint = object_hint(
                "Sensor motion",
                "Local odometry, not a vehicle track",
                [],
                path,
                "Moderate",
            )
            bounds = expanded(path, 3)
            return self.plans({"ego": hint}, bounds)
        a = a[:: max(1, math.ceil(len(a) / 32000))].copy()
        a[:, 2] += self.v["height"]
        a = a[(a[:, 2] > 0.12) & (a[:, 2] < 3.4)]
        ids = (
            np.floor(a[:, 0] * 7).astype(int) * 1024 + np.floor(a[:, 1] * 7).astype(int)
        ) * 32 + np.floor(a[:, 2] * 6).astype(int)
        self.tick += 1
        if self.tick % 6 == 1:
            self.votes.append(structures(a))
            self.fixed = {}
            for k, item in self.votes[-1].items():
                if (
                    sum(
                        k in q
                        and np.linalg.norm(
                            np.mean(item["outline"], 0) - np.mean(q[k]["outline"], 0)
                        )
                        < 0.45
                        for q in self.votes
                    )
                    >= 3
                ):
                    self.fixed[k] = dict(
                        item,
                        strength="Moderate",
                        basis=item["basis"] + " · repeated structure",
                    )
        if self.background is None:
            self.scans.append(np.unique(ids))
            if len(self.scans) < 8:
                return dict(
                    items=[],
                    plans={},
                    status=f"Learning fixed background {len(self.scans)}/8",
                )
            keys = np.unique(np.concatenate(self.scans))
            self.background = keys
        change = a[~np.isin(ids, self.background)]
        if len(change) > max(240, 0.58 * len(a)) and len(self.background) > 50:
            self.tracks.clear()
            self.recent.clear()
            self.fixed.clear()
            self.votes.clear()
            return dict(
                items=[], plans={}, status="Scene changed · verify mount and restart"
            )
        self.track(clusters(change), t)
        items = dict(self.fixed)
        items.update(
            {
                k: dict(h, age=round(t - at, 2))
                for k, (at, h) in self.recent.items()
                if t - at <= 6
            }
        )
        return self.plans(items)

    def track(self, objects, t):
        self.tracks = [r for r in self.tracks if t - r["time"] <= 0.65]
        pairs = []
        for i, r in enumerate(self.tracks):
            dt = t - r["time"]
            for j, (kind, p, box, dz) in enumerate(objects):
                if r["kind"] != kind:
                    continue
                d = np.linalg.norm(p - r["pts"][-1])
                if d <= 0.3 + dt * (4 if kind == "person" else 25):
                    pairs.append((d, i, j))
        used = set()
        matched = {}
        for d, i, j in sorted(pairs):
            if i not in used and j not in matched:
                used.add(i)
                matched[j] = self.tracks[i]
        for j, (kind, p, box, dz) in enumerate(objects):
            if j not in matched:
                if len(self.tracks) >= 48:
                    continue
                r = dict(kind=kind, pts=deque(maxlen=24), times=deque(maxlen=24))
                self.tracks.append(r)
            else:
                r = matched[j]
            r["time"] = t
            r["pts"].append(p)
            r["times"].append(t)
            path = np.array(r["pts"])
            if len(path) < 4:
                continue
            d = np.linalg.norm(path[-1] - path[0])
            length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
            if d < (0.65 if kind == "person" else 2) or d < 0.65 * length:
                continue
            speed = d / (t - r["times"][0])
            if not 0.15 < speed < (4 if kind == "person" else 25):
                continue
            name = "Person" if kind == "person" else "Vehicle"
            self.recent[kind] = (
                t,
                object_hint(
                    name,
                    f"{len(path)} observations · {d:.1f} m displacement · {dz:.1f} m vertical span",
                    rectangle(box),
                    path,
                    "Stronger" if len(path) >= 8 and d > 0.8 * length else "Moderate",
                ),
            )

    def plans(self, items, ego=None):
        plans = {}

        def add(task, patch, source):
            from site_setup import validate

            l, b, r, t = self.v["region"]
            box = patch[task]
            if not (l <= box[0] < box[2] <= r and b <= box[1] < box[3] <= t):
                return
            try:
                validate({**self.v, **patch})
            except ValueError:
                return
            plans[task] = dict(patch=patch, source=source)

        if ego is not None:
            add("robotics", {"robotics": ego}, "ego")
        if "aisle" in items:
            add(
                "robotics",
                dict(robotics=expanded(items["aisle"]["outline"], 0.5)),
                "aisle",
            )
        if "rack" in items:
            box = expanded(items["rack"]["outline"], 0.1)
            add("warehouse", dict(warehouse=box), "rack")
            add("measurement", dict(measurement=box), "rack")
        if "door" in items:
            door = items["door"]
            add(
                "people",
                dict(
                    people=expanded(door["outline"], 0.12),
                    countLine=sum(door["gate"], []),
                ),
                "door",
            )
        if "person" in items:
            path = np.array(items["person"]["path"])
            v = path[-1] - path[0]
            v = v / np.linalg.norm(v)
            mid = path.mean(0)
            normal = np.array([-v[1], v[0]])
            line = np.array([mid + normal, mid - normal])
            if "door" in items:
                gate = np.array(items["door"]["gate"])
                edge = gate[1] - gate[0]
                perp = np.array([-edge[1], edge[0]])
                signed = (path - gate[0]) @ perp
                along = (path - gate[0]) @ edge / (edge @ edge)
                for i in range(1, len(path)):
                    if (
                        signed[i] * signed[i - 1] <= 0
                        and abs(signed[i] - signed[i - 1]) > 1e-5
                    ):
                        f = signed[i - 1] / (signed[i - 1] - signed[i])
                        if 0 <= along[i - 1] + f * (along[i] - along[i - 1]) <= 1:
                            line = gate if perp @ v > 0 else gate[::-1]
                            items["door"] = dict(
                                items["door"],
                                strength="Stronger",
                                basis="Observed path crosses a repeated wall gap",
                                path=rounded(path),
                            )
                            break
            add(
                "people",
                dict(people=expanded(line, 0.48), countLine=rounded(line.flatten())),
                "door" if items.get("door", {}).get("path") else "person",
            )
        if "vehicle" in items:
            path = np.array(items["vehicle"]["path"])
            dx, dy = path[-1] - path[0]
            if abs(dx) >= 4 and abs(dy) < 0.28 * abs(dx):
                center = float(np.median(path[:, 1]))
                # Keep the observed path in one lane. The opposite lane is assumed.
                low = round(center - (1.5 if dx > 0 else 4.5), 2)
                reach = min(40, max(12, math.ceil(np.max(abs(path[:, 0])) + 3)))
                gate = round(float(np.median(path[:, 0])), 2)
                add(
                    "traffic",
                    dict(
                        traffic=[-reach, low, reach, round(low + 6, 2)], roadGate=gate
                    ),
                    "vehicle",
                )
        for k in ["rack", "door", "person", "vehicle", "aisle"]:
            if k not in items:
                continue
            pts = items[k]["path"] or items[k]["outline"]
            box = expanded(pts, 0.38)
            outer = expanded(pts, 1)
            add(
                "safety",
                dict(safety=box, danger=rectangle(box), perimeter=rectangle(outer)),
                k,
            )
            if "safety" in plans:
                break
        return dict(
            items=[dict(item, key=k) for k, item in items.items()],
            plans=plans,
            status=(
                "Candidates only · verify labels and boundaries"
                if items
                else "No supported class · geometry available"
            ),
        )
