import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding

from docuchat.config import Settings
from server.app import create_app

H = {"X-Requested-With": "docuchat"}


class StructuredStub:
    def __init__(self, payload):
        self.payload = payload

    def with_structured_output(self, schema):
        outer = self

        class Chain:
            def invoke(self, _):
                return schema(**outer.payload)

        return Chain()


def make_client(tmp_path, llm=None):
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), llm_factory=lambda s: llm,
                     embeddings_factory=lambda s: DeterministicFakeEmbedding(size=8))
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    return c


CLASS = {"title": "Aula CSO", "kind": "aula", "start": "2026-12-01T10:00", "end": "2026-12-01T12:00", "rrule": "FREQ=WEEKLY;BYDAY=TU,TH;UNTIL=20261218"}


def test_event_crud_and_expansion(tmp_path):
    c = make_client(tmp_path)
    created = c.post("/api/agenda/events", json=CLASS, headers=H).json()
    assert created["id"]
    occ = c.get("/api/agenda/events", params={"start": "2026-12-01T00:00", "end": "2026-12-09T00:00"}).json()
    assert [o["start"][:10] for o in occ] == ["2026-12-01", "2026-12-03", "2026-12-08"]
    c.post(f"/api/agenda/events/{created['id']}/skip", json={"date": "2026-12-03"}, headers=H)
    occ = c.get("/api/agenda/events", params={"start": "2026-12-01T00:00", "end": "2026-12-09T00:00"}).json()
    assert [o["start"][:10] for o in occ] == ["2026-12-01", "2026-12-08"]
    c.put(f"/api/agenda/events/{created['id']}", json={**CLASS, "title": "CSO (sala 2)"}, headers=H)
    assert c.get("/api/agenda/series").json()[0]["title"] == "CSO (sala 2)"
    c.delete(f"/api/agenda/events/{created['id']}", headers=H)
    assert c.get("/api/agenda/series").json() == []


def test_invalid_event_is_rejected(tmp_path):
    c = make_client(tmp_path)
    bad = {**CLASS, "end": "2026-12-01T09:00"}
    assert c.post("/api/agenda/events", json=bad, headers=H).status_code == 422


def test_tasks_crud_sorted_open_first_by_due(tmp_path):
    c = make_client(tmp_path)
    a = c.post("/api/agenda/tasks", json={"title": "B", "due": "2026-12-20"}, headers=H).json()
    c.post("/api/agenda/tasks", json={"title": "A", "due": "2026-12-10"}, headers=H)
    c.put(f"/api/agenda/tasks/{a['id']}", json={"title": "B", "due": "2026-12-20", "done": True}, headers=H)
    c.post("/api/agenda/tasks", json={"title": "C", "due": "2026-12-15"}, headers=H)
    assert [t["title"] for t in c.get("/api/agenda/tasks").json()] == ["A", "C", "B"]  # abertas por prazo, concluídas no fim
    c.delete(f"/api/agenda/tasks/{a['id']}", headers=H)
    assert len(c.get("/api/agenda/tasks").json()) == 2


def test_parse_returns_drafts_without_saving(tmp_path):
    stub = StructuredStub({"events": [{**CLASS, "reminder_min": None, "notes": ""}]})
    c = make_client(tmp_path, llm=stub)
    r = c.post("/api/agenda/parse", json={"text": "aulas de CSO"}, headers=H).json()
    assert r["events"][0]["title"] == "Aula CSO" and r["warnings"] == []
    assert c.get("/api/agenda/series").json() == []  # nada gravado até confirmares


def test_free_slots_endpoint(tmp_path):
    c = make_client(tmp_path)
    c.post("/api/agenda/events", json={"title": "x", "start": "2026-12-04T10:00", "end": "2026-12-04T12:00"}, headers=H)
    slots = c.get("/api/agenda/free", params={"day": "2026-12-04", "min_minutes": 60}).json()
    assert [(s["start"][11:16], s["end"][11:16]) for s in slots] == [("08:00", "10:00"), ("12:00", "22:00")]


def test_ics_feed_needs_the_secret_token(tmp_path):
    c = make_client(tmp_path)
    c.post("/api/agenda/events", json=CLASS, headers=H)
    path = c.get("/api/agenda/feed").json()["path"]
    r = TestClient(c.app).get(path)  # sem cookie: é assim que o telemóvel subscreve
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar") and b"BEGIN:VEVENT" in r.content
    assert TestClient(c.app).get("/ics/token-errado.ics").status_code == 404


def test_new_task_without_date_gets_today(tmp_path):
    from datetime import datetime

    from docuchat.agenda import TZ
    c = make_client(tmp_path)
    t = c.post("/api/agenda/tasks", json={"title": "Sem data"}, headers=H).json()
    assert t["due"] == datetime.now(TZ).date().isoformat()
    kept = c.post("/api/agenda/tasks", json={"title": "Com data", "due": "2027-01-05"}, headers=H).json()
    assert kept["due"] == "2027-01-05"


def test_task_title_and_date_can_be_edited(tmp_path):
    c = make_client(tmp_path)
    t = c.post("/api/agenda/tasks", json={"title": "Antes", "due": "2026-12-20"}, headers=H).json()
    r = c.put(f"/api/agenda/tasks/{t['id']}", json={**t, "title": "Depois", "due": "2026-12-27"}, headers=H).json()
    assert r["title"] == "Depois" and r["due"] == "2026-12-27"
    assert [(x["title"], x["due"]) for x in c.get("/api/agenda/tasks").json()] == [("Depois", "2026-12-27")]
