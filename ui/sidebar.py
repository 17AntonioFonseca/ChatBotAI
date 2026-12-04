"""Barra lateral: motor, ficheiros, biblioteca, conversas e definições de segurança."""

from __future__ import annotations

import streamlit as st

from docuchat.config import Settings
from docuchat.errors import DocuChatError
from docuchat.library import DocMeta, Library
from docuchat.loaders import SUPPORTED, SourceFile
from ui import components as ui
from ui import services

ENGINES = {"Nuvem · Gemini": "gemini", "Local · Ollama": "ollama"}


# ---------------------------------------------------------------------------- callbacks
def _open_chat(library: Library, chat_id: str) -> None:
    chat = library.load_chat(chat_id)
    st.session_state.chat = chat
    existing = {m.id for m in library.docs()}
    for doc_id in existing:
        st.session_state[f"sel_{doc_id}"] = doc_id in chat["doc_ids"]
    st.session_state.view = "Conversa"


def _new_chat() -> None:
    st.session_state.chat = None
    st.session_state.view = "Conversa"


def _delete_chat(library: Library, chat_id: str) -> None:
    library.delete_chat(chat_id)
    if (st.session_state.chat or {}).get("id") == chat_id:
        st.session_state.chat = None


def _remove_doc(library: Library, doc_id: str) -> None:
    library.remove(doc_id)
    st.session_state.pop(f"sel_{doc_id}", None)


def _save_tags(library: Library, doc_id: str) -> None:
    library.set_tags(doc_id, st.session_state[f"tags_{doc_id}"].split(","))


def _lock() -> None:
    st.session_state.library = None
    st.session_state.chat = None
    st.cache_resource.clear()


def _wipe(library: Library) -> None:
    library.wipe()
    st.session_state.library = None
    st.session_state.chat = None
    st.cache_resource.clear()


# ---------------------------------------------------------------------------- blocos
def _engine_block(settings: Settings, base: Settings) -> Settings:
    current = next(k for k, v in ENGINES.items() if v == settings.provider)
    choice = st.segmented_control("Motor", list(ENGINES), default=current, key="engine_choice", width="stretch")
    if choice and ENGINES[choice] != settings.provider:
        st.session_state.provider = ENGINES[choice]
        st.rerun()

    if settings.is_local:
        ok, missing = services.ollama_status(settings.ollama_base_url, (settings.ollama_chat_model, settings.ollama_embedding_model))
        if not ok:
            st.caption(":orange[Ollama não encontrado.] Instala-o em ollama.com e corre `ollama serve`.")
        elif missing:
            st.caption(":orange[Faltam modelos:] " + ", ".join(f"`ollama pull {m}`" for m in missing))
        else:
            st.caption(":green[Ollama ligado.] Tudo corre neste computador.")
    elif not settings.api_key:
        key = st.text_input("Chave Google AI", type="password", placeholder="Cola a tua GOOGLE_API_KEY",
                            help="Fica só na memória desta sessão. Define GOOGLE_API_KEY no .env para não a pedir.")
        if key:
            st.session_state.api_key = key.strip()
            st.rerun()
    return settings


def _upload_block(library: Library, settings: Settings) -> None:
    for err in st.session_state.pop("flash_errors", []):
        st.warning(err, icon=":material/warning:")
    if not settings.ready:
        return
    n = st.session_state.setdefault("uploader_n", 0)
    ups = st.file_uploader(
        "Adicionar ficheiros",
        type=[e.lstrip(".") for e in SUPPORTED],
        accept_multiple_files=True,
        key=f"uploader_{n}",
        help=f"PDF (também digitalizados), Word, Excel, TXT, MD, CSV · até {settings.max_file_mb} MB cada.",
    )
    if ups:
        files = [SourceFile(u.name, u.getvalue()) for u in ups[: settings.max_files]]
        st.session_state.flash_errors = services.ingest(library, settings, files)
        st.session_state.uploader_n = n + 1  # limpa o seletor
        st.rerun()


