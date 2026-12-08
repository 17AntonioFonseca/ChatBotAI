import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.config import Settings
from server.app import create_app

H = {"X-Requested-With": "docuchat"}
SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "amazon-q3-2025.pdf"


def make_client(tmp_path, replies=("As vendas subiram 13%.",)):
    llm = GenericFakeChatModel(messages=iter(AIMessage(content=r) for r in replies))
    app = create_app(Settings(api_key="k", home=tmp_path / "lib", ocr=False), llm_factory=lambda s: llm,
                     embeddings_factory=lambda s: DeterministicFakeEmbedding(size=32))
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    return c


def upload(c):
    return c.post("/api/docs", files=[("files", ("amazon.pdf", SAMPLE.read_bytes(), "application/pdf"))], headers=H)


def test_upload_lists_and_deletes_document(tmp_path):
    c = make_client(tmp_path)
    r = upload(c).json()
    assert len(r["added"]) == 1 and r["errors"] == [] and r["added"][0]["usable"] is True
    docs = c.get("/api/docs").json()
    assert [d["name"] for d in docs] == ["amazon.pdf"]
    c.put(f"/api/docs/{docs[0]['id']}/tags", json={"tags": ["finanças", " "]}, headers=H)
    assert c.get("/api/docs").json()[0]["tags"] == ["finanças"]
    c.delete(f"/api/docs/{docs[0]['id']}", headers=H)
    assert c.get("/api/docs").json() == []


def test_upload_reports_bad_file_but_keeps_good_ones(tmp_path):
    c = make_client(tmp_path)
    r = c.post("/api/docs", files=[("files", ("a.pdf", SAMPLE.read_bytes(), "application/pdf")), ("files", ("x.exe", b"MZ", "application/octet-stream"))], headers=H).json()
    assert len(r["added"]) == 1 and r["errors"][0]["name"] == "x.exe"


def events(resp):
    return [json.loads(x) for x in resp.text.splitlines() if x]


def test_chat_streams_sources_tokens_and_saves_conversation(tmp_path):
    c = make_client(tmp_path)
    doc = upload(c).json()["added"][0]["id"]
    ev = events(c.post("/api/docs/chat", json={"doc_ids": [doc], "question": "vendas?"}, headers=H))
    assert ev[0]["type"] == "sources" and ev[0]["sources"]
    assert "".join(e["text"] for e in ev if e["type"] == "token").strip() == "As vendas subiram 13%."
    assert ev[-1]["type"] == "done"
    chat = c.get(f"/api/chats/{ev[-1]['chat_id']}").json()
    assert [m["role"] for m in chat["messages"]] == ["user", "assistant"] and chat["messages"][1]["sources"]
    assert c.get("/api/chats").json()[0]["id"] == chat["id"]


def test_chat_validates_input(tmp_path):
    c = make_client(tmp_path)
    assert c.post("/api/docs/chat", json={"doc_ids": ["nada"], "question": "x"}, headers=H).status_code == 400
    assert c.post("/api/docs/chat", json={"doc_ids": [], "question": ""}, headers=H).status_code == 400


def test_chat_reports_model_failure_as_event_not_crash(tmp_path):
    c = make_client(tmp_path, replies=())  # o modelo falso esgota-se
    doc = upload(c).json()["added"][0]["id"]
    ev = events(c.post("/api/docs/chat", json={"doc_ids": [doc], "question": "vendas?"}, headers=H))
    assert ev[-1]["type"] == "error" and ev[-1]["message"]


def make_dual(tmp_path):
    """Dois motores: regista com que definições cada pedido chegou aos modelos."""
    seen = {"llm": [], "emb": []}

    def llm_factory(s):
        seen["llm"].append(s.provider)
        return GenericFakeChatModel(messages=iter(AIMessage(content="Resposta.") for _ in range(5)))

    def emb_factory(s):
        seen["emb"].append(s.provider)
        return DeterministicFakeEmbedding(size=32)

    app = create_app(Settings(api_key="k", home=tmp_path / "lib", ocr=False), llm_factory=llm_factory, embeddings_factory=emb_factory)
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    return c, seen


def upload_with(c, provider):
    return c.post("/api/docs", data={"provider": provider}, files=[("files", ("amazon.pdf", SAMPLE.read_bytes(), "application/pdf"))], headers=H).json()


def test_upload_chooses_the_engine_per_file(tmp_path):
    c, seen = make_dual(tmp_path)
    added = upload_with(c, "ollama")["added"][0]
    assert added["engine"] == "ollama" and seen["emb"] == ["ollama"]
    assert c.get("/api/docs").json()[0]["engine"] == "ollama"


def test_private_document_is_never_sent_to_gemini(tmp_path):
    c, seen = make_dual(tmp_path)
    doc = upload_with(c, "ollama")["added"][0]["id"]
    seen["llm"].clear(); seen["emb"].clear()
    r = c.post("/api/docs/chat", json={"doc_ids": [doc], "question": "x?", "provider": "gemini"}, headers=H)
    assert r.status_code == 400 and "Ollama" in r.json()["detail"]
    assert seen["llm"] == [] and seen["emb"] == []  # nada chegou ao Gemini
    ev = events(c.post("/api/docs/chat", json={"doc_ids": [doc], "question": "x?", "provider": "ollama"}, headers=H))
    assert ev[-1]["type"] == "done" and set(seen["llm"]) == {"ollama"} and set(seen["emb"]) == {"ollama"}


def test_gemini_document_with_ollama_chat_asks_for_reindex(tmp_path):
    c, _ = make_dual(tmp_path)
    doc = upload_with(c, "gemini")["added"][0]["id"]
    r = c.post("/api/docs/chat", json={"doc_ids": [doc], "question": "x?", "provider": "ollama"}, headers=H)
    assert r.status_code == 400 and "reindex" in r.json()["detail"].lower()


def test_engines_endpoint_reports_availability(tmp_path):
    c, _ = make_dual(tmp_path)
    e = c.get("/api/engines").json()
    assert e["gemini"]["ready"] is True and {"up", "model"} <= set(e["ollama"])
