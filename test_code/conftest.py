"""Make the modules in src/ importable from the tests."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

SAMPLE_CSV = ROOT / "SDR_test_files" / "SDR_WithErrors_01.csv"
