import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.config import Settings
from docuchat.errors import DocumentTooLargeError, DocuChatError, EmptyDocumentError, explain_error
from docuchat.models import build_index
from docuchat.pdf import PdfFile, extract_pages, load_documents
from docuchat.rag import Assistant, format_context, to_lc_messages, to_sources


# ---------- PDF ----------
def test_extracts_text_per_page(sample_pdf):
    pages = extract_pages(sample_pdf)
    assert len(pages) == 4
    assert pages[0][0] == 1 and "AMAZON" in pages[0][1].upper()


def test_chunks_carry_file_and_page_metadata(sample_pdf, settings):
    docs = load_documents(sample_pdf, settings)
    assert docs and all(d.metadata["source"] == "amazon.pdf" for d in docs)
    assert {d.metadata["page"] for d in docs} == {1, 2, 3, 4}
    assert all(len(d.page_content) <= settings.chunk_size for d in docs)


def test_pdf_without_text_raises_friendly_error(blank_pdf, settings):
    with pytest.raises(EmptyDocumentError, match="scan.pdf"):
        load_documents(blank_pdf, settings)


def test_too_large_pdf_is_rejected(sample_pdf):
    tiny = Settings(api_key="k", max_pdf_mb=0)
    with pytest.raises(DocumentTooLargeError):
        load_documents(sample_pdf, tiny)


def test_digest_depends_on_content_not_name():
    a, b, c = PdfFile("x.pdf", b"one"), PdfFile("x.pdf", b"two"), PdfFile("y.pdf", b"one")
    assert a.digest != b.digest  # mesmo nome, conteúdo diferente
    assert a.digest == c.digest  # nome diferente, mesmo conteúdo


# ---------- RAG ----------
def test_to_sources_dedupes_by_file_and_page():
    docs = [
        Document(page_content="a " * 200, metadata={"source": "f.pdf", "page": 2}),
        Document(page_content="b", metadata={"source": "f.pdf", "page": 2}),
        Document(page_content="c", metadata={"source": "f.pdf", "page": 5}),
    ]
    sources = to_sources(docs)
    assert [(s.file, s.page) for s in sources] == [("f.pdf", 2), ("f.pdf", 5)]
    assert sources[0].snippet.endswith("…")


def test_context_is_labelled_for_citation():
    ctx = format_context([Document(page_content="olá", metadata={"source": "f.pdf", "page": 3})])
    assert ctx.startswith("[f.pdf, p. 3]")


def test_history_conversion_roles():
    msgs = to_lc_messages([{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}])
    assert [m.type for m in msgs] == ["human", "ai"]


def _assistant(sample_pdf, settings, replies):
    store = build_index([sample_pdf], settings, DeterministicFakeEmbedding(size=32))
    llm = GenericFakeChatModel(messages=iter(AIMessage(content=r) for r in replies))
    return Assistant(store, llm, top_k=3, history_messages=4)


def test_end_to_end_answer_streams_with_fake_models(sample_pdf, settings):
    bot = _assistant(sample_pdf, settings, ["Vendas líquidas subiram 13%."])
    docs = bot.retrieve("net sales")
    assert 0 < len(docs) <= 3
    assert "".join(bot.stream_answer(docs, [], "net sales?")).strip() == "Vendas líquidas subiram 13%."


def test_follow_up_is_rewritten_only_with_history(sample_pdf, settings):
    bot = _assistant(sample_pdf, settings, ["What were AWS sales?"])
    assert bot.standalone_question([], "e a AWS?") == "e a AWS?"  # sem histórico: não gasta chamada
    history = [{"role": "user", "content": "net sales?"}, {"role": "assistant", "content": "13%"}]
    assert bot.standalone_question(history, "e a AWS?") == "What were AWS sales?"


# ---------- Erros ----------
@pytest.mark.parametrize(
    "raw, expected",
    [
        (Exception("429 RESOURCE_EXHAUSTED quota"), "limite"),
        (Exception("403 PERMISSION_DENIED api key"), "chave"),
        (ConnectionError("connection refused"), "contactar"),
        (Exception("boom"), "Algo correu mal"),
    ],
)
def test_explain_error_is_human(raw, expected):
    assert expected in explain_error(raw)


def test_domain_errors_pass_through():
    assert explain_error(DocuChatError("mensagem própria")) == "mensagem própria"


# ---------- UI helpers ----------
def test_escape_math_protects_dollar_amounts():
    from ui.components import escape_math

    assert escape_math("US$ 180 e US$ 158") == r"US\$ 180 e US\$ 158"
    assert escape_math(r"já escapado \$5") == r"já escapado \$5"  # idempotente
