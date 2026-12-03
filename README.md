# AAI-HYPR Dashboard

A Python dashboard for a hydraulic pump, prepared using agentic AI.

## Requirements

- Python 3.12 (see `.python-version`)
- [uv](https://docs.astral.sh/uv/) for the virtual environment and dependencies

## Setup with uv

```powershell
uv venv .venv --python "C:\Program Files\Python312\python.exe"
.venv\Scripts\activate
uv sync
```

## Setup without uv

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Managing dependencies

Dependencies are managed with uv only. After every `uv add`, `uv remove`, or
manual edit to `pyproject.toml`, run both commands below so `uv.lock` and
`requirements.txt` stay in sync, and commit all three files together:

```powershell
uv lock
uv pip compile pyproject.toml -o requirements.txt
```

## What the dashboard shows

- Two rows of three indicators with a separator line between them:
  - first row: oil pressure, oil temperature, oil level
  - second row: pump vibration, cycle time, filter pressure
- **The three oil readings** are dials with the needle, exact value, and Min, Typical and Max marked:
  - oil pressure (scale 100 to 200)
  - oil temperature (scale 30 to 70), with a deep orange rim and face
  - oil level (scale 60 to 100), with a deep gray rim and face
- **The other three readings** are themed thermometers.
- A pale yellow page background, set in `.streamlit/config.toml` (read when the dashboard is run from the project root).
- Each sensor shows its icon from `assets/`, named after the sensor in lower case (for example `assets/oil_level.png`). Replace a file to change that icon, then restart the dashboard.
- Values between Min and Max (inclusive) are green, anything outside is red. If a value is beyond the end of a scale, the needle or fill stops at the end of the scale and the exact number is still shown.
- Min, Typical and Max come from each file's headers, for example `Oil_Pressure-(bar)-[140;160;180]`.

## Last displayed file and match percentage

While a file plays, the dashboard records the rows exactly as they are displayed. After the whole file has played once, it
writes `temp/last_displayed_SDR_file.csv` (same format as the source file, overwriting the previous one), compares each row with the
same-numbered row of the source file and shows the percentage of matching rows (100.0% expected). The percentage is hidden until a
full playback has finished, and again on Restart or when a new file is chosen. A partial run (restart, or a new file before the last
row) writes nothing. The `temp` folder is tracked in git through `temp/.gitkeep`; the generated CSV is ignored.

## Running the dashboard

uv runs commands inside the project's `.venv`, so no activation is needed:

```powershell
uv run streamlit run src/app.py
```

## Running the tests

```powershell
uv run python -m pytest test_code
```
