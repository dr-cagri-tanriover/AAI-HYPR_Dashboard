"""HYPR press dashboard: load a CSV file and play it back row by row.

Run with:  uv run streamlit run src/app.py
"""

from __future__ import annotations

import time

import streamlit as st

import playback
import recorder
import visuals
from data_loader import TIME_COLUMN, ColumnSpec, PressData, ValidationError, load_press_csv
from playback import PlaybackState, Status

LARGE_FONT_CSS = """
<style>
html { font-size: 18px; }                       /* scales every rem-based Streamlit size */
.block-container { padding-top: 4rem; padding-bottom: 0.5rem; max-width: 100%; }
[data-testid="stVerticalBlock"] { gap: 0.6rem; }
.stButton button { font-size: 1.2rem; padding: 0.4rem 1.5rem; }
.match { font-size: 2.1rem; font-weight: 700; line-height: 1.2; }
.match small { font-size: 1.1rem; font-weight: 400; opacity: 0.75; }
/* Keep the progress bar blue: with a custom theme it would turn red, which reads as an alarm. */
[data-testid="stProgressBarTrack"] > div { background-color: #1c83e1; }
/* Line between the two rows of indicators; the bottom margin gives the second row some clearance. */
hr.indicator-separator { border: none; border-top: 3px solid #8a8f98; margin: 0.4rem 0 1.4rem 0; }
</style>
"""


VIEW_METERS = "meters"
VIEW_TRENDS = "trends"


# ---- helpers ---------------------------------------------------------------


def fmt(value: float, spec: ColumnSpec) -> str:
    return f"{value:.{spec.decimals}f}"


def reset_run() -> None:
    """Discard any partly recorded output and hide the match percentage."""
    press = st.session_state.press
    st.session_state.recorder = recorder.recorder_for(press) if press is not None else None
    st.session_state.match = None


def _set(new_state: PlaybackState) -> None:
    st.session_state.playback = new_state
    st.session_state.last_tick = time.monotonic()


def on_start() -> None:
    if st.session_state.playback.status is Status.IDLE:
        reset_run()  # a new run begins
    _set(playback.start(st.session_state.playback))


def on_pause() -> None:
    _set(playback.pause(st.session_state.playback))  # keeps the recording


def on_toggle_pause() -> None:
    """The Trends page's single button: pauses while playing, resumes while paused."""
    state = st.session_state.playback
    _set(playback.pause(state) if state.status is Status.PLAYING else playback.start(state))


def show_trends() -> None:
    st.session_state.view = VIEW_TRENDS  # playback keeps running; only the page changes


def show_meters() -> None:
    st.session_state.view = VIEW_METERS


def on_restart() -> None:
    reset_run()  # partial output is thrown away, the percentage is hidden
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
    st.session_state.view = VIEW_METERS  # a new file always opens on the meters
    if upload is not None:
        try:
            press = load_press_csv(upload)
        except ValidationError as exc:
            st.session_state.error = str(exc)
        else:
            st.session_state.press = press
            st.session_state.playback = playback.new_playback(press.n_rows)
    reset_run()


def record_displayed(press: PressData, state: PlaybackState, displayed: dict[str, str]) -> None:
    """Record the row just shown. After the last row, save the file and compare it with the source."""
    rec: recorder.DisplayRecorder = st.session_state.recorder
    rec.record(state.row, displayed)
    if state.status is Status.FINISHED and st.session_state.match is None and rec.rows:
        st.session_state.match = recorder.save_and_compare(rec, press, recorder.OUTPUT_PATH)


# ---- display ---------------------------------------------------------------

# Which readings sit on which row, left to right.
INDICATOR_ROWS = (
    ("Oil_Pressure", "Oil_Temperature", "Oil_Level"),
    ("Pump_Vibration", "Cycle_Time", "Filter_Pressure"),
)


def indicator_svg(name: str, value: float, spec: ColumnSpec) -> str:
    """The oil readings are dials, the others themed thermometers."""
    if name in visuals.DIAL_ACCENTS:
        return visuals.dial_svg(value, spec, visuals.SCALES[name])
    return visuals.thermometer_svg(value, spec, visuals.SCALES[name], visuals.THEMES[name])


def render_trends(press: PressData, state: PlaybackState) -> None:
    """Six line charts, three per row, of the rows shown so far (up to and including the current row)."""
    shown = press.frame.iloc[: state.row]
    times = shown[TIME_COLUMN].tolist()
    time_spec = press.columns[TIME_COLUMN]
    for names in INDICATOR_ROWS:
        for column, name in zip(st.columns(len(names)), names):
            svg = visuals.trend_svg(times, shown[name].tolist(), press.columns[name], time_spec)
            column.markdown(svg, unsafe_allow_html=True)


def render_meters(press: PressData, row) -> None:
    """Two rows of three equal columns (dials, then thermometers) with a separator line between them."""
    for number, names in enumerate(INDICATOR_ROWS):
        if number:
            st.markdown("<hr class='indicator-separator'>", unsafe_allow_html=True)
        for column, name in zip(st.columns(len(names)), names):
            column.markdown(
                indicator_svg(name, float(row[name]), press.columns[name]),
                unsafe_allow_html=True,  # st.html strips SVG, st.markdown keeps it
            )


