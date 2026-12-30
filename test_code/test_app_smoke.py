"""Tests of the Streamlit page. AppTest cannot upload files, so the state a loaded file would
produce is put into session state directly."""

import pytest
from streamlit.testing.v1 import AppTest

import playback
import recorder
from conftest import ROOT, SAMPLE_CSV
from data_loader import EXPECTED_COLUMNS, load_press_csv
from playback import PlaybackState, Status

APP = str(ROOT / "src" / "app.py")


@pytest.fixture
def press():
    return load_press_csv(SAMPLE_CSV)


@pytest.fixture
def out_path(tmp_path, monkeypatch):
    path = tmp_path / "temp" / "last_displayed_SDR_file.csv"
    monkeypatch.setattr(recorder, "OUTPUT_PATH", path)
    return path


def displayed(press, number):
    row = press.frame.iloc[number - 1]
    return {name: f"{row[name]:.{press.columns[name].decimals}f}" for name in EXPECTED_COLUMNS}


def make_app(press, row, status, recorded=None, skip=(), view="meters"):
    """An app that already has `press` loaded and has displayed rows 1..recorded (default row - 1)."""
    at = AppTest.from_file(APP, default_timeout=30)
    rec = recorder.recorder_for(press)
    for number in range(1, (row - 1 if recorded is None else recorded) + 1):
        if number not in skip:
            rec.record(number, displayed(press, number))
    at.session_state["press"] = press
    at.session_state["loaded_file_id"] = None  # keep the preset state (no upload to sync with)
    at.session_state["playback"] = PlaybackState(n_rows=press.n_rows, row=row, status=status)
    at.session_state["recorder"] = rec
    at.session_state["match"] = None
    at.session_state["view"] = view
    return at


def match_texts(at):
    return [m.value for m in at.markdown if "Match with source file" in m.value]


def button(at, label):
    return next(b for b in at.button if b.label == label)


# ---- before a file is chosen -----------------------------------------------


def test_no_file_shows_prompt_and_disables_playback():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Choose a CSV file" in i.value for i in at.info)
    buttons = {b.label: b for b in at.button}
    assert set(buttons) == {"Start", "Pause", "Restart", "Trends"}
    assert all(b.disabled for b in buttons.values())
    assert not at.dataframe and not at.metric  # no history table, no readings
    assert not match_texts(at)


# ---- layout ----------------------------------------------------------------


def test_indicators_are_in_two_rows_of_three_with_a_separator_between(press, out_path):
    at = make_app(press, row=5, status=Status.PAUSED).run()
    assert not at.exception
    kinds = []
    for block in (m.value for m in at.markdown):
        if block.startswith("<svg"):
            kinds.append(block.partition('aria-label="')[2].split(" ")[0])
        elif block.startswith("<hr class='indicator-separator'>"):
            kinds.append("separator")
    assert kinds[:7] == [
        "Oil_Pressure", "Oil_Temperature", "Oil_Level",
        "separator",
        "Pump_Vibration", "Cycle_Time", "Filter_Pressure",
    ]
    assert [len(c.children) for c in at.columns if any("<svg" in m.value for m in c.markdown)] == [1] * 6


def trend_blocks(at):
    return [m.value for m in at.markdown if m.value.startswith("<svg") and " trend," in m.value]


def test_meter_page_has_the_meters_and_no_trend_charts(press, out_path):
    at = make_app(press, row=5, status=Status.PAUSED).run()
    assert not at.exception
    assert trend_blocks(at) == []
    assert not any("Reading trends" in m.value for m in at.markdown)
    assert [b.label for b in at.button] == ["Start", "Pause", "Restart", "Trends"]


