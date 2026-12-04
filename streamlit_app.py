"""Docu Chat — conversa privada com os teus PDFs."""

from __future__ import annotations

import time
import traceback
from html import escape
from pathlib import Path

import streamlit as st

from docuchat.config import Settings, load_settings
from docuchat.errors import DocuChatError, explain_error
from docuchat.models import build_index, make_embeddings, make_llm
from docuchat.pdf import PdfFile
from docuchat.rag import Assistant, to_sources
from ui import components as ui

SAMPLE_PDF = Path(__file__).parent / "samples" / "amazon-q3-2025.pdf"

st.set_page_config(page_title="Docu Chat", page_icon=":material/auto_awesome:", layout="centered")
ui.inject_styles()


# ----------------------------------------------------------------------------------------------
# Estado e recursos em cache
# ----------------------------------------------------------------------------------------------
def init_state() -> None:
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("docs_key", None)
    st.session_state.setdefault("pending", None)
    st.session_state.setdefault("api_key", None)
    st.session_state.setdefault("use_sample", False)


@st.cache_resource(show_spinner=False, max_entries=3, ttl=60 * 60 * 2)
def cached_index(digests: tuple[str, ...], embed_model: str, chunking: tuple[int, int], _files, _settings: Settings):
    """O índice vive só em memória e expira sozinho. A chave é o conteúdo (hash), não o nome."""
    return build_index(_files, _settings, make_embeddings(_settings))


@st.cache_resource(show_spinner=False, max_entries=2)
def cached_llm(chat_model: str, max_tokens: int, _settings: Settings):
    return make_llm(_settings)


def wipe_everything() -> None:
    """Botão 'Apagar tudo': esquece documentos, conversa e índices."""
    st.cache_resource.clear()
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def reset_chat() -> None:
    st.session_state.messages = []


def use_sample() -> None:
    st.session_state.use_sample = True


def pick_suggestion() -> None:
    choice = st.session_state.get("suggestion")
    if choice:
        st.session_state.pending = ui.SUGGESTIONS[choice]
    st.session_state.suggestion = None


init_state()
settings = load_settings()
if not settings.api_key and st.session_state.api_key:
    settings = settings.with_key(st.session_state.api_key)

# ----------------------------------------------------------------------------------------------
# Barra lateral
# ----------------------------------------------------------------------------------------------
with st.sidebar:
    st.html('<p class="dc-brand">Docu Chat</p>')
    st.caption("Conversa privada com os teus PDFs")

    if not settings.api_key:
        key = st.text_input(
            "Chave Google AI",
            type="password",
            placeholder="Cola aqui a tua GOOGLE_API_KEY",
            help="Fica só na memória desta sessão. Para não a voltares a pedir, define GOOGLE_API_KEY no ficheiro .env.",
        )
        if key:
            st.session_state.api_key = key.strip()
            st.rerun()

    uploads = st.file_uploader(
        "Documentos",
        type="pdf",
        accept_multiple_files=True,
        help=f"Até {settings.max_files} PDFs, {settings.max_pdf_mb} MB cada.",
    )

    files: list[PdfFile] = []
    if uploads:
        st.session_state.use_sample = False  # um upload real substitui o exemplo
        for up in uploads[: settings.max_files]:
            files.append(PdfFile(name=up.name, data=up.getvalue()))
        if len(uploads) > settings.max_files:
            st.warning(f"Só uso os primeiros {settings.max_files} ficheiros.")
    elif st.session_state.use_sample and SAMPLE_PDF.exists():
        files.append(PdfFile(name=SAMPLE_PDF.name, data=SAMPLE_PDF.read_bytes()))
    for f in files:
        st.html(f'<div class="dc-doc"><span>{escape(f.name)}</span><span>{f.size_mb:.1f} MB</span></div>')

    st.divider()
    st.button("Nova conversa", icon=":material/add:", on_click=reset_chat, disabled=not st.session_state.messages, width="stretch")
    st.button("Apagar tudo", icon=":material/delete:", on_click=wipe_everything, width="stretch",
              help="Esquece documentos, conversa e índices desta sessão.")

    if st.session_state.messages and files:
        st.download_button(
            "Descarregar conversa",
            ui.conversation_markdown(st.session_state.messages, [f.name for f in files]),
            file_name="conversa-docu-chat.md",
            mime="text/markdown",
            icon=":material/download:",
            width="stretch",
        )

    st.html(
        '<p class="dc-note">Os PDFs ficam só em memória, nunca em disco. Para pesquisar e responder, '
        "os excertos relevantes são enviados à API Google Gemini.</p>"
    )

