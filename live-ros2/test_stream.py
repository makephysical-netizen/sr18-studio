"""Offline regression tests. ROS and hardware are not needed."""

from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import Mock
import numpy as np
from cloud_stream import Stream, decode
from dashboard import Manager, Checks, TYPE


def cloud(ns=1000000000, big=False, size=4, pad=0):
    w, h = 20, 10
    stride = 4 * size
    row = w * stride + pad
    data = bytearray(row * h)
    a = np.ndarray(
        (h, w, 4),
        (">" if big else "<") + "f" + str(size),
        data,
        strides=(row, stride, size),
    )
    a[:] = [3.0, 2.0, 7.0, 1.0]
    fields = [
        NS(name=k, count=1, offset=i * size, datatype=7 if size == 4 else 8)
        for i, k in enumerate("zyix")
    ]
    return NS(
        width=w,
        height=h,
        row_step=row,
        point_step=stride,
        data=data,
        fields=fields,
        is_bigendian=big,
        header=NS(frame_id="test", stamp=NS(sec=ns // 10**9, nanosec=ns % 10**9)),
    )


class Layout(TestCase):
    def test_endian_padding_and_float_sizes(self):
        for big in (True, False):
            for size in (4, 8):
                for pad in (0, 12):
                    a = decode(cloud(big=big, size=size, pad=pad))
                    self.assertEqual(a.shape, (200, 3))
                    self.assertTrue((a == [1, 2, 3]).all())

    def test_nonfinite_and_zero(self):
        m = cloud()
        a = np.frombuffer(m.data, "<f4").reshape(-1, 4)
        a[:4, 0] = [np.nan, np.inf, -np.inf, 1e5]
        a[4] = 0
        self.assertEqual(len(decode(m)), 195)
        a[5:130] = 0
        with self.assertRaises(ValueError):
            decode(m)

    def test_dimensions(self):
        for k, v in dict(
            height=0, width=500001, row_step=1, point_step=9, data=b""
        ).items():
            m = cloud()
            setattr(m, k, v)
            with self.assertRaises(ValueError):
                decode(m)

    def test_schema(self):
        for k, v in [
            ("name", "x"),
            ("offset", 1),
            ("count", 0),
            ("datatype", 4),
            ("offset", 15),
            ("name", "Z"),
        ]:
            m = cloud()
            setattr(m.fields[0], k, v)
            with self.assertRaises(ValueError):
                decode(m)

    def test_topic(self):
        for topic in ["", "foo", "/1", "/a b", "/f-", "/a//b", "/a/", "/b\n", None]:
            with self.assertRaises(ValueError):
                Stream(topic, "test", None)
        with self.assertRaises(ValueError):
            Stream("/ok", "", None)


class Recovery(TestCase):
    def setUp(self):
        self.now = 20.0
        self.s = Stream("/test", "test", lambda: lambda a, t: t, lambda: self.now)
        self.post(10)

    def post(self, n):
        self.now += 0.1
        self.s.receive(cloud(n * 100000000))
        self.s.process_one()
        return self.s.snapshot()["sample"]

    def test_time(self):
        self.assertEqual(self.post(11)["result"], 0.1)
        self.assertIsNone(self.post(11))
        self.assertIsNone(self.post(9))
        self.assertEqual(self.post(12)["result"], 0)
        self.assertEqual(self.post(17)["result"], 0)
        self.assertEqual(self.s.count["out_of_order"], 2)
        self.assertEqual(self.s.count["recoveries"], 2)

    def test_stale(self):
        for i in range(5):
            self.now += 1.1
            self.assertIsNone(self.s.snapshot()["sample"])
            self.assertEqual(self.post(11 + i)["result"], 0)
        self.assertEqual(self.s.count["recoveries"], 5)

    def test_hold_on_bad_frame(self):
        m = cloud(1100000000)
        m.header.frame_id = "other"
        self.s.receive(m)
        self.assertIsNone(self.s.snapshot()["sample"])
        self.assertEqual(self.s.count["invalid_header"], 1)
        self.assertEqual(self.post(12)["result"], 0)

    def test_new_endpoint(self):
        self.s.publisher(b"one")
        self.s.publisher(b"two")
        self.assertIsNone(self.s.snapshot()["sample"])
        self.assertEqual(self.post(1)["result"], 0)

    def test_empty(self):
        m = cloud(1100000000)
        m.width = 0
        self.s.receive(m)
        self.s.process_one()
        self.assertEqual(self.s.snapshot()["status"], "Empty cloud")
        self.assertIsNone(self.s.snapshot()["sample"])

    def test_replaced(self):
        for i in range(11, 16):
            self.s.receive(cloud(i * 100000000))
        self.s.process_one()
        self.assertEqual(self.s.count["superseded"], 4)
        self.assertEqual(self.s.count["processing_resets"], 1)
        self.assertEqual(self.s.snapshot()["sample"]["result"], 0)

    def test_invalidated_in_flight(self):
        self.s.processor = lambda a, t: self.s.reset("Test break")
        self.assertIsNone(self.post(11))
        self.assertEqual(self.s.count["stale_output"], 1)

    def test_failure_and_stop(self):
        self.s.processor = lambda a, t: float("nan")
        self.assertIsNone(self.post(11))
        self.assertEqual(self.s.count["rejected"], 1)
        self.assertEqual(self.post(12)["result"], 0)
        self.s.stop()
        self.assertIsNone(self.post(13))

    def test_issue_log_bounded(self):
        for n in range(11, 41):
            self.post(n)
            self.post(n)
        self.assertEqual(len(self.s.history), 24)

    def test_diagnostics(self):
        mgr = Manager(Mock(), Checks)
        self.s.topic = "/sr18/points"
        mgr.active = self.s
        mgr.diag(
            NS(
                status=[
                    NS(
                        name="sr18: driver",
                        values=[
                            NS(key="device_state", value="standby"),
                            NS(key="fault_count", value="0"),
                        ],
                    )
                ]
            )
        )
        mgr.dynamic_tf(
            NS(
                transforms=[
                    NS(
                        child_frame_id="test",
                        header=NS(frame_id="odom", stamp=NS(sec=4, nanosec=0)),
                    )
                ]
            )
        )
        ctx = mgr.status()["stream"]["context"]
        self.assertIn("stale", ctx["tf"])
        self.assertEqual(ctx["device"]["device_state"], "standby")
        mgr.device = (0, {})
        self.assertIsNone(mgr.status()["stream"]["context"]["device"])

    def test_ambiguous(self):
        mgr = Manager(Mock(), Checks)
        mgr.node.get_topic_names_and_types.return_value = [("/test", [TYPE])]
        mgr.node.get_publishers_info_by_topic.return_value = [Mock(), Mock()]
        mgr.active = self.s
        mgr.sub = Mock()
        mgr.scan()
        self.assertIsNone(mgr.sub)
        self.assertIsNone(mgr.status()["stream"]["sample"])
        self.assertIn("Ambiguous", self.s.reason)

    def test_config(self):
        mgr = Manager(Mock(), Checks)
        for q in [{}, {"mode": "fixed", "axes": False}]:
            with self.assertRaises(ValueError):
                mgr.configure(q)
        mgr.node.count_publishers.return_value = 2
        with self.assertRaises(ValueError):
            mgr.configure(dict(topic="/x", frame="x", axes=True, mode="fixed"))

    def test_examples(self):
        for mode in ["fixed", "vehicle"]:
            a = Checks(mode)(decode(cloud()), 0)
            self.assertEqual(len(a["apps"]), 6)
            self.assertEqual("required" in a["apps"]["people"], mode == "vehicle")


if __name__ == "__main__":
    main()
