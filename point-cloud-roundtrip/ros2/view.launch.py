"""Launch RViz2. Optional playback is restricted to one point topic and TF."""

from pathlib import Path
import re
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    OpaqueFunction,
    TimerAction,
)
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def create_nodes(context):
    config = (
        Path(get_package_share_directory("sr18_roundtrip_rviz")) / "point-cloud.rviz"
    )
    bag = LaunchConfiguration("bag").perform(context)
    frame = LaunchConfiguration("frame").perform(context)
    topic = LaunchConfiguration("topic").perform(context)
    speed = float(LaunchConfiguration("rate").perform(context))
    if not re.fullmatch(r"/[A-Za-z_]\w*(?:/[A-Za-z_]\w*)*", topic, re.ASCII):
        raise ValueError("Choose one absolute PointCloud2 topic")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_/-]*", frame):
        raise ValueError("Choose a fixed frame without a leading slash")
    if not 0 < speed <= 32:
        raise ValueError("Playback rate must be in (0, 32]")
    actions = [
        Node(
            package="rviz2",
            executable="rviz2",
            arguments=["-d", str(config), "-f", frame],
            remappings=[("/sr18/points", topic)],
            output="screen",
        )
    ]
    if bag:
        file = Path(bag).expanduser().resolve()
        if not file.is_file() or file.suffix.lower() != ".mcap":
            raise ValueError("Choose a single .mcap file")
        env = os.environ
        if not env.get("ROS_DOMAIN_ID") or env["ROS_DOMAIN_ID"] == "0":
            raise ValueError("Choose an unused nonzero ROS_DOMAIN_ID for playback")
        play = ExecuteProcess(
            cmd=[
                "ros2",
                "bag",
                "play",
                str(file),
                "-s",
                "mcap",
                "--disable-keyboard-controls",
                "--rate",
                str(speed),
                "--topics",
                topic,
                "/tf",
                "/tf_static",
            ],
            output="screen",
        )
        actions.append(TimerAction(period=4.0, actions=[play]))
    return actions


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "bag",
                default_value="",
                description="Optional local MCAP file. Leave empty for RViz only.",
            ),
            DeclareLaunchArgument("topic", default_value="/sr18/points"),
            DeclareLaunchArgument("frame", default_value="sr18"),
            DeclareLaunchArgument("rate", default_value="1.0"),
            OpaqueFunction(function=create_nodes),
        ]
    )
