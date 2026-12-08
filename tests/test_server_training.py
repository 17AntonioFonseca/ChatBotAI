from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from docuchat.config import Settings
from server.app import create_app

H = {"X-Requested-With": "docuchat"}
HEADER = '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"\n'


def row(day, ex, kg, reps, i=0):
    return f'"Treino","{day} Nov 2026, 18:00","{day} Nov 2026, 19:00","","{ex}",,"",{i},"normal",{kg},{reps},,,\n'


CSV = (HEADER + row(10, "Bench Press (Barbell)", 60, 8) + row(10, "Bench Press (Barbell)", 60, 8, 1)
       + row(17, "Bench Press (Barbell)", 62.5, 8) + row(17, "Squat (Barbell)", 80, 5)).encode()


def make_client(tmp_path, replies=("Vai bem.",)):
    llm = GenericFakeChatModel(messages=iter(AIMessage(content=r) for r in replies))
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), llm_factory=lambda s: llm,
                     embeddings_factory=lambda s: DeterministicFakeEmbedding(size=8))
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    return c


def upload(c, data=CSV):
    return c.post("/api/training/import", files={"file": ("workouts.csv", data, "text/csv")}, headers=H)


def test_import_is_idempotent(tmp_path):
    c = make_client(tmp_path)
    assert upload(c).json()["new"] == 2
    again = upload(c).json()
    assert again["new"] == 0 and again["total"] == 2


def test_bad_csv_is_a_clear_error(tmp_path):
    c = make_client(tmp_path)
    r = upload(c, b"isto,nao,e,hevy\n1,2,3,4\n")
    assert r.status_code == 400 and "Hevy" in r.json()["detail"]


def test_dashboard_and_exercise_progress(tmp_path):
    c = make_client(tmp_path)
    upload(c)
    d = c.get("/api/training/dashboard", params={"today": "2026-11-20"}).json()
    assert d["total_workouts"] == 2 and len(d["weekly"]) == 12
    assert d["records"][0]["exercise"] in ("Bench Press (Barbell)", "Squat (Barbell)")
    assert "Bench Press (Barbell)" in d["exercises"]
    prog = c.get("/api/training/exercise", params={"name": "Bench Press (Barbell)", "today": "2026-11-20"}).json()
    assert [p["kg"] for p in prog["history"]] == [60, 62.5] and prog["next"]["reps"] >= 8


def test_plan_uses_free_slots_and_apply_creates_events(tmp_path):
    c = make_client(tmp_path)
    upload(c)
    plan = c.post("/api/training/plan", json={"today": "2026-11-23"}, headers=H).json()
    assert plan["sessions"], plan
    applied = c.post("/api/training/plan/apply", json=plan, headers=H).json()
    assert applied["created"] == len(plan["sessions"])
    series = c.get("/api/agenda/series").json()
    assert all(e["kind"] == "treino" for e in series) and len(series) == len(plan["sessions"])


def test_prefs_roundtrip_and_feed_token_not_editable(tmp_path):
    c = make_client(tmp_path)
    p = c.put("/api/training/prefs", json={"sessions_target": 4, "feed_token": "x"}, headers=H).json()
    assert p["sessions_target"] == 4 and p["feed_token"] is None
    assert c.get("/api/training/prefs").json()["sessions_target"] == 4


def test_coach_explains_from_numbers(tmp_path):
    c = make_client(tmp_path, replies=("Treina pernas esta semana.",))
    upload(c)
    r = c.post("/api/training/coach", json={"today": "2026-11-20"}, headers=H).json()
    assert r["text"] == "Treina pernas esta semana." and r["alerts"] is not None


def test_plan_never_uses_days_the_user_excluded(tmp_path):
    c = make_client(tmp_path)
    upload(c)
    c.put("/api/training/prefs", json={"sessions_target": 3, "training_days": [0, 2, 4]}, headers=H)  # seg, qua, sex
    assert c.get("/api/training/prefs").json()["training_days"] == [0, 2, 4]
    plan = c.post("/api/training/plan", json={"today": "2026-11-23"}, headers=H).json()
    assert plan["sessions"] and all(__import__("datetime").date.fromisoformat(s["start"][:10]).weekday() in (0, 2, 4) for s in plan["sessions"])
    only_sunday = c.post("/api/training/plan", json={"today": "2026-11-23", "days": [6]}, headers=H).json()
    assert [__import__("datetime").date.fromisoformat(s["start"][:10]).weekday() for s in only_sunday["sessions"]] == [6]


def test_exercise_history_lists_every_working_set_for_the_tooltip(tmp_path):
    c = make_client(tmp_path)
    upload(c)
    hist = c.get("/api/training/exercise", params={"name": "Bench Press (Barbell)", "today": "2026-11-20"}).json()["history"]
    assert hist[0]["sets"] == [{"kg": 60, "reps": 8}, {"kg": 60, "reps": 8}]
    assert hist[1]["sets"] == [{"kg": 62.5, "reps": 8}]


def test_coach_handles_gemini_block_replies(tmp_path):
    blocks = [{"type": "text", "text": "Treina pernas.", "extras": {"signature": "EqMBCq"}}]
    c = make_client(tmp_path, replies=(blocks,))
    upload(c)
    r = c.post("/api/training/coach", json={"today": "2026-11-20"}, headers=H).json()
    assert r["text"] == "Treina pernas."
