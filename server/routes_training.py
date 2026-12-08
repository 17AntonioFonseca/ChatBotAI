"""Treino: importação do export do Hevy, painel de progresso, plano semanal e conselho do treinador."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile

from docuchat.agenda import expand, free_slots
from docuchat.text import text_of
from docuchat.training import (Plan, alerts, exercise_progress, last_trained, llm_summary, muscle_group, parse_hevy_csv,
                               personal_records, plan_to_events, sets_by_group, suggest_next, weekly_counts, weekly_plan)

from .app import authed
from .state import AppState
from .stores import Stores

router = APIRouter(prefix="/api/training")

COACH_PROMPT = """És um treinador pessoal prudente. Com base APENAS nestes números, escreve em português de Portugal,
em 4 a 6 frases curtas: o que está a correr bem, o ponto mais importante a corrigir e o foco da próxima semana.
Não inventes dados nem dês conselhos médicos. Se algo causar dor, recomenda falar com um profissional.

Dados: {data}"""


def _today(body_or_query: str | None) -> date:
    try:
        return date.fromisoformat(body_or_query) if body_or_query else date.today()
    except ValueError:
        raise HTTPException(422, "Data inválida (AAAA-MM-DD).")


@router.post("/import")
async def import_csv(file: UploadFile = File(...), state: AppState = Depends(authed)):
    try:
        workouts, issues = parse_hevy_csv(await file.read())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    s = Stores(state.vault)
    new = s.add_workouts(workouts)
    return {"new": new, "total": len(s.workouts()), "issues": issues}


@router.get("/dashboard")
def dashboard(today: str | None = None, state: AppState = Depends(authed)):
    day = _today(today)
    ws = Stores(state.vault).workouts()
    last = last_trained(ws)
    month_ago = day - timedelta(days=28)
    return {
        "total_workouts": len(ws),
        "weekly": [{**r, "week": r["week"].isoformat()} for r in weekly_counts(ws, 12, day)],
        "groups": sets_by_group(ws, month_ago, day),
        "days_since": {g: (day - d).days for g, d in last.items()},
        "alerts": [a.model_dump() for a in alerts(ws, day)],
        "records": [{**r, "date": r["date"].isoformat()} for r in personal_records(ws)[:12]],
        "exercises": sorted({e.name for w in ws for e in w.exercises}),
        "last_workout": ws[-1].start.isoformat() if ws else None,
    }


@router.get("/exercise")
def exercise(name: str, today: str | None = None, state: AppState = Depends(authed)):
    ws = Stores(state.vault).workouts()
    day = _today(today)
    hist = exercise_progress(ws, name)
    nxt = suggest_next(ws, name, day)
    nxt["last"] = {**nxt["last"], "date": nxt["last"]["date"].isoformat()} if nxt["last"] else None
    return {"name": name, "group": muscle_group(name), "history": [{**h, "date": h["date"].isoformat()} for h in hist], "next": nxt}


@router.get("/prefs")
def get_prefs(state: AppState = Depends(authed)):
    return Stores(state.vault).prefs()


@router.put("/prefs")
def put_prefs(body: dict = Body(...), state: AppState = Depends(authed)):
    changes = {k: v for k, v in body.items() if isinstance(v, int) and not isinstance(v, bool)}
    days = body.get("training_days")
    if isinstance(days, list):
        changes["training_days"] = sorted({int(d) for d in days if isinstance(d, int) and 0 <= d <= 6})
    return Stores(state.vault).set_prefs(**changes)


def _slots_for_week(s: Stores, start: date, days: int = 7):
    prefs = s.prefs()
    events = s.events()
    slots = {}
    for i in range(days):
        d = start + timedelta(days=i)
        occ = expand(events, datetime.combine(d, datetime.min.time()), datetime.combine(d + timedelta(days=1), datetime.min.time()))
        slots[d] = free_slots(occ, d, prefs["day_start"], prefs["day_end"], 45)
    return slots


@router.post("/plan")
def plan(body: dict = Body(default={}), state: AppState = Depends(authed)):
    s = Stores(state.vault)
    day = _today(body.get("today"))
    prefs = s.prefs()
    days = body.get("days", prefs["training_days"])
    allowed = {int(d) for d in days if isinstance(d, int) and 0 <= d <= 6}
    p = weekly_plan(s.workouts(), _slots_for_week(s, day), day, prefs["sessions_target"], prefs["session_minutes"], allowed)
    return p.model_dump(mode="json")


@router.post("/plan/apply")
def apply_plan(p: Plan, state: AppState = Depends(authed)):
    s = Stores(state.vault)
    events = plan_to_events(p)
    for ev in events:
        s.save_event(ev)
    return {"created": len(events)}


@router.post("/coach")
def coach(body: dict = Body(default={}), state: AppState = Depends(authed)):
    s = Stores(state.vault)
    day = _today(body.get("today"))
    ws = s.workouts()
    if not ws:
        raise HTTPException(400, "Importa primeiro o export do Hevy.")
    reply = state.llm().invoke(COACH_PROMPT.format(data=llm_summary(ws, day)))
    return {"text": text_of(reply.content), "alerts": [a.model_dump() for a in alerts(ws, day)]}
