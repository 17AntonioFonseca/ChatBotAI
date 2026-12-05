import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_community.vectorstores import FAISS

from docuchat.retrieval import HybridRetriever, bm25_scores, reciprocal_rank_fusion, tokenize


def test_tokenize_keeps_acronyms_and_digits():
    assert tokenize("A ABI mudou em 2018!") == ["abi", "mudou", "em", "2018"]


def test_tokenize_strips_accents():
    assert tokenize("Proteção") == ["protecao"]


def test_bm25_ranks_exact_term_first():
    corpus = [tokenize(t) for t in ["fala de memória", "a abi define binários", "fala de ficheiros"]]
    scores = bm25_scores(["abi"], corpus)
    assert scores.index(max(scores)) == 1


def test_bm25_empty_corpus():
    assert bm25_scores(["abi"], []) == []


def test_rrf_prefers_items_in_both_rankings():
    assert reciprocal_rank_fusion([[1, 2, 3], [3, 1, 4]])[0] == 1


def _store(docs):
    emb = DeterministicFakeEmbedding(size=32)
    return FAISS.from_documents(docs, emb)


def _docs(texts, source="f.pdf"):
    return [Document(page_content=t, metadata={"source": source, "page": i + 1, "label": f"p. {i + 1}"}) for i, t in enumerate(texts)]


def test_hybrid_finds_acronym_missed_by_vectors():
    docs = _docs(["memória virtual", "escalonador", "ficheiros e discos", "interrupções", "a ABI define o contrato binário", "redes"])
    got = HybridRetriever(docs, _store(docs), k=3).invoke("ABI")
    assert got[0].page_content.startswith("a ABI")


def test_hybrid_works_with_empty_text_docs():
    docs = _docs(["", "", ""])
    assert len(HybridRetriever(docs, _store(docs), k=2).invoke("ABI")) <= 2  # não levanta


def test_hybrid_keeps_source_per_document():
    docs = _docs(["a ABI define"], "um.pdf") + _docs(["outra coisa", "mais uma"], "dois.pdf")
    got = HybridRetriever(docs, _store(docs), k=3).invoke("ABI")
    assert got[0].metadata["source"] == "um.pdf"
    assert {d.metadata["source"] for d in got} <= {"um.pdf", "dois.pdf"}


def test_hybrid_matches_accent_insensitive():
    docs = _docs(["a proteção isola processos", "memória", "discos"])
    assert HybridRetriever(docs, _store(docs), k=1).invoke("protecao")[0].page_content.startswith("a proteção")


# ---------- documento inteiro e fábrica ----------
from langchain_core.documents import Document as _Doc  # noqa: E402

from docuchat.config import Settings  # noqa: E402
from docuchat.library import Library  # noqa: E402
from docuchat.retrieval import FullContextRetriever, make_retriever  # noqa: E402
from docuchat.vault import MemoryVault  # noqa: E402


class _Stub:
    def invoke(self, query):
        return [_Doc(page_content="fallback", metadata={"source": "s", "label": "p. 1", "page": 1})]


def _library(sample_pdf, settings):
    lib = Library(MemoryVault(), settings)
    emb = DeterministicFakeEmbedding(size=32)
    return lib, emb, lib.add(sample_pdf, emb)


def test_full_context_returns_every_page(sample_pdf, settings):
    lib, _, meta = _library(sample_pdf, settings)
    r = FullContextRetriever(lib, [meta.id], max_chars=10**6, fallback=_Stub())
    docs = r.invoke("x")
    assert len(docs) == len(lib.full_docs([meta.id])) > 1
    assert r.used_fallback is False


def test_full_context_falls_back_when_too_big(sample_pdf, settings):
    lib, _, meta = _library(sample_pdf, settings)
    r = FullContextRetriever(lib, [meta.id], max_chars=10, fallback=_Stub())
    assert r.invoke("x")[0].page_content == "fallback"
    assert r.used_fallback is True


def test_make_retriever_modes(sample_pdf, settings):
    lib, emb, meta = _library(sample_pdf, settings)
    store = lib.build_store([meta.id], emb)
    for mode in ("vector", "hybrid", "full"):
        r = make_retriever(settings, lib, [meta.id], store, mode=mode)
        assert r.invoke("net sales")
    with pytest.raises(ValueError):
        make_retriever(settings, lib, [meta.id], store, mode="inexistente")


def test_settings_default_retrieval_is_hybrid():
    assert Settings().retrieval == "hybrid" and Settings().full_context_chars == 14000
