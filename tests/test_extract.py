from datetime import date

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.extract import Invoice, deadlines, extract, to_dataframe, to_xlsx


class StructuredStub:
    """Imita um modelo com saída estruturada."""

    def __init__(self, result):
        self.result = result

    def with_structured_output(self, schema):
        from langchain_core.runnables import RunnableLambda

        return RunnableLambda(lambda _: self.result)


def test_extract_with_structured_output():
    inv = Invoice(supplier="ACME", total=123.4, due_date="2026-12-31")
    out = extract(StructuredStub(inv), "texto", "invoice")
    assert out["supplier"] == "ACME" and out["total"] == 123.4 and out["customer"] is None


def test_extract_falls_back_to_json_text():
    class NoStructured(GenericFakeChatModel):
        def with_structured_output(self, schema, **kw):
            raise NotImplementedError

    llm = NoStructured(messages=iter([AIMessage(content='Aqui: {"parties": ["A", "B"], "end_date": "2027-01-01", "extra": 1}')]))
    out = extract(llm, "texto", "contract")
    assert out["parties"] == ["A", "B"] and out["end_date"] == "2027-01-01" and "extra" not in out


def _records():
    return [
        {"kind": "invoice", "doc_name": "f1.pdf", "data": {"supplier": "ACME", "total": 10.0, "due_date": "2026-12-10"}},
        {"kind": "contract", "doc_name": "c1.docx", "data": {"parties": ["X", "Y"], "end_date": "2026-11-01"}},
        {"kind": "invoice", "doc_name": "f2.pdf", "data": {"due_date": "não é uma data"}},
    ]


def test_dataframe_and_xlsx():
    df = to_dataframe(_records(), "invoice")
    assert list(df["Documento"]) == ["f1.pdf", "f2.pdf"] and df.loc[0, "Total"] == 10.0
    assert to_dataframe(_records(), "contract").loc[0, "Partes"] == "X; Y"
    assert to_xlsx(df)[:2] == b"PK"  # um .xlsx é um zip


def test_deadlines_sorted_with_days_and_invalid_dates_ignored():
    dl = deadlines(_records(), today=date(2026, 12, 4))
    assert [(d["documento"], d["dias"]) for d in dl] == [("c1.docx", -33), ("f1.pdf", 6)]