def test_trend_page_shows_six_charts_in_a_3_by_2_grid_and_no_meters(press, out_path):
    at = make_app(press, row=5, status=Status.PAUSED, view="trends").run()
    assert not at.exception
    blocks = [m.value for m in at.markdown if m.value.startswith("<svg")]
    assert len(blocks) == 6 and all(" trend," in b for b in blocks)
    assert not any(m.value.startswith("<hr") for m in at.markdown)
    trend_columns = [c for c in at.columns if any(" trend," in m.value for m in c.markdown)]
    assert len(trend_columns) == 6
    # Two rows of three: the first three charts are the first row.
    assert [b.partition('aria-label="')[2].split(" ")[0] for b in trend_blocks(at)] == [
        "Oil_Pressure", "Oil_Temperature", "Oil_Level", "Pump_Vibration", "Cycle_Time", "Filter_Pressure",
    ]
    assert [b.label for b in at.button] == ["Start", "Pause", "Restart", "Trends", "View Meter Displays", "Resume"]


def test_trend_charts_grow_with_playback_and_show_only_displayed_rows(press, out_path):
    for row in (1, 5, 20, 49):
        at = make_app(press, row=row, status=Status.PAUSED, view="trends").run()
        assert not at.exception
        assert len(trend_blocks(at)) == 6
        for block in trend_blocks(at):
            assert block.count('class="marker"') == row
            assert f"{row} samples" in block
            assert block.count('class="ref-line"') == 3


def test_no_trend_charts_before_the_first_row(press, out_path):
    at = make_app(press, row=0, status=Status.IDLE, recorded=0).run()
    assert not at.exception and trend_blocks(at) == []
    assert button(at, "Trends").disabled  # nothing to show until Start is pressed


def test_trends_tab_is_enabled_once_the_meters_are_visible(press, out_path):
    at = make_app(press, row=5, status=Status.PLAYING).run()
    assert not button(at, "Trends").disabled
    button(at, "Trends").click().run()
    assert at.session_state["view"] == "trends"
    assert len(trend_blocks(at)) == 6
    # Switching pages leaves playback running.
    assert at.session_state["playback"].status is Status.PLAYING


def test_view_meter_displays_returns_to_the_meters_without_changing_playback(press, out_path):
    at = make_app(press, row=5, status=Status.PLAYING, view="trends").run()
    before = at.session_state["playback"]
    button(at, "View Meter Displays").click().run()
    assert at.session_state["view"] == "meters"
    assert trend_blocks(at) == [] and not button(at, "Trends").disabled
    assert at.session_state["playback"].status is before.status


def test_trend_page_pause_button_pauses_then_resumes_in_step_with_the_top_buttons(press, out_path):
    at = make_app(press, row=20, status=Status.PLAYING, view="trends").run()
    assert button(at, "Pause").disabled is False
    assert [b.label for b in at.button if b.key == "trends_pause_resume"] == ["Pause"]
    at.button(key="trends_pause_resume").click().run()
    assert at.session_state["playback"].status is Status.PAUSED
    assert at.button(key="trends_pause_resume").label == "Resume"
    assert button(at, "Start").disabled is False  # the top buttons followed
    assert len(at.session_state["recorder"].rows) == 20  # pausing keeps the recording
    at.button(key="trends_pause_resume").click().run()
    assert at.session_state["playback"].status is Status.PLAYING
    assert at.button(key="trends_pause_resume").label == "Pause"


def test_top_pause_and_start_update_the_trend_page_button(press, out_path):
    at = make_app(press, row=20, status=Status.PLAYING, view="trends").run()
    button(at, "Pause").click().run()  # the existing Pause button
    assert at.button(key="trends_pause_resume").label == "Resume"
    button(at, "Start").click().run()  # the existing way to resume
    assert at.button(key="trends_pause_resume").label == "Pause"
    assert at.session_state["playback"].status is Status.PLAYING


def test_recording_continues_on_the_trend_page_and_the_match_is_shown(press, out_path):
    at = make_app(press, row=49, status=Status.FINISHED, view="trends").run()
    assert not at.exception
    assert any("100.0%" in t for t in match_texts(at))
    assert out_path.read_bytes() == SAMPLE_CSV.read_bytes()
    assert at.button(key="trends_pause_resume").disabled  # nothing left to pause


