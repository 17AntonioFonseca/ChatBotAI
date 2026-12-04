"""Docu Chat: biblioteca privada e cifrada, com conversa, extração de dados e prazos."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from docuchat.config import load_settings
from docuchat.loaders import SourceFile
from ui import components as ui
from ui import gate, services, sidebar, views

SAMPLE_PDF = Path(__file__).parent / "samples" / "amazon-q3-2025.pdf"
VIEWS = ["Conversa", "Extrair", "Prazos"]

st.set_page_config(page_title="Docu Chat", page_icon=":material/auto_awesome:", layout="wide")

for key, default in {"library": None, "chat": None, "pending": None, "provider": None, "api_key": None, "view": "Conversa"}.items():
    st.session_state.setdefault(key, default)
ui.inject_styles(wide=st.session_state.library is not None and st.session_state.view in ("Extrair", "Prazos"))

base = load_settings()
settings = base.with_provider(st.session_state.provider or base.provider)
if not settings.api_key and st.session_state.api_key:
    settings = settings.with_key(st.session_state.api_key)

# ---- 1) entrada: criar/desbloquear a biblioteca -------------------------------------------------
library = st.session_state.library
if library is None:
    gate.render(base)
    st.stop()
library.settings = settings

# ---- 2) barra lateral ---------------------------------------------------------------------------
settings, selected = sidebar.render(library, settings, base)
library.settings = settings

if not settings.ready:
    ui.hero()
    st.info("Define a tua chave na barra lateral (ou GOOGLE_API_KEY no ficheiro .env), ou muda para o motor local.", icon=":material/key:")
    st.stop()

# ---- 3) biblioteca vazia ------------------------------------------------------------------------
if not library.docs():
    ui.hero(title="A biblioteca está <em>vazia</em>")
    if SAMPLE_PDF.exists():
        _, mid, _ = st.columns([1, 1.4, 1])
        if mid.button("Experimentar com um exemplo", icon=":material/play_arrow:", width="stretch"):
            st.session_state.flash_errors = services.ingest(library, settings, [SourceFile(SAMPLE_PDF.name, SAMPLE_PDF.read_bytes())])
            st.rerun()
    st.stop()

# ---- 4) vistas ----------------------------------------------------------------------------------
left, right = st.columns([5, 2], vertical_alignment="center")
view = left.segmented_control("Vista", VIEWS, default="Conversa", key="view", label_visibility="collapsed") or "Conversa"
with right:
    if view == "Conversa":
        views.chat_export(st.session_state.chat)

if view == "Conversa":
    views.chat_view(library, settings, selected)
elif view == "Extrair":
    views.extract_view(library, settings, selected)
else:
    views.deadlines_view(library)
