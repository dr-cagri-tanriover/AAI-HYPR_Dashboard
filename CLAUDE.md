# Project notes for Claude

- Python 3.12 (`C:\Program Files\Python312\python.exe`), virtual environment in `.venv`.
- Activate `.venv\Scripts\activate` before running any project command.
- Use uv for all dependency management. Never use pip, venv, virtualenv or conda directly.
- Ask before adding any new third-party dependency.
- After every `uv add`, `uv remove`, or manual edit to `pyproject.toml`, run:
  - `uv lock`
  - `uv pip compile pyproject.toml -o requirements.txt`

  `pyproject.toml`, `uv.lock` and `requirements.txt` must always be committed together and stay in sync.
