"""Persistência (no cofre cifrado) de eventos, tarefas, treinos e preferências."""

from __future__ import annotations

import secrets
from datetime import date

from docuchat.agenda import Event, Task
from docuchat.training import Workout
from docuchat.vault import VaultError

DEFAULT_PREFS = {"sessions_target": 3, "session_minutes": 60, "day_start": 8, "day_end": 22, "feed_token": None, "training_days": [0, 1, 2, 3, 4, 5, 6]}


class Stores:
    def __init__(self, vault):
        self.vault = vault

    def _all(self, kind: str, model):
        return [model.model_validate(self.vault.get(kind, i)) for i in self.vault.ids(kind)]

    # eventos
    def events(self) -> list[Event]:
        return self._all("events", Event)

    def get_event(self, event_id: str) -> Event:
        return Event.model_validate(self.vault.get("events", event_id))

    def save_event(self, ev: Event) -> Event:
        self.vault.put("events", ev.id, ev.model_dump(mode="json"))
        return ev

    def delete_event(self, event_id: str) -> None:
        self.vault.delete("events", event_id)

    # tarefas
    def tasks(self) -> list[Task]:
        return sorted(self._all("tasks", Task), key=lambda t: (t.done, t.due or date.max, t.priority))

    def get_task(self, task_id: str) -> Task:
        return Task.model_validate(self.vault.get("tasks", task_id))

    def save_task(self, t: Task) -> Task:
        self.vault.put("tasks", t.id, t.model_dump(mode="json"))
        return t

    def delete_task(self, task_id: str) -> None:
        self.vault.delete("tasks", task_id)

    # treinos
    def workouts(self) -> list[Workout]:
        return sorted(self._all("workouts", Workout), key=lambda w: w.start)

    def add_workouts(self, workouts: list[Workout]) -> int:
        """Grava os treinos novos (mesmo id = mesmo início: não duplica). Devolve quantos eram novos."""
        have = set(self.vault.ids("workouts"))
        new = 0
        for w in workouts:
            new += w.id not in have
            self.vault.put("workouts", w.id, w.model_dump(mode="json"))
        return new

    # preferências
    def prefs(self) -> dict:
        try:
            return {**DEFAULT_PREFS, **self.vault.get("prefs", "main")}
        except VaultError:
            return dict(DEFAULT_PREFS)

    def set_prefs(self, **changes) -> dict:
        prefs = {**self.prefs(), **{k: v for k, v in changes.items() if k in DEFAULT_PREFS and k != "feed_token"}}
        self.vault.put("prefs", "main", prefs)
        return prefs

    def feed_token(self) -> str:
        prefs = self.prefs()
        if not prefs["feed_token"]:
            prefs["feed_token"] = secrets.token_urlsafe(24)
            self.vault.put("prefs", "main", prefs)
        return prefs["feed_token"]
