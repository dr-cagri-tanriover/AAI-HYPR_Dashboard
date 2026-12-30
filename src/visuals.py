"""Dial and thermometer visuals for the press dashboard.

No Streamlit code lives here. The scale and colour rules are small pure
functions; the dial and the thermometers are inline SVG. Each one carries its
sensor's icon, read from ``assets/<sensor name in lower case>.png``.
"""

from __future__ import annotations

import base64
import math
from functools import lru_cache
from html import escape
from pathlib import Path

from data_loader import ColumnSpec, Limits

GREEN = "#2e9e5b"
RED = "#d93636"
GREY = "#8a8f98"

ABOVE_MAX = "ABOVE MAX"
BELOW_MIN = "BELOW MIN"

ICON_DIR = Path(__file__).resolve().parent.parent / "assets"

# Display scale (low, high) for each reading. Values beyond a scale end stop at
# the end of the scale, but the exact number is still shown.
SCALES: dict[str, tuple[float, float]] = {
    "Oil_Pressure": (100.0, 200.0),
    "Oil_Temperature": (30.0, 70.0),
    "Pump_Vibration": (0.0, 3.0),
    "Cycle_Time": (25.0, 35.0),
    "Oil_Level": (60.0, 100.0),
    "Filter_Pressure": (0.0, 3.0),
}

# Readings shown as dials, with the colour that tells each dial apart (rim and tinted face).
# Red and green are kept for the in-range status, so these colours do not replace them.
DIAL_ACCENTS: dict[str, str | None] = {
    "Oil_Pressure": None,  # the original dial, without an accent
    "Oil_Temperature": "#e65100",  # deep orange
    "Oil_Level": "#424242",  # deep gray
}

# Readings shown as thermometers, and the look of each one.
THEMES: dict[str, str] = {
    "Pump_Vibration": "zigzag",  # tube with zigzag tick marks
    "Cycle_Time": "tube",  # plain tube
    "Filter_Pressure": "tube",  # plain tube
}


# ---- rules -----------------------------------------------------------------


def scale_fraction(value: float, low: float, high: float) -> float:
    """Position of ``value`` on the scale from 0 to 1, stopping at the scale ends."""
    return min(max((value - low) / (high - low), 0.0), 1.0)


def is_in_range(value: float, limits: Limits, decimals: int) -> bool:
    """True from Min to Max inclusive. The value is rounded to the column's data decimals first."""
    return limits.minimum <= round(value, decimals) <= limits.maximum


def status_color(value: float, limits: Limits, decimals: int) -> str:
    return GREEN if is_in_range(value, limits, decimals) else RED


def range_tag(value: float, limits: Limits, decimals: int) -> str | None:
    """"ABOVE MAX" or "BELOW MIN" for a reading outside its limits, else None. Uses the same rounding as the colour."""
    rounded = round(value, decimals)
    if rounded > limits.maximum:
        return ABOVE_MAX
    if rounded < limits.minimum:
        return BELOW_MIN
    return None


def needle_angle(value: float, low: float, high: float) -> float:
    """Needle angle in degrees: 0 at the left end of the dial, 180 at the right end."""
    return 180.0 * scale_fraction(value, low, high)


# ---- icons -----------------------------------------------------------------


def icon_path(sensor: str) -> Path:
    """The icon file of a sensor: ``Oil_Level`` is ``assets/oil_level.png``."""
    return ICON_DIR / f"{sensor.lower()}.png"


@lru_cache(maxsize=None)
def _icon_uri(sensor: str) -> str:
    """The icon as a data URI, so the SVG needs no file server."""
    return "data:image/png;base64," + base64.b64encode(icon_path(sensor).read_bytes()).decode("ascii")


def _icon(sensor: str, x: float, y: float, width: float, height: float) -> str:
    """The sensor's icon on a white badge. The icons are dark on white, so this also reads on a dark theme."""
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="6" fill="#ffffff"/>'
        f'<image class="icon" href="{_icon_uri(sensor)}" x="{x + 2}" y="{y + 2}" '
        f'width="{width - 4}" height="{height - 4}" preserveAspectRatio="xMidYMid meet"/>'
    )


def _aria_tag(tag: str | None) -> str:
    return f", {tag.lower()}" if tag else ""


