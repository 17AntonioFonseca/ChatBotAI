"""Biblioteca: documentos indexados, conversas e extrações, sobre um Vault (cifrado) ou MemoryVault.

Os vetores ficam guardados, por isso reabrir a biblioteca não volta a gastar a API de embeddings.
"""

from __future__ import annotations

import base64
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from .config import Settings
from .errors import DocuChatError
from .loaders import SourceFile, load_units, to_chunks
from .ocr import OcrFn

Progress = Callable[[str], None]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------- embeddings
def embed_texts(
    embeddings: Embeddings,
    texts: Sequence[str],
    batch: int = 32,
    progress: Progress | None = None,
    retries: int = 4,
    sleep: Callable[[float], None] = time.sleep,
) -> np.ndarray:
    """Embeddings em lotes, com repetição e espera crescente se a API pedir calma (quota)."""
    out: list[list[float]] = []
    for start in range(0, len(texts), batch):
        part = list(texts[start : start + batch])
        for attempt in range(retries):
            try:
                out.extend(embeddings.embed_documents(part))
                break
            except Exception as exc:  # noqa: BLE001
                busy = any(k in str(exc).lower() for k in ("429", "quota", "rate", "resource_exhausted", "unavailable"))
                if attempt == retries - 1 or not busy:
                    raise
                sleep(2 ** (attempt + 1) * 3)
        if progress:
            progress(f"A indexar… {min(start + batch, len(texts))}/{len(texts)} blocos")
    return np.asarray(out, dtype=np.float32)


def _pack(vectors: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(vectors, dtype=np.float32).tobytes()).decode()


def _unpack(blob: str, count: int) -> np.ndarray:
    arr = np.frombuffer(base64.b64decode(blob), dtype=np.float32)
    return arr.reshape(count, -1) if count else arr.reshape(0, 0)


# ---------------------------------------------------------------------------- modelos de dados
@dataclass(frozen=True)
class DocMeta:
    id: str
    name: str
    ext: str
    added: str
    units: int
    chunks: int
    ocr_units: int
    embedding_id: str
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, d: dict) -> "DocMeta":
        return cls(**{**d, "tags": tuple(d.get("tags", []))})

    def to_dict(self) -> dict:
        return {**self.__dict__, "tags": list(self.tags)}


