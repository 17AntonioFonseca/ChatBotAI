"""Documentos: biblioteca, indexação e conversa com fontes (streaming NDJSON)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from docuchat.errors import DocuChatError, explain_error
from docuchat.loaders import SourceFile
from docuchat.ocr import make_ocr
from docuchat.rag import Assistant, to_sources
from docuchat.retrieval import make_retriever

from .app import authed
from .state import AppState

router = APIRouter(prefix="/api")


def line(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False) + "\n"


def _doc(m, state: AppState) -> dict:
    d = asdict(m)
    d["tags"] = list(m.tags)
    d["usable"] = m.embedding_id == state.settings.embedding_id  # False: foi indexado com outro modelo (reindexar)
    return d


@router.get("/docs")
def list_docs(state: AppState = Depends(authed)):
    return [_doc(m, state) for m in state.library().docs()]


@router.post("/docs")
def upload(files: list[UploadFile] = File(...), state: AppState = Depends(authed)):
    s, lib = state.settings, state.library()
    embeddings = state.embeddings()
    try:
        ocr = make_ocr(s, state.llm(), s.ocr_engine) if s.ocr else None
    except DocuChatError:
        ocr = None
    added, errors = [], []
    for up in files:
        data = up.file.read()
        try:
            if len(data) > s.max_file_mb * 1024 * 1024:
                raise DocuChatError(f"Ficheiro com mais de {s.max_file_mb} MB.")
            added.append(_doc(lib.add(SourceFile(up.filename or "ficheiro", data), embeddings, ocr), state))
        except Exception as exc:  # noqa: BLE001 - um ficheiro mau não pára os restantes
            errors.append({"name": up.filename, "error": explain_error(exc)})
    return {"added": added, "errors": errors}


@router.delete("/docs/{doc_id}")
def delete_doc(doc_id: str, state: AppState = Depends(authed)):
    state.library().remove(doc_id)
    return {"ok": True}


@router.put("/docs/{doc_id}/tags")
def set_tags(doc_id: str, body: dict = Body(...), state: AppState = Depends(authed)):
    state.library().set_tags(doc_id, [str(t).strip() for t in body.get("tags", []) if str(t).strip()])
    return {"ok": True}


@router.post("/docs/{doc_id}/reindex")
def reindex(doc_id: str, state: AppState = Depends(authed)):
    state.library().reembed(doc_id, state.embeddings())
    return {"ok": True}


@router.get("/chats")
def list_chats(state: AppState = Depends(authed)):
    return [{k: c[k] for k in ("id", "title", "updated", "doc_ids")} for c in state.library().chats()]


@router.get("/chats/{chat_id}")
def get_chat(chat_id: str, state: AppState = Depends(authed)):
    return state.library().load_chat(chat_id)


@router.delete("/chats/{chat_id}")
def delete_chat(chat_id: str, state: AppState = Depends(authed)):
    state.library().delete_chat(chat_id)
    return {"ok": True}


def answer_from_docs(state: AppState, doc_ids: list[str], question: str, history: list[dict]) -> Iterator[dict]:
    """Eventos: sources, depois tokens. Partilhado com o chat único."""
    lib, s = state.library(), state.settings
    embeddings, llm = state.embeddings(), state.llm()
    store = lib.build_store(doc_ids, embeddings)
    bot = Assistant(store, llm, top_k=s.top_k, history_messages=s.history_messages, retriever=make_retriever(s, lib, doc_ids, store))
    docs = bot.retrieve(bot.standalone_question(history, question))
    yield {"type": "sources", "sources": [asdict(x) for x in to_sources(docs)]}
    for piece in bot.stream_answer(docs, history, question):
        yield {"type": "token", "text": piece}


@router.post("/docs/chat")
def chat(body: dict = Body(...), state: AppState = Depends(authed)):
    lib = state.library()
    question = str(body.get("question", "")).strip()
    doc_ids = [i for i in body.get("doc_ids", []) if i in {m.id for m in lib.docs()}]
    if not question:
        raise HTTPException(400, "Escreve uma pergunta.")
    if not doc_ids:
        raise HTTPException(400, "Escolhe pelo menos um documento.")
    chat_id = body.get("chat_id")
    record = lib.load_chat(chat_id) if chat_id else lib.new_chat(doc_ids)
    history = record["messages"]

    def stream() -> Iterator[str]:
        sources, parts = [], []
        try:
            for event in answer_from_docs(state, doc_ids, question, history):
                if event["type"] == "sources":
                    sources = event["sources"]
                else:
                    parts.append(event["text"])
                yield line(event)
        except Exception as exc:  # noqa: BLE001
            yield line({"type": "error", "message": explain_error(exc)})
            return
        record["doc_ids"] = doc_ids
        record["messages"] += [{"role": "user", "content": question}, {"role": "assistant", "content": "".join(parts), "sources": sources}]
        lib.save_chat(record)
        yield line({"type": "done", "chat_id": record["id"]})

    return StreamingResponse(stream(), media_type="application/x-ndjson")
