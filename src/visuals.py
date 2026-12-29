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
