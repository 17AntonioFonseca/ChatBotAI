import pytest
from fastapi.testclient import TestClient

from docuchat.config import Settings
from server.app import create_app

H = {"X-Requested-With": "docuchat"}


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), idle_seconds=1800)
    return TestClient(app)


def test_status_before_any_library(client):
    r = client.get("/api/auth/status").json()
    assert r["exists"] is False and r["unlocked"] is False


def test_create_unlock_lock_cycle(client):
    assert client.post("/api/auth/create", json={"passphrase": "curta"}, headers=H).status_code == 400  # < 8 caracteres
    assert client.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H).status_code == 200
    assert client.get("/api/auth/status").json()["unlocked"] is True
    client.post("/api/auth/lock", headers=H)
    assert client.get("/api/auth/status").json()["unlocked"] is False
    assert client.post("/api/auth/unlock", json={"passphrase": "errada-errada"}, headers=H).status_code == 401
    assert client.post("/api/auth/unlock", json={"passphrase": "uma-frase-segura"}, headers=H).status_code == 200


def test_protected_routes_need_a_session(client):
    assert client.get("/api/docs").status_code == 401
    client.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    assert client.get("/api/docs").status_code == 200


def test_mutations_without_custom_header_are_rejected(client):
    client.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    assert client.post("/api/auth/lock").status_code == 403  # proteção contra pedidos de outros sites


def test_too_many_wrong_passphrases_are_throttled(client):
    client.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    client.post("/api/auth/lock", headers=H)
    codes = [client.post("/api/auth/unlock", json={"passphrase": f"errada-{i}-xx"}, headers=H).status_code for i in range(7)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    # mesmo com a palavra-passe certa, fica bloqueado durante o castigo
    assert client.post("/api/auth/unlock", json={"passphrase": "uma-frase-segura"}, headers=H).status_code == 429


def test_idle_session_locks_the_vault(tmp_path):
    clock = [1000.0]
    app = create_app(Settings(api_key="k", home=tmp_path / "lib"), idle_seconds=60, clock=lambda: clock[0])
    c = TestClient(app)
    c.post("/api/auth/create", json={"passphrase": "uma-frase-segura"}, headers=H)
    assert c.get("/api/docs").status_code == 200
    clock[0] += 61
    assert c.get("/api/docs").status_code == 401
    assert c.get("/api/auth/status").json()["unlocked"] is False
