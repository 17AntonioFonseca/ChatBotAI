"""Testes de fumo da interface (headless, sem browser nem API)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


def _app(monkeypatch, key):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    if key:
        monkeypatch.setenv("GOOGLE_API_KEY", key)
    return AppTest.from_file(APP, default_timeout=30)


def test_asks_for_key_when_missing(monkeypatch):
    at = _app(monkeypatch, None).run()
    assert not at.exception
    assert any("chave" in i.value.lower() for i in at.info)
    assert at.text_input[0].label == "Chave Google AI"


def test_landing_without_documents(monkeypatch):
    at = _app(monkeypatch, "test-key").run()
    assert not at.exception
    assert not at.chat_input  # sem documentos não há conversa
