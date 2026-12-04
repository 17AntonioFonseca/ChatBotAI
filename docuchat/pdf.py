"""Leitura de PDFs: texto por página (para citar páginas) e divisão em blocos."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

import pdfplumber
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .config import Settings
from .errors import DocumentTooLargeError, EmptyDocumentError


@dataclass(frozen=True)
class PdfFile:
    name: str
    data: bytes

    @property
    def digest(self) -> str:
        """Identidade pelo conteúdo (não pelo nome): dois PDFs diferentes nunca colidem."""
        return hashlib.sha256(self.data).hexdigest()

    @property
    def size_mb(self) -> float:
        return len(self.data) / (1024 * 1024)


def extract_pages(pdf: PdfFile) -> list[tuple[int, str]]:
    """Devolve [(nº da página, texto)] só com páginas que têm texto."""
    pages: list[tuple[int, str]] = []
    with pdfplumber.open(io.BytesIO(pdf.data)) as doc:
        for number, page in enumerate(doc.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append((number, text))
    return pages


def load_documents(pdf: PdfFile, settings: Settings) -> list[Document]:
    """PDF -> blocos de texto com metadados (ficheiro + página)."""
    if pdf.size_mb > settings.max_pdf_mb:
        raise DocumentTooLargeError(
            f"'{pdf.name}' tem {pdf.size_mb:.1f} MB; o limite é {settings.max_pdf_mb} MB."
        )

    pages = extract_pages(pdf)
    if not pages:
        raise EmptyDocumentError(
            f"Não encontrei texto em '{pdf.name}'. Pode ser um PDF digitalizado (só imagens), "
            "que ainda não suporto (OCR)."
        )

    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", ". ", " ", ""],
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    docs: list[Document] = []
    for number, text in pages:
        for chunk in splitter.split_text(text):
            docs.append(Document(page_content=chunk, metadata={"source": pdf.name, "page": number}))
    return docs
