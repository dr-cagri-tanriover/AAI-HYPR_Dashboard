"""Load and validate a HYPR press CSV file (feature F01).

No Streamlit code lives here. The only entry point the UI needs is
:func:`load_press_csv`, which returns a :class:`PressData` or raises
:class:`ValidationError` with a plain-language message.

Expected header format (comma-delimited, UTF-8 with or without a BOM)::

    Sample_Time-(min),Oil_Pressure-(bar)-[140;160;180],...

``[min;typical;max]`` limits are required on the six reading columns and are
not used on ``Sample_Time``.
"""

from __future__ import annotations

import csv
import io
import os
import re
from dataclasses import dataclass
from typing import BinaryIO

import numpy as np
import pandas as pd

ENCODING = "utf-8-sig"

TIME_COLUMN = "Sample_Time"
READING_COLUMNS = (
    "Oil_Pressure",
    "Oil_Temperature",
    "Pump_Vibration",
    "Cycle_Time",
    "Oil_Level",
    "Filter_Pressure",
)
EXPECTED_COLUMNS = (TIME_COLUMN, *READING_COLUMNS)

# Name-(unit) with an optional trailing -[limits].
_HEADER_RE = re.compile(r"^(?P<name>[^-()\[\]]+)-\((?P<unit>[^()]*)\)(?:-\[(?P<limits>[^\[\]]*)\])?$")
_OTHER_DELIMITERS = (";", "\t", "|")


class ValidationError(ValueError):
    """The file cannot be used. The message is safe to show to the user."""


@dataclass(frozen=True)
class Limits:
    minimum: float
    typical: float
    maximum: float


@dataclass(frozen=True)
class ColumnSpec:
    """Metadata for one column, taken from its header and its data."""

    name: str
    unit: str
    limits: Limits | None  # None for Sample_Time
    decimals: int  # most decimal places found in the column's data
    header: str = ""  # the header text exactly as written in the file


@dataclass(frozen=True)
class PressData:
    frame: pd.DataFrame  # plain column names, float values, EXPECTED_COLUMNS order
    columns: dict[str, ColumnSpec]

    @property
    def n_rows(self) -> int:
        return len(self.frame)


def parse_header(header: str) -> tuple[str, str, Limits | None]:
    """Split ``Oil_Pressure-(bar)-[140;160;180]`` into name, unit and limits."""
    match = _HEADER_RE.match(header.strip())
    if match is None:
        raise ValidationError(
            f"Column header '{header}' is not in the form Name-(unit) or Name-(unit)-[min;typical;max]."
        )
    limits = None
    if match["limits"] is not None:
        parts = match["limits"].split(";")
        try:
            if len(parts) != 3:
                raise ValueError
            limits = Limits(*(float(p) for p in parts))
        except ValueError:
            raise ValidationError(
                f"Column header '{header}' has limits that cannot be read. "
                "Expected three numbers like [140;160;180]."
            ) from None
    return match["name"], match["unit"], limits


def _read_bytes(source: bytes | str | os.PathLike | BinaryIO) -> bytes:
    if isinstance(source, bytes):
        return source
    if isinstance(source, (str, os.PathLike)):
        with open(source, "rb") as handle:
            return handle.read()
    return source.read()


def _decimals(texts: pd.Series) -> int:
    """Most digits after the decimal point in a column of numeric text."""
    return max((len(t.partition(".")[2]) for t in texts), default=0)


def load_press_csv(source: bytes | str | os.PathLike | BinaryIO) -> PressData:
    """Read and validate a press CSV. Raises :class:`ValidationError` if unusable."""
    try:
        text = _read_bytes(source).decode(ENCODING)
    except UnicodeDecodeError:
        raise ValidationError("The file is not UTF-8 text. Please choose a CSV file.") from None

    if not text.strip():
        raise ValidationError("The file is empty.")

    header_line = text.splitlines()[0]
    if "," not in header_line:
        found = next((d for d in _OTHER_DELIMITERS if d in header_line), None)
        if found is not None:
            raise ValidationError(f"The file must be comma-delimited, but it appears to use '{found}'.")

    headers = next(csv.reader(io.StringIO(text)))

    # Column names: seven expected names, each with a parsable header.
    parsed = {}
    for header in headers:
        name, unit, limits = parse_header(header)
        if name in parsed:
            raise ValidationError(f"Column '{name}' appears more than once.")
        parsed[name] = (header, unit, limits)
    missing = [c for c in EXPECTED_COLUMNS if c not in parsed]
    unexpected = [c for c in parsed if c not in EXPECTED_COLUMNS]
    if missing or unexpected:
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected: " + ", ".join(unexpected))
        raise ValidationError("The file does not have the expected columns (" + "; ".join(details) + ").")
    for name in READING_COLUMNS:
        if parsed[name][2] is None:
            raise ValidationError(f"Column '{name}' needs limits in its header, like {name}-(unit)-[min;typical;max].")

    reader = csv.reader(io.StringIO(text))
    next(reader)  # header, already read
    rows = []
    for number, fields in enumerate((r for r in reader if r), start=1):  # skips blank lines
        if len(fields) != len(headers):
            raise ValidationError(f"Data row {number} has {len(fields)} values but the header has {len(headers)}.")
        rows.append(fields)
    raw = pd.DataFrame(rows, columns=headers, dtype=str)

    if raw.empty:
        raise ValidationError("The file has a header but no data rows.")

    # Numeric check on every column; report the first bad cell.
    values = {}
    specs = {}
    for name in EXPECTED_COLUMNS:
        header, unit, limits = parsed[name]
        texts = raw[header].astype(str).str.strip()
        numbers = pd.to_numeric(texts, errors="coerce")
        bad = ~np.isfinite(numbers.to_numpy(dtype=float))
        if bad.any():
            row = int(np.argmax(bad))
            raise ValidationError(
                f"Column '{name}' must be numeric, but data row {row + 1} contains '{texts.iloc[row]}'."
            )
        values[name] = numbers.astype(float)
        specs[name] = ColumnSpec(
            name=name,
            unit=unit,
            limits=None if name == TIME_COLUMN else limits,
            decimals=_decimals(texts),
            header=header,
        )

    return PressData(frame=pd.DataFrame(values), columns=specs)
