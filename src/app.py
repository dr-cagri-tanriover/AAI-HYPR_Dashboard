"""HYPR press dashboard: F01, load a CSV file and play it back row by row.

Run with:  streamlit run src/app.py
"""

from __future__ import annotations

import time

import streamlit as st

import playback
from data_loader import READING_COLUMNS, TIME_COLUMN, ColumnSpec, PressData, ValidationError, load_press_csv
from playback import PlaybackState, Status

LARGE_FONT_CSS = """
<style>
html { font-size: 20px; }                       /* scales every rem-based Streamlit size */
.block-container { padding-top: 2rem; max-width: 100%; }
[data-testid="stMetricValue"] { font-size: 2.6rem; }
[data-testid="stMetricLabel"] p { font-size: 1.1rem; }
.stButton button { font-size: 1.2rem; padding: 0.5rem 1.5rem; }
.limits { font-size: 0.9rem; opacity: 0.7; margin-top: -0.6rem; }
</style>
"""


# ---- helpers ---------------------------------------------------------------


def label(spec: ColumnSpec) -> str:
    return f"{spec.name.replace('_', ' ')} ({spec.unit})"


def fmt(value: float, spec: ColumnSpec) -> str:
    return f"{value:.{spec.decimals}f}"


def _set(new_state: PlaybackState) -> None:
    st.session_state.playback = new_state
    st.session_state.last_tick = time.monotonic()


def on_start() -> None:
    _set(playback.start(st.session_state.playback))


def on_pause() -> None:
    _set(playback.pause(st.session_state.playback))


def on_restart() -> None:
    _set(playback.restart(st.session_state.playback))


def sync_with_upload(upload) -> None:
    """Choosing a different file (or clearing it) stops playback and resets everything."""
    file_id = upload.file_id if upload is not None else None
    if file_id == st.session_state.get("loaded_file_id", "unset"):
        return
    st.session_state.loaded_file_id = file_id
    st.session_state.press = None
    st.session_state.error = None
    st.session_state.playback = None
    if upload is None:
        return
    try:
        press = load_press_csv(upload)
    except ValidationError as exc:
        st.session_state.error = str(exc)
        return
    st.session_state.press = press
    st.session_state.playback = playback.new_playback(press.n_rows)


# ---- display ---------------------------------------------------------------


def render_data(press: PressData, state: PlaybackState) -> None:
    """Progress, current readings and history up to the current row."""
    if state.row == 0:
        st.info("Press Start to begin playback.")
        return

    frame = press.frame.iloc[: state.row]
    current = frame.iloc[-1]
    time_spec = press.columns[TIME_COLUMN]

    st.progress(state.progress, text=f"Row {state.row} of {state.n_rows}")
    st.markdown(f"### Sample time: {fmt(current[TIME_COLUMN], time_spec)} {time_spec.unit} since the start")

    tiles = st.columns(len(READING_COLUMNS))
    for tile, name in zip(tiles, READING_COLUMNS):
        spec = press.columns[name]
        limits = spec.limits
        with tile:
            st.metric(label(spec), fmt(current[name], spec))
            st.markdown(
                f"<div class='limits'>Min {limits.minimum:g} · Typ {limits.typical:g} · Max {limits.maximum:g}</div>",
                unsafe_allow_html=True,
            )

    st.subheader("History (newest first)")
    st.dataframe(
        frame.iloc[::-1],
        hide_index=True,
        width="stretch",
        height=420,
        column_config={
            name: st.column_config.NumberColumn(label(spec), format=f"%.{spec.decimals}f")
            for name, spec in press.columns.items()
        },
    )


def playback_view(press: PressData, seconds_per_row: float) -> None:
    """Runs on a timer while playing. Advances at most one row per run."""
    state: PlaybackState = st.session_state.playback
    if state.status is Status.PLAYING and playback.tick_due(st.session_state.last_tick, time.monotonic(), seconds_per_row):
        state = playback.tick(state)
        _set(state)
        if state.status is Status.FINISHED:
            st.rerun()  # full rerun so the buttons update (Restart becomes Replay)
    render_data(press, state)


# ---- page ------------------------------------------------------------------

st.set_page_config(page_title="HYPR Press Dashboard", layout="wide")
st.markdown(LARGE_FONT_CSS, unsafe_allow_html=True)
st.title("HYPR Press Dashboard")

for key in ("press", "error", "playback"):
    st.session_state.setdefault(key, None)
st.session_state.setdefault("last_tick", 0.0)

left, right = st.columns([3, 2])
with left:
    upload = st.file_uploader("Select a press data file (CSV)", type=["csv"])
with right:
    seconds_per_row = st.slider(
        "Playback speed: seconds per row",
        min_value=playback.MIN_SECONDS_PER_ROW,
        max_value=playback.MAX_SECONDS_PER_ROW,
        value=playback.DEFAULT_SECONDS_PER_ROW,
        step=0.25,
        help="Rows always play one at a time, so none are skipped.",
    )

sync_with_upload(upload)
press: PressData | None = st.session_state.press
state: PlaybackState | None = st.session_state.playback

if st.session_state.error:
    st.error(st.session_state.error)

# Controls (disabled until a valid file is loaded)
loaded = state is not None
status = state.status if loaded else None
b_start, b_pause, b_restart, _ = st.columns([1, 1, 1, 5])
b_start.button(
    "Start", on_click=on_start, disabled=status not in (Status.IDLE, Status.PAUSED), width="stretch"
)
b_pause.button("Pause", on_click=on_pause, disabled=status is not Status.PLAYING, width="stretch")
b_restart.button(
    "Replay" if status is Status.FINISHED else "Restart",
    on_click=on_restart,
    disabled=status in (None, Status.IDLE),
    width="stretch",
)

if not loaded:
    if not st.session_state.error:
        st.info("Choose a CSV file to begin.")
else:
    playing = state.status is Status.PLAYING
    run_every = playback.clamp_seconds_per_row(seconds_per_row) / 2 if playing else None
    # Poll twice per row interval; tick_due() decides when a row actually advances.
    st.fragment(run_every=run_every)(playback_view)(press, seconds_per_row)
