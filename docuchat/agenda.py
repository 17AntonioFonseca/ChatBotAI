"""Agenda própria: eventos (com repetição), tarefas, janelas livres, feed .ics e entrada em linguagem natural.

Todas as horas são locais (Europe/Lisbon), guardadas sem fuso. O fuso só entra ao exportar para .ics.
Regras de repetição seguem o RFC 5545 (RRULE), calculadas com python-dateutil.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from icalendar import Alarm, Calendar, Event as IcsEvent, Todo
from pydantic import BaseModel, Field, field_validator, model_validator

TZ = ZoneInfo("Europe/Lisbon")
EVENT_KINDS = ("aula", "reunião", "entrega", "consulta", "treino", "tarefa", "pessoal")
WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def new_id() -> str:
    return uuid.uuid4().hex[:16]


class Event(BaseModel):
    id: str = Field(default_factory=new_id)
    title: str
    kind: str = "pessoal"
    start: datetime
    end: datetime
    rrule: str | None = None  # RFC 5545, sem DTSTART; UNTIL pode vir só como data (YYYYMMDD)
    exdates: list[date] = Field(default_factory=list)  # ocorrências canceladas
    reminder_min: int | None = None
    notes: str = ""

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        return v if v in EVENT_KINDS else "pessoal"

    @model_validator(mode="after")
    def _order(self) -> "Event":
        if self.end <= self.start:
            raise ValueError("O fim tem de ser depois do início.")
        return self


class Task(BaseModel):
    id: str = Field(default_factory=new_id)
    title: str
    due: date | None = None
    done: bool = False
    priority: int = 2  # 1 alta · 2 normal · 3 baixa
    notes: str = ""


class Occurrence(BaseModel):
    event_id: str
    title: str
    kind: str
    start: datetime
    end: datetime
    recurring: bool = False
    notes: str = ""


class Slot(BaseModel):
    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


# ------------------------------------------------------------------------- repetição
def _normalize_rrule(rule: str) -> str:
    """UNTIL só com data inclui o dia todo; UNTIL com Z passa a hora local (dtstart é sem fuso)."""
    rule = re.sub(r"UNTIL=(\d{8})(?![\dT])", r"UNTIL=\1T235959", rule)
    return re.sub(r"(UNTIL=\d{8}T\d{6})Z", r"\1", rule)


def expand(events: list[Event], start: datetime, end: datetime) -> list[Occurrence]:
    """Ocorrências que tocam o intervalo [start, end), por ordem de início."""
    out: list[Occurrence] = []
    for ev in events:
        length = ev.end - ev.start
        starts: list[datetime]
        recurring = False
        if ev.rrule:
            try:
                rule = rrulestr(_normalize_rrule(ev.rrule), dtstart=ev.start)
                starts = [s for s in rule.between(start - length, end, inc=True) if s.date() not in ev.exdates]
                recurring = True
            except (ValueError, TypeError):
                starts = [ev.start]  # regra inválida: trata como evento simples
        else:
            starts = [ev.start]
        for s in starts:
            if s < end and s + length > start:
                out.append(Occurrence(event_id=ev.id, title=ev.title, kind=ev.kind, start=s, end=s + length, recurring=recurring, notes=ev.notes))
    return sorted(out, key=lambda o: (o.start, o.end))


def free_slots(occurrences: list[Occurrence], day: date, start_hour: int = 8, end_hour: int = 22, min_minutes: int = 45) -> list[Slot]:
    """Intervalos livres do dia, dentro da janela [start_hour, end_hour), com pelo menos `min_minutes`."""
    window_start = datetime.combine(day, time(start_hour))
    window_end = datetime.combine(day, time(end_hour))
    busy = sorted((max(o.start, window_start), min(o.end, window_end)) for o in occurrences if o.end > window_start and o.start < window_end)
    slots, cursor = [], window_start
    for b_start, b_end in busy:
        if b_start > cursor:
            slots.append(Slot(start=cursor, end=b_start))
        cursor = max(cursor, b_end)
    if cursor < window_end:
        slots.append(Slot(start=cursor, end=window_end))
    return [s for s in slots if s.minutes >= min_minutes]


# ------------------------------------------------------------------------- .ics
def _ics_rrule(rule: str) -> str:
    """Com DTSTART em fuso, o RFC exige UNTIL em UTC."""
    def to_utc(m: re.Match) -> str:
        local = datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=TZ)
        return "UNTIL=" + local.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")

    return re.sub(r"UNTIL=(\d{8}T\d{6})", to_utc, _normalize_rrule(rule))


def to_ics(events: list[Event], tasks: list[Task] | tuple[Task, ...] = (), name: str = "Personal Goat") -> bytes:
    """Calendário só de leitura para subscrever no telemóvel (lembretes nativos)."""
    cal = Calendar()
    cal.add("prodid", "-//Personal Goat//PT")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", name)
    cal.add("x-wr-timezone", "Europe/Lisbon")
    stamp = datetime.now(ZoneInfo("UTC"))
    for ev in events:
        item = IcsEvent()
        item.add("uid", f"{ev.id}@docuchat")
        item.add("dtstamp", stamp)
        item.add("summary", ev.title)
        item.add("dtstart", ev.start.replace(tzinfo=TZ))
        item.add("dtend", ev.end.replace(tzinfo=TZ))
        if ev.notes:
            item.add("description", ev.notes)
        item.add("categories", [ev.kind])
        if ev.rrule:
            item.add("rrule", _ics_rrule(ev.rrule))
        for d in ev.exdates:
            item.add("exdate", datetime.combine(d, ev.start.time()).replace(tzinfo=TZ))
        if ev.reminder_min is not None:
            alarm = Alarm()
            alarm.add("action", "DISPLAY")
            alarm.add("description", ev.title)
            alarm.add("trigger", timedelta(minutes=-ev.reminder_min))
            item.add_component(alarm)
        cal.add_component(item)
    for t in tasks:
        todo = Todo()
        todo.add("uid", f"{t.id}@docuchat")
        todo.add("dtstamp", stamp)
        todo.add("summary", t.title)
        if t.due:
            todo.add("due", t.due)
        todo.add("status", "COMPLETED" if t.done else "NEEDS-ACTION")
        cal.add_component(todo)
    return cal.to_ical()


# ------------------------------------------------------------------------- linguagem natural
class EventDraft(BaseModel):
    title: str
    kind: str = "pessoal"
    start: str  # AAAA-MM-DDTHH:MM, hora local
    end: str
    rrule: str | None = None
    reminder_min: int | None = None
    notes: str = ""


class DraftList(BaseModel):
    events: list[EventDraft]


PARSE_PROMPT = """És o módulo de agenda de um assistente pessoal. Converte o texto do utilizador em eventos.
Hoje é {weekday}, {today} (hora local de Lisboa, agora {now}).
Regras:
- Datas e horas em AAAA-MM-DDTHH:MM, 24 horas, fuso Europe/Lisbon. "Amanhã", "sexta", "dia 15" são relativos a hoje; nunca no passado.
- O primeiro evento de uma série começa na primeira ocorrência futura.
- Repetições em `rrule` no formato RFC 5545 sem DTSTART (ex.: FREQ=WEEKLY;BYDAY=TU,TH;UNTIL=20270120). Sem repetição: null.
- Sem hora de fim dita, usa 60 minutos (aulas e reuniões: 60; consultas: 30).
- `kind` é um de: aula, reunião, entrega, consulta, treino, tarefa, pessoal.
- Não inventes eventos que o texto não menciona.

Texto: {text}"""


def parse_events(llm, text: str, now: datetime | None = None) -> tuple[list[Event], list[str]]:
    """Texto livre -> eventos (rascunhos). Devolve também avisos sobre o que não foi possível ler."""
    now = now or datetime.now(TZ).replace(tzinfo=None)
    prompt = PARSE_PROMPT.format(weekday=WEEKDAYS[now.weekday()], today=now.date().isoformat(), now=now.strftime("%H:%M"), text=text)
    result = llm.with_structured_output(DraftList).invoke(prompt)
    events, warnings = [], []
    for draft in result.events:
        try:
            events.append(Event(
                title=draft.title.strip(), kind=draft.kind, start=datetime.fromisoformat(draft.start),
                end=datetime.fromisoformat(draft.end), rrule=draft.rrule or None,
                reminder_min=draft.reminder_min, notes=draft.notes,
            ))
        except ValueError:
            warnings.append(f"Não consegui ler “{draft.title}” (data ou hora inválida).")
    return events, warnings
