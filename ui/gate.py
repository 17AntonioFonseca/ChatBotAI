"""Ecrã de entrada: criar/desbloquear a biblioteca cifrada, ou usar uma sessão temporária."""

from __future__ import annotations

import streamlit as st

from docuchat.config import Settings
from docuchat.errors import DocuChatError
from docuchat.library import Library
from docuchat.vault import MemoryVault, Vault
from ui import components as ui


def _open(vault, base: Settings) -> None:
    st.session_state.library = Library(vault, base)
    st.session_state.chat = None


def render(base: Settings) -> None:
    exists = Vault.exists(base.home)
    ui.hero(
        sub="A tua biblioteca guarda-se cifrada neste computador. Sem a palavra-passe, os ficheiros são ilegíveis."
    )
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        if exists:
            with st.form("unlock", border=False):
                pw = st.text_input("Palavra-passe", type="password", placeholder="Palavra-passe da biblioteca")
                go = st.form_submit_button("Desbloquear", icon=":material/lock_open:", width="stretch")
            if go:
                try:
                    _open(Vault.unlock(base.home, pw), base)
                    st.rerun()
                except DocuChatError as exc:
                    st.error(str(exc), icon=":material/error:")
        else:
            with st.form("create", border=False):
                pw = st.text_input("Escolhe uma palavra-passe", type="password", placeholder="Mínimo 8 caracteres")
                pw2 = st.text_input("Repete a palavra-passe", type="password", placeholder="Repete")
                go = st.form_submit_button("Criar biblioteca cifrada", icon=":material/lock:", width="stretch")
            st.caption("Atenção: se a perderes, **não há recuperação**. É assim que a cifra protege os teus dados.")
            if go:
                if pw != pw2:
                    st.error("As palavras-passe não coincidem.", icon=":material/error:")
                else:
                    try:
                        _open(Vault.create(base.home, pw), base)
                        st.rerun()
                    except DocuChatError as exc:
                        st.error(str(exc), icon=":material/error:")

        st.button(
            "Usar sessão temporária (não guarda nada)",
            icon=":material/visibility_off:",
            width="stretch",
            on_click=lambda: _open(MemoryVault(), base),
        )
