"""Agenda: eventos (com repetição), tarefas, janelas livres, rascunhos por texto e feed .ics."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response

from docuchat.agenda import TZ, Event, Task, expand, free_slots, parse_events, to_ics

from .app import authed
from .state import AppState
from .stores import Stores

router = APIRouter(prefix="/api/agenda")
feed_router = APIRouter()


def stores(state: AppState) -> Stores:
    return Stores(state.vault)


def _missing(what: str):
    return HTTPException(404, f"{what} não encontrado.")


@router.get("/series")
def series(state: AppState = Depends(authed)):
    """Eventos tal como foram criados (uma entrada por série)."""
    return [e.model_dump(mode="json") for e in sorted(stores(state).events(), key=lambda e: e.start)]


@router.get("/events")
def occurrences(start: datetime, end: datetime, state: AppState = Depends(authed)):
    return [o.model_dump(mode="json") for o in expand(stores(state).events(), start, end)]


@router.post("/events")
def create_event(ev: Event, state: AppState = Depends(authed)):
    return stores(state).save_event(ev).model_dump(mode="json")


@router.put("/events/{event_id}")
def update_event(event_id: str, ev: Event, state: AppState = Depends(authed)):
    s = stores(state)
    try:
        old = s.get_event(event_id)
    except Exception:
        raise _missing("Evento")
    return s.save_event(ev.model_copy(update={"id": event_id, "exdates": ev.exdates or old.exdates})).model_dump(mode="json")


@router.delete("/events/{event_id}")
def delete_event(event_id: str, state: AppState = Depends(authed)):
    stores(state).delete_event(event_id)
    return {"ok": True}


@router.post("/events/{event_id}/skip")
def skip_occurrence(event_id: str, body: dict = Body(...), state: AppState = Depends(authed)):
    """Cancela só uma ocorrência de uma série."""
    s = stores(state)
    try:
        ev = s.get_event(event_id)
        day = date.fromisoformat(body["date"])
    except (KeyError, ValueError):
        raise HTTPException(422, "Indica a data (AAAA-MM-DD).")
    except Exception:
        raise _missing("Evento")
    if day not in ev.exdates:
        ev.exdates.append(day)
    return s.save_event(ev).model_dump(mode="json")


@router.get("/tasks")
def list_tasks(state: AppState = Depends(authed)):
    return [t.model_dump(mode="json") for t in stores(state).tasks()]


@router.post("/tasks")
def create_task(t: Task, state: AppState = Depends(authed)):
    if t.due is None:  # as tarefas têm sempre data: por omissão, hoje
        t = t.model_copy(update={"due": datetime.now(TZ).date()})
    return stores(state).save_task(t).model_dump(mode="json")


@router.put("/tasks/{task_id}")
def update_task(task_id: str, t: Task, state: AppState = Depends(authed)):
    return stores(state).save_task(t.model_copy(update={"id": task_id})).model_dump(mode="json")


@router.delete("/tasks/{task_id}")
def delete_task(task_id: str, state: AppState = Depends(authed)):
    stores(state).delete_task(task_id)
    return {"ok": True}


@router.post("/parse")
def parse(body: dict = Body(...), state: AppState = Depends(authed)):
    """Texto livre -> rascunhos. Nada é gravado: o utilizador confirma no ecrã."""
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(422, "Escreve o que queres marcar.")
    events, warnings = parse_events(state.llm(), text)
    return {"events": [e.model_dump(mode="json") for e in events], "warnings": warnings}


@router.get("/free")
def free(day: date, min_minutes: int = 45, state: AppState = Depends(authed)):
    s = stores(state)
    prefs = s.prefs()
    occ = expand(s.events(), datetime.combine(day, datetime.min.time()), datetime.combine(day + timedelta(days=1), datetime.min.time()))
    return [x.model_dump(mode="json") for x in free_slots(occ, day, prefs["day_start"], prefs["day_end"], min_minutes)]


@router.get("/feed")
def feed(state: AppState = Depends(authed)):
    return {"path": f"/ics/{stores(state).feed_token()}.ics"}


@feed_router.get("/ics/{token}.ics")
def ics(token: str, request: Request):
    """Subscrição só de leitura (o telemóvel não envia cookies). O segredo está no endereço."""
    state: AppState = request.app.state.dc
    if state.vault is None:
        raise HTTPException(404)
    s = Stores(state.vault)
    if token != s.feed_token():
        raise HTTPException(404)
    return Response(to_ics(s.events(), s.tasks()), media_type="text/calendar")