# ----------------------------------------------------------------------------------------------
# Corpo
# ----------------------------------------------------------------------------------------------
if not settings.api_key:
    ui.hero()
    st.info("Define a tua chave na barra lateral (ou GOOGLE_API_KEY no ficheiro .env) para começar.", icon=":material/key:")
    st.stop()

if not files:
    ui.hero()
    if SAMPLE_PDF.exists():
        _, mid, _ = st.columns([1, 1.4, 1])
        mid.button("Experimentar com um exemplo", icon=":material/play_arrow:", on_click=use_sample, width="stretch")
    st.stop()

# Documentos novos => conversa nova (evita respostas misturadas)
docs_key = tuple(f.digest for f in files)
if st.session_state.docs_key != docs_key:
    st.session_state.docs_key = docs_key
    st.session_state.messages = []

try:
    with st.spinner("A ler e indexar os documentos…"):
        store = cached_index(
            docs_key,
            settings.embedding_model,
            (settings.chunk_size, settings.chunk_overlap),
            files,
            settings,
        )
        llm = cached_llm(settings.chat_model, settings.max_output_tokens, settings)
except Exception as exc:  # noqa: BLE001 - queremos mostrar uma mensagem humana, não um traceback
    st.error(explain_error(exc), icon=":material/error:")
    if not isinstance(exc, DocuChatError):
        with st.expander("Detalhes técnicos", type="compact"):
            st.code("".join(traceback.format_exception(exc)), language="text")
    st.stop()

assistant = Assistant(store, llm, top_k=settings.top_k, history_messages=settings.history_messages)

typed = st.chat_input("Pergunta algo sobre os documentos…", submit_mode="disable", max_chars=2000)
question = st.session_state.pending or typed
st.session_state.pending = None

if not st.session_state.messages and not question:
    ui.greeting([f.name for f in files])
    st.pills(
        "Sugestões",
        list(ui.SUGGESTIONS),
        key="suggestion",
        on_change=pick_suggestion,
        label_visibility="collapsed",
    )

for m in st.session_state.messages:
    with st.chat_message(m["role"], avatar=":material/person:" if m["role"] == "user" else ":material/auto_awesome:"):
        st.markdown(ui.escape_math(m["content"]))
        if m["role"] == "assistant":
            ui.sources_block(m.get("sources", []))

if question:
    history = list(st.session_state.messages)

    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(ui.escape_math(question))

    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        started = time.perf_counter()
        try:
            with st.status(":shimmer[A pensar]", type="compact") as status:
                if history:
                    with st.status("A perceber a pergunta", type="step"):
                        standalone = assistant.standalone_question(history, question)
                        st.caption(standalone)
                else:
                    standalone = question
                with st.status("A procurar nos documentos", type="step"):
                    docs = assistant.retrieve(standalone)
                    sources = to_sources(docs)
                    st.caption(" · ".join(f"{s.file} p. {s.page}" for s in sources))
                status.update(label=f"Encontrei {len(sources)} passagens em {time.perf_counter() - started:.1f}s", state="complete")

            raw: list[str] = []

            def tokens():
                for piece in assistant.stream_answer(docs, history, question):
                    raw.append(piece)
                    yield ui.escape_math(piece)

            st.write_stream(tokens())
            answer = "".join(raw)  # guardamos o texto original; o escape é só de visualização
            ui.sources_block(sources)
        except Exception as exc:  # noqa: BLE001
            st.error(explain_error(exc), icon=":material/error:")
            with st.expander("Detalhes técnicos", type="compact"):
                st.code("".join(traceback.format_exception(exc)), language="text")
            st.stop()

    st.session_state.messages += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer, "sources": sources},
    ]
    st.rerun()  # reabilita a caixa de escrita e atualiza a barra lateral (botões, exportar)
