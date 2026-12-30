import base64
import re

import pytest

from conftest import SAMPLE_CSV
from data_loader import READING_COLUMNS, Limits, load_press_csv
from visuals import (
    ABOVE_MAX,
    BELOW_MIN,
    DIAL_ACCENTS,
    GREEN,
    RED,
    SCALES,
    THEMES,
    dial_svg,
    icon_path,
    is_in_range,
    needle_angle,
    range_tag,
    scale_fraction,
    status_color,
    nice_ticks,
    thermometer_svg,
    trend_svg,
    trend_x_range,
    trend_y_range,
)

LIMITS = Limits(140.0, 160.0, 180.0)


@pytest.fixture(scope="module")
def columns():
    return load_press_csv(SAMPLE_CSV).columns


# ---- scales ----------------------------------------------------------------


def test_scales_are_the_agreed_ranges():
    assert SCALES == {
        "Oil_Pressure": (100.0, 200.0),
        "Oil_Temperature": (30.0, 70.0),
        "Pump_Vibration": (0.0, 3.0),
        "Cycle_Time": (25.0, 35.0),
        "Oil_Level": (60.0, 100.0),
        "Filter_Pressure": (0.0, 3.0),
    }


def test_every_reading_is_either_a_dial_or_a_thermometer():
    assert DIAL_ACCENTS == {"Oil_Pressure": None, "Oil_Temperature": "#e65100", "Oil_Level": "#424242"}
    assert THEMES == {"Pump_Vibration": "zigzag", "Cycle_Time": "tube", "Filter_Pressure": "tube"}
    assert sorted([*DIAL_ACCENTS, *THEMES]) == sorted(READING_COLUMNS)


@pytest.mark.parametrize(
    "value, expected",
    [(100, 0.0), (150, 0.5), (200, 1.0), (50, 0.0), (250, 1.0), (-1e9, 0.0), (1e9, 1.0)],
)
def test_scale_fraction_stops_at_the_scale_ends(value, expected):
    assert scale_fraction(value, 100, 200) == expected


@pytest.mark.parametrize("value, angle", [(100, 0), (150, 90), (200, 180), (90, 0), (260, 180)])
def test_needle_angle_stops_at_the_end_of_the_scale(value, angle):
    assert needle_angle(value, 100, 200) == angle


# ---- in-range rule and colour ---------------------------------------------


@pytest.mark.parametrize(
    "value, in_range",
    [
        (140.0, True),  # equal to Min
        (180.0, True),  # equal to Max
        (160.0, True),
        (139.9, False),  # just below Min
        (180.1, False),  # just above Max
        (100.0, False),
        (250.0, False),  # beyond the scale
    ],
)
def test_range_rule_at_the_boundaries_one_decimal(value, in_range):
    assert is_in_range(value, LIMITS, decimals=1) is in_range
    assert status_color(value, LIMITS, decimals=1) == (GREEN if in_range else RED)


def test_range_rule_rounds_to_the_data_decimals():
    vib = Limits(1.0, 1.8, 2.8)
    assert is_in_range(2.8, vib, 2) and is_in_range(1.0, vib, 2)
    assert not is_in_range(2.81, vib, 2) and not is_in_range(0.99, vib, 2)
    # Float noise just past a limit is still "equal to the limit" at 2 decimals.
    assert is_in_range(2.8000000000000003, vib, 2)
    assert is_in_range(0.9999999999999999, vib, 2)


# ---- dial ------------------------------------------------------------------


def needle_rotation(svg: str) -> float:
    """Rotation in degrees of the needle polygon (0 = pointing straight up)."""
    match = re.search(r'class="needle"[^>]*transform="rotate\((-?[\d.]+) ', svg)
    return float(match.group(1))


def test_dial_scale_marks_value_and_unit(columns):
    svg = dial_svg(150.0, columns["Oil_Pressure"])
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    for text in (">100<", ">Min 140<", ">Typ 160<", ">Max 180<", ">200<"):
        assert text in svg
    assert "150.0" in svg and "bar" in svg
    assert "Oil Pressure" in svg


