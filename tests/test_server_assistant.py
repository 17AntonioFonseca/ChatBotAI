import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.config import Settings
from server.app import create_app
from server.routes_assistant import heuristic_intent

H = {"X-Requested-With": "docuchat"}


@pytest.mark.parametrize("text, has_docs, expected", [
    ("marca aula de CSO terça às 10h", True, "agenda_create"),
    ("lembra-me de ir ao dentista amanhã às 15h", False, "agenda_create"),
    ("faz-me um plano de treino para esta semana", True, "training_plan"),
    ("como está a evoluir o meu supino?", True, "training_ask"),
    ("o que tenho amanhã?", True, "agenda_ask"),
    ("quando estou livre esta semana?", False, "agenda_ask"),
    ("resume o contrato", True, "docs_ask"),
    ("explica-me o que é uma API", False, "general"),
])
def test_heuristic_intent(text, has_docs, expected):
    assert heuristic_intent(text, has_docs) == expected


def make_client(tmp_path, replies):
    llm = GenericFakeChatModel(messages=iter(AIMessage(content=r) for r in replies))
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), llm_factory=lambda s: llm,
                     embeddings_factory=lambda s: DeterministicFakeEmbedding(size=8))
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    return c


def ask(c, question, **extra):
    r = c.post("/api/assistant", json={"question": question, **extra}, headers=H)
    return [json.loads(x) for x in r.text.splitlines() if x]


def test_agenda_question_is_answered_with_the_agenda_as_context(tmp_path):
    c = make_client(tmp_path, ["Tens uma aula às 10h."])
    c.post("/api/agenda/events", json={"title": "Aula CSO", "kind": "aula", "start": "2026-12-08T10:00", "end": "2026-12-08T12:00"}, headers=H)
    events = ask(c, "o que tenho amanhã?", today="2026-12-07")
    assert events[0] == {"type": "intent", "intent": "agenda_ask"}
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Tens uma aula às 10h."
    assert events[-1]["type"] == "done"


def test_general_question_streams_tokens(tmp_path):
    c = make_client(tmp_path, ["Uma API é uma interface."])
    events = ask(c, "explica-me o que é uma API")
    assert events[0]["intent"] == "general" and events[-1]["type"] == "done"


def test_plan_request_returns_a_plan_event(tmp_path):
    from tests.test_server_training import CSV

    c = make_client(tmp_path, ["Aqui está o plano."])
    c.post("/api/training/import", files={"file": ("w.csv", CSV, "text/csv")}, headers=H)
    events = ask(c, "faz-me um plano de treino", today="2026-11-23")
    plan = [e for e in events if e["type"] == "plan"]
    assert plan and "sessions" in plan[0]["plan"]


def test_plan_without_data_asks_for_the_export(tmp_path):
    c = make_client(tmp_path, [])
    events = ask(c, "faz-me um plano de treino")
    assert "Hevy" in "".join(e.get("text", "") for e in events)


def test_empty_question_is_rejected(tmp_path):
    c = make_client(tmp_path, [])
    assert c.post("/api/assistant", json={"question": " "}, headers=H).status_code == 400


def test_today_summary(tmp_path):
    c = make_client(tmp_path, [])
    c.post("/api/agenda/events", json={"title": "Reunião", "kind": "reunião", "start": "2026-12-07T09:00", "end": "2026-12-07T10:00"}, headers=H)
    c.post("/api/agenda/tasks", json={"title": "Entregar relatório", "due": "2026-12-07"}, headers=H)
    c.post("/api/agenda/tasks", json={"title": "Atrasada", "due": "2026-12-01"}, headers=H)
    c.post("/api/agenda/tasks", json={"title": "Longe", "due": "2027-03-01"}, headers=H)
    t = c.get("/api/today", params={"now": "2026-12-07T08:00"}).json()
    assert [o["title"] for o in t["events"]] == ["Reunião"]
    assert [x["title"] for x in t["tasks"]] == ["Atrasada", "Entregar relatório"]
    assert t["next_event"]["title"] == "Reunião" and t["free_minutes"] > 0
    assert t["training"]["has_data"] is False
