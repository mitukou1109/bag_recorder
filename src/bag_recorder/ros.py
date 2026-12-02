"""ROS-related functionality for bag recorder."""

import os
import signal
import subprocess
import sys
import termios
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

# Constants
EXCLUDED_TOPICS = [
    "/rosout",
    "/rosout_agg",
    "/parameter_events",
]
ROS_VERSION_ENV = "ROS_VERSION"
ROS2_VERSION_VALUE = "2"
SHUTDOWN_TIMEOUT_SECONDS = 5
PARAM_DUMP_TIMEOUT_SECONDS = 10
BAG_START_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class RosConfig:
    """ROS command and naming configuration."""

    topic_list_cmd: List[str]
    bag_record_cmd: List[str]
    output_flag: str
    timestamp_format: str
    default_name_template: str


@dataclass(frozen=True)
class BagNameConfig:
    """Output name components shared by recording processes."""

    output_name: str | None
    timestamp: str
    suffix: str = ""


ROS1_CONFIG = RosConfig(
    topic_list_cmd=["rostopic", "list"],
    bag_record_cmd=["rosbag", "record"],
    output_flag="-O",
    timestamp_format="%Y-%m-%d-%H-%M-%S",
    default_name_template="{timestamp}-{index}.bag",
)

ROS2_CONFIG = RosConfig(
    topic_list_cmd=["ros2", "topic", "list"],
    bag_record_cmd=["ros2", "bag", "record"],
    output_flag="-o",
    timestamp_format="%Y_%m_%d-%H_%M_%S",
    default_name_template="rosbag2_{timestamp}-{index}",
)


def get_ros_config() -> RosConfig:
    """Get ROS configuration based on ROS version."""
    if os.getenv(ROS_VERSION_ENV) == ROS2_VERSION_VALUE:
        return ROS2_CONFIG
    return ROS1_CONFIG


def fetch_topic_list(command: List[str]) -> List[str]:
    """Fetch available ROS topics.

    Args:
        command: Command to list topics

    Returns:
        List of topic names excluding predefined topics

    Raises:
        SystemExit: If command fails or no topics available
    """
    result = subprocess.run(command, capture_output=True, text=True)

    if result.stderr:
        print(f"Error fetching topics: {result.stderr}", file=sys.stderr)
        sys.exit(1)

    topics = [
        topic
        for topic in result.stdout.rstrip("\r\n").split("\n")
        if topic and topic not in EXCLUDED_TOPICS
    ]

    if not topics:
        print("No topics available to record")
        sys.exit(1)

    return topics


def fetch_node_list() -> list[str]:
    """Fetch the ROS 2 node names available for parameter recording."""
    result = subprocess.run(["ros2", "node", "list"], capture_output=True, text=True)

    if result.returncode:
        print(f"Error fetching nodes: {result.stderr.strip()}", file=sys.stderr)
        return []

    return sorted(set(result.stdout.split()))


def _dump_node_parameters(node: str, destination: Path) -> None:
    """Write the YAML returned by ROS 2 for one node."""
    try:
        result = subprocess.run(
            ["ros2", "param", "dump", node],
            capture_output=True,
            text=True,
            timeout=PARAM_DUMP_TIMEOUT_SECONDS,
        )
        if result.returncode or not result.stdout.strip():
            reason = result.stderr.strip() or "no YAML returned"
            print(f"Error dumping parameters for {node}: {reason}", file=sys.stderr)
            return

        with destination.open("x") as output:
            output.write(result.stdout)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Error dumping parameters for {node}: {error}", file=sys.stderr)


