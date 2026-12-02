"""Smoke test of the Streamlit page with no file chosen (uploads are not supported by AppTest)."""

from conftest import ROOT
from streamlit.testing.v1 import AppTest


def test_no_file_shows_prompt_and_disables_playback():
    at = AppTest.from_file(str(ROOT / "src" / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("Choose a CSV file" in i.value for i in at.info)
    buttons = {b.label: b for b in at.button}
    assert set(buttons) == {"Start", "Pause", "Restart"}
    assert all(b.disabled for b in buttons.values())
    assert not at.dataframe and not at.metric  # no data shown before a file is chosen
