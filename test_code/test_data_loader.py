import io

import pytest

from conftest import SAMPLE_CSV
from data_loader import (
    EXPECTED_COLUMNS,
    READING_COLUMNS,
    Limits,
    ValidationError,
    load_press_csv,
    parse_header,
)

HEADER = (
    "Sample_Time-(min),Oil_Pressure-(bar)-[140;160;180],Oil_Temperature-(°C)-[40;48;55],"
    "Pump_Vibration-(mm/s)-[1.0;1.8;2.8],Cycle_Time-(s)-[28;30;32],Oil_Level-(%)-[70;80;90],"
    "Filter_Pressure-(bar)-[0.5;1.2;2.5]"
)
ROW = "0,159.6,46.9,1.79,30.2,80.0,1.11"


def csv_bytes(*lines: str, bom: bool = True, newline: str = "\r\n") -> bytes:
    return (("﻿" if bom else "") + newline.join(lines) + newline).encode("utf-8")


# ---- header parsing -------------------------------------------------------


def test_parse_header_with_limits():
    assert parse_header("Oil_Pressure-(bar)-[140;160;180]") == ("Oil_Pressure", "bar", Limits(140.0, 160.0, 180.0))


def test_parse_header_without_limits():
    assert parse_header("Sample_Time-(min)") == ("Sample_Time", "min", None)


def test_parse_header_unit_with_slash_percent_and_degree():
    assert parse_header("Pump_Vibration-(mm/s)-[1.0;1.8;2.8]")[1] == "mm/s"
    assert parse_header("Oil_Level-(%)-[70;80;90]")[1] == "%"
    assert parse_header("Oil_Temperature-(°C)-[40;48;55]")[1] == "°C"


def test_parse_header_limits_are_floats():
    _, _, limits = parse_header("Filter_Pressure-(bar)-[0.5;1.2;2.5]")
    assert limits == Limits(0.5, 1.2, 2.5)
    assert all(isinstance(v, float) for v in (limits.minimum, limits.typical, limits.maximum))


@pytest.mark.parametrize(
    "header",
    [
        "Oil_Pressure",
        "Oil_Pressure-bar",
        "Oil_Pressure-(bar)-[140;160]",
        "Oil_Pressure-(bar)-[140;160;abc]",
        "Oil_Pressure-(bar)-[]",
    ],
)
def test_parse_header_bad(header):
    with pytest.raises(ValidationError):
        parse_header(header)


# ---- loading the real sample ---------------------------------------------


def test_load_sample_file_shape_and_time():
    data = load_press_csv(SAMPLE_CSV)
    assert data.n_rows == 49
    assert list(data.frame.columns) == list(EXPECTED_COLUMNS)
    assert data.frame["Sample_Time"].iloc[0] == 0
    assert data.frame["Sample_Time"].iloc[-1] == 480
    assert (data.frame["Sample_Time"].diff().dropna() == 10).all()


def test_load_sample_file_units_and_limits():
    data = load_press_csv(SAMPLE_CSV)
    assert data.columns["Sample_Time"].unit == "min"
    assert data.columns["Sample_Time"].limits is None
    assert data.columns["Oil_Pressure"].limits == Limits(140.0, 160.0, 180.0)
    assert data.columns["Oil_Temperature"].unit == "°C"
    assert data.columns["Pump_Vibration"].limits == Limits(1.0, 1.8, 2.8)
    assert data.columns["Filter_Pressure"].limits == Limits(0.5, 1.2, 2.5)


def test_load_sample_file_decimals():
    data = load_press_csv(SAMPLE_CSV)
    assert data.columns["Sample_Time"].decimals == 0
    assert data.columns["Oil_Pressure"].decimals == 1
    assert data.columns["Pump_Vibration"].decimals == 2
    assert data.columns["Filter_Pressure"].decimals == 2


