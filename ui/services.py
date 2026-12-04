"""Ligação entre o Streamlit e o núcleo: modelos em cache, índice em cache e ingestão de ficheiros."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import streamlit as st

from docuchat.config import Settings
from docuchat.errors import explain_error
from docuchat.library import Library
from docuchat.loaders import SourceFile
from docuchat.models import make_embeddings, make_llm
from docuchat.ocr import make_ocr


def _fp(key: str | None) -> str:
    """Impressão digital da chave (para a cache distinguir chaves sem a guardar em claro)."""
    return hashlib.sha256((key or "").encode()).hexdigest()[:8]


@st.cache_resource(show_spinner=False, max_entries=4)
def _llm(provider: str, model: str, max_tokens: int, base_url: str, key_fp: str, _settings: Settings):
    return make_llm(_settings)


@st.cache_resource(show_spinner=False, max_entries=4)
def _embeddings(embedding_id: str, base_url: str, key_fp: str, _settings: Settings):
    return make_embeddings(_settings)


def get_llm(s: Settings):
    return _llm(s.provider, s.active_chat_model, s.max_output_tokens, s.ollama_base_url, _fp(s.api_key), s)


def get_embeddings(s: Settings):
    return _embeddings(s.embedding_id, s.ollama_base_url, _fp(s.api_key), s)


@st.cache_resource(show_spinner=False, max_entries=4, ttl=60 * 60 * 2)
def _store(doc_ids: tuple[str, ...], embedding_id: str, _library: Library, _embeddings):
    return _library.build_store(doc_ids, _embeddings)


def get_store(library: Library, doc_ids: Sequence[str], s: Settings):
    """Índice FAISS em memória para os documentos escolhidos (a partir dos vetores guardados)."""
    return _store(tuple(sorted(doc_ids)), s.embedding_id, library, get_embeddings(s))


@st.cache_data(show_spinner=False, ttl=20)
def ollama_status(base_url: str, wanted: tuple[str, ...]) -> tuple[bool, list[str]]:
    """(servidor a responder?, modelos que faltam descarregar)."""
    try:
        import ollama

        have = {m.model.split(":")[0] for m in ollama.Client(host=base_url, timeout=2).list().models}
        return True, [w for w in wanted if w.split(":")[0] not in have]
    except Exception:  # noqa: BLE001
        return False, list(wanted)


def ingest(library: Library, s: Settings, files: Sequence[SourceFile]) -> list[str]:
    """Indexa ficheiros com progresso visível. Devolve mensagens de erro (vazio = tudo bem)."""
    errors: list[str] = []
    embeddings, llm = get_embeddings(s), get_llm(s)
    ocr = make_ocr(s, llm, s.ocr_engine)
    with st.status("A preparar…", expanded=True) as status:
        for f in files:
            try:
                status.update(label=f"A ler {f.name}…")
                meta = library.add(f, embeddings, ocr, progress=lambda m: status.update(label=m))
                extra = f" · {meta.ocr_units} página(s) por OCR" if meta.ocr_units else ""
                st.write(f":material/check: {f.name} · {meta.chunks} blocos{extra}")
            except Exception as exc:  # noqa: BLE001 - um ficheiro mau não pára os restantes
                msg = f"{f.name}: {explain_error(exc)}"
                errors.append(msg)
                st.write(f":material/error: {msg}")
        status.update(label="Concluído" if not errors else "Concluído com avisos", state="complete" if not errors else "error")
    return errors
