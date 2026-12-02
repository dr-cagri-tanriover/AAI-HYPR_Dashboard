"""Record the rows shown on the dashboard, save them, and compare with the source.

No Streamlit code lives here. The dashboard calls :meth:`DisplayRecorder.record`
with the exact text it displayed for each row. After a full playback the text is
written to ``temp/last_displayed_SDR_file.csv`` in the same format as the source
file (UTF-8 BOM, comma delimiter, same header text, CRLF line endings).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import numpy as np

from data_loader import EXPECTED_COLUMNS, PressData, ValidationError, load_press_csv

OUTPUT_FILE_NAME = "last_displayed_SDR_file.csv"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "temp"
OUTPUT_PATH = OUTPUT_DIR / OUTPUT_FILE_NAME

_BOM = "﻿"
_EOL = "\r\n"


@dataclass
class DisplayRecorder:
    """Collects the displayed text of each row, in the order it was shown."""

    headers: tuple[str, ...]  # header text per column, in EXPECTED_COLUMNS order
    rows: list[tuple[str, ...]] = field(default_factory=list)
    last_row_number: int = 0

    def record(self, row_number: int, displayed: Mapping[str, str]) -> None:
        """Add the row just displayed. Redrawing the same row again adds nothing."""
        if row_number == self.last_row_number:
            return
        self.rows.append(tuple(displayed[name] for name in EXPECTED_COLUMNS))
        self.last_row_number = row_number

    def reset(self) -> None:
        """Throw away everything recorded so far."""
        self.rows.clear()
        self.last_row_number = 0

    def to_csv_bytes(self) -> bytes:
        lines = [",".join(self.headers)] + [",".join(row) for row in self.rows]
        return (_BOM + _EOL.join(lines) + _EOL).encode("utf-8")


def recorder_for(press: PressData) -> DisplayRecorder:
    return DisplayRecorder(headers=tuple(press.columns[name].header for name in EXPECTED_COLUMNS))


@dataclass(frozen=True)
class MatchResult:
    matching: int
    total: int  # rows in the source file

    @property
    def percent(self) -> float:
        return 100.0 * self.matching / self.total if self.total else 0.0

    @property
    def text(self) -> str:
        return f"{self.percent:.1f}%"


def compare_with_source(source: PressData, output_csv: bytes) -> MatchResult:
    """Row n of the output must equal row n of the source in all seven columns."""
    total = source.n_rows
    try:
        output = load_press_csv(output_csv)
    except ValidationError:
        return MatchResult(0, total)
    a = source.frame[list(EXPECTED_COLUMNS)].to_numpy()
    b = output.frame[list(EXPECTED_COLUMNS)].to_numpy()
    n = min(len(a), len(b))
    matching = int((a[:n] == b[:n]).all(axis=1).sum())
    return MatchResult(matching, total)


def save_and_compare(recorder: DisplayRecorder, source: PressData, path: Path = OUTPUT_PATH) -> MatchResult:
    """Write the recorded rows to ``path`` (overwriting), read them back and compare."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(recorder.to_csv_bytes())
    return compare_with_source(source, path.read_bytes())
