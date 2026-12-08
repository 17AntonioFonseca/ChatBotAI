"""Treino: importar o export da Hevy, medir progresso, alertar e montar a semana.

As contas (volume, recordes, estagnação, progressão, escolha de dias) são código determinístico.
O modelo de linguagem só explica e conversa; nunca calcula números.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from pydantic import BaseModel, Field

from .agenda import Event, Slot

REQUIRED_COLUMNS = {"title", "start_time", "end_time", "exercise_title", "set_type"}
MAIN_GROUPS = ("pernas", "costas", "peito", "ombros")


class SetLog(BaseModel):
    kind: str = "normal"  # warmup | normal | dropset | failure
    kg: float | None = None
    reps: int | None = None
    km: float | None = None
    seconds: int | None = None
    rpe: float | None = None


class ExerciseLog(BaseModel):
    name: str
    notes: str = ""
    sets: list[SetLog] = Field(default_factory=list)


class Workout(BaseModel):
    id: str
    title: str
    start: datetime
    end: datetime
    exercises: list[ExerciseLog] = Field(default_factory=list)

    @property
    def minutes(self) -> int:
        return round((self.end - self.start).total_seconds() / 60)


# --------------------------------------------------------------------------- importação
_MONTHS = {
    "jan": 1, "janeiro": 1, "fev": 2, "fevereiro": 2, "feb": 2, "mar": 3, "março": 3, "marco": 3, "abr": 4, "abril": 4, "apr": 4,
    "mai": 5, "maio": 5, "may": 5, "jun": 6, "junho": 6, "jul": 7, "julho": 7, "ago": 8, "agosto": 8, "aug": 8,
    "set": 9, "setembro": 9, "sep": 9, "out": 10, "outubro": 10, "oct": 10, "nov": 11, "novembro": 11, "dez": 12, "dezembro": 12, "dec": 12,
}
_DATE = re.compile(r"(\d{1,2})(?:\s+de)?\s+([^\s,.\d]+)\.?(?:\s+de)?\s+(\d{4}),?\s+(\d{1,2}):(\d{2})")


def _parse_datetime(text: str) -> datetime:
    text = text.strip()
    m = _DATE.fullmatch(text)
    if m and m.group(2).lower() in _MONTHS:
        d, mon, y, hh, mm = m.groups()
        return datetime(int(y), _MONTHS[mon.lower()], int(d), int(hh), int(mm))
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Data não reconhecida: {text!r}") from None


def _num(value: str | None) -> float | None:
    value = (value or "").strip()
    return float(value) if value else None


def _int(value: str | None) -> int | None:
    n = _num(value)
    return None if n is None else int(n)


def _period_issue(title: str, start: datetime) -> str | None:
    t, h = title.lower(), start.hour
    expected = None
    if "matinal" in t or "☀" in title:
        expected = ("matinal", h >= 14)
    elif "tarde" in t or "💪" in title:
        expected = ("da tarde", h < 11 or h >= 20)
    elif "noturno" in t or "noite" in t or "🏋" in title:
        expected = ("noturno", h < 17)
    if expected and expected[1]:
        return f"“{title}” ({start:%d/%m}): o título diz {expected[0]}, mas começou às {start:%H:%M}."
    return None


def _warmup_issues(w: Workout) -> list[str]:
    out = []
    for ex in w.exercises:
        sets = [s for s in ex.sets if s.kind == "normal" and s.kg]
        if len(sets) < 2:
            continue
        top = max(s.kg for s in sets)
        first = sets[0]
        if first.kg < 0.6 * top and (first.reps or 0) <= 5:
            out.append(f"{ex.name} ({w.start:%d/%m}): {first.kg:g} kg × {first.reps} parece aquecimento marcado como série normal.")
    return out


def parse_hevy_csv(data: bytes) -> tuple[list[Workout], list[str]]:
    """Export da Hevy (CSV) -> treinos e avisos de qualidade dos dados. Reimportar dá os mesmos ids."""
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not REQUIRED_COLUMNS.issubset(set(reader.fieldnames or [])):
        raise ValueError("Isto não parece um export de treinos da Hevy (faltam colunas).")
    grouped: dict[tuple[str, str], dict] = {}
    for row in reader:
        key = (row["start_time"], row["title"])
        w = grouped.setdefault(key, {"title": row["title"], "start": _parse_datetime(row["start_time"]), "end": _parse_datetime(row["end_time"]), "ex": {}})
        ex = w["ex"].setdefault(row["exercise_title"], ExerciseLog(name=row["exercise_title"], notes=(row.get("exercise_notes") or "").strip()))
        kind = row["set_type"] if row["set_type"] in ("warmup", "normal", "dropset", "failure") else "normal"
        ex.sets.append(SetLog(kind=kind, kg=_num(row.get("weight_kg")), reps=_int(row.get("reps")), km=_num(row.get("distance_km")),
                              seconds=_int(row.get("duration_seconds")), rpe=_num(row.get("rpe"))))
    workouts = []
    for w in grouped.values():
        wid = hashlib.sha1(w["start"].isoformat().encode()).hexdigest()[:16]
        workouts.append(Workout(id=wid, title=w["title"], start=w["start"], end=max(w["end"], w["start"] + timedelta(minutes=1)), exercises=list(w["ex"].values())))
    workouts.sort(key=lambda w: w.start)
    issues = []
    for w in workouts:
        if (msg := _period_issue(w.title, w.start)):
            issues.append(msg)
        issues.extend(_warmup_issues(w))
    return workouts, issues


# --------------------------------------------------------------------------- grupos musculares
_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("cardio", ("air bike", "bike", "treadmill", "running", "elliptical", "stair", "rowing machine", "jump rope", "cycling")),
    ("ombros", ("rear delt", "lateral raise", "overhead press", "shoulder press", "front raise", "face pull", "arnold", "upright row")),
    ("tríceps", ("triceps", "tricep", "skullcrusher", "skull crusher", "pushdown", "close grip bench")),
    ("core", ("crunch", "sit up", "sit-up", "plank", "leg raise", "jackknife", "ab wheel", "russian twist")),
    ("pernas", ("leg curl", "leg press", "leg extension", "squat", "lunge", "hip adduction", "hip abduction", "calf", "deadlift", "romanian", "hip thrust", "glute", "hack")),
    ("bíceps", ("curl",)),
    ("costas", ("row", "pull up", "pull-up", "pulldown", "chin up", "chin-up", "back extension", "pullover")),
    ("peito", ("bench", "chest", "fly", "pec", "push up", "push-up", "dip")),
]


def muscle_group(exercise: str) -> str:
    name = exercise.lower()
    for group, words in _RULES:
        if any(w in name for w in words):
            return group
    return "outros"


# --------------------------------------------------------------------------- contas
def e1rm(kg: float | None, reps: int | None) -> float | None:
    """Força máxima estimada (Epley)."""
    return round(kg * (1 + reps / 30), 1) if kg and reps else None


def _working(ex: ExerciseLog) -> list[SetLog]:
    return [s for s in ex.sets if s.kind != "warmup"]


def _top_set(ex: ExerciseLog) -> SetLog | None:
    sets = [s for s in _working(ex) if s.reps]
    if not sets:
        return None
    return max(sets, key=lambda s: (e1rm(s.kg, s.reps) or 0, s.reps or 0))


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly_counts(workouts: list[Workout], weeks: int, today: date) -> list[dict]:
    first = _monday(today) - timedelta(weeks=weeks - 1)
    rows = [{"week": first + timedelta(weeks=i), "sessions": 0, "sets": 0} for i in range(weeks)]
    index = {r["week"]: r for r in rows}
    for w in workouts:
        row = index.get(_monday(w.start.date()))
        if row:
            row["sessions"] += 1
            row["sets"] += sum(len(_working(ex)) for ex in w.exercises)
    return rows


def sets_by_group(workouts: list[Workout], since: date, until: date) -> dict[str, int]:
    out: Counter[str] = Counter()
    for w in workouts:
        if since <= w.start.date() <= until:
            for ex in w.exercises:
                out[muscle_group(ex.name)] += len(_working(ex))
    return dict(out)


def last_trained(workouts: list[Workout]) -> dict[str, date]:
    out: dict[str, date] = {}
    for w in sorted(workouts, key=lambda w: w.start):
        for ex in w.exercises:
            out[muscle_group(ex.name)] = w.start.date()
    return out


def exercise_progress(workouts: list[Workout], name: str) -> list[dict]:
    rows = []
    for w in sorted(workouts, key=lambda w: w.start):
        for ex in w.exercises:
            top = _top_set(ex) if ex.name == name else None
            if top:
                rows.append({"date": w.start.date(), "kg": top.kg, "reps": top.reps, "e1rm": e1rm(top.kg, top.reps),
                             "volume": sum((s.kg or 0) * (s.reps or 0) for s in _working(ex)),
                             "sets": [{"kg": s.kg, "reps": s.reps} for s in _working(ex)]})
    return rows


def personal_records(workouts: list[Workout]) -> list[dict]:
    best: dict[str, dict] = {}
    for w in workouts:
        for ex in w.exercises:
            for s in _working(ex):
                est = e1rm(s.kg, s.reps)
                if est and (ex.name not in best or est > best[ex.name]["e1rm"]):
                    best[ex.name] = {"exercise": ex.name, "kg": s.kg, "reps": s.reps, "e1rm": est, "date": w.start.date()}
    return sorted(best.values(), key=lambda r: -r["e1rm"])


def top_exercises(workouts: list[Workout], group: str, n: int = 3) -> list[str]:
    counts = Counter(ex.name for w in workouts for ex in w.exercises if muscle_group(ex.name) == group)
    return [name for name, _ in counts.most_common(n)]


# --------------------------------------------------------------------------- alertas
class Alert(BaseModel):
    kind: str  # grupo_esquecido | pausa | estagnacao | recuo
    severity: str  # alta | média | baixa
    title: str
    detail: str = ""
    group: str | None = None
    exercise: str | None = None


_ORDER = {"alta": 0, "média": 1, "baixa": 2}


def alerts(workouts: list[Workout], today: date) -> list[Alert]:
    if not workouts:
        return []
    out: list[Alert] = []
    last = last_trained(workouts)
    for group in sorted(set(MAIN_GROUPS) | {g for g in last if g in ("bíceps", "tríceps", "core")}):
        seen = last.get(group)
        if seen is None:
            continue
        days = (today - seen).days
        if days >= 10:
            sev = "alta" if days >= 21 else "média"
            out.append(Alert(kind="grupo_esquecido", severity=sev, group=group, title=f"{group.capitalize()} há {days} dias sem treino",
                             detail=f"Último treino de {group}: {seen:%d/%m}."))
    gap = (today - max(w.start.date() for w in workouts)).days
    if gap >= 7:
        out.append(Alert(kind="pausa", severity="alta" if gap >= 14 else "média", title=f"{gap} dias sem treinar", detail="Volta com cargas mais leves."))
    names = {ex.name for w in workouts for ex in w.exercises}
    stagnant: list[tuple[int, Alert]] = []
    regressed: list[Alert] = []
    for name in sorted(names):
        prog = exercise_progress(workouts, name)
        tail = [(p["kg"], p["reps"]) for p in prog]
        streak = 0
        while streak < len(tail) and tail[-1 - streak] == tail[-1]:
            streak += 1
        if len(prog) >= 3 and streak >= 3:
            p = prog[-1]
            stagnant.append((streak, Alert(kind="estagnacao", severity="média", exercise=name, title=f"{name}: igual há {streak} treinos",
                                           detail=f"{p['kg'] or 'peso corporal'} × {p['reps']}; tenta subir carga ou repetições.")))
        elif len(prog) >= 4:
            best_before = max((p["e1rm"] or 0) for p in prog[:-1][-8:])
            if best_before and prog[-1]["e1rm"] is not None and prog[-1]["e1rm"] < 0.9 * best_before:
                regressed.append(Alert(kind="recuo", severity="média", exercise=name, title=f"{name}: abaixo do teu nível",
                                       detail=f"Força estimada {prog[-1]['e1rm']:g} kg contra {best_before:g} kg antes."))
    out += [a for _, a in sorted(stagnant, key=lambda t: -t[0])[:3]]  # só as mais estagnadas: evita ruído
    out += regressed[:2]
    return sorted(out, key=lambda a: (_ORDER[a.severity], a.title))


# --------------------------------------------------------------------------- progressão e plano
def _round_to_plate(kg: float) -> float:
    return round(kg / 2.5) * 2.5


def suggest_next(workouts: list[Workout], exercise: str, today: date) -> dict:
    prog = exercise_progress(workouts, exercise)
    if not prog:
        return {"kg": None, "reps": 10, "note": "Sem histórico: começa leve e regista.", "last": None}
    last = prog[-1]
    kg, reps = last["kg"], last["reps"] or 8
    days = (today - last["date"]).days
    if days >= 21:
        new_kg = _round_to_plate(kg * 0.9) if kg else None
        return {"kg": new_kg, "reps": 8, "note": f"Voltas após uma pausa de {days} dias: carga 10 % abaixo.", "last": last}
    if reps >= 10:
        return {"kg": (kg + 2.5) if kg else None, "reps": 8 if kg else reps + 1, "note": "Chegaste ao topo das repetições: sobe a carga.", "last": last}
    return {"kg": kg, "reps": reps + 1, "note": "Mesma carga, mais uma repetição.", "last": last}


class PlannedExercise(BaseModel):
    name: str
    sets: int
    reps: int
    kg: float | None = None
    note: str = ""


class PlanSession(BaseModel):
    date: date
    start: datetime
    end: datetime
    title: str
    groups: list[str]
    exercises: list[PlannedExercise]


class Plan(BaseModel):
    sessions: list[PlanSession] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


_SPLITS = [("pernas", "core"), ("peito", "tríceps"), ("costas", "bíceps"), ("ombros", "bíceps")]
_DEFAULTS = {
    "pernas": ["Squat (Barbell)", "Leg Press (Machine)", "Lying Leg Curl (Machine)"], "core": ["Decline Crunch (Weighted)"],
    "peito": ["Incline Bench Press (Smith Machine)", "Chest Fly (Machine)", "Chest Press (Machine)"], "tríceps": ["Triceps Pushdown", "Overhead Triceps Extension (Cable)"],
    "costas": ["Lat Pulldown (Cable)", "Seated Cable Row - Bar Grip", "Pull Up"], "bíceps": ["Preacher Curl (Machine)", "Hammer Curl (Dumbbell)"],
    "ombros": ["Seated Overhead Press (Barbell)", "Lateral Raise (Machine)", "Rear Delt Reverse Fly (Cable)"],
}


def _preferred_hour(workouts: list[Workout]) -> int:
    hours = Counter(w.start.hour for w in workouts)
    return hours.most_common(1)[0][0] if hours else 18


def _pick_days(days: list[date], n: int) -> list[date]:
    chosen: list[date] = []
    for d in days:
        if len(chosen) < n and (not chosen or (d - chosen[-1]).days >= 2):
            chosen.append(d)
    for d in days:  # se faltar, relaxa o descanso entre treinos
        if len(chosen) < n and d not in chosen:
            chosen.append(d)
    return sorted(chosen)


def weekly_plan(workouts: list[Workout], slots_by_day: dict[date, list[Slot]], today: date, sessions_target: int = 3, session_minutes: int = 60, allowed_weekdays: set[int] | None = None) -> Plan:
    """`allowed_weekdays`: dias em que o utilizador pode treinar (0 = segunda). None = todos."""
    plan = Plan()
    if allowed_weekdays is not None and not allowed_weekdays:
        plan.warnings.append("Não escolheste nenhum dia para treinar.")
        return plan
    usable: dict[date, Slot] = {}
    for d in sorted(slots_by_day):
        if allowed_weekdays is not None and d.weekday() not in allowed_weekdays:
            continue
        fits = [s for s in slots_by_day[d] if d >= today and s.minutes >= session_minutes]
        if fits:
            usable[d] = fits[0]
    if not usable:
        plan.warnings.append(f"Não há janelas livres de {session_minutes} minutos nos próximos dias.")
        return plan
    days = _pick_days(list(usable), sessions_target)
    if len(days) < sessions_target:
        plan.warnings.append(f"Pediste {sessions_target} treinos, mas só encontrei {len(days)} dia(s) possível(is) com tempo livre.")
    last = last_trained(workouts)
    stale = lambda g: (today - last[g]).days if g in last else 30  # noqa: E731  nunca treinado: prioridade moderada
    splits = sorted(_SPLITS, key=lambda sp: -stale(sp[0]))[: len(days)]
    hour = _preferred_hour(workouts)
    for d, split in zip(days, splits):
        slot = usable[d]
        latest_start = slot.end - timedelta(minutes=session_minutes)
        start = min(max(datetime.combine(d, time(hour)), slot.start), latest_start)
        exercises = []
        for i, group in enumerate(split):
            names = top_exercises(workouts, group, 3 if i == 0 else 2) or _DEFAULTS.get(group, [])[: 3 if i == 0 else 2]
            for name in names:
                s = suggest_next(workouts, name, today)
                exercises.append(PlannedExercise(name=name, sets=3 if i == 0 else 2, reps=s["reps"], kg=s["kg"], note=s["note"]))
        plan.sessions.append(PlanSession(date=d, start=start, end=start + timedelta(minutes=session_minutes), title=" + ".join(g.capitalize() for g in split),
                                         groups=list(split), exercises=exercises))
    return plan


def plan_to_events(plan: Plan) -> list[Event]:
    return [Event(title=f"Treino: {s.title}", kind="treino", start=s.start, end=s.end, reminder_min=30,
                  notes="\n".join(f"{e.name}: {e.sets}×{e.reps}" + (f" @ {e.kg:g} kg" if e.kg else "") for e in s.exercises)) for s in plan.sessions]


def llm_summary(workouts: list[Workout], today: date) -> dict:
    """Resumo mínimo (só números e tipos) para o modelo comentar. Sem notas nem títulos livres."""
    last = last_trained(workouts)
    return {
        "hoje": today.isoformat(),
        "treinos_ultimas_semanas": [{"semana": r["week"].isoformat(), "treinos": r["sessions"], "series": r["sets"]} for r in weekly_counts(workouts, 6, today)],
        "dias_desde_ultimo_treino_por_grupo": {g: (today - d).days for g, d in last.items()},
        "alertas": [a.title for a in alerts(workouts, today)],
        "recordes": [{"exercicio": r["exercise"], "kg": r["kg"], "reps": r["reps"]} for r in personal_records(workouts)[:6]],
    }
