import io

import pytest
from docx import Document as Docx
from openpyxl import Workbook

from docuchat.config import Settings
from docuchat.errors import DocumentTooLargeError, EmptyDocumentError, UnsupportedFormatError
from docuchat.loaders import SourceFile, load_units, to_chunks

S = Settings(api_key="k")


def test_pdf_pages_and_labels(sample_pdf):
    units = load_units(sample_pdf, S)
    assert len(units) == 4 and units[0].label == "p. 1" and not units[0].ocr


def test_chunks_carry_metadata(sample_pdf):
    chunks = to_chunks(load_units(sample_pdf, S), "amazon.pdf", S)
    assert {c.metadata["page"] for c in chunks} == {1, 2, 3, 4}
    assert all(c.metadata["label"].startswith("p. ") and len(c.page_content) <= S.chunk_size for c in chunks)


def test_blank_pdf_without_ocr_explains_why(blank_pdf):
    with pytest.raises(EmptyDocumentError, match="OCR"):
        load_units(blank_pdf, S, ocr=None)


def test_scanned_pdf_uses_ocr_when_available(scanned_pdf):
    seen = []

    def fake_ocr(png: bytes) -> str:
        seen.append(png[:4])
        return "Texto reconhecido pelo OCR com mais de vinte e cinco caracteres"

    units = load_units(scanned_pdf, S, ocr=fake_ocr)
    assert seen == [b"\x89PNG"] and units[0].ocr and "reconhecido" in units[0].text


def test_scanned_pdf_without_ocr_fails_clearly(scanned_pdf):
    with pytest.raises(EmptyDocumentError):
        load_units(scanned_pdf, S, ocr=None)


def test_ocr_failure_on_a_page_is_not_fatal(scanned_pdf):
    def broken(_png):
        raise RuntimeError("motor avariado")

    with pytest.raises(EmptyDocumentError):  # sem texto nenhum, mas sem rebentar com a exceção do motor
        load_units(scanned_pdf, S, ocr=broken)


def test_docx_paragraphs_and_tables():
    d = Docx()
    d.add_paragraph("Contrato de prestação de serviços")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Valor", "1200 EUR"
    buf = io.BytesIO()
    d.save(buf)
    units = load_units(SourceFile("c.docx", buf.getvalue()), S)
    assert units[0].label == "secção 1" and "Contrato" in units[0].text and "Valor | 1200 EUR" in units[0].text


def test_xlsx_one_unit_per_sheet():
    wb = Workbook()
    wb.active.title = "Vendas"
    wb.active.append(["Mês", "Total"])
    wb.active.append(["Jan", 100])
    wb.create_sheet("Custos").append(["Renda", 500])
    buf = io.BytesIO()
    wb.save(buf)
    units = load_units(SourceFile("f.xlsx", buf.getvalue()), S)
    assert [u.label for u in units] == ["folha 'Vendas'", "folha 'Custos'"]
    assert "Jan | 100" in units[0].text


@pytest.mark.parametrize("raw", ["olá ção".encode("utf-8"), "olá ção".encode("cp1252")])
def test_text_decoding(raw):
    assert "ção" in load_units(SourceFile("n.txt", raw), S)[0].text


def test_unsupported_and_too_large(sample_pdf):
    with pytest.raises(UnsupportedFormatError):
        load_units(SourceFile("x.exe", b"MZ"), S)
    with pytest.raises(DocumentTooLargeError):
        load_units(sample_pdf, Settings(api_key="k", max_file_mb=0))


def test_digest_depends_on_content_not_name():
    a, b, c = SourceFile("x.pdf", b"one"), SourceFile("x.pdf", b"two"), SourceFile("y.pdf", b"one")
    assert a.digest != b.digest and a.digest == c.digest
