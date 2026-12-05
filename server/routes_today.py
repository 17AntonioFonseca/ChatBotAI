"""Hoje: o dia num relance (compromissos, tarefas, tempo livre e treino)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends

from docuchat.agenda import TZ, expand, free_slots
from docuchat.training import alerts, last_trained

from .app import authed
from .state import AppState
from .stores import Stores

router = APIRouter(prefix="/api")


def _now(value: str | None) -> datetime:
    return datetime.fromisoformat(value) if value else datetime.now(TZ).replace(tzinfo=None)


def today_summary(s: Stores, now: datetime) -> dict:
    day = now.date()
    prefs = s.prefs()
    midnight = datetime.combine(day, datetime.min.time())
    events = expand(s.events(), midnight, midnight + timedelta(days=1))
    upcoming = [o for o in events if o.end > now]
    slots = [x for x in free_slots(events, day, prefs["day_start"], prefs["day_end"], 30) if x.end > now]
    tasks = [t for t in s.tasks() if not t.done and t.due and t.due <= day]
    workouts = s.workouts()
    training: dict = {"has_data": bool(workouts)}
    if workouts:
        last = workouts[-1].start.date()
        training |= {"days_since_last": (day - last).days, "alerts": [a.model_dump() for a in alerts(workouts, day)[:3]],
                     "forgotten": sorted(((g, (day - d).days) for g, d in last_trained(workouts).items()), key=lambda x: -x[1])[:3]}
    return {
        "now": now.isoformat(timespec="minutes"),
        "events": [o.model_dump(mode="json") for o in events],
        "next_event": upcoming[0].model_dump(mode="json") if upcoming else None,
        "tasks": [t.model_dump(mode="json") for t in tasks],
        "free_minutes": sum(x.minutes for x in slots),
        "training": training,
    }


@router.get("/today")
def today(now: str | None = None, state: AppState = Depends(authed)):
    return today_summary(Stores(state.vault), _now(now))