def test_load_accepts_bytes_path_and_file_object():
    raw = SAMPLE_CSV.read_bytes()
    assert load_press_csv(raw).n_rows == 49
    assert load_press_csv(str(SAMPLE_CSV)).n_rows == 49
    assert load_press_csv(io.BytesIO(raw)).n_rows == 49


def test_bom_is_stripped_from_first_column():
    data = load_press_csv(SAMPLE_CSV)
    assert "Sample_Time" in data.frame.columns


def test_load_without_bom_and_with_lf():
    data = load_press_csv(csv_bytes(HEADER, ROW, bom=False, newline="\n"))
    assert data.n_rows == 1


def test_columns_in_any_order_are_reordered():
    names = HEADER.split(",")
    reversed_header = ",".join(reversed(names))
    reversed_row = ",".join(reversed(ROW.split(",")))
    data = load_press_csv(csv_bytes(reversed_header, reversed_row))
    assert list(data.frame.columns) == list(EXPECTED_COLUMNS)
    assert data.frame["Oil_Pressure"].iloc[0] == 159.6


# ---- validation errors ----------------------------------------------------


def error_for(content: bytes) -> str:
    with pytest.raises(ValidationError) as exc:
        load_press_csv(content)
    return str(exc.value)


def test_empty_file():
    assert "empty" in error_for(b"").lower()


def test_semicolon_delimited():
    content = csv_bytes(HEADER.replace(",", ";"), ROW.replace(",", ";"))
    assert "comma-delimited" in error_for(content)


def test_tab_delimited():
    content = csv_bytes(HEADER.replace(",", "\t"), ROW.replace(",", "\t"))
    assert "comma-delimited" in error_for(content)


def test_header_only_has_no_rows():
    assert "no data rows" in error_for(csv_bytes(HEADER))


def test_missing_column():
    header = ",".join(HEADER.split(",")[:-1])
    row = ",".join(ROW.split(",")[:-1])
    message = error_for(csv_bytes(header, row))
    assert "missing: Filter_Pressure" in message


def test_unexpected_column():
    message = error_for(csv_bytes(HEADER + ",Extra-(x)-[1;2;3]", ROW + ",1"))
    assert "unexpected: Extra" in message


def test_misspelled_column_name():
    message = error_for(csv_bytes(HEADER.replace("Oil_Level", "Oil_Lvl"), ROW))
    assert "missing: Oil_Level" in message and "unexpected: Oil_Lvl" in message


def test_duplicate_column():
    header = HEADER + ",Oil_Level-(%)-[70;80;90]"
    assert "more than once" in error_for(csv_bytes(header, ROW + ",80.0"))


def test_reading_column_without_limits():
    message = error_for(csv_bytes(HEADER.replace("-[140;160;180]", ""), ROW))
    assert "Oil_Pressure" in message and "limits" in message


def test_reading_column_with_unparsable_limits():
    message = error_for(csv_bytes(HEADER.replace("[140;160;180]", "[140;high;180]"), ROW))
    assert "limits" in message


def test_non_numeric_reading_reports_row_and_column():
    bad = "10,abc,46.9,1.79,30.2,80.0,1.11"
    message = error_for(csv_bytes(HEADER, ROW, bad))
    assert "Oil_Pressure" in message and "data row 2" in message and "abc" in message


def test_blank_reading_is_rejected():
    message = error_for(csv_bytes(HEADER, "0,159.6,,1.79,30.2,80.0,1.11"))
    assert "Oil_Temperature" in message and "data row 1" in message


def test_non_numeric_sample_time():
    message = error_for(csv_bytes(HEADER, "soon,159.6,46.9,1.79,30.2,80.0,1.11"))
    assert "Sample_Time" in message


def test_ragged_row_is_rejected_with_plain_message():
    message = error_for(csv_bytes(HEADER, ROW + ",1,2,3"))
    assert "Data row 1 has 10 values" in message


def test_not_utf8():
    assert "UTF-8" in error_for(b"\xff\xfe\x00\x01 not utf8 \x80\x81")
