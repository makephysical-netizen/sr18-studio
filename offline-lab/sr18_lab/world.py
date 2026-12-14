"""Build an entirely local Gazebo Harmonic test range. No remote models."""

from xml.etree import ElementTree as ET
from pathlib import Path
from math import pi
from .common import need

# Each entry uses world XYZ and rotation in radians. Units are metres.
BOXES = {
    "floor": ((0, 0, -0.10, 0, 0, 0), (22, 22, 0.2)),
    "target": ((3.05, 0, 1.35, 0, 0, 0), (0.1, 2.4, 2.7)),
    "post": ((1.45, 0.35, 1.2, 0, 0, 0), (0.1, 0.17, 2.4)),
    "ramp": ((-3, 0, 0.55, 0, 0.25, 0), (4, 3, 0.08)),
    "side": ((0, -4.05, 1.2, 0, 0, 0), (2, 0.10, 2.4)),
    "box": ((0.6, 2.15, 0.45, 0, 0, 0), (0.75, 0.3, 0.9)),
}


def prop(parent, key, text):
    element = ET.SubElement(parent, key)
    element.text = str(text)
    return element


def vec(numbers):
    return " ".join(f"{x:.14g}" for x in numbers)


def make_world(hz=5):
    need(hz in (5, 10), "choose 5 or 10 simulated sweeps per second")
    root = ET.Element("sdf", version="1.10")
    w = ET.SubElement(root, "world", name="sr18_range")
    p = ET.SubElement(w, "physics", name="timing", type="ignored")
    prop(p, "max_step_size", "0.001")
    prop(p, "real_time_factor", "0.6")
    for file, klass in [
        ("physics", "Physics"),
        ("user-commands", "UserCommands"),
        ("scene-broadcaster", "SceneBroadcaster"),
        ("sensors", "Sensors"),
    ]:
        sys = ET.SubElement(
            w, "plugin", filename="gz-sim-" + file + "-system", name="gz::sim::systems::" + klass
        )
        if file == "sensors":
            prop(sys, "render_engine", "ogre2")
    for k, (pose, size) in BOXES.items():
        m = ET.SubElement(w, "model", name=k)
        prop(m, "static", "true")
        prop(m, "pose", vec(pose))
        b = ET.SubElement(m, "link", name="body")
        for kind in ("collision", "visual"):
            obj = ET.SubElement(b, kind, name=kind)
            prop(ET.SubElement(ET.SubElement(obj, "geometry"), "box"), "size", vec(size))
            if kind == "visual":
                mat = ET.SubElement(obj, "material")
                prop(mat, "ambient", "0.35 0.70 0.68 1" if k != "post" else "0.95 0.5 0.15 1")
    m = ET.SubElement(w, "model", name="simulation")
    prop(m, "static", "true")
    prop(m, "pose", "0 0 1 0 0 0")
    b = ET.SubElement(m, "link", name="lab_lidar")
    lidar = ET.SubElement(b, "sensor", type="gpu_lidar", name="rays")
    for k, v in [
        ("always_on", "true"),
        ("topic", "/sr18_sim/lidar"),
        ("gz_frame_id", "lab_lidar"),
        ("update_rate", hz),
        ("visualize", "false"),
    ]:
        prop(lidar, k, v)
    rays = ET.SubElement(lidar, "lidar")
    sc = ET.SubElement(rays, "scan")
    cols = 3000 // hz
    for key, n, a, b in [
        ("horizontal", cols, -pi, pi - 2 * pi / cols),
        ("vertical", 18, -8 * pi / 180, 40 * pi / 180),
    ]:
        z = ET.SubElement(sc, key)
        for k, v in [("samples", n), ("resolution", 1), ("min_angle", a), ("max_angle", b)]:
            prop(z, k, v)
    limits = ET.SubElement(rays, "range")
    for k, v in [("min", 0.12), ("max", 12), ("resolution", 0.001)]:
        prop(limits, k, v)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode") + "\n"


def save_world(path, hz):
    with Path(path).open("x", encoding="utf8") as file:
        file.write(make_world(hz))
