# Project notes for Claude

## Environment and dependencies

- Python 3.12 in `.venv`. Run through uv: `uv run streamlit run src/app.py`, `uv run python -m pytest test_code`.
- Use uv for all dependency management, never pip, venv, virtualenv or conda. Ask before adding any new third-party dependency.
- After any dependency change run `uv lock` and `uv pip compile pyproject.toml -o requirements.txt`, and commit `pyproject.toml`, `uv.lock` and `requirements.txt` together.
- Keep Plotly installed, although the current visuals are inline SVG.

## Git

- Work in the local project folder. Develop and test on `Experimentation_branch_1`.
- No Claude co-author or attribution lines.
- One feature at a time, one commit per feature.
- Demo versions are annotated tags `demo-vN` (demo-v1 to demo-v6 so far).

## Layout

- `src/app.py` is the Streamlit entry point. `data_loader.py`, `playback.py`, `recorder.py` and `visuals.py` hold the logic. `src/main.py` is an unused placeholder.
- `test_code/` has tests and test data, `SDR_test_files/` the sample input, `assets/<sensor name in lower case>.png` the icons, `.streamlit/config.toml` the pale yellow light theme. `temp/` is tracked and generated CSVs are ignored.

## Dashboard decisions

- Dials and thermometers stay instead of separate metric cards. Row one: oil pressure, oil temperature (deep orange), oil level (deep gray), all dials. Row two: pump vibration, cycle time, filter pressure (thermometers). A separator sits between the rows.
- Limits come from the file headers. Values are rounded to the data's decimals before comparing. In range is green, outside is red. Past a scale end the needle or fill stops and the exact number still shows.
- Playback speed is a multiplier (1.0 = one row per second), and no row is skipped.
- After a full playback the displayed rows are saved to `temp/last_displayed_SDR_file.csv` and the match percentage is shown.
- Sample_Time is minutes since the start. Target screen is 1920x1080. Report exports are left out for now.

## Planned features, not started until the owner says so

1. "ABOVE MAX" or "BELOW MIN" tags.
2. F03 out-of-range counts.
3. F04 trend charts.
4. Trends button and back button, with playback pausing on every switch.
