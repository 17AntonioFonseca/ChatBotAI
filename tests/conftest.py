import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docuchat.config import Settings  # noqa: E402
from docuchat.pdf import PdfFile  # noqa: E402

SAMPLE = ROOT / "samples" / "amazon-q3-2025.pdf"

# PDF válido de uma página, sem texto (simula um documento digitalizado)
BLANK_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R/Size 4>>\n%%EOF"
)


@pytest.fixture
def settings():
    return Settings(api_key="test-key")


@pytest.fixture
def sample_pdf():
    return PdfFile("amazon.pdf", SAMPLE.read_bytes())


@pytest.fixture
def blank_pdf():
    return PdfFile("scan.pdf", BLANK_PDF)
