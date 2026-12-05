import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.config import Settings, load_settings
from docuchat.errors import DocuChatError, explain_error
from docuchat.library import Library
from docuchat.models import make_embeddings, make_llm
from docuchat.rag import Assistant, format_context, to_lc_messages, to_sources
from docuchat.vault import MemoryVault


# ---------- RAG ----------
def test_to_sources_dedupes_sorts_and_keeps_labels():
    docs = [
        Document(page_content="a " * 200, metadata={"source": "f.pdf", "page": 5, "label": "p. 5"}),
        Document(page_content="b", metadata={"source": "f.pdf", "page": 2, "label": "p. 2"}),
        Document(page_content="c", metadata={"source": "f.pdf", "page": 2, "label": "p. 2"}),
        Document(page_content="d", metadata={"source": "g.xlsx", "page": 1, "label": "folha 'Vendas'"}),
    ]
    sources = to_sources(docs)
    assert [(s.file, s.label) for s in sources] == [("f.pdf", "p. 2"), ("f.pdf", "p. 5"), ("g.xlsx", "folha 'Vendas'")]
    assert sources[1].snippet.endswith("…")


def test_context_is_labelled_for_citation():
    ctx = format_context([Document(page_content="olá", metadata={"source": "f.pdf", "page": 3, "label": "p. 3"})])
    assert ctx.startswith("[f.pdf, p. 3]")


def test_history_conversion_roles():
    msgs = to_lc_messages([{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}])
    assert [m.type for m in msgs] == ["human", "ai"]


def _assistant(sample_pdf, settings, replies):
    lib = Library(MemoryVault(), settings)
    emb = DeterministicFakeEmbedding(size=32)
    meta = lib.add(sample_pdf, emb)
    llm = GenericFakeChatModel(messages=iter(AIMessage(content=r) for r in replies))
    return Assistant(lib.build_store([meta.id], emb), llm, top_k=3, history_messages=4)


def test_end_to_end_answer_streams_with_fake_models(sample_pdf, settings):
    bot = _assistant(sample_pdf, settings, ["Vendas líquidas subiram 13%."])
    docs = bot.retrieve("net sales")
    assert 0 < len(docs) <= 3
    assert "".join(bot.stream_answer(docs, [], "net sales?")).strip() == "Vendas líquidas subiram 13%."


def test_follow_up_is_rewritten_only_with_history(sample_pdf, settings):
    bot = _assistant(sample_pdf, settings, ["What were AWS sales?"])
    assert bot.standalone_question([], "e a AWS?") == "e a AWS?"
    history = [{"role": "user", "content": "net sales?"}, {"role": "assistant", "content": "13%"}]
    assert bot.standalone_question(history, "e a AWS?") == "What were AWS sales?"


# ---------- Erros ----------
@pytest.mark.parametrize(
    "raw, expected",
    [
        (Exception("429 RESOURCE_EXHAUSTED quota"), "limite"),
        (Exception("403 PERMISSION_DENIED api key"), "chave"),
        (ConnectionError("connection refused"), "contactar"),
        (ConnectionError("Failed to connect to Ollama at localhost:11434"), "Ollama"),
        (Exception("boom"), "Algo correu mal"),
    ],
)
def test_explain_error_is_human(raw, expected):
    assert expected in explain_error(raw)


def test_domain_errors_pass_through():
    assert explain_error(DocuChatError("mensagem própria")) == "mensagem própria"


# ---------- Providers / config ----------
def test_ready_depends_on_provider():
    assert not Settings().ready
    assert Settings(api_key="k").ready
    assert Settings(provider="ollama").ready  # local não precisa de chave


def test_embedding_id_differs_per_provider():
    s = Settings(api_key="k")
    assert s.embedding_id != s.with_provider("ollama").embedding_id
    assert s.with_provider("inexistente").provider == "gemini"


def test_factories_build_the_right_classes():
    local = Settings(provider="ollama", ollama_base_url="http://localhost:1")
    assert type(make_llm(local)).__name__ == "ChatOllama"
    assert make_llm(local).num_ctx == local.ollama_num_ctx == 8192
    assert make_llm(local).reasoning is False  # sem "pensar" por omissão
    assert make_llm(Settings(provider="ollama", ollama_reasoning=True)).reasoning is True
    assert type(make_embeddings(local)).__name__ == "OllamaEmbeddings"


def test_full_docs_returns_one_entry_per_page(sample_pdf, settings):
    lib = Library(MemoryVault(), settings)
    meta = lib.add(sample_pdf, DeterministicFakeEmbedding(size=8))
    docs = lib.full_docs([meta.id])
    labels = [d.metadata["label"] for d in docs]
    assert labels and len(labels) == len(set(labels))
    assert all(d.metadata["source"] == "amazon.pdf" and d.page_content for d in docs)


def test_load_settings_reads_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCUCHAT_PROVIDER", "OLLAMA")
    monkeypatch.setenv("DOCUCHAT_HOME", str(tmp_path))
    monkeypatch.setenv("DOCUCHAT_OCR", "0")
    s = load_settings()
    assert s.provider == "ollama" and s.home == tmp_path and s.ocr is False


# ---------- UI helpers ----------
def test_escape_math_protects_dollar_amounts():
    from ui.components import escape_math

    assert escape_math("US$ 180 e US$ 158") == r"US\$ 180 e US\$ 158"
    assert escape_math(r"já escapado \$5") == r"já escapado \$5"


def test_assistant_uses_injected_retriever(sample_pdf, settings):
    class Fixed:
        def invoke(self, query):
            return [Document(page_content="fixo", metadata={"source": "x", "label": "p. 1", "page": 1})]

    lib = Library(MemoryVault(), settings)
    emb = DeterministicFakeEmbedding(size=32)
    meta = lib.add(sample_pdf, emb)
    bot = Assistant(lib.build_store([meta.id], emb), GenericFakeChatModel(messages=iter([])), retriever=Fixed())
    assert bot.retrieve("qualquer")[0].page_content == "fixo"


def test_load_settings_reads_retrieval(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCUCHAT_HOME", str(tmp_path))
    monkeypatch.setenv("DOCUCHAT_RETRIEVAL", "full")
    assert load_settings().retrieval == "full"
    monkeypatch.setenv("DOCUCHAT_RETRIEVAL", "xx")
    assert load_settings().retrieval == "hybrid"


def test_local_defaults_follow_phase0_evaluation():
    s = Settings()
    assert s.ollama_chat_model == "qwen3:4b-instruct-2507-q4_K_M"
    assert s.ollama_embedding_model == "bge-m3"
    assert s.retrieval == "hybrid" and s.ollama_reasoning is False