def _tag(text: str, x: float, y: float, width: float, height: float, font_size: float) -> str:
    """A red pill with white bold text; ``x`` and ``y`` are its top left corner."""
    return (
        f'<g class="range-tag">'
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height / 2}" fill="{RED}"/>'
        f'<text x="{x + width / 2}" y="{y + height / 2 + font_size * 0.35:.1f}" font-size="{font_size}" font-weight="700" '
        f'fill="#ffffff" text-anchor="middle">{text}</text></g>'
    )


# ---- dial (inline SVG) -----------------------------------------------------

_DIAL_W, _DIAL_H = 640, 400
_DIAL_HEADROOM = 10  # extra space above, so a label at the very top of the dial is not cut off
_DIAL_CX, _DIAL_CY = 320.0, 270.0
_DIAL_R_OUT, _DIAL_R_IN = 230.0, 160.0
_DIAL_RIM = 14.0  # width of the coloured rim outside the zones


def _polar(radius: float, angle_deg: float) -> tuple[float, float]:
    """Point on the dial: angle 0 is the left end, 90 the top, 180 the right end."""
    rad = math.radians(angle_deg)
    return _DIAL_CX - radius * math.cos(rad), _DIAL_CY - radius * math.sin(rad)


def _zone_path(start_deg: float, end_deg: float, r_out: float = _DIAL_R_OUT, r_in: float = _DIAL_R_IN) -> str:
    """A band of the dial between two angles and two radii."""
    ox1, oy1 = _polar(r_out, start_deg)
    ox2, oy2 = _polar(r_out, end_deg)
    ix2, iy2 = _polar(r_in, end_deg)
    ix1, iy1 = _polar(r_in, start_deg)
    return (
        f"M{ox1:.1f} {oy1:.1f} A{r_out} {r_out} 0 0 1 {ox2:.1f} {oy2:.1f} "
        f"L{ix2:.1f} {iy2:.1f} A{r_in} {r_in} 0 0 0 {ix1:.1f} {iy1:.1f} Z"
    )


def dial_svg(value: float, spec: ColumnSpec, scale: tuple[float, float] | None = None) -> str:
    """Half-circle dial: red/green zones, a needle, Min/Typical/Max marked, exact value and unit."""
    low, high = scale or SCALES[spec.name]
    limits = spec.limits
    color = status_color(value, limits, spec.decimals)

    def angle(v: float) -> float:
        return needle_angle(v, low, high)

    # Icon in the top left corner, small enough to stay above a "Min" label at 45 degrees.
    parts: list[str] = [_icon(spec.name, 8, -2, 92, 66)]
    accent = DIAL_ACCENTS.get(spec.name)
    if accent:
        face = _zone_path(0, 180, r_out=_DIAL_R_IN, r_in=0.1)
        rim = _zone_path(0, 180, r_out=_DIAL_R_OUT + _DIAL_RIM, r_in=_DIAL_R_OUT)
        parts.append(f'<path class="face" d="{face}" fill="{accent}" fill-opacity="0.18"/>')
        parts.append(f'<path class="rim" d="{rim}" fill="{accent}"/>')
    zones = [(low, limits.minimum, RED), (limits.minimum, limits.maximum, GREEN), (limits.maximum, high, RED)]
    for a, b, zone_color in zones:
        if angle(b) > angle(a):
            parts.append(f'<path d="{_zone_path(angle(a), angle(b))}" fill="{zone_color}" fill-opacity="0.30"/>')

    marks = [
        (low, f"{low:g}"),
        (limits.minimum, f"Min {limits.minimum:g}"),
        (limits.typical, f"Typ {limits.typical:g}"),
        (limits.maximum, f"Max {limits.maximum:g}"),
        (high, f"{high:g}"),
    ]
    for v, text in marks:
        deg = angle(v)
        x1, y1 = _polar(_DIAL_R_OUT, deg)
        x2, y2 = _polar(_DIAL_R_OUT + 16, deg)
        tx, ty = _polar(_DIAL_R_OUT + 24, deg)
        cos = -math.cos(math.radians(deg))  # negative on the left half, positive on the right half
        anchor = "end" if cos < -0.25 else "start" if cos > 0.25 else "middle"
        dy = 6 if abs(cos) > 0.25 else 0
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="currentColor" stroke-width="4"/>')
        parts.append(f'<text x="{tx:.1f}" y="{ty + dy:.1f}" font-size="26" fill="currentColor" text-anchor="{anchor}">{text}</text>')

    needle = f"{_DIAL_CX - 9},{_DIAL_CY} {_DIAL_CX + 9},{_DIAL_CY} {_DIAL_CX},{_DIAL_CY - (_DIAL_R_OUT - 12)}"
    parts.append(f'<polygon class="needle" points="{needle}" fill="{color}" transform="rotate({angle(value) - 90:.2f} {_DIAL_CX} {_DIAL_CY})"/>')
    parts.append(f'<circle cx="{_DIAL_CX}" cy="{_DIAL_CY}" r="18" fill="{color}"/>')

    value_text = f"{value:.{spec.decimals}f}"
    parts.append(
        f'<text x="{_DIAL_CX}" y="{_DIAL_CY + 80}" font-size="72" font-weight="700" fill="{color}" text-anchor="middle">'
        f'{value_text} <tspan font-size="36" font-weight="400">{escape(spec.unit)}</tspan></text>'
    )
    parts.append(
        f'<text x="{_DIAL_CX}" y="{_DIAL_CY + 122}" font-size="30" font-weight="700" fill="currentColor" text-anchor="middle">'
        f'{escape(spec.name.replace("_", " "))}</text>'
    )
    tag = range_tag(value, limits, spec.decimals)
    if tag == BELOW_MIN:  # bottom corner on the side of the scale the reading fell off
        parts.append(_tag(tag, 4, 364, 166, 36, 24))
    elif tag == ABOVE_MAX:
        parts.append(_tag(tag, _DIAL_W - 170, 364, 166, 36, 24))
    return (
        f'<svg viewBox="0 {-_DIAL_HEADROOM} {_DIAL_W} {_DIAL_H + _DIAL_HEADROOM}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;height:320px" role="img" aria-label="{escape(spec.name)} {value_text} {escape(spec.unit)}{_aria_tag(tag)}">'
        + "".join(parts)
        + "</svg>"
    )


