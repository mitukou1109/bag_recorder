"""Scrollable checkbox selection interface using bullet library."""

import os
import shutil
import signal
from collections.abc import Callable, Sequence
from enum import Enum, auto
from typing import Any, cast

import bullet.charDef as charDef
import bullet.colors as colors
import bullet.keyhandler as keyhandler
import bullet.utils as utils

# Constants
UP_INDICATOR = "↑ ↑ ↑"
DOWN_INDICATOR = "↓ ↓ ↓"
DEFAULT_PROCESS_INDEX = 1
UNASSIGNED_INDEX_LABEL = "-"


class Navigation(Enum):
    SWITCH_TAB = auto()


class CheckScroll:
    """Interactive scrollable checkbox list for terminal.

    Attributes:
        prompt: Prompt text to display
        choices: List of options
        checked: Boolean list of checked states
        check: Character to display for checked items
        align: Left padding
    """

    def __init__(
        self,
        *,
        prompt: str,
        choices: list[str],
        checked: Sequence[bool] | None = None,
        process_indices: Sequence[int | None] | None = None,
        check: str = "*",
        align: int = 1,
        show_process_indices: bool = True,
        tabbed: bool = False,
    ) -> None:
        """Initialize CheckScroll.

        Args:
            prompt: Prompt text to display
            choices: List of options
            checked: Initial checked states (defaults to all False)
            check: Character for checked items
            align: Left padding
            margin: Space between checkbox and text

        """
        self.show_process_indices = show_process_indices
        self.tabbed = tabbed
        self.prompt = prompt
        self.choices = choices
        self.checked = (
            list(checked)[: len(self.choices)]
            if checked is not None
            else [False] * len(self.choices)
        )
        self.checked.extend([False] * (len(self.choices) - len(self.checked)))
        self.pos = 0
        self.top = 0

        if process_indices is None:
            self.process_indices: list[int | None] = [
                DEFAULT_PROCESS_INDEX
            ] * len(self.choices)
        else:
            sanitized: list[int | None] = []
            for value in process_indices:
                if value is None:
                    sanitized.append(None)
                else:
                    sanitized.append(max(DEFAULT_PROCESS_INDEX, int(value)))
            self.process_indices = sanitized + [DEFAULT_PROCESS_INDEX] * (
                len(self.choices) - len(sanitized)
            )
            self.process_indices = self.process_indices[: len(self.choices)]
        self._normalize_indices_inplace()

        self.align = align
        self.check = check

    def _choice_label(self, idx: int) -> str:
        """Build the display label for a choice.

        Args:
            idx: Index of the choice

        Returns:
            Formatted label string
        """
        marker = UNASSIGNED_INDEX_LABEL
        if self.checked[idx]:
            marker = str(self.process_indices[idx]) if self.show_process_indices else self.check

        return f"[{marker}] {self.choices[idx]}"

    def _render(self) -> None:
        """Draw the visible rows without wrapping or scrolling the terminal."""
        try:
            columns, lines = os.get_terminal_size()
        except OSError:
            columns, lines = shutil.get_terminal_size()

        columns, lines = max(1, columns), max(1, lines)
        show_prompt = bool(self.prompt) and (lines > 1 or not self.choices)
        show_borders = lines >= 4
        reserved_rows = int(show_prompt) + (2 if show_borders else 0)
        height = min(len(self.choices), lines - reserved_rows)
        self.top = max(0, min(self.top, self.pos, len(self.choices) - height))
        if height and self.pos >= self.top + height:
            self.top = self.pos - height + 1

        indent = " " * min(self.align, max(0, columns - 12))
        rows = []
        if show_prompt:
            rows.append(self.prompt[:columns])
        if show_borders:
            rows.append((indent + UP_INDICATOR)[:columns] if self.top else "")

        bottom = self.top + height
        for idx in range(self.top, bottom):
            label = (indent + self._choice_label(idx))[:columns]
            if idx == self.pos:
                label = colors.REVERSE + label + colors.RESET
            rows.append(label)

        if show_borders:
            rows.append((indent + DOWN_INDICATOR)[:columns] if bottom < len(self.choices) else "")

        # Carriage returns cancel pending wrap when a row fills the last column.
        utils.forceWrite("\033[H\033[J" + "\r\n".join(rows) + "\r")

    @keyhandler.register(charDef.SPACE_CHAR)
    def toggle_row(self) -> None:
        """Toggle the checkbox state of the current row."""
        if not self.choices:
            return
        self.checked[self.pos] = not self.checked[self.pos]
        if self.checked[self.pos]:
            if self.process_indices[self.pos] is None:
                self.process_indices[self.pos] = DEFAULT_PROCESS_INDEX
        else:
            self.process_indices[self.pos] = None
        self._normalize_indices_inplace()
        self._render()

    @keyhandler.register(charDef.ARROW_LEFT_KEY)
    def decrease_process_index(self) -> None:
        """Decrease process index for the current checked row."""
        if not self.show_process_indices or not self.choices or not self.checked[self.pos]:
            return
        current_value = self.process_indices[self.pos]
        if current_value is None:
            return
        if current_value == DEFAULT_PROCESS_INDEX:
            return
        self.process_indices[self.pos] = current_value - 1
        self._normalize_indices_inplace()
        self._render()

    @keyhandler.register(charDef.ARROW_RIGHT_KEY)
    def increase_process_index(self) -> None:
        """Increase process index for the current checked row."""
        if not self.show_process_indices or not self.choices or not self.checked[self.pos]:
            return
        current_value = self.process_indices[self.pos]
        if current_value is None:
            current_value = DEFAULT_PROCESS_INDEX
        max_index = self._max_index()
        if current_value >= max_index:
            return
        self.process_indices[self.pos] = current_value + 1
        self._normalize_indices_inplace()
        self._render()

    @keyhandler.register(charDef.ARROW_UP_KEY)
    def move_up(self) -> None:
        """Move selection up, scrolling if necessary."""
        if self.pos > 0:
            self.pos -= 1
            self._render()

    @keyhandler.register(charDef.ARROW_DOWN_KEY)
    def move_down(self) -> None:
        """Move selection down, scrolling if necessary."""
        if self.pos + 1 < len(self.choices):
            self.pos += 1
            self._render()

    @keyhandler.register(charDef.NEWLINE_KEY)
    def accept(self) -> list[tuple[str, int]]:
        """Accept selection and return checked choices."""
        return self.selections()

    def selections(self) -> list[tuple[str, int]]:
        """Return the current checked choices."""
        selections: list[tuple[str, int]] = []
        for choice, process_index, is_checked in zip(
            self.choices, self.process_indices, self.checked
        ):
            if is_checked and process_index is not None:
                selections.append((choice, process_index))
        return selections

    @keyhandler.register(charDef.INTERRUPT_KEY)
    def interrupt(self) -> None:
        """Handle keyboard interrupt (Ctrl+C)."""
        raise KeyboardInterrupt

    @keyhandler.register(charDef.TAB_KEY)
    def switch_tab(self) -> Navigation | None:
        """Return control to the tab selector."""
        if not self.tabbed:
            return None

        return Navigation.SWITCH_TAB

    def launch(self) -> list[tuple[str, int]] | Navigation:
        """Launch the interactive selection UI.

        Returns:
            List of selected choices
        """
        handle_input = cast(Callable[[], Any | None], getattr(self, "handle_input"))
        previous_handler = signal.signal(signal.SIGWINCH, self._handle_window_change)
        try:
            self._render()
            while True:
                result = handle_input()
                if result is not None:
                    return cast(list[tuple[str, int]] | Navigation, result)
        finally:
            signal.signal(signal.SIGWINCH, previous_handler)

    def _handle_window_change(self, *_) -> None:
        self._render()

    def _max_index(self) -> int:
        """Return the maximum allowed process index."""
        return sum(self.checked)

    def _normalize_indices_inplace(self) -> None:
        """Normalize indices to be contiguous without touching the UI."""
        for i, checked in enumerate(self.checked):
            if not checked:
                self.process_indices[i] = None
            elif self.process_indices[i] is None:
                self.process_indices[i] = DEFAULT_PROCESS_INDEX

        checked_indices: set[int] = set()
        for i, checked in enumerate(self.checked):
            process_index = self.process_indices[i]
            if checked and process_index is not None:
                checked_indices.add(process_index)
        if not checked_indices:
            return

        mapping = {old: new for new, old in enumerate(sorted(checked_indices), start=1)}
        for i, checked in enumerate(self.checked):
            process_index = self.process_indices[i]
            if checked and process_index is not None:
                self.process_indices[i] = mapping[process_index]


CheckScroll = cast(type[CheckScroll], keyhandler.init(CheckScroll))
