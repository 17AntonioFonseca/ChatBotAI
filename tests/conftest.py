import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docuchat.config import Settings  # noqa: E402
from docuchat.loaders import SourceFile  # noqa: E402

SAMPLE = ROOT / "samples" / "amazon-q3-2025.pdf"

# PDF válido de uma página, sem texto nem imagens
BLANK_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R/Size 4>>\n%%EOF"
)


@pytest.fixture
def settings(tmp_path):
    return Settings(api_key="test-key", home=tmp_path / "lib")


@pytest.fixture
def sample_pdf():
    return SourceFile("amazon.pdf", SAMPLE.read_bytes())


@pytest.fixture
def blank_pdf():
    return SourceFile("blank.pdf", BLANK_PDF)


@pytest.fixture
def scanned_pdf():
    """PDF só com a imagem da 1.ª página do exemplo (como um documento digitalizado)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(SAMPLE.read_bytes())
    img = doc[0].render(scale=1.5).to_pil().convert("RGB")
    doc.close()
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return SourceFile("scan.pdf", buf.getvalue())
