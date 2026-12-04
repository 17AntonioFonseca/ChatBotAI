"""Testes de fumo da interface (headless, sem browser nem API)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from docuchat.vault import Vault

APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCUCHAT_HOME", str(tmp_path / "lib"))
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("DOCUCHAT_PROVIDER", "gemini")
    return tmp_path / "lib"


def _app():
    return AppTest.from_file(APP, default_timeout=30)


def test_first_run_offers_to_create_the_library(home):
    at = _app().run()
    assert not at.exception
    assert [t.label for t in at.text_input] == ["Escolhe uma palavra-passe", "Repete a palavra-passe"]


def test_create_library_then_lands_on_empty_state(home):
    at = _app().run()
    at.text_input[0].set_value("uma-frase-segura")
    at.text_input[1].set_value("uma-frase-segura")
    at.button[0].click().run()
    assert not at.exception and Vault.exists(home)
    assert any("Biblioteca cifrada" in c.value for c in at.sidebar.caption)


def test_mismatched_passwords_are_rejected(home):
    at = _app().run()
    at.text_input[0].set_value("uma-frase-segura")
    at.text_input[1].set_value("outra-diferente-1")
    at.button[0].click().run()
    assert not Vault.exists(home) and any("coincidem" in e.value for e in at.error)


def test_unlock_wrong_then_right(home):
    Vault.create(home, "uma-frase-segura")
    at = _app().run()
    assert at.text_input[0].label == "Palavra-passe"
    at.text_input[0].set_value("errada-errada-1")
    at.button[0].click().run()
    assert any("errada" in e.value.lower() for e in at.error)
    at.text_input[0].set_value("uma-frase-segura")
    at.button[0].click().run()
    assert not at.exception and not at.error


def test_temporary_session_needs_no_vault(home):
    at = _app().run()
    next(b for b in at.button if "temporária" in b.label).click().run()
    assert not at.exception and not Vault.exists(home)
    assert any("Sessão temporária" in c.value for c in at.sidebar.caption)
