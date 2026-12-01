"""ROS bag recorder with interactive topic selection."""

import argparse
import sys

from bag_recorder.cache import get_cache_path, load_cached_selection, save_selection
from bag_recorder.ros import (
    ROS2_CONFIG,
    fetch_node_list,
    fetch_topic_list,
    get_ros_config,
    record_bag,
)
from bag_recorder.ui import select_recording


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Record ROS bags with interactive topic selection.",
        epilog=(
            "Additional arguments are passed to rosbag record (ROS 1) or ros2 bag record (ROS 2). "
        ),
    )
    parser.add_argument("--suffix", default="", help="Suffix before the process index.")
    args, additional_args = parser.parse_known_args()

    try:
        cache_path = get_cache_path()
        ros_config = get_ros_config()

        # Fetch available topics
        topics = fetch_topic_list(ros_config.topic_list_cmd)

        # Load cached selection
        cached_selection, cached_process_indices = load_cached_selection(
            cache_path, topics
        )

        # Select topics and parameter nodes interactively
        selected_topics, selected_nodes = select_recording(
            topics,
            cached_selection,
            cached_process_indices,
            nodes=fetch_node_list() if ros_config is ROS2_CONFIG else None,
        )

        if not selected_topics:
            sys.exit(0)

        # Save selection
        save_selection(cache_path, selected_topics)

        # Record bag
        record_bag(
            ros_config,
            selected_topics,
            additional_args,
            suffix=args.suffix,
            parameter_nodes=selected_nodes,
        )

    except KeyboardInterrupt:
        sys.exit(0)