class Library:
    def __init__(self, vault, settings: Settings):
        self.vault = vault
        self.settings = settings

    @property
    def persistent(self) -> bool:
        return bool(getattr(self.vault, "persistent", False))

    # ------------------------------------------------------------------ documentos
    def docs(self) -> list[DocMeta]:
        metas = [DocMeta.from_dict(self.vault.get("docs", i)) for i in self.vault.ids("docs")]
        return sorted(metas, key=lambda m: m.added, reverse=True)

    def get_meta(self, doc_id: str) -> DocMeta:
        return DocMeta.from_dict(self.vault.get("docs", doc_id))

    def doc_id(self, f: SourceFile) -> str:
        return f.digest[:32]

    def add(
        self,
        f: SourceFile,
        embeddings: Embeddings,
        ocr: OcrFn | None = None,
        progress: Progress | None = None,
        tags: Sequence[str] = (),
    ) -> DocMeta:
        """Lê, divide, calcula vetores e guarda. Se o mesmo conteúdo já existe, reutiliza."""
        doc_id = self.doc_id(f)
        if doc_id in self.vault.ids("docs"):
            meta = self.get_meta(doc_id)
            if meta.embedding_id != self.settings.embedding_id:
                self.reembed(doc_id, embeddings, progress)
                meta = self.get_meta(doc_id)
            return meta

        units = load_units(f, self.settings, ocr, progress)
        chunks = to_chunks(units, f.name, self.settings)
        vectors = embed_texts(embeddings, [c.page_content for c in chunks], progress=progress)

        meta = DocMeta(
            id=doc_id, name=f.name, ext=f.ext, added=now_iso(), units=len(units), chunks=len(chunks),
            ocr_units=sum(u.ocr for u in units), embedding_id=self.settings.embedding_id, tags=tuple(tags),
        )
        self.vault.put(
            "vecs", doc_id,
            {
                "chunks": [{"text": c.page_content, "page": c.metadata["page"], "label": c.metadata["label"]} for c in chunks],
                "vectors": _pack(vectors),
            },
        )
        self.vault.put("docs", doc_id, meta.to_dict())
        return meta

    def reembed(self, doc_id: str, embeddings: Embeddings, progress: Progress | None = None) -> None:
        """Recalcula os vetores (ex.: mudaste de modelo/provider). Usa o texto já guardado."""
        pack = self.vault.get("vecs", doc_id)
        vectors = embed_texts(embeddings, [c["text"] for c in pack["chunks"]], progress=progress)
        self.vault.put("vecs", doc_id, {**pack, "vectors": _pack(vectors)})
        meta = self.get_meta(doc_id)
        self.vault.put("docs", doc_id, {**meta.to_dict(), "embedding_id": self.settings.embedding_id})

    def set_tags(self, doc_id: str, tags: Sequence[str]) -> None:
        meta = self.get_meta(doc_id)
        clean = sorted({t.strip().lower() for t in tags if t.strip()})
        self.vault.put("docs", doc_id, {**meta.to_dict(), "tags": clean})

    def remove(self, doc_id: str) -> None:
        self.vault.delete("docs", doc_id)
        self.vault.delete("vecs", doc_id)

    def all_tags(self) -> list[str]:
        return sorted({t for m in self.docs() for t in m.tags})

    # ------------------------------------------------------------------ pesquisa
    def load_chunks(self, doc_ids: Sequence[str]) -> tuple[list[Document], np.ndarray]:
        docs: list[Document] = []
        mats: list[np.ndarray] = []
        for doc_id in doc_ids:
            meta, pack = self.get_meta(doc_id), self.vault.get("vecs", doc_id)
            if meta.embedding_id != self.settings.embedding_id:
                raise DocuChatError(
                    f"'{meta.name}' foi indexado com outro modelo ({meta.embedding_id}). Usa 'Reindexar' na biblioteca."
                )
            for c in pack["chunks"]:
                docs.append(Document(page_content=c["text"], metadata={"source": meta.name, "page": c["page"], "label": c["label"]}))
            mats.append(_unpack(pack["vectors"], len(pack["chunks"])))
        return docs, (np.vstack(mats) if mats else np.zeros((0, 0), dtype=np.float32))

    def build_store(self, doc_ids: Sequence[str], embeddings: Embeddings) -> FAISS:
        """Índice FAISS em memória a partir dos vetores guardados (sem chamar a API de embeddings)."""
        docs, vectors = self.load_chunks(doc_ids)
        if not docs:
            raise DocuChatError("Escolhe pelo menos um documento.")
        return FAISS.from_embeddings(
            [(d.page_content, v) for d, v in zip(docs, vectors.tolist())],
            embeddings,
            metadatas=[d.metadata for d in docs],
        )

    def full_docs(self, doc_ids: Sequence[str]) -> list[Document]:
        """O documento inteiro, uma entrada por página/folha/secção (para documentos pequenos: sem pesquisa)."""
        docs: list[Document] = []
        for doc_id in doc_ids:
            meta, pack = self.get_meta(doc_id), self.vault.get("vecs", doc_id)
            by_label: dict[str, tuple[int, list[str]]] = {}
            for c in pack["chunks"]:
                page, parts = by_label.setdefault(c["label"], (c["page"], []))
                parts.append(c["text"])
            for label, (page, parts) in by_label.items():
                docs.append(Document(page_content="\n".join(parts), metadata={"source": meta.name, "page": page, "label": label}))
        return docs

    def full_text(self, doc_id: str, max_chars: int = 60000) -> str:
        """Texto do documento (para extração estruturada), cortado para caber no modelo."""
        pack = self.vault.get("vecs", doc_id)
        text = "\n\n".join(f"[{c['label']}]\n{c['text']}" for c in pack["chunks"])
        return text[:max_chars]

    # ------------------------------------------------------------------ conversas
    def new_chat(self, doc_ids: Sequence[str]) -> dict:
        return {"id": uuid.uuid4().hex[:16], "title": "Nova conversa", "doc_ids": list(doc_ids),
                "created": now_iso(), "updated": now_iso(), "messages": []}

    def save_chat(self, chat: dict) -> None:
        chat["updated"] = now_iso()
        if chat["title"] == "Nova conversa" and chat["messages"]:
            first = chat["messages"][0]["content"].strip().replace("\n", " ")
            chat["title"] = first[:60] + ("…" if len(first) > 60 else "")
        self.vault.put("chats", chat["id"], chat)

    def chats(self) -> list[dict]:
        out = [self.vault.get("chats", i) for i in self.vault.ids("chats")]
        return sorted(out, key=lambda c: c["updated"], reverse=True)

    def load_chat(self, chat_id: str) -> dict:
        return self.vault.get("chats", chat_id)

    def delete_chat(self, chat_id: str) -> None:
        self.vault.delete("chats", chat_id)

    # ------------------------------------------------------------------ extrações
    def save_extraction(self, record: dict) -> str:
        record.setdefault("id", uuid.uuid4().hex[:16])
        record.setdefault("created", now_iso())
        self.vault.put("extractions", record["id"], record)
        return record["id"]

    def extractions(self) -> list[dict]:
        out = [self.vault.get("extractions", i) for i in self.vault.ids("extractions")]
        return sorted(out, key=lambda r: r["created"], reverse=True)

    def delete_extraction(self, record_id: str) -> None:
        self.vault.delete("extractions", record_id)

    def wipe(self) -> None:
        self.vault.wipe()