# ---- thermometers (inline SVG) ---------------------------------------------

_VIEW_W, _VIEW_H = 260, 312
_TOP, _BOTTOM = 74.0, 222.0  # y of scale high and scale low
_CX = 96.0  # tube centre


def _y(fraction: float) -> float:
    return _BOTTOM - fraction * (_BOTTOM - _TOP)


def _zigzag(x_mid: float) -> str:
    steps = 14
    points = []
    for i in range(steps + 1):
        x = x_mid + (7 if i % 2 else -7)
        points.append(f"{x:.1f},{_BOTTOM - i * (_BOTTOM - _TOP) / steps:.1f}")
    return f'<polyline points="{" ".join(points)}" fill="none" stroke="{GREY}" stroke-width="2.5" stroke-linejoin="round"/>'


def thermometer_svg(value: float, spec: ColumnSpec, scale: tuple[float, float], theme: str) -> str:
    """One vertical, themed gauge as an SVG string: tube, fill, limit marks, value."""
    low, high = scale
    limits = spec.limits
    color = status_color(value, limits, spec.decimals)
    fraction = scale_fraction(value, low, high)
    y_fill = _y(fraction)
    unit = escape(spec.unit)
    value_text = f"{value:.{spec.decimals}f}"

    left, right = _CX - 14, _CX + 14
    parts: list[str] = [
        f'<rect x="{left}" y="{_TOP - 6}" width="28" height="{_BOTTOM - _TOP + 12}" rx="14" fill="{GREY}" fill-opacity="0.15" stroke="{GREY}" stroke-width="4"/>',
        f'<rect x="{left + 5}" y="{y_fill}" width="18" height="{_BOTTOM + 6 - y_fill}" rx="8" fill="{color}"/>',
    ]
    if theme == "zigzag":
        parts.append(_zigzag(left - 18))

    parts.append(_icon(spec.name, _CX - 36, 27, 72, 38))  # between the name and the tube

    # Min / Typical / Max marks on the right of the tube.
    for name, limit in (("Min", limits.minimum), ("Typ", limits.typical), ("Max", limits.maximum)):
        yy = _y(scale_fraction(limit, low, high))
        parts.append(f'<line x1="{right - 6}" y1="{yy}" x2="{right + 14}" y2="{yy}" stroke="currentColor" stroke-width="3"/>')
        parts.append(f'<text x="{right + 20}" y="{yy + 6}" font-size="17" fill="currentColor">{name} {limit:g}</text>')

    # Scale ends, exact value and sensor name.
    parts.append(f'<text x="{_CX - 56}" y="{_TOP + 5}" font-size="14" fill="{GREY}" text-anchor="end">{high:g}</text>')
    parts.append(f'<text x="{_CX - 56}" y="{_BOTTOM + 5}" font-size="14" fill="{GREY}" text-anchor="end">{low:g}</text>')
    parts.append(f'<text x="{_VIEW_W / 2}" y="300" font-size="30" font-weight="700" fill="{color}" text-anchor="middle">{value_text} <tspan font-size="19" font-weight="400">{unit}</tspan></text>')
    parts.append(f'<text x="{_VIEW_W / 2}" y="22" font-size="21" font-weight="700" fill="currentColor" text-anchor="middle">{escape(spec.name.replace("_", " "))}</text>')

    tag = range_tag(value, limits, spec.decimals)
    if tag:  # between the bottom of the tube and the value
        parts.append(_tag(tag, _VIEW_W / 2 - 75, 238, 150, 30, 21))
    return (
        f'<svg viewBox="0 0 {_VIEW_W} {_VIEW_H}" xmlns="http://www.w3.org/2000/svg" '
        f'style="width:100%;height:310px" role="img" aria-label="{escape(spec.name)} {value_text} {unit}{_aria_tag(tag)}">'
        + "".join(parts)
        + "</svg>"
    )


