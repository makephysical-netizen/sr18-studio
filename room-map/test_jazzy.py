"""Additional tests on Jazzy. No nodes are started and no device is needed."""

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from room import score, CELL, pgm
from test_room import rectangle

try:
    import rclpy  # noqa: F401
except ImportError:
    raise unittest.SkipTest("Source ROS 2 Jazzy to run these tests.")
import yaml
from nav_msgs.msg import OccupancyGrid
from map_room import (
    EPOCH,
    WORLD,
    POINTS,
    ODOM,
    generate,
    readback,
    require_local,
    transform,
)
from verify_map import compare, read_source


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.input = Path(tmp.name) / "sample"
        cls.sha = generate(cls.input, 5, True, 0.12)

    def test_all_messages(self):
        samples = readback(self.input, 5, self.sha)
        self.assertEqual(len(samples), 81)
        t, odom, cloud = samples[-1]
        self.assertEqual(t, EPOCH + 16 * 10**9)
        self.assertAlmostEqual(transform(odom).transform.translation.x, 0.12)
        self.assertEqual(cloud.width, 10800)
        self.assertEqual(len(cloud.data), 129600)
        self.assertEqual(cloud.header.stamp, odom.header.stamp)

    def test_mismatched_count(self):
        with self.assertRaisesRegex(ValueError, "Unpaired"):
            readback(self.input, 10, self.sha)

    def test_wrong_hash(self):
        for topic in (POINTS, ODOM):
            manifest = self.sha.copy()
            manifest[EPOCH + 4 * 10**9, topic] = bytes(32)
            with self.assertRaisesRegex(ValueError, "CDR"):
                readback(self.input, 5, manifest)

    def test_missing_pair(self):
        for topic in (POINTS, ODOM):
            manifest = self.sha.copy()
            del manifest[EPOCH, topic]
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                readback(self.input, 5, manifest)

    def test_local_domain_required(self):
        clean = {
            "ROS_DISTRO": "jazzy",
            "ROS_DOMAIN_ID": "78",
            "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
        }
        with patch.dict(os.environ, clean, clear=True):
            require_local()
        for key, val in (
            ("ROS_DISTRO", "humble"),
            ("ROS_DOMAIN_ID", "0"),
            ("ROS_DOMAIN_ID", "102"),
            ("ROS_DOMAIN_ID", "eight"),
            ("ROS_AUTOMATIC_DISCOVERY_RANGE", "SUBNET"),
            ("ROS_STATIC_PEERS", "other"),
            ("ROS_DISCOVERY_SERVER", "other"),
        ):
            with (
                patch.dict(os.environ, {**clean, key: val}, clear=True),
                self.assertRaises(ValueError),
            ):
                require_local()


class ReloadTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = d = Path(t.name)
        self.work = d / "reader"
        self.work.mkdir()
        self.original = g = rectangle()
        m = OccupancyGrid()
        m.info.resolution = CELL
        m.info.height, m.info.width = g.shape
        m.info.origin.orientation.w = 1.0
        m.header.frame_id = WORLD
        m.data = g.ravel().tolist()
        self.msg = m
        self.meta = meta = dict(
            synthetic=True,
            frame=WORLD,
            grid=list(g.shape[::-1]),
            origin_xy_m=[0, 0],
            cell_m=m.info.resolution,
            **score(g, m.info.resolution),
        )
        self.cfg = dict(
            image="room.pgm",
            resolution=m.info.resolution,
            origin=[0, 0, 0],
            negate=0,
            occupied_thresh=0.65,
            free_thresh=0.196,
            mode="trinary",
        )
        (d / "room.yaml").write_text(yaml.safe_dump(self.cfg))
        (d / "result.json").write_text(json.dumps(meta))
        (d / "room.pgm").write_bytes(pgm(g))
        np.save(d / "occupancy.npy", g, allow_pickle=False)

    def test_exact_read(self):
        g, meta = read_source(self.folder, self.work)
        verified = compare(self.msg, g, meta)
        self.assertEqual(verified["changed"], 0)
        self.assertTrue(verified["wall_test"])

    def test_unknown_changed(self):
        self.assertEqual(self.msg.data[0], -1)
        self.msg.data[0] = 0
        with self.assertRaisesRegex(ValueError, "1 of"):
            compare(self.msg, self.original, self.meta)

    def test_frame_scale_and_origin(self):
        for case in range(5):
            m = copy.deepcopy(self.msg)
            if case == 0:
                m.header.frame_id = "other"
            elif case == 1:
                m.info.resolution = 0.5
            elif case == 2:
                m.info.origin.orientation.z = 1.0
            elif case == 3:
                m.info.origin.position.x = 0.25
            elif case == 4:
                m.info.height += 1
            with self.assertRaisesRegex(ValueError, "Geometry"):
                compare(m, self.original, self.meta)

    def test_unmatched_metadata(self):
        for key, value in [
            ("negate", 1),
            ("mode", "raw"),
            ("resolution", 5.0),
            ("origin", [0, 0, 1]),
            ("image", "other.pgm"),
        ]:
            (self.folder / "room.yaml").write_text(
                yaml.safe_dump({**self.cfg, key: value})
            )
            with self.assertRaisesRegex(ValueError, "YAML"):
                read_source(self.folder, self.work)

    def test_truncated_inputs(self):
        for name in ["room.pgm", "occupancy.npy"]:
            p = self.folder / name
            raw = p.read_bytes()
            p.write_bytes(raw[:-1])
            with self.assertRaises(ValueError):
                read_source(self.folder, self.work)
            p.write_bytes(raw)


if __name__ == "__main__":
    unittest.main()
