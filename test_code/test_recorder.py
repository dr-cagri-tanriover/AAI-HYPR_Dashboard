import pytest

from conftest import SAMPLE_CSV
from data_loader import EXPECTED_COLUMNS, load_press_csv
from recorder import (
    OUTPUT_FILE_NAME,
    OUTPUT_PATH,
    MatchResult,
    compare_with_source,
    recorder_for,
    save_and_compare,
)


@pytest.fixture(scope="module")
def source():
    return load_press_csv(SAMPLE_CSV)


def displayed(source, index):
    """The text the dashboard shows for row `index` (0-based): values at their data decimals."""
    row = source.frame.iloc[index]
    return {name: f"{row[name]:.{source.columns[name].decimals}f}" for name in EXPECTED_COLUMNS}


def play(source, rows=None, skip=()):
    """Record rows 1..N (or the first `rows`), leaving out 1-based row numbers in `skip`."""
    recorder = recorder_for(source)
    for number in range(1, (rows or source.n_rows) + 1):
        if number not in skip:
            recorder.record(number, displayed(source, number - 1))
    return recorder


def test_output_location_is_temp_folder_at_project_root():
    assert OUTPUT_PATH.name == OUTPUT_FILE_NAME == "last_displayed_SDR_file.csv"
    assert OUTPUT_PATH.parent.name == "temp"
    assert (OUTPUT_PATH.parent.parent / "src").is_dir()  # the project root


def test_recording_builds_rows_from_displayed_text(source):
    recorder = play(source, rows=3)
    assert recorder.rows[0] == ("0", "159.6", "46.9", "1.79", "30.2", "80.0", "1.11")
    assert len(recorder.rows) == 3


def test_redrawing_the_same_row_does_not_duplicate_it(source):
    recorder = recorder_for(source)
    recorder.record(1, displayed(source, 0))
    recorder.record(1, displayed(source, 0))  # e.g. slider moved or pause
    assert len(recorder.rows) == 1


def test_reset_discards_everything(source):
    recorder = play(source, rows=10)
    recorder.reset()
    assert recorder.rows == []
    recorder.record(1, displayed(source, 0))  # a new run starts again at row 1
    assert len(recorder.rows) == 1


def test_csv_is_byte_identical_to_the_source_file(source):
    assert play(source).to_csv_bytes() == SAMPLE_CSV.read_bytes()


def test_csv_format_bom_crlf_header_and_comma():
    data = play(load_press_csv(SAMPLE_CSV), rows=2).to_csv_bytes()
    assert data.startswith(b"\xef\xbb\xbfSample_Time-(min),Oil_Pressure-(bar)-[140;160;180],")
    assert data.endswith(b"\r\n") and b"\n" not in data.replace(b"\r\n", b"")
    assert data.count(b"\r\n") == 3  # header + 2 rows


def test_full_playback_matches_100_percent(source, tmp_path):
    result = save_and_compare(play(source), source, tmp_path / "out.csv")
    assert result == MatchResult(49, 49)
    assert result.percent == 100.0
    assert result.text == "100.0%"


def test_saved_file_is_the_recorded_bytes(source, tmp_path):
    path = tmp_path / "out.csv"
    save_and_compare(play(source), source, path)
    assert path.read_bytes() == SAMPLE_CSV.read_bytes()


def test_second_full_run_overwrites_the_old_file(source, tmp_path):
    path = tmp_path / "out.csv"
    first = play(source)
    save_and_compare(first, source, path)
    path.write_bytes(path.read_bytes() + b"stale")  # pretend the old file is different
    save_and_compare(play(source), source, path)
    assert path.read_bytes() == SAMPLE_CSV.read_bytes()


def test_missing_folder_is_created(source, tmp_path):
    path = tmp_path / "nested" / "out.csv"
    save_and_compare(play(source), source, path)
    assert path.exists()


def test_skipped_row_gives_less_than_100_percent(source):
    recorder = play(source, skip={10})
    result = compare_with_source(source, recorder.to_csv_bytes())
    assert result.matching < result.total == 49
    assert result.percent < 100.0
    # Rows 1-9 still match; later rows shift by one and are compared by number.
    assert result.matching >= 9


def test_changed_value_counts_as_one_mismatched_row(source):
    recorder = play(source)
    row = list(recorder.rows[4])
    row[1] = "999.9"
    recorder.rows[4] = tuple(row)
    result = compare_with_source(source, recorder.to_csv_bytes())
    assert result == MatchResult(48, 49)
    assert result.text == "98.0%"


def test_match_percentage_has_one_decimal():
    assert MatchResult(2, 3).text == "66.7%"
    assert MatchResult(0, 49).text == "0.0%"


def test_unreadable_output_counts_as_no_match(source):
    assert compare_with_source(source, b"garbage") == MatchResult(0, 49)