def _doc_row(library: Library, m: DocMeta, settings: Settings) -> bool:
    c1, c2 = st.columns([6, 1.4], vertical_alignment="center")
    picked = c1.checkbox(m.name, value=True, key=f"sel_{m.id}")
    with c2.popover(":material/more_horiz:", width="stretch"):
        st.caption(f"{m.units} unidades · {m.chunks} blocos" + (f" · {m.ocr_units} por OCR" if m.ocr_units else ""))
        st.text_input("Etiquetas (separadas por vírgulas)", value=", ".join(m.tags), key=f"tags_{m.id}",
                      on_change=_save_tags, args=(library, m.id))
        if m.embedding_id != settings.embedding_id:
            st.warning("Indexado com outro motor.", icon=":material/sync_problem:")
            if st.button("Reindexar", key=f"re_{m.id}", icon=":material/sync:", width="stretch"):
                with st.spinner("A reindexar…"):
                    library.reembed(m.id, services.get_embeddings(settings))
                st.rerun()
        st.button("Remover", key=f"rm_{m.id}", icon=":material/delete:", width="stretch",
                  on_click=_remove_doc, args=(library, m.id))
    return picked


def _docs_block(library: Library, settings: Settings) -> list[str]:
    docs = library.docs()
    if not docs:
        st.caption("Ainda sem documentos.")
        return []
    tags = library.all_tags()
    wanted = st.pills("Etiquetas", tags, selection_mode="multi", key="tag_filter", label_visibility="collapsed") if tags else []
    selected = []
    for m in docs:
        if wanted and not set(wanted) & set(m.tags):
            continue
        if _doc_row(library, m, settings):
            selected.append(m.id)
    return selected


def _chats_block(library: Library) -> None:
    chats = library.chats()
    st.button("Nova conversa", icon=":material/add:", width="stretch", on_click=_new_chat,
              disabled=st.session_state.chat is None)
    current = (st.session_state.chat or {}).get("id")
    for c in chats[:8]:
        a, b = st.columns([6, 1.2], vertical_alignment="center")
        a.button(c["title"], key=f"chat_{c['id']}", on_click=_open_chat, args=(library, c["id"]), width="stretch",
                 type="primary" if c["id"] == current else "secondary")
        b.button("", key=f"del_{c['id']}", icon=":material/close:", on_click=_delete_chat, args=(library, c["id"]),
                 help="Apagar conversa")


def _security_block(library: Library, settings: Settings) -> None:
    if library.persistent:
        st.button("Bloquear", icon=":material/lock:", width="stretch", on_click=_lock)
        with st.popover("Palavra-passe", icon=":material/key:", width="stretch"):
            with st.form("chpw", border=False):
                old = st.text_input("Atual", type="password")
                new = st.text_input("Nova", type="password")
                go = st.form_submit_button("Alterar", width="stretch")
            if go:
                try:
                    library.vault = library.vault.change_passphrase(old, new)
                    st.success("Palavra-passe alterada.")
                except DocuChatError as exc:
                    st.error(str(exc))
    with st.popover("Apagar tudo", icon=":material/delete_forever:", width="stretch"):
        st.caption("Apaga documentos, vetores, conversas e extrações." + (" Não tem volta." if library.persistent else ""))
        if st.checkbox("Confirmo", key="confirm_wipe"):
            st.button("Apagar definitivamente", icon=":material/delete_forever:", type="primary", width="stretch",
                      on_click=_wipe, args=(library,))


def render(library: Library, settings: Settings, base: Settings) -> tuple[Settings, list[str]]:
    """Desenha a barra lateral. Devolve (definições efetivas, ids dos documentos selecionados)."""
    with st.sidebar:
        st.html('<p class="dc-brand">Docu Chat</p>')
        st.caption("Biblioteca cifrada" if library.persistent else "Sessão temporária · nada é guardado")

        settings = _engine_block(settings, base)
        _upload_block(library, settings)

        st.divider()
        selected = _docs_block(library, settings)

        st.divider()
        _chats_block(library)

        st.divider()
        _security_block(library, settings)

        where = "cifrada em `" + str(library.settings.home) + "`" if library.persistent else "só em memória"
        privacy = (
            "Tudo corre neste computador." if settings.is_local
            else "Os excertos relevantes e as tuas perguntas são enviados à API Google Gemini."
        )
        st.html(f'<p class="dc-note">Biblioteca {where}. {privacy}</p>')
    return settings, selected