# ---- trend line charts (inline SVG) ------------------------------------------

_TREND_W, _TREND_H = 640, 380
_PLOT_L, _PLOT_R = 78.0, 520.0  # left and right edge of the plot area
_PLOT_T, _PLOT_B = 62.0, 304.0  # top and bottom edge of the plot area
_TREND_LINE = "#263238"  # the data line; the markers carry the green / red status

# The three reference lines: colour and dash pattern, so they differ without relying on colour alone.
# "Average" in the request is the Typical limit of the file header.
_REFERENCE_LINES: tuple[tuple[str, str, str, str], ...] = (
    # label, dash pattern, colour, which limit
    ("Max", "10 5", "#00796b", "maximum"),
    ("Typical", "2 5", "#7b1fa2", "typical"),
    ("Min", "10 5", "#1565c0", "minimum"),
)


def nice_ticks(low: float, high: float, target: int = 5) -> list[float]:
    """Round tick values (1, 2, 5 times a power of ten) that cover most of ``low`` to ``high``."""
    span = high - low
    if span <= 0:
        return [low]
    raw = span / target
    magnitude = 10 ** math.floor(math.log10(raw))
    step = next(m * magnitude for m in (1, 2, 5, 10) if m * magnitude >= raw)
    first = math.ceil(low / step - 1e-9)
    last = math.floor(high / step + 1e-9)
    return [round(i * step, 10) for i in range(first, last + 1)]


def trend_y_range(values: list[float], limits: Limits, scale: tuple[float, float]) -> tuple[float, float]:
    """The meter's scale, widened when the readings shown so far or the limits fall outside it."""
    low, high = scale
    seen = [*values, limits.minimum, limits.typical, limits.maximum]
    lowest, highest = min(seen), max(seen)
    pad = 0.05 * (high - low)
    if lowest < low:
        low = lowest - pad
    if highest > high:
        high = highest + pad
    return low, high


def trend_x_range(times: list[float]) -> tuple[float, float]:
    """The sample times shown so far, with a little room so the end markers are not clipped."""
    first, last = times[0], times[-1]
    pad = 0.04 * (last - first) if last > first else 1.0
    return first - pad, last + pad


def _spread_labels(ys: list[float], gap: float) -> list[float]:
    """Move labels (given top to bottom by y) apart so none is closer than ``gap`` to the one above."""
    placed: list[float] = []
    for y in ys:
        placed.append(max(y, placed[-1] + gap) if placed else y)
    return placed


