from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from pme.search import Search

APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr("vues.commun.build_search", Search)
    return AppTest.from_file(APP, default_timeout=60).run()


@pytest.mark.parametrize("page", ["vues/assistant.py", "vues/simulateurs.py", "vues/sources.py"])
def test_pages_open(app, page):
    app.switch_page(page).run()
    assert not app.exception


def test_without_key_the_app_shows_passages(app):
    app.chat_input[0].set_value("Dois-je encore payer la TAP ?").run()
    assert not app.exception
    assert "n'est pas activée" in app.info[0].value
    assert any("TAP" in e.label for e in app.expander)
