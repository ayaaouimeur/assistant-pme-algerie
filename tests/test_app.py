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


@pytest.mark.parametrize("page", ["vues/assistant.py", "vues/simulateurs.py", "vues/sources.py"])
def test_pages_are_signed_once_without_code_links(app, page):
    app.switch_page(page).run()
    shown = [e.proto.body for e in app.get("html")] + [e.value for e in [*app.markdown, *app.caption]]
    assert sum("Conçu par Aya Aouimeur" in text for text in shown) == 1
    assert not any("github" in text.lower() for text in shown if "<style>" not in text)


def test_without_key_the_app_still_helps(app):
    app.chat_input[0].set_value("Dois-je encore payer la TAP ?").run()
    assert not app.exception
    assert "n'est pas activée" in app.info[0].value
    assert any("TAP" in e.label for e in app.expander)


def test_without_key_a_link_request_gets_the_link(app):
    app.chat_input[0].set_value("C'est quoi le site de l'auto-entrepreneur ?").run()
    assert not app.exception
    assert any("https://anae.dz/" in m.value for m in app.markdown)


class FakeModel:
    models = ("faux",)

    def __init__(self, key):
        self.seen = []

    def stream(self, model, system, contents, tools=None):
        FakeModel.last = contents
        yield {"text": "La TAP est supprimée [1].\n@@ documents | Et la TVA ?"}


def test_conversation_with_memory_and_suggestions(app, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "cle-de-test")
    monkeypatch.setattr("pme.llm.Gemini", FakeModel)
    app.chat_input[0].set_value("Dois-je encore payer la TAP ?").run()
    assert not app.exception
    assert any('"Source 1' in m.value for m in app.markdown)
    follow = next(b for b in app.button if b.label == "Et la TVA\u00a0?")
    follow.click().run()
    assert not app.exception
    assert [c["role"] for c in FakeModel.last] == ["user", "model", "user"]
    assert "Et la TVA ?" in FakeModel.last[-1]["parts"][0]["text"]
    next(b for b in app.button if b.label == "Nouvelle conversation").click().run()
    assert app.title[0].value == "Parlons de votre entreprise"


def test_unexpected_failure_still_gives_the_documents(app, monkeypatch):
    class Broken(FakeModel):
        def stream(self, *args):
            raise RuntimeError("panne")
            yield

    monkeypatch.setenv("GEMINI_API_KEY", "autre-cle-de-test")
    monkeypatch.setattr("pme.llm.Gemini", Broken)
    app.chat_input[0].set_value("La TAP existe-t-elle encore pour un magasin ?").run()
    assert not app.exception
    assert "Réessayez" in app.info[0].value and any("TAP" in e.label for e in app.expander)
