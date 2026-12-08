from datetime import datetime

from fastapi.testclient import TestClient
from langchain_core.embeddings import DeterministicFakeEmbedding

from docuchat.agenda import Event, Task
from docuchat.config import Settings
from docuchat.vault import MemoryVault
from server.app import create_app
from server.push import GONE, PushService
from server.stores import Stores

SUB = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k", "auth": "a"}}
H = {"X-Requested-With": "docuchat"}


class Recorder:
    def __init__(self, fail=None):
        self.sent, self.fail = [], fail or {}

    def __call__(self, sub, payload, vapid_pem, subject):
        if sub["endpoint"] in self.fail:
            raise self.fail[sub["endpoint"]]
        self.sent.append((sub["endpoint"], payload))


def service(sender=None):
    vault = MemoryVault()
    return vault, PushService(lambda: vault, sender or Recorder())


def event(title, start, end, reminder=15, **kw):
    return Event(title=title, start=datetime.fromisoformat(start), end=datetime.fromisoformat(end), reminder_min=reminder, **kw)


def test_keys_are_created_once_and_persist():
    vault, svc = service()
    k1 = svc.public_key()
    assert len(k1) > 60 and svc.public_key() == k1
    assert PushService(lambda: vault, Recorder()).public_key() == k1


def test_reminder_fires_once_inside_its_window():
    vault, svc = service()
    svc.subscribe(SUB)
    Stores(vault).save_event(event("Reunião", "2026-12-07T10:00", "2026-12-07T11:00", 15))
    assert svc.tick(datetime(2026, 12, 7, 9, 40)) == 0  # ainda cedo
    assert svc.tick(datetime(2026, 12, 7, 9, 46)) == 1
    assert svc.tick(datetime(2026, 12, 7, 9, 50)) == 0  # não repete
    assert "Reunião" in svc.sender.sent[0][1] and "10:00" in svc.sender.sent[0][1]


def test_event_without_reminder_and_past_events_stay_silent():
    vault, svc = service()
    svc.subscribe(SUB)
    s = Stores(vault)
    s.save_event(event("Sem lembrete", "2026-12-07T10:00", "2026-12-07T11:00", None))
    s.save_event(event("Passado", "2026-12-07T08:00", "2026-12-07T09:00", 15))
    assert svc.tick(datetime(2026, 12, 7, 9, 50)) == 0


def test_recurring_event_reminds_each_occurrence():
    vault, svc = service()
    svc.subscribe(SUB)
    Stores(vault).save_event(event("Aula", "2026-12-01T10:00", "2026-12-01T12:00", 30, rrule="FREQ=WEEKLY;BYDAY=TU,TH"))
    assert svc.tick(datetime(2026, 12, 3, 9, 35)) == 1  # quinta
    assert svc.tick(datetime(2026, 12, 8, 9, 35)) == 1  # terça seguinte


def test_morning_digest_of_tasks_once_a_day():
    vault, svc = service()
    svc.subscribe(SUB)
    s = Stores(vault)
    s.save_task(Task(title="Entregar relatório", due=datetime(2026, 12, 7).date()))
    s.save_task(Task(title="Feita", due=datetime(2026, 12, 7).date(), done=True))
    assert svc.tick(datetime(2026, 12, 7, 7, 59)) == 0
    assert svc.tick(datetime(2026, 12, 7, 8, 5)) == 1
    assert svc.tick(datetime(2026, 12, 7, 9, 0)) == 0
    assert "Entregar relatório" in svc.sender.sent[0][1] and "Feita" not in svc.sender.sent[0][1]


def test_dead_subscription_is_removed():
    vault, svc = service(Recorder(fail={SUB["endpoint"]: GONE()}))
    svc.subscribe(SUB)
    Stores(vault).save_event(event("X", "2026-12-07T10:00", "2026-12-07T11:00"))
    svc.tick(datetime(2026, 12, 7, 9, 50))
    assert svc.count() == 0


def test_subscribe_is_idempotent_and_unsubscribe_works():
    _, svc = service()
    svc.subscribe(SUB); svc.subscribe(SUB)
    assert svc.count() == 1
    svc.unsubscribe(SUB["endpoint"])
    assert svc.count() == 0


def test_push_routes(tmp_path):
    rec = Recorder()
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), llm_factory=lambda s: None,
                     embeddings_factory=lambda s: DeterministicFakeEmbedding(size=8), push_sender=rec, push_interval=None)
    c = TestClient(app)
    assert c.get("/api/push/key").status_code == 401
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    assert len(c.get("/api/push/key").json()["key"]) > 60
    assert c.post("/api/push/subscribe", json=SUB, headers=H).json()["subscriptions"] == 1
    assert c.post("/api/push/test", headers=H).json()["sent"] == 1 and rec.sent
    assert c.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]}, headers=H).json()["subscriptions"] == 0


def test_test_notification_reports_why_delivery_failed():
    vault, svc = service(Recorder(fail={SUB["endpoint"]: RuntimeError("403: BadJwtToken")}))
    svc.subscribe(SUB)
    r = svc.send_test()
    assert r["sent"] == 0 and r["subscriptions"] == 1 and "BadJwtToken" in r["error"]
    assert svc.count() == 1  # falha temporária não apaga a subscrição


def test_test_notification_without_devices_says_so():
    _, svc = service()
    assert svc.send_test() == {"sent": 0, "subscriptions": 0, "error": None}