def _dump_bag_parameters(
    process: subprocess.Popen, bag_dir: Path, nodes: Sequence[str]
) -> None:
    """Wait for rosbag2 to create its output directory, then dump parameters."""
    deadline = time.monotonic() + BAG_START_TIMEOUT_SECONDS
    while not bag_dir.is_dir():
        if process.poll() is not None or time.monotonic() >= deadline:
            print(f"Bag directory unavailable for parameter dumps: {bag_dir}", file=sys.stderr)
            return
        time.sleep(0.05)

    for node in nodes:
        filename = node.lstrip("/").replace("/", "__") + ".yaml"
        if filename == "metadata.yaml":
            print(f"Cannot dump parameters for {node}: {filename} is reserved", file=sys.stderr)
            continue

        _dump_node_parameters(node, bag_dir / filename)


def record_bag(
    config: RosConfig,
    selections: List[Tuple[str, int]],
    additional_args: List[str],
    *,
    suffix: str = "",
    parameter_nodes: Sequence[str] = (),
) -> None:
    """Start ROS bag recording.

    Args:
        config: ROS command and naming configuration
        selections: Topics with their assigned process index
        additional_args: Additional command line arguments
        suffix: Text inserted before the process index
        parameter_nodes: ROS 2 nodes to dump at recording start
    """
    if not selections:
        return

    grouped_topics: Dict[int, List[str]] = {}
    for topic, process_index in selections:
        grouped_topics.setdefault(process_index, []).append(topic)

    additional_args = list(additional_args)
    naming = BagNameConfig(
        output_name=_extract_output_name(additional_args, config),
        timestamp=time.strftime(config.timestamp_format),
        suffix=suffix,
    )

    processes = []
    first_bag = None
    dump_parameters = config is ROS2_CONFIG and bool(parameter_nodes)

    tty_state = None
    if sys.stdin.isatty():
        try:
            tty_state = termios.tcgetattr(sys.stdin.fileno())
        except termios.error:
            pass

    try:
        for process_index in sorted(grouped_topics):
            topics = grouped_topics[process_index]
            output_args = _build_output_args(config, naming, process_index)
            if dump_parameters and not processes:
                first_bag = Path(output_args[1])
                if first_bag.exists():
                    print(f"Bag output already exists: {first_bag}", file=sys.stderr)
                    return

            processes.append(
                subprocess.Popen(
                    config.bag_record_cmd + output_args + topics + additional_args,
                    start_new_session=True,
                )
            )

        if first_bag is not None:
            _dump_bag_parameters(processes[0], first_bag, parameter_nodes)

        for process in processes:
            process.wait()
    except KeyboardInterrupt:
        _shutdown_processes(processes)
    except OSError:
        _shutdown_processes(processes)
        raise
    finally:
        if tty_state is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, tty_state)


def _extract_output_name(args: List[str], config: RosConfig) -> str | None:
    """Remove output options and return the last supplied name."""
    flags = {config.output_flag}
    if config is ROS2_CONFIG:
        flags.add("--output")

    name = None
    index = 0
    while index < len(args):
        flag, separator, value = args[index].partition("=")
        if flag not in flags:
            index += 1
        elif separator:
            name = value
            del args[index]
        elif index + 1 < len(args):
            name = args[index + 1]
            del args[index:index + 2]
        else:
            break

    return name


def _build_output_args(
    config: RosConfig,
    naming: BagNameConfig,
    process_index: int,
) -> List[str]:
    """Build output args that guarantee unique bag names."""
    index = f"{naming.suffix}-{process_index}" if naming.suffix else str(process_index)

    if naming.output_name:
        name = f"{naming.output_name}-{index}"
    else:
        name = config.default_name_template.format(
            timestamp=naming.timestamp, index=index
        )
    return [config.output_flag, name]


def _shutdown_processes(processes: List[subprocess.Popen]) -> None:
    """Gracefully stop bag processes after Ctrl+C."""
    for process in processes:
        _send_sigint(process)

    for process in processes:
        try:
            process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()


def _send_sigint(process: subprocess.Popen) -> None:
    """Send SIGINT to the process group if available."""
    try:
        os.killpg(process.pid, signal.SIGINT)
    except ProcessLookupError:
        return
    except OSError:
        process.send_signal(signal.SIGINT)
