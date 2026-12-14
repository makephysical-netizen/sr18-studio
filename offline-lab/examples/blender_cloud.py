"""Run in Blender with a new metric scene. Import Lab PLY geometry at real scale."""

import json
import math
from pathlib import Path
import struct
import sys
import time

import bpy


def load(file):
    path = Path(file).resolve(strict=True)
    if path.suffix.lower() != ".ply" or path.stat().st_size > 5_000_000:
        raise ValueError("expected a Lab PLY file under 5 MB")
    a, sep, b = path.read_bytes().partition(b"end_header\n")
    n = len(b) // 24
    expected = (
        "ply\nformat binary_little_endian 1.0\ncomment Local metres\n"
        "element vertex " + str(n) + "\nproperty double x\nproperty double y\nproperty double z\n"
    )
    if a != expected.encode("ascii") or not sep or not 0 < n <= 200000 or len(b) != 24 * n:
        raise ValueError("expected a binary little-endian XYZ file from Offline Lab")
    pts = list(struct.iter_unpack("<3d", b))
    if not all(math.isfinite(v) and abs(v) < 1e5 for q in pts for v in q):
        raise ValueError("use smaller local coordinates")
    return path, pts


def add_points(obj):
    tree = bpy.data.node_groups.new("Offline Lab dots", "GeometryNodeTree")
    tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    a = tree.nodes.new("NodeGroupInput")
    b = tree.nodes.new("NodeGroupOutput")
    ball = tree.nodes.new("GeometryNodeMeshIcoSphere")
    ball.inputs["Subdivisions"].default_value = 1
    ball.inputs["Radius"].default_value = 0.018
    dots = tree.nodes.new("GeometryNodeInstanceOnPoints")
    a.location = (-430, 145)
    ball.location = (-430, -55)
    dots.location = (-130, 115)
    b.location = (140, 115)
    tree.links.new(a.outputs["Geometry"], dots.inputs["Points"])
    tree.links.new(ball.outputs["Mesh"], dots.inputs["Instance"])
    tree.links.new(dots.outputs["Instances"], b.inputs["Geometry"])
    obj.modifiers.new("18 mm dot radius", "NODES").node_group = tree


def add_cloud(file):
    path, points = load(file)
    if bpy.context.scene.unit_settings.scale_length != 1.0:
        raise ValueError("use one metre per Blender unit")
    before = set(bpy.data.objects)
    start = time.perf_counter()
    ret = bpy.ops.wm.ply_import(
        filepath=str(path),
        forward_axis="Y",
        up_axis="Z",
        global_scale=1.0,
        use_scene_unit=False,
        merge_verts=False,
    )
    duration = time.perf_counter() - start
    new = set(bpy.data.objects).difference(before)
    if ret != {"FINISHED"} or len(new) != 1:
        raise RuntimeError("PLY import failed")
    obj = new.pop()
    if len(obj.data.vertices) != len(points):
        raise ValueError("point count changed")
    err = max(math.dist(obj.matrix_world @ v.co, ref) for v, ref in zip(obj.data.vertices, points))
    if err > 1e-5:
        raise ValueError("position error over 10 micrometres, move closer to the local origin")
    obj.name = "Lab | " + path.stem
    add_points(obj)
    obj.show_name = False
    bpy.context.view_layer.update()
    print(
        "OFFLINE_LAB "
        + json.dumps(
            dict(
                blender=bpy.app.version_string,
                points=len(points),
                max_error_m=err,
                import_ms=duration * 1000,
                metres_per_unit=1.0,
                representation="static mesh with dot instances",
                streaming=False,
            )
        )
    )
    return obj


if __name__ == "__main__":
    if "--" not in sys.argv:
        raise ValueError("put the local PLY path after --")
    for file in sys.argv[sys.argv.index("--") + 1 :]:
        add_cloud(file)
