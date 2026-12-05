"""Recuperação de excertos: pesquisa híbrida (palavras-chave + vetorial).

O BM25 apanha o que os vetores deixam escapar (siglas, números, nomes próprios);
os vetores apanham o que as palavras-chave não veem (paráfrases, outro idioma).
Cada lado produz uma lista ordenada e a fusão por posições (RRF) junta-as.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

from .config import RETRIEVAL_MODES, Settings

if TYPE_CHECKING:
    from .library import Library

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Minúsculas, sem acentos; guarda siglas e números (2 ou mais caracteres)."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return [t for t in _TOKEN.findall(plain) if len(t) >= 2]


def bm25_scores(query_tokens: list[str], corpus_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """BM25 Okapi: uma pontuação por texto do corpus (0 se não partilha nenhuma palavra)."""
    n = len(corpus_tokens)
    if n == 0:
        return []
    avg_len = (sum(len(d) for d in corpus_tokens) / n) or 1.0
    df: Counter[str] = Counter()
    for doc in corpus_tokens:
        df.update(set(doc))
    scores = []
    for doc in corpus_tokens:
        tf = Counter(doc)
        score = 0.0
        for term in set(query_tokens):
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(doc) / avg_len))
        scores.append(score)
    return scores


def reciprocal_rank_fusion(rankings: Sequence[Sequence[int]], k: int = 60) -> list[int]:
    """Junta listas ordenadas de ids: soma 1/(k+posição) por lista; maior soma primeiro."""
    fused: Counter[int] = Counter()
    for ranking in rankings:
        for position, item in enumerate(ranking):
            fused[item] += 1.0 / (k + position + 1)
    return [item for item, _ in sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))]


def _key(doc: Document) -> tuple[str, str, int]:
    m = doc.metadata
    return (str(m.get("source")), str(m.get("label")), hash(doc.page_content))


class HybridRetriever:
    """BM25 + pesquisa vetorial, fundidos por posições. Mantém os metadados de cada excerto."""

    def __init__(self, docs: Sequence[Document], store: FAISS, k: int, fetch_k: int | None = None):
        self._docs = list(docs)
        self._store = store
        self._k = k
        self._fetch_k = fetch_k or max(k * 4, 20)
        self._corpus = [tokenize(d.page_content) for d in self._docs]
        self._index = {}
        for i, d in enumerate(self._docs):
            self._index.setdefault(_key(d), i)

    def invoke(self, query: str) -> list[Document]:
        if not self._docs:
            return []
        fetch = min(self._fetch_k, len(self._docs))
        scores = bm25_scores(tokenize(query), self._corpus)
        by_words = [i for i in sorted(range(len(scores)), key=lambda i: -scores[i]) if scores[i] > 0][:fetch]
        by_meaning = [self._index[k] for d in self._store.similarity_search(query, k=fetch) if (k := _key(d)) in self._index]
        return [self._docs[i] for i in reciprocal_rank_fusion([by_words, by_meaning])[: self._k]]


class Retriever(Protocol):
    def invoke(self, query: str) -> list[Document]: ...


class FullContextRetriever:
    """Devolve o documento inteiro (uma entrada por página) se couber; senão recorre ao `fallback`.

    `used_fallback` diz o que aconteceu na última chamada, para a interface o poder avisar.
    """

    def __init__(self, library: Library, doc_ids: Sequence[str], max_chars: int, fallback: Retriever):
        self._library = library
        self._doc_ids = list(doc_ids)
        self._max_chars = max_chars
        self._fallback = fallback
        self.used_fallback = False

    def invoke(self, query: str) -> list[Document]:
        docs = self._library.full_docs(self._doc_ids)
        self.used_fallback = sum(len(d.page_content) for d in docs) > self._max_chars
        return self._fallback.invoke(query) if self.used_fallback else docs


def make_retriever(
    settings: Settings, library: Library, doc_ids: Sequence[str], store: FAISS, *, mode: str | None = None
) -> Retriever:
    """Escolhe o recuperador: vector (MMR), hybrid (BM25 + vetorial) ou full (documento inteiro se couber)."""
    mode = mode or settings.retrieval
    if mode not in RETRIEVAL_MODES:
        raise ValueError(f"Modo de pesquisa desconhecido: {mode!r}")
    k = settings.top_k
    if mode == "vector":
        return store.as_retriever(search_type="mmr", search_kwargs={"k": k, "fetch_k": k * 4})
    hybrid = HybridRetriever(library.load_chunks(doc_ids)[0], store, k=k)
    if mode == "hybrid":
        return hybrid
    return FullContextRetriever(library, doc_ids, settings.full_context_chars, fallback=hybrid)