@pytest.mark.parametrize("value, rotation", [(100.0, -90), (150.0, 0), (160.0, 18), (200.0, 90)])
def test_dial_needle_position(columns, value, rotation):
    assert needle_rotation(dial_svg(value, columns["Oil_Pressure"])) == pytest.approx(rotation, abs=0.01)


def test_dial_needle_and_value_colour_follow_the_range_rule(columns):
    spec = columns["Oil_Pressure"]
    inside = dial_svg(160.0, spec)
    assert f'class="needle" points="' in inside and inside.count(f'fill="{GREEN}"') >= 4  # zone, needle, hub, value
    outside = dial_svg(135.0, spec)
    assert 'class="needle"' in outside and re.search(rf'class="needle"[^>]*fill="{RED}"', outside)
    assert re.search(rf'class="needle"[^>]*fill="{GREEN}"', inside)


def test_dial_boundary_values_are_green(columns):
    spec = columns["Oil_Pressure"]
    for value in (140.0, 180.0):
        assert re.search(rf'class="needle"[^>]*fill="{GREEN}"', dial_svg(value, spec))
    for value in (139.9, 180.1):
        assert re.search(rf'class="needle"[^>]*fill="{RED}"', dial_svg(value, spec))


def test_dial_needle_stops_at_scale_end_but_shows_exact_number(columns):
    spec = columns["Oil_Pressure"]
    high = dial_svg(231.7, spec)
    assert needle_rotation(high) == pytest.approx(90, abs=0.01)  # right end of the scale
    assert "231.7" in high and re.search(rf'class="needle"[^>]*fill="{RED}"', high)
    low = dial_svg(87.3, spec)
    assert needle_rotation(low) == pytest.approx(-90, abs=0.01)  # left end of the scale
    assert "87.3" in low


def test_dial_has_red_green_red_zones(columns):
    svg = dial_svg(160.0, columns["Oil_Pressure"])
    zones = re.findall(r'<path d="M[^"]*" fill="(#[0-9a-f]{6})" fill-opacity="0.30"/>', svg)
    assert zones == [RED, GREEN, RED]


@pytest.mark.parametrize("name", ["Oil_Temperature", "Oil_Level"])
def test_accented_dial_has_its_own_colour_and_keeps_the_status_colours(columns, name):
    spec, (low, high) = columns[name], SCALES[name]
    accent = DIAL_ACCENTS[name]
    svg = dial_svg(spec.limits.typical, spec)
    for text in (f">{low:g}<", f">Min {spec.limits.minimum:g}<", f">Typ {spec.limits.typical:g}<",
                 f">Max {spec.limits.maximum:g}<", f">{high:g}<"):
        assert text in svg
    assert re.search(rf'class="rim"[^>]*fill="{accent}"', svg)
    assert re.search(rf'class="face"[^>]*fill="{accent}"', svg)
    assert re.findall(r'<path d="M[^"]*" fill="(#[0-9a-f]{6})" fill-opacity="0.30"/>', svg) == [RED, GREEN, RED]
    assert re.search(rf'class="needle"[^>]*fill="{GREEN}"', svg)
    assert re.search(rf'class="needle"[^>]*fill="{RED}"', dial_svg(high, spec))
    assert needle_rotation(dial_svg((low + high) / 2, spec)) == pytest.approx(0, abs=0.01)


def test_oil_pressure_dial_has_no_accent(columns):
    svg = dial_svg(160.0, columns["Oil_Pressure"])
    assert 'class="rim"' not in svg and 'class="face"' not in svg


# ---- thermometers ----------------------------------------------------------


@pytest.mark.parametrize("name", list(THEMES))
def test_thermometer_shows_exact_value_unit_and_limits(columns, name):
    spec = columns[name]
    svg = thermometer_svg(spec.limits.typical, spec, SCALES[name], THEMES[name])
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert f"{spec.limits.typical:.{spec.decimals}f}" in svg
    assert spec.unit in svg
    for label, limit in (("Min", spec.limits.minimum), ("Typ", spec.limits.typical), ("Max", spec.limits.maximum)):
        assert f"{label} {limit:g}" in svg


