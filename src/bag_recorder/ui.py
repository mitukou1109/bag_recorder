"""User interface management for bag recorder."""

import sys
import termios

import bullet.cursor as cursor
import bullet.utils as utils

from bag_recorder.check_scroll import CheckScroll, Navigation


def select_recording(
    topics: list[str],
    cached_selection: list[bool] | None,
    cached_process_indices: list[int] | None,
    *,
    nodes: list[str] | None = None,
) -> tuple[list[tuple[str, int]], list[str]]:
    """Select topics and, for ROS 2, nodes in separate tabs."""
    topic_tab = CheckScroll(
        prompt=(
            "Choose topics to record:" if nodes is None
            else "[Topics] (Tab to Parameters)"
        ),
        choices=topics,
        checked=cached_selection,
        process_indices=cached_process_indices,
        tabbed=nodes is not None,
    )
    tabs = [topic_tab]
    if nodes is not None:
        tabs.append(
            CheckScroll(
                prompt="[Parameters] (Tab to Topics)"
                + ("" if nodes else "  No nodes available"),
                choices=nodes,
                show_process_indices=False,
                tabbed=True,
            )
        )

    tty_state = None
    if sys.stdin.isatty():
        try:
            tty_state = termios.tcgetattr(sys.stdin.fileno())
        except termios.error:
            tty_state = None

    active = 0
    utils.forceWrite("\033[?1049h")
    try:
        with cursor.hide():
            while tabs[active].launch() is Navigation.SWITCH_TAB:
                active = 1 - active

        selected_nodes = [node for node, _ in tabs[1].selections()] if nodes else []
        return topic_tab.selections(), selected_nodes
    finally:
        utils.forceWrite("\033[?1049l")
        if tty_state is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, tty_state)
