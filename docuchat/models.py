"""Fábricas de modelos e do índice vetorial (o único sítio que fala com o Gemini)."""

from __future__ import annotations

from collections.abc import Sequence

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from .config import Settings
from .pdf import PdfFile, load_documents


def make_embeddings(settings: Settings) -> Embeddings:
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=settings.embedding_model, google_api_key=settings.api_key)


def make_llm(settings: Settings) -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.chat_model,
        max_output_tokens=settings.max_output_tokens,
        google_api_key=settings.api_key,
    )


def build_index(files: Sequence[PdfFile], settings: Settings, embeddings: Embeddings | None = None) -> FAISS:
    """Lê todos os PDFs e cria um único índice FAISS em memória (nada é gravado em disco)."""
    docs: list[Document] = []
    for f in files:
        docs.extend(load_documents(f, settings))
    return FAISS.from_documents(docs, embeddings or make_embeddings(settings))
