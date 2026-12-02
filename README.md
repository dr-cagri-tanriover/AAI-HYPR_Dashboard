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

## Running the dashboard

uv runs commands inside the project's `.venv`, so no activation is needed:

```powershell
uv run streamlit run src/app.py
```

## Running the tests

```powershell
uv run python -m pytest test_code
```