def trend_svg(times: list[float], values: list[float], spec: ColumnSpec, time_spec: ColumnSpec,
              scale: tuple[float, float] | None = None) -> str:
    """Line chart of one reading against Sample_Time, with a marker per sample.

    ``times`` and ``values`` hold only the rows shown so far. Three horizontal lines mark the
    Max, Typical and Min limits of the file header. Markers are green in range and red outside.
    """
    limits = spec.limits
    y_low, y_high = trend_y_range(values, limits, scale or SCALES[spec.name])
    x_low, x_high = trend_x_range(times)

    def px(t: float) -> float:
        return _PLOT_L + (t - x_low) / (x_high - x_low) * (_PLOT_R - _PLOT_L)

    def py(v: float) -> float:
        return _PLOT_B - (v - y_low) / (y_high - y_low) * (_PLOT_B - _PLOT_T)

    unit = escape(spec.unit)
    parts: list[str] = [_icon(spec.name, 8, 8, 60, 40)]
    parts.append(
        f'<text x="{(_PLOT_L + _PLOT_R) / 2:.0f}" y="38" font-size="25" font-weight="700" fill="currentColor" '
        f'text-anchor="middle">{escape(spec.name.replace("_", " "))} ({unit})</text>'
    )
    parts.append(f'<rect x="{_PLOT_L}" y="{_PLOT_T}" width="{_PLOT_R - _PLOT_L}" height="{_PLOT_B - _PLOT_T}" fill="{GREY}" fill-opacity="0.07"/>')

    # Grid lines and tick labels.
    for tick in nice_ticks(y_low, y_high):
        y = py(tick)
        parts.append(f'<line x1="{_PLOT_L}" y1="{y:.1f}" x2="{_PLOT_R}" y2="{y:.1f}" stroke="{GREY}" stroke-opacity="0.3" stroke-width="1"/>')
        parts.append(f'<text x="{_PLOT_L - 8}" y="{y + 6:.1f}" font-size="17" fill="currentColor" text-anchor="end">{tick:g}</text>')
    for tick in nice_ticks(x_low, x_high):
        x = px(tick)
        parts.append(f'<line x1="{x:.1f}" y1="{_PLOT_T}" x2="{x:.1f}" y2="{_PLOT_B}" stroke="{GREY}" stroke-opacity="0.3" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{_PLOT_B + 24}" font-size="17" fill="currentColor" text-anchor="middle">{tick:g}</text>')
    parts.append(f'<rect x="{_PLOT_L}" y="{_PLOT_T}" width="{_PLOT_R - _PLOT_L}" height="{_PLOT_B - _PLOT_T}" fill="none" stroke="{GREY}" stroke-width="2"/>')

    # Axis titles.
    parts.append(
        f'<text x="{(_PLOT_L + _PLOT_R) / 2:.0f}" y="{_TREND_H - 24}" font-size="19" fill="currentColor" text-anchor="middle">'
        f'{escape(time_spec.name.replace("_", " "))} ({escape(time_spec.unit)})</text>'
    )
    parts.append(
        f'<text transform="translate(20 {(_PLOT_T + _PLOT_B) / 2:.0f}) rotate(-90)" font-size="19" fill="currentColor" '
        f'text-anchor="middle">{unit}</text>'
    )

    # Reference lines, labelled at the right edge. Labels are spread apart if the limits are close.
    ordered = sorted(
        ((py(getattr(limits, attr)), label, dash, color, getattr(limits, attr)) for label, dash, color, attr in _REFERENCE_LINES),
        key=lambda item: item[0],
    )
    label_ys = _spread_labels([item[0] for item in ordered], 22.0)
    for (y, label, dash, color, limit), label_y in zip(ordered, label_ys):
        parts.append(
            f'<line class="ref-line" data-ref="{label}" x1="{_PLOT_L}" y1="{y:.1f}" x2="{_PLOT_R}" y2="{y:.1f}" '
            f'stroke="{color}" stroke-width="3" stroke-dasharray="{dash}"/>'
        )
        parts.append(
            f'<text x="{_PLOT_R + 8}" y="{label_y + 6:.1f}" font-size="18" font-weight="700" fill="{color}">{label} {limit:g}</text>'
        )

    # The data: a line through every sample so far, then a marker on each.
    points = [(px(t), py(v)) for t, v in zip(times, values)]
    if len(points) > 1:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        parts.append(f'<polyline class="data-line" points="{path}" fill="none" stroke="{_TREND_LINE}" stroke-width="3" stroke-linejoin="round"/>')
    for (x, y), v in zip(points, values):
        color = status_color(v, limits, spec.decimals)
        parts.append(f'<circle class="marker" cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')

    latest = f"{values[-1]:.{spec.decimals}f}"
    return (
        f'<svg viewBox="0 0 {_TREND_W} {_TREND_H}" xmlns="http://www.w3.org/2000/svg" style="width:100%" role="img" '
        f'aria-label="{escape(spec.name)} trend, {len(values)} samples, latest {latest} {unit}">'
        + "".join(parts)
        + "</svg>"
    )
