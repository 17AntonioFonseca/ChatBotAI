"""Pipeline RAG: reescrever pergunta -> pesquisar -> responder em streaming com fontes."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

CONDENSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Given the chat history and the latest user question, rewrite the question as a "
            "standalone question that can be understood without the history. Keep the user's "
            "language. Do NOT answer it. If it is already standalone, return it unchanged.",
        ),
        MessagesPlaceholder("chat_history"),
        ("human", "{question}"),
    ]
)

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a precise, calm assistant answering questions about the user's PDF documents.\n\n"
            "Rules:\n"
            "1. Answer ONLY from the context below. Never use outside knowledge.\n"
            "2. Reply in the same language as the user's question.\n"
            "3. Be complete but concise: include the relevant numbers, names and dates. "
            "Use short bullet points for lists.\n"
            "4. When useful, cite where a fact comes from as (file, label) using exactly the labels in the "
            "context, e.g. (report.pdf, p. 3).\n"
            "5. If the context does not contain the answer, say so plainly and suggest what to look for.\n\n"
            "Context:\n{context}",
        ),
        MessagesPlaceholder("chat_history"),
        ("human", "{question}"),
    ]
)


@dataclass(frozen=True)
class Source:
    file: str
    page: int  # posição (para ordenar)
    label: str  # como se cita: "p. 3", "folha 'Vendas'"…
    snippet: str


def format_context(docs: Sequence[Document]) -> str:
    """Cada bloco vem etiquetado com ficheiro e página, para o modelo poder citar."""
    return "\n\n".join(
        f"[{d.metadata.get('source', '?')}, {d.metadata.get('label') or 'p. ' + str(d.metadata.get('page', '?'))}]"
        f"\n{d.page_content}"
        for d in docs
    )


def to_sources(docs: Sequence[Document], snippet_chars: int = 220) -> list[Source]:
    """Fontes únicas (ficheiro+página), ordenadas por ficheiro e página (mais fácil de ler)."""
    seen: set[tuple[str, int]] = set()
    out: list[Source] = []
    for d in docs:
        key = (d.metadata.get("source", "?"), int(d.metadata.get("page", 0)))
        if key in seen:
            continue
        seen.add(key)
        text = " ".join(d.page_content.split())
        label = d.metadata.get("label", f"p. {key[1]}")
        out.append(Source(key[0], key[1], label, text[:snippet_chars] + ("…" if len(text) > snippet_chars else "")))
    return sorted(out, key=lambda s: (s.file, s.page))


def to_lc_messages(history: Sequence[dict]) -> list[BaseMessage]:
    return [
        HumanMessage(content=m["content"]) if m["role"] == "user" else AIMessage(content=m["content"])
        for m in history
    ]


def chunk_text(chunk) -> str:
    """Texto de um chunk de streaming (alguns modelos devolvem lista de partes)."""
    content = getattr(chunk, "content", chunk)
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)


class Assistant:
    """Liga o índice vetorial ao modelo de chat. Sem dependência do Streamlit (testável)."""

    def __init__(
        self, store: FAISS, llm: BaseChatModel, top_k: int = 5, history_messages: int = 6, retriever=None
    ):
        # `retriever`: qualquer objeto com invoke(pergunta) -> list[Document]; omissão = MMR vetorial
        self._retriever = retriever or store.as_retriever(search_type="mmr", search_kwargs={"k": top_k, "fetch_k": top_k * 4})
        self._condense = CONDENSE_PROMPT | llm | StrOutputParser()
        self._answer = ANSWER_PROMPT | llm
        self._history_messages = history_messages

    def _recent(self, history: Sequence[dict]) -> list[BaseMessage]:
        return to_lc_messages(history[-self._history_messages :])

    def standalone_question(self, history: Sequence[dict], question: str) -> str:
        recent = self._recent(history)
        if not recent:
            return question
        return self._condense.invoke({"chat_history": recent, "question": question}).strip() or question

    def retrieve(self, question: str) -> list[Document]:
        return self._retriever.invoke(question)

    def stream_answer(self, docs: Sequence[Document], history: Sequence[dict], question: str) -> Iterator[str]:
        payload = {"context": format_context(docs), "chat_history": self._recent(history), "question": question}
        for chunk in self._answer.stream(payload):
            text = chunk_text(chunk)
            if text:
                yield text
