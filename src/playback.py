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

MIN_SECONDS_PER_ROW = 0.25  # fastest allowed playback
MAX_SECONDS_PER_ROW = 5.0
DEFAULT_SECONDS_PER_ROW = 1.0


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


def clamp_seconds_per_row(seconds: float) -> float:
    return min(max(seconds, MIN_SECONDS_PER_ROW), MAX_SECONDS_PER_ROW)


def tick_due(last_tick: float, now: float, seconds_per_row: float) -> bool:
    """True once a full row interval has passed since the last tick.

    A small tolerance (10 percent) absorbs timer jitter.
    """
    return now - last_tick >= 0.9 * clamp_seconds_per_row(seconds_per_row)
