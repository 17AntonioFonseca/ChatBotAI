"""Leitura de ficheiros (PDF, Word, Excel, texto) para unidades citáveis, e divisão em blocos.

Cada unidade tem um rótulo humano ("p. 3", "folha 'Vendas'", "secção 2") que vai para as citações.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePath

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .config import Settings
from .errors import DocumentTooLargeError, EmptyDocumentError, UnsupportedFormatError
from .ocr import OcrFn

SUPPORTED = (".pdf", ".docx", ".xlsx", ".txt", ".md", ".csv")
SECTION_CHARS = 3000  # tamanho aproximado das "secções" de Word/texto
MAX_SHEET_ROWS = 5000


@dataclass(frozen=True)
class SourceFile:
    name: str
    data: bytes

    @property
    def digest(self) -> str:
        """Identidade pelo conteúdo (não pelo nome): ficheiros diferentes nunca colidem."""
        return hashlib.sha256(self.data).hexdigest()

    @property
    def size_mb(self) -> float:
        return len(self.data) / (1024 * 1024)

    @property
    def ext(self) -> str:
        return PurePath(self.name).suffix.lower()


@dataclass(frozen=True)
class Unit:
    number: int  # ordem (nº de página, folha, secção)
    label: str  # como se cita: "p. 3"
    text: str
    ocr: bool = False


Progress = Callable[[str], None]


def _group(paragraphs: list[str], limit: int = SECTION_CHARS) -> list[str]:
    """Agrupa parágrafos em secções de ~limit caracteres (sem cortar parágrafos)."""
    out, cur, size = [], [], 0
    for p in paragraphs:
        if cur and size + len(p) > limit:
            out.append("\n".join(cur))
            cur, size = [], 0
        cur.append(p)
        size += len(p) + 1
    if cur:
        out.append("\n".join(cur))
    return out


# ---------------------------------------------------------------------------- PDF
def _render_png(pdf_bytes: bytes, index: int, scale: float = 2.0) -> bytes:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        buf = io.BytesIO()
        doc[index].render(scale=scale).to_pil().save(buf, format="PNG")
        return buf.getvalue()
    finally:
        doc.close()


def _pdf_units(f: SourceFile, settings: Settings, ocr: OcrFn | None, progress: Progress | None) -> list[Unit]:
    import pdfplumber

    units: list[Unit] = []
    with pdfplumber.open(io.BytesIO(f.data)) as doc:
        total = len(doc.pages)
        for i, page in enumerate(doc.pages):
            text = (page.extract_text() or "").strip()
            used_ocr = False
            if len(text) < settings.ocr_min_chars and ocr is not None:
                if progress:
                    progress(f"OCR da página {i + 1}/{total} de {f.name}")
                try:
                    text = ocr(_render_png(f.data, i)).strip()
                    used_ocr = True
                except Exception:  # noqa: BLE001 - uma página ilegível não deve deitar tudo abaixo
                    text = ""
            if text:
                units.append(Unit(i + 1, f"p. {i + 1}", text, used_ocr))
    return units


# ---------------------------------------------------------------------------- Word
def _docx_units(f: SourceFile) -> list[Unit]:
    from docx import Document as Docx

    doc = Docx(io.BytesIO(f.data))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return [Unit(n, f"secção {n}", t) for n, t in enumerate(_group(parts), start=1)]


# ---------------------------------------------------------------------------- Excel
def _xlsx_units(f: SourceFile) -> list[Unit]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(f.data), read_only=True, data_only=True)
    units: list[Unit] = []
    try:
        for n, ws in enumerate(wb.worksheets, start=1):
            lines = []
            for r, row in enumerate(ws.iter_rows(values_only=True)):
                if r >= MAX_SHEET_ROWS:
                    lines.append(f"[… folha cortada às {MAX_SHEET_ROWS} linhas]")
                    break
                cells = ["" if v is None else str(v).strip() for v in row]
                if any(cells):
                    lines.append(" | ".join(cells).rstrip(" |"))
            if lines:
                units.append(Unit(n, f"folha '{ws.title}'", "\n".join(lines)))
    finally:
        wb.close()
    return units


# ---------------------------------------------------------------------------- texto
def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _text_units(f: SourceFile) -> list[Unit]:
    paragraphs = [p.strip() for p in _decode(f.data).splitlines() if p.strip()]
    return [Unit(n, f"parte {n}", t) for n, t in enumerate(_group(paragraphs), start=1)]


# ---------------------------------------------------------------------------- API
def load_units(f: SourceFile, settings: Settings, ocr: OcrFn | None = None, progress: Progress | None = None) -> list[Unit]:
    if f.ext not in SUPPORTED:
        raise UnsupportedFormatError(
            f"'{f.name}': formato não suportado. Usa {', '.join(e.lstrip('.') for e in SUPPORTED)}."
        )
    if f.size_mb > settings.max_file_mb:
        raise DocumentTooLargeError(f"'{f.name}' tem {f.size_mb:.1f} MB; o limite é {settings.max_file_mb} MB.")

    if f.ext == ".pdf":
        units = _pdf_units(f, settings, ocr, progress)
    elif f.ext == ".docx":
        units = _docx_units(f)
    elif f.ext == ".xlsx":
        units = _xlsx_units(f)
    else:
        units = _text_units(f)

    if not units:
        hint = ""
        if f.ext == ".pdf" and ocr is None:
            hint = " Parece digitalizado (só imagens) e o OCR não está disponível: instala o RapidOCR (`pip install rapidocr-onnxruntime`) ou usa o motor Gemini."
        raise EmptyDocumentError(f"Não encontrei texto em '{f.name}'.{hint}")
    return units


def to_chunks(units: list[Unit], name: str, settings: Settings) -> list[Document]:
    """Unidades -> blocos de texto com metadados (ficheiro + posição + rótulo)."""
    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", ". ", " ", ""],
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    docs: list[Document] = []
    for u in units:
        for chunk in splitter.split_text(u.text):
            docs.append(Document(page_content=chunk, metadata={"source": name, "page": u.number, "label": u.label}))
    return docs