def render_data(press: PressData, state: PlaybackState) -> None:
    """Progress, then either the meters or the trend charts for the current row."""
    if state.row == 0:
        st.info("Press Start to begin playback.")
        return

    row = press.frame.iloc[state.row - 1]
    displayed = {name: fmt(row[name], spec) for name, spec in press.columns.items()}
    time_spec = press.columns[TIME_COLUMN]
    # Record what this run of the script displays, whichever page is showing, so the recording
    # (and the match percentage after the last row) never depends on the page. After the last row
    # this also saves the file and works out the match, so the percentage can be shown in the same draw.
    record_displayed(press, state, displayed)

    left, right = st.columns([3, 2])
    left.markdown(
        f"#### Row {state.row} of {state.n_rows} &nbsp;·&nbsp; Sample time: {displayed[TIME_COLUMN]} {time_spec.unit} since the start"
    )
    match = st.session_state.match
    if match is not None:
        right.markdown(
            f"<div class='match'>Match with source file: {match.text} "
            f"<small>({match.matching} of {match.total} rows)</small></div>",
            unsafe_allow_html=True,
        )
    st.progress(state.progress)

    if st.session_state.view == VIEW_TRENDS:
        st.markdown("#### Reading trends")
        render_trends(press, state)
    else:
        render_meters(press, row)


def playback_view(press: PressData, speed: float) -> None:
    """Runs on a timer while playing. Advances at most one row per run."""
    state: PlaybackState = st.session_state.playback
    if state.status is Status.PLAYING and playback.tick_due(st.session_state.last_tick, time.monotonic(), speed):
        state = playback.tick(state)
        _set(state)
        if state.status is Status.FINISHED:
            st.rerun()  # full rerun so the buttons update (Restart becomes Replay)
    render_data(press, state)


# ---- page ------------------------------------------------------------------

st.set_page_config(page_title="HYPR Press Dashboard", layout="wide")
st.markdown(LARGE_FONT_CSS, unsafe_allow_html=True)
for key in ("press", "error", "playback", "recorder", "match"):
    st.session_state.setdefault(key, None)
st.session_state.setdefault("view", VIEW_METERS)
st.session_state.setdefault("last_tick", 0.0)

title, left, right = st.columns([3, 4, 3])
with title:
    st.markdown("## HYPR Press Dashboard")
with left:
    upload = st.file_uploader("Select a press data file (CSV)", type=["csv"])
with right:
    speed = st.slider(
        "Playback speed (1.0 = 1 row per second)",
        min_value=playback.MIN_SPEED,
        max_value=playback.MAX_SPEED,
        value=playback.DEFAULT_SPEED,
        step=0.25,
        help="Higher is faster, lower is slower. Rows always play one at a time, so none are skipped.",
    )

sync_with_upload(upload)
press: PressData | None = st.session_state.press
state: PlaybackState | None = st.session_state.playback

if st.session_state.error:
    st.error(st.session_state.error)

# Controls (disabled until a valid file is loaded)
loaded = state is not None
status = state.status if loaded else None
on_trends_page = st.session_state.view == VIEW_TRENDS and loaded and state.row > 0
b_start, b_pause, b_restart, b_trends, _ = st.columns([1, 1, 1, 1, 4])
b_start.button("Start", on_click=on_start, disabled=status not in (Status.IDLE, Status.PAUSED), width="stretch")
b_pause.button("Pause", on_click=on_pause, disabled=status is not Status.PLAYING, width="stretch")
b_restart.button(
    "Replay" if status is Status.FINISHED else "Restart",
    on_click=on_restart,
    disabled=status in (None, Status.IDLE),
    width="stretch",
)
# The Trends tab appears once a file is loaded and works once the meters are on screen (after Start).
b_trends.button(
    "Trends",
    on_click=show_trends,
    disabled=not loaded or state.row == 0 or on_trends_page,
    type="primary" if on_trends_page else "secondary",
    width="stretch",
)

# Buttons of the Trends page. They sit outside the playback fragment so a click redraws the whole
# page, which keeps them and the controls above in step.
if on_trends_page:
    b_back, b_toggle, _ = st.columns([2, 1, 5])
    b_back.button("View Meter Displays", on_click=show_meters, width="stretch")
    b_toggle.button(
        "Resume" if status is Status.PAUSED else "Pause",
        on_click=on_toggle_pause,
        disabled=status not in (Status.PLAYING, Status.PAUSED),
        width="stretch",
        key="trends_pause_resume",
    )

if not loaded:
    if not st.session_state.error:
        st.info("Choose a CSV file to begin.")
else:
    playing = state.status is Status.PLAYING
    run_every = playback.seconds_per_row(speed) / 2 if playing else None
    # Poll twice per row interval; tick_due() decides when a row actually advances.
    st.fragment(run_every=run_every)(playback_view)(press, speed)
