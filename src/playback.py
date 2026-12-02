"""Playback state for the press dashboard (feature F01).

Pure functions on an immutable state; no Streamlit code. ``row`` is the
1-based number of the row currently shown (0 before a run has started), so
the rows to display are always ``frame.iloc[:row]``.

Rows can only advance one at a time via :func:`tick`, so no row is ever
skipped, however slowly the UI redraws.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

# Playback speed is a multiplier: 1.0 = one row per second, 2.0 = two rows per
# second, 0.5 = one row every two seconds. The cap keeps rows from being skipped.
MIN_SPEED = 0.25
MAX_SPEED = 5.0
DEFAULT_SPEED = 1.0


class Status(Enum):
    IDLE = "idle"  # file loaded, run not started
    PLAYING = "playing"
    PAUSED = "paused"
    FINISHED = "finished"  # last row reached; history kept


@dataclass(frozen=True)
class PlaybackState:
    n_rows: int
    row: int = 0
    status: Status = Status.IDLE

    @property
    def progress(self) -> float:
        return self.row / self.n_rows if self.n_rows else 0.0


def new_playback(n_rows: int) -> PlaybackState:
    if n_rows < 1:
        raise ValueError("Playback needs at least one row.")
    return PlaybackState(n_rows=n_rows)


def _at_row(state: PlaybackState, row: int) -> PlaybackState:
    status = Status.FINISHED if row >= state.n_rows else Status.PLAYING
    return replace(state, row=row, status=status)


def start(state: PlaybackState) -> PlaybackState:
    """Begin a run (row 1) from idle, or resume from pause. Otherwise unchanged."""
    if state.status is Status.IDLE:
        return _at_row(state, 1)
    if state.status is Status.PAUSED:
        return replace(state, status=Status.PLAYING)
    return state


def pause(state: PlaybackState) -> PlaybackState:
    if state.status is Status.PLAYING:
        return replace(state, status=Status.PAUSED)
    return state


def restart(state: PlaybackState) -> PlaybackState:
    """Go back to row 1 and play again (also used for Replay after the last row)."""
    return _at_row(state, 1)


def tick(state: PlaybackState) -> PlaybackState:
    """Advance by exactly one row if playing; finish on the last row."""
    if state.status is not Status.PLAYING:
        return state
    return _at_row(state, state.row + 1)


def clamp_speed(speed: float) -> float:
    return min(max(speed, MIN_SPEED), MAX_SPEED)


def seconds_per_row(speed: float) -> float:
    """Time between rows for a speed multiplier (1.0 gives 1 second)."""
    return 1.0 / clamp_speed(speed)


def tick_due(last_tick: float, now: float, speed: float) -> bool:
    """True once a full row interval has passed since the last tick.

    A small tolerance (10 percent) absorbs timer jitter.
    """
    return now - last_tick >= 0.9 * seconds_per_row(speed)
