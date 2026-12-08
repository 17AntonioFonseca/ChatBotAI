"""Lembretes push (Web Push / VAPID). Corre enquanto o cofre estiver aberto: só lê eventos e tarefas dele."""

from __future__ import annotations

import base64
import json
import os
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta

from cryptography.hazmat.primitives import serialization

from docuchat.agenda import TZ, expand
from docuchat.vault import VaultError

from .stores import Stores

SUBJECT = os.environ.get("DOCUCHAT_PUSH_SUBJECT", "mailto:docuchat@example.com")
DIGEST_HOUR = 8
KEEP_SENT = timedelta(days=3)


class GONE(Exception):
    """A subscrição já não existe (aplicação desinstalada ou permissão retirada)."""


def webpush_sender(sub: dict, payload: str, vapid_pem: str, subject: str) -> None:
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    try:
        webpush(subscription_info=sub, data=payload, vapid_private_key=Vapid.from_pem(vapid_pem.encode()), vapid_claims={"sub": subject}, ttl=3600)
    except WebPushException as exc:
        resp = exc.response
        if resp is not None and resp.status_code in (404, 410):
            raise GONE() from exc
        detail = f"{resp.status_code}: {(resp.text or '')[:200]}" if resp is not None else str(exc)[:200]
        raise RuntimeError(detail) from exc


class PushService:
    def __init__(self, vault_getter: Callable[[], object | None], sender: Callable = webpush_sender, subject: str = SUBJECT):
        self._vault = vault_getter
        self.sender = sender
        self.subject = subject
        self._lock = threading.Lock()
        self.last_error: str | None = None

    # ---------------------------------------------------------------- armazenamento
    def _load(self) -> dict:
        vault = self._vault()
        try:
            return vault.get("prefs", "push")
        except VaultError:
            return {}

    def _save(self, data: dict) -> None:
        self._vault().put("prefs", "push", data)

    def _keys(self, data: dict) -> dict:
        if "private_pem" not in data:
            from py_vapid import Vapid

            v = Vapid()
            v.generate_keys()
            pub = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
            data["private_pem"] = v.private_pem().decode()
            data["public"] = base64.urlsafe_b64encode(pub).decode().rstrip("=")
            data.setdefault("subscriptions", [])
            data.setdefault("sent", {})
        return data

    def public_key(self) -> str:
        with self._lock:
            data = self._load()
            if "private_pem" not in data:
                data = self._keys(data)
                self._save(data)
            return data["public"]

    # ---------------------------------------------------------------- subscrições
    def count(self) -> int:
        return len(self._load().get("subscriptions", []))

    def subscribe(self, sub: dict) -> int:
        with self._lock:
            data = self._keys(self._load())
            data["subscriptions"] = [s for s in data["subscriptions"] if s["endpoint"] != sub["endpoint"]] + [sub]
            self._save(data)
            return len(data["subscriptions"])

    def unsubscribe(self, endpoint: str) -> int:
        with self._lock:
            data = self._keys(self._load())
            data["subscriptions"] = [s for s in data["subscriptions"] if s["endpoint"] != endpoint]
            self._save(data)
            return len(data["subscriptions"])

    # ---------------------------------------------------------------- envio
    def _deliver(self, data: dict, title: str, body: str, tag: str) -> int:
        self.last_error: str | None = None
        payload = json.dumps({"title": title, "body": body, "tag": tag, "url": "/"}, ensure_ascii=False)
        alive, delivered = [], 0
        for sub in data["subscriptions"]:
            try:
                self.sender(sub, payload, data["private_pem"], self.subject)
                alive.append(sub)
                delivered += 1
            except GONE:
                continue
            except Exception as exc:  # noqa: BLE001 - falha temporária: mantém a subscrição, tenta no próximo ciclo
                self.last_error = str(exc)[:300]
                alive.append(sub)
        data["subscriptions"] = alive
        return delivered

    def send_test(self) -> dict:
        with self._lock:
            data = self._keys(self._load())
            total = len(data["subscriptions"])
            n = self._deliver(data, "Personal Goat", "Os lembretes estão a funcionar neste aparelho.", "teste")
            self._save(data)
            return {"sent": n, "subscriptions": total, "error": self.last_error if total and not n else None}

    def _due(self, now: datetime, s: Stores, sent: dict) -> list[tuple[str, str, str, str]]:
        """(chave, título, texto, tag) dos avisos que já devem sair e ainda não saíram."""
        out = []
        events = [e for e in s.events() if e.reminder_min is not None]
        by_id = {e.id: e for e in events}
        horizon = max((e.reminder_min for e in events), default=0)
        for occ in expand(events, now, now + timedelta(minutes=horizon + 1)):
            ev = by_id[occ.event_id]
            key = f"{occ.event_id}@{occ.start.isoformat()}"
            if key not in sent and occ.start - timedelta(minutes=ev.reminder_min) <= now < occ.start:
                mins = max(1, round((occ.start - now).total_seconds() / 60))
                out.append((key, occ.title, f"às {occ.start:%H:%M} · daqui a {mins} min", key))
        if now.hour >= DIGEST_HOUR:
            today = now.date()
            tasks = [t for t in s.tasks() if not t.done and t.due and t.due <= today]
            key = f"tasks@{today.isoformat()}"
            if tasks and key not in sent:
                names = ", ".join(t.title for t in tasks[:4]) + (f" e mais {len(tasks) - 4}" if len(tasks) > 4 else "")
                out.append((key, f"{len(tasks)} tarefa(s) para hoje", names, key))
        return out

    def tick(self, now: datetime | None = None) -> int:
        """Envia o que está na hora. Devolve quantos avisos saíram."""
        if self._vault() is None:
            return 0
        now = now or datetime.now(TZ).replace(tzinfo=None)
        with self._lock:
            data = self._load()
            if not data.get("subscriptions"):
                return 0
            sent = data.setdefault("sent", {})
            fired = 0
            for key, title, body, tag in self._due(now, Stores(self._vault()), sent):
                if self._deliver(data, title, body, tag):
                    sent[key] = now.isoformat()
                    fired += 1
            data["sent"] = {k: v for k, v in sent.items() if now - datetime.fromisoformat(v) < KEEP_SENT}
            self._save(data)
            return fired


def start_scheduler(service: PushService, interval: float) -> Callable[[], None]:
    stop = threading.Event()

    def loop():
        while not stop.wait(interval):
            try:
                service.tick()
            except Exception:  # noqa: BLE001 - o agendador nunca pode cair
                pass

    threading.Thread(target=loop, daemon=True, name="docuchat-push").start()
    return stop.set
