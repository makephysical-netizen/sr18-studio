"""Interactive or headless simulation. Keep /clock in an unused local ROS domain."""

import os
from pathlib import Path
import uuid
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    OpaqueFunction,
    SetEnvironmentVariable,
    Shutdown,
)
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def has_publisher():
    # A waiting RViz / echo subscriber alone does not occupy a topic.
    import rclpy
    from rclpy.signals import SignalHandlerOptions
    import time

    ctx = rclpy.Context()
    rclpy.init(args=[], context=ctx, signal_handler_options=SignalHandlerOptions.NO)
    n = rclpy.create_node("sr18_lab_preflight", context=ctx)
    try:
        time.sleep(1.25)
        return bool(n.count_publishers("/sr18_sim/lidar/points") or n.count_publishers("/clock"))
    finally:
        n.destroy_node()
        ctx.shutdown()


def actions(context):
    if not 1 <= int(os.getenv("ROS_DOMAIN_ID", "0")) <= 101:
        raise RuntimeError("Set an unused ROS_DOMAIN_ID in 1..101 for this exercise.")
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    if has_publisher():
        raise RuntimeError(
            "This domain already has a simulation topic. Choose a clean ROS_DOMAIN_ID."
        )
    hz = LaunchConfiguration("hz").perform(context)
    gui = LaunchConfiguration("gui").perform(context) == "true"
    root = Path(get_package_share_directory("sr18_offline_lab"))
    cmd = (
        ["gz", "sim", "-r"]
        + ([] if gui else ["-s"])
        + [str(root / "worlds" / ("sr18_" + hz + ".sdf"))]
    )
    return [
        SetEnvironmentVariable("GZ_PARTITION", "lab_" + uuid.uuid4().hex),
        SetEnvironmentVariable("GZ_IP", "127.0.0.1"),
        SetEnvironmentVariable("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST"),
        ExecuteProcess(cmd=cmd, output="screen", on_exit=Shutdown()),
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            arguments=[
                "/sr18_sim/lidar/points@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked",
                "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            ],
            output="screen",
        ),
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            arguments=["--z", "1", "--frame-id", "lab_world", "--child-frame-id", "lab_lidar"],
        ),
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("hz", default_value="5", choices=["5", "10"]),
            DeclareLaunchArgument("gui", default_value="false", choices=["false", "true"]),
            OpaqueFunction(function=actions),
        ]
    )