def test_thermometer_colour_follows_the_range_rule_including_boundaries(columns):
    spec = columns["Cycle_Time"]  # limits 28 / 30 / 32
    scale, theme = SCALES["Cycle_Time"], THEMES["Cycle_Time"]
    for value in (28.0, 30.0, 32.0):
        svg = thermometer_svg(value, spec, scale, theme)
        assert GREEN in svg and RED not in svg
    for value in (27.9, 32.1):
        svg = thermometer_svg(value, spec, scale, theme)
        assert RED in svg and GREEN not in svg


def test_thermometer_fill_stops_at_scale_end_but_number_is_exact(columns):
    spec = columns["Pump_Vibration"]  # scale 0 to 3
    scale, theme = SCALES["Pump_Vibration"], THEMES["Pump_Vibration"]
    over = thermometer_svg(3.4, spec, scale, theme)
    at_end = thermometer_svg(3.0, spec, scale, theme)
    assert "3.40" in over
    assert over.replace("3.40", "3.00") == at_end  # identical drawing apart from the number
    under = thermometer_svg(-0.5, spec, scale, theme)
    zero = thermometer_svg(0.0, spec, scale, theme)
    assert "-0.50" in under
    assert under.replace("-0.50", "0.00") == zero


def test_only_the_vibration_thermometer_has_zigzag_ticks(columns):
    def svg_for(name):
        spec = columns[name]
        return thermometer_svg(spec.limits.typical, spec, SCALES[name], THEMES[name])

    assert "<polyline" in svg_for("Pump_Vibration")
    for name in ("Cycle_Time", "Filter_Pressure"):
        assert "<polyline" not in svg_for(name)


# ---- range tags ------------------------------------------------------------


@pytest.mark.parametrize(
    "value, tag",
    [
        (139.9, BELOW_MIN),
        (100.0, BELOW_MIN),
        (180.1, ABOVE_MAX),
        (250.0, ABOVE_MAX),  # beyond the scale
        (140.0, None),  # equal to Min is in range
        (180.0, None),  # equal to Max is in range
        (160.0, None),
    ],
)
def test_range_tag_matches_the_range_rule(value, tag):
    assert range_tag(value, LIMITS, decimals=1) == tag
    assert (tag is None) is is_in_range(value, LIMITS, decimals=1)


def test_range_tag_rounds_to_the_data_decimals():
    vib = Limits(1.0, 1.8, 2.8)
    assert range_tag(2.8000000000000003, vib, 2) is None
    assert range_tag(0.9999999999999999, vib, 2) is None
    assert range_tag(2.81, vib, 2) == ABOVE_MAX and range_tag(0.99, vib, 2) == BELOW_MIN


def svg_for(columns, name, value):
    spec = columns[name]
    if name in DIAL_ACCENTS:
        return dial_svg(value, spec, SCALES[name])
    return thermometer_svg(value, spec, SCALES[name], THEMES[name])


@pytest.mark.parametrize("name", READING_COLUMNS)
def test_every_meter_shows_the_tag_only_when_out_of_range(columns, name):
    limits = columns[name].limits
    inside = svg_for(columns, name, limits.typical)
    assert 'class="range-tag"' not in inside and ABOVE_MAX not in inside and BELOW_MIN not in inside
    for limit in (limits.minimum, limits.maximum):  # the boundaries are in range
        assert 'class="range-tag"' not in svg_for(columns, name, limit)

    above = svg_for(columns, name, limits.maximum + 10 ** -columns[name].decimals)
    assert above.count('class="range-tag"') == 1 and f">{ABOVE_MAX}<" in above and BELOW_MIN not in above
    assert f"above max" in above  # also in the accessible label
    below = svg_for(columns, name, limits.minimum - 10 ** -columns[name].decimals)
    assert below.count('class="range-tag"') == 1 and f">{BELOW_MIN}<" in below and ABOVE_MAX not in below


def test_tag_shows_even_when_the_value_is_past_the_scale_end(columns):
    assert f">{ABOVE_MAX}<" in svg_for(columns, "Oil_Pressure", 231.7)
    assert f">{BELOW_MIN}<" in svg_for(columns, "Filter_Pressure", -0.4)


# ---- icons -----------------------------------------------------------------


