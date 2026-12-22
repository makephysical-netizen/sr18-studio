"""Publish a synthetic box on /demo/points in an isolated ROS domain."""

import argparse
import os
import time
import numpy as np


def box(t):
    a = np.linspace(-3.0, 3.0, 100)
    b = np.linspace(-1.0, 1.0, 12)
    y, z = np.meshgrid(a, b)
    x = np.full_like(y, 2.5) + 0.15 * np.sin(t)
    front = np.stack((x, y, z), axis=-1)
    side = np.stack((y, np.full_like(y, 3), z), axis=-1)
    return (
        np.concatenate([front, front * [-1, 1, 1], side, side * [1, -1, 1]])
        .reshape(-1, 3)
        .astype("<f4")
    )


def main():
    import rclpy
    from sensor_msgs.msg import PointCloud2, PointField

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument(
        "--pause",
        action="store_true",
        help="Pause for two seconds after each ten seconds of data",
    )
    p.add_argument(
        "--floor",
        action="store_true",
        help="Add a floor at 1.2 m and tilt the demo by 6 degrees",
    )
    args = p.parse_args()
    if (
        os.environ.get("ROS_DOMAIN_ID") != "71"
        or os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE") != "LOCALHOST"
    ):
        p.error(
            "Use ROS_DOMAIN_ID=71 and ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST for this example"
        )
    rclpy.init(args=[])
    node = rclpy.create_node("lidar_box_example")
    time.sleep(1)
    if node.count_publishers("/demo/points"):
        raise RuntimeError("Another publisher is already using /demo/points")
    pub = node.create_publisher(PointCloud2, "/demo/points", 5)
    start = time.monotonic()
    print("Synthetic /demo/points · frame demo · 5 Hz", flush=True)
    while rclpy.ok():
        t = time.monotonic() - start
        if t >= args.seconds:
            break
        if not args.pause or t % 12 < 10:
            a = box(t)
            if args.floor:
                from site_setup import rotation

                x, y = np.meshgrid(
                    np.linspace(-2.3, 2.3, 50), np.linspace(-2.8, 2.8, 60)
                )
                floor = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, -1.2)])
                a = (np.vstack([a, floor]) @ rotation(6, 0, 0)).astype("<f4")
            m = PointCloud2(
                height=1, width=len(a), point_step=12, row_step=a.nbytes, is_dense=True
            )
            m.header.frame_id = "demo"
            m.header.stamp = node.get_clock().now().to_msg()
            m.fields = [
                PointField(name=k, count=1, datatype=7, offset=4 * i)
                for i, k in enumerate("xyz")
            ]
            m.data.frombytes(a.tobytes())
            pub.publish(m)
        time.sleep(0.2)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
