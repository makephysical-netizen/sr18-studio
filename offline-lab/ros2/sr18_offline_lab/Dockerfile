# Ubuntu 24.04 Jazzy image index for arm64 and amd64. No network after pull.
FROM ros:jazzy-ros-base-noble@sha256:c7f97b40c5f31c00622bad14535a1fda6cc4d650f3c4c1b21e898cb68e68f75c
SHELL ["/bin/bash","-c"]
WORKDIR /lab
COPY CMakeLists.txt package.xml src/sr18_offline_lab/
COPY scripts src/sr18_offline_lab/scripts
COPY launch src/sr18_offline_lab/launch
COPY config src/sr18_offline_lab/config
COPY worlds src/sr18_offline_lab/worlds
RUN source /opt/ros/jazzy/setup.bash && colcon build --packages-select sr18_offline_lab --cmake-args -DBUILD_TESTING=OFF && dpkg-query -W > versions.tsv
ENV ROS_DOMAIN_ID=72 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST HOME=/tmp PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
CMD ["bash","-ec","source /lab/install/setup.bash && ros2 run sr18_offline_lab seven"]