@pytest.mark.parametrize("name", READING_COLUMNS)
def test_each_sensor_shows_the_icon_from_its_own_file(columns, name):
    spec = columns[name]
    if name in DIAL_ACCENTS:
        svg = dial_svg(spec.limits.typical, spec)
    else:
        svg = thermometer_svg(spec.limits.typical, spec, SCALES[name], THEMES[name])
    assert icon_path(name).name == f"{name.lower()}.png"
    expected = base64.b64encode(icon_path(name).read_bytes()).decode("ascii")
    assert re.findall(r'<image class="icon" href="data:image/png;base64,([^"]+)"', svg) == [expected]


# ---- trend charts -----------------------------------------------------------


def trend_for(columns, frame, name, rows):
    shown = frame.iloc[:rows]
    return trend_svg(shown["Sample_Time"].tolist(), shown[name].tolist(), columns[name], columns["Sample_Time"])


@pytest.fixture(scope="module")
def press():
    return load_press_csv(SAMPLE_CSV)


def test_nice_ticks_are_round_numbers_inside_the_range():
    assert nice_ticks(0, 360) == [0, 100, 200, 300]
    assert nice_ticks(100, 200) == [100, 120, 140, 160, 180, 200]
    assert nice_ticks(0, 3) == [0, 1, 2, 3]
    assert nice_ticks(5, 5) == [5]


def test_y_range_is_the_scale_unless_data_or_limits_fall_outside_it():
    assert trend_y_range([150.0, 170.0], LIMITS, (100.0, 200.0)) == (100.0, 200.0)
    low, high = trend_y_range([95.0, 230.0], LIMITS, (100.0, 200.0))
    assert low < 95.0 and high > 230.0


def test_x_range_holds_only_the_times_given_with_a_little_room():
    low, high = trend_x_range([0.0, 10.0, 20.0])
    assert low < 0.0 and 20.0 < high < 25.0
    low, high = trend_x_range([0.0])
    assert low < 0.0 < high  # a single sample still gets a drawable range


@pytest.mark.parametrize("name", READING_COLUMNS)
def test_trend_has_a_marker_per_row_and_three_labelled_reference_lines(press, name):
    spec = press.columns[name]
    for rows in (1, 2, 17, press.n_rows):
        svg = trend_for(press.columns, press.frame, name, rows)
        assert svg.count('class="marker"') == rows
        assert svg.count('class="data-line"') == (1 if rows > 1 else 0)
        for label, value in (("Max", spec.limits.maximum), ("Typical", spec.limits.typical), ("Min", spec.limits.minimum)):
            assert f'data-ref="{label}"' in svg and f">{label} {value:g}<" in svg
    assert "Sample Time (min)" in svg and f"({spec.unit})" in svg


@pytest.mark.parametrize("name", READING_COLUMNS)
def test_trend_markers_are_green_in_range_and_red_outside_it(press, name):
    spec = press.columns[name]
    svg = trend_for(press.columns, press.frame, name, press.n_rows)
    expected = [status_color(v, spec.limits, spec.decimals) for v in press.frame[name]]
    assert re.findall(r'class="marker" cx="[\d.]+" cy="[\d.]+" r="[\d.]+" fill="(#\w+)"', svg) == expected
    assert {GREEN, RED} >= set(expected)


def test_trend_reference_lines_sit_at_their_own_heights(press):
    svg = trend_for(press.columns, press.frame, "Oil_Pressure", 10)
    ys = {m[0]: float(m[1]) for m in re.findall(r'data-ref="(\w+)" x1="[\d.]+" y1="([\d.]+)"', svg)}
    assert ys["Max"] < ys["Typical"] < ys["Min"]  # SVG y grows downwards, so larger readings sit higher


def test_trend_data_stays_inside_the_plot_even_when_a_reading_leaves_the_scale(press):
    svg = trend_for(press.columns, press.frame, "Pump_Vibration", press.n_rows)  # peaks at 3.34 on a 0 to 3 scale
    for cy in re.findall(r'class="marker" cx="[\d.]+" cy="([\d.]+)"', svg):
        assert 62.0 <= float(cy) <= 304.0