def test_range_tags_appear_next_to_exactly_the_meters_that_are_out_of_range(press, out_path):
    from visuals import ABOVE_MAX, BELOW_MIN, range_tag

    seen = set()
    for number in range(1, press.n_rows + 1):
        row = press.frame.iloc[number - 1]
        expected = {
            name: range_tag(float(row[name]), spec.limits, spec.decimals)
            for name, spec in press.columns.items()
            if name != "Sample_Time"
        }
        at = make_app(press, row=number, status=Status.PAUSED).run()
        assert not at.exception
        shown = {}
        for block in (m.value for m in at.markdown if m.value.startswith("<svg") and " trend," not in m.value):
            name = block.partition('aria-label="')[2].split(" ")[0]
            shown[name] = ABOVE_MAX if f">{ABOVE_MAX}<" in block else BELOW_MIN if f">{BELOW_MIN}<" in block else None
        assert shown == expected
        seen.update(t for t in expected.values() if t)
    assert seen == {ABOVE_MAX, BELOW_MIN}  # the sample file exercises both tags


# ---- saving and the match percentage ----------------------------------------


def test_full_playback_saves_the_file_and_shows_100_percent(press, out_path):
    at = make_app(press, row=49, status=Status.FINISHED).run()  # the last row is displayed by this run
    assert not at.exception
    assert any("Match with source file: 100.0%" in t and "49 of 49" in t for t in match_texts(at))
    assert out_path.read_bytes() == SAMPLE_CSV.read_bytes()
    assert button(at, "Replay") is not None


def test_no_history_table_is_shown_while_playing(press, out_path):
    at = make_app(press, row=5, status=Status.PAUSED).run()
    assert not at.exception and not at.dataframe


def test_percentage_is_hidden_and_nothing_is_written_before_the_last_row(press, out_path):
    at = make_app(press, row=20, status=Status.PAUSED).run()
    assert not at.exception
    assert match_texts(at) == []
    assert not out_path.exists()


def test_pause_does_not_discard_the_recording(press, out_path):
    at = make_app(press, row=20, status=Status.PLAYING).run()
    button(at, "Pause").click().run()
    rec = at.session_state["recorder"]
    assert len(rec.rows) == 20  # rows 1..19 plus the row just displayed
    assert at.session_state["playback"].status is Status.PAUSED


def test_skipped_row_gives_less_than_100_percent_and_is_shown(press, out_path):
    at = make_app(press, row=49, status=Status.FINISHED, recorded=48, skip={10}).run()
    texts = match_texts(at)
    assert len(texts) == 1 and "100.0%" not in texts[0]
    assert out_path.exists()


def test_second_full_run_overwrites_the_old_file(press, out_path):
    out_path.parent.mkdir(parents=True)
    out_path.write_bytes(b"old contents")
    make_app(press, row=49, status=Status.FINISHED).run()
    assert out_path.read_bytes() == SAMPLE_CSV.read_bytes()


# ---- restart and new file ---------------------------------------------------


def test_restart_midway_discards_partial_output_and_writes_nothing(press, out_path):
    at = make_app(press, row=20, status=Status.PAUSED).run()
    button(at, "Restart").click().run()
    rec = at.session_state["recorder"]
    assert [r[0] for r in rec.rows] == ["0"]  # only row 1 of the new run
    assert at.session_state["playback"].row == 1
    assert match_texts(at) == [] and not out_path.exists()


def test_restart_after_a_full_run_hides_the_percentage(press, out_path):
    at = make_app(press, row=49, status=Status.FINISHED).run()
    assert match_texts(at)
    button(at, "Replay").click().run()
    assert match_texts(at) == []
    assert at.session_state["match"] is None
    assert len(at.session_state["recorder"].rows) == 1


def test_start_from_idle_begins_with_an_empty_recording(press, out_path):
    at = make_app(press, row=0, status=Status.IDLE, recorded=0).run()
    button(at, "Start").click().run()
    assert at.session_state["playback"].row == 1
    assert [r[0] for r in at.session_state["recorder"].rows] == ["0"]
