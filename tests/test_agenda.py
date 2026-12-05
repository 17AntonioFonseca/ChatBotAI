from datetime import date, datetime

import pytest

from docuchat.agenda import (
    Event,
    Task,
    expand,
    free_slots,
    parse_events,
    to_ics,
)


def dt(s):
    return datetime.fromisoformat(s)


def weekly_class():
    return Event(
        title="Aula CSO", kind="aula", start=dt("2026-12-01T10:00"), end=dt("2026-12-01T12:00"),
        rrule="FREQ=WEEKLY;BYDAY=TU,TH;UNTIL=20261218",
    )


def test_event_rejects_end_before_start():
    with pytest.raises(ValueError):
        Event(title="x", start=dt("2026-12-01T10:00"), end=dt("2026-12-01T09:00"))


def test_unknown_kind_falls_back_to_personal():
    assert Event(title="x", kind="inventado", start=dt("2026-12-01T10:00"), end=dt("2026-12-01T11:00")).kind == "pessoal"


def test_weekly_rule_expands_and_includes_until_day():
    occ = expand([weekly_class()], dt("2026-12-01T00:00"), dt("2027-01-01T00:00"))
    days = [o.start.date().isoformat() for o in occ]
    # terças e quintas, de 1 a 18 de dezembro (18 é quinta: o último dia conta)
    assert days == ["2026-12-01", "2026-12-03", "2026-12-08", "2026-12-10", "2026-12-15", "2026-12-17"]
    assert all(o.recurring and o.end - o.start == dt("2026-12-01T12:00") - dt("2026-12-01T10:00") for o in occ)


def test_until_day_is_inclusive():
    ev = Event(title="x", start=dt("2026-12-01T10:00"), end=dt("2026-12-01T11:00"), rrule="FREQ=DAILY;UNTIL=20261203")
    assert [o.start.day for o in expand([ev], dt("2026-12-01T00:00"), dt("2026-12-31T00:00"))] == [1, 2, 3]


def test_exdates_skip_occurrences():
    ev = weekly_class().model_copy(update={"exdates": [date(2026, 12, 3)]})
    days = [o.start.date() for o in expand([ev], dt("2026-12-01T00:00"), dt("2026-12-10T00:00"))]
    assert date(2026, 12, 3) not in days and date(2026, 12, 1) in days


def test_single_event_overlap_window():
    ev = Event(title="x", start=dt("2026-12-05T23:00"), end=dt("2026-12-06T01:00"))
    assert len(expand([ev], dt("2026-12-06T00:00"), dt("2026-12-07T00:00"))) == 1  # atravessa a meia-noite
    assert expand([ev], dt("2026-12-07T00:00"), dt("2026-12-08T00:00")) == []


def test_invalid_rrule_is_ignored_not_fatal():
    ev = Event(title="x", start=dt("2026-12-01T10:00"), end=dt("2026-12-01T11:00"), rrule="isto não é uma regra")
    assert len(expand([ev], dt("2026-12-01T00:00"), dt("2026-12-02T00:00"))) == 1  # cai para evento simples


def test_free_slots_between_events():
    evs = [
        Event(title="a", start=dt("2026-12-04T10:00"), end=dt("2026-12-04T12:00")),
        Event(title="b", start=dt("2026-12-04T11:00"), end=dt("2026-12-04T13:00")),  # sobrepõe-se
    ]
    occ = expand(evs, dt("2026-12-04T00:00"), dt("2026-12-05T00:00"))
    slots = free_slots(occ, date(2026, 12, 4), start_hour=8, end_hour=18, min_minutes=60)
    assert [(s.start.hour, s.end.hour) for s in slots] == [(8, 10), (13, 18)]


def test_free_slots_drops_short_gaps():
    ev = Event(title="a", start=dt("2026-12-04T08:30"), end=dt("2026-12-04T17:45"))
    occ = expand([ev], dt("2026-12-04T00:00"), dt("2026-12-05T00:00"))
    assert free_slots(occ, date(2026, 12, 4), start_hour=8, end_hour=18, min_minutes=45) == []


def test_ics_has_timezone_rrule_in_utc_and_alarm():
    ev = weekly_class().model_copy(update={"reminder_min": 30, "exdates": [date(2026, 12, 3)]})
    text = to_ics([ev], [Task(title="Entregar relatório", due=date(2026, 12, 20))]).decode()
    assert "BEGIN:VCALENDAR" in text and "TZID=Europe/Lisbon" in text
    assert "UNTIL=20261218T235959Z" in text and "BYDAY=TU,TH" in text and "FREQ=WEEKLY" in text
    assert "EXDATE" in text and "BEGIN:VALARM" in text and "TRIGGER:-PT30M" in text
    assert "BEGIN:VTODO" in text and "Entregar relatório" in text


class _Structured:
    def __init__(self, payload):
        self.payload = payload

    def with_structured_output(self, schema):
        outer = self

        class Chain:
            def invoke(self, _prompt):
                return schema(**outer.payload)

        return Chain()


def test_parse_events_builds_events_and_drops_invalid():
    llm = _Structured({"events": [
        {"title": "Aula CSO", "kind": "aula", "start": "2026-12-08T10:00", "end": "2026-12-08T12:00",
         "rrule": "FREQ=WEEKLY;BYDAY=TU,TH;UNTIL=20270120", "reminder_min": None, "notes": ""},
        {"title": "Quebrado", "kind": "aula", "start": "amanhã", "end": "2026-12-08T12:00", "rrule": None, "reminder_min": None, "notes": ""},
    ]})
    events, warnings = parse_events(llm, "aulas de CSO às terças e quintas", now=dt("2026-12-05T09:00"))
    assert [e.title for e in events] == ["Aula CSO"]
    assert events[0].rrule.startswith("FREQ=WEEKLY") and len(warnings) == 1
