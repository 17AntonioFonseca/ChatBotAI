from datetime import date, datetime, time, timedelta

import pytest

from docuchat.agenda import Slot
from docuchat.training import (
    ExerciseLog,
    SetLog,
    Workout,
    alerts,
    e1rm,
    muscle_group,
    parse_hevy_csv,
    personal_records,
    suggest_next,
    weekly_counts,
    weekly_plan,
)

HEADER = '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"\n'
CSV = HEADER + "\n".join([
    '"Treinamento Matinal ☀️","4 de set. de 2026, 18:35","4 de set. de 2026, 19:36","","Squat (Barbell)",,"2x series - aquecimento \n2x peso normal",0,"normal",20,3,,,',
    '"Treinamento Matinal ☀️","4 de set. de 2026, 18:35","4 de set. de 2026, 19:36","","Squat (Barbell)",,"2x series - aquecimento \n2x peso normal",1,"normal",50,10,,,',
    '"Treinamento Matinal ☀️","4 de set. de 2026, 18:35","4 de set. de 2026, 19:36","","Pull Up",,"",0,"normal",,10,,,',
    '"Treino da tarde 💪","7 de out. de 2026, 11:18","7 de out. de 2026, 12:07","","Air Bike",,"",0,"normal",,,,210,',
    '"Treino da tarde 💪","7 de out. de 2026, 11:18","7 de out. de 2026, 12:07","","Triceps Dip (Weighted)",,"",0,"warmup",0,15,,,',
    '"Treino da tarde 💪","7 de out. de 2026, 11:18","7 de out. de 2026, 12:07","","Triceps Dip (Weighted)",,"",1,"normal",10,10,,,',
]) + "\n"


def test_parse_hevy_csv_reads_pt_dates_notes_and_sets():
    workouts, issues = parse_hevy_csv(CSV.encode("utf-8"))
    assert [w.start for w in workouts] == [datetime(2026, 9, 4, 18, 35), datetime(2026, 10, 7, 11, 18)]
    squat = workouts[0].exercises[0]
    assert squat.name == "Squat (Barbell)" and "aquecimento" in squat.notes and "\n" in squat.notes
    assert [s.kg for s in squat.sets] == [20, 50] and squat.sets[0].reps == 3
    assert workouts[0].exercises[1].sets[0].kg is None  # peso corporal
    assert workouts[1].exercises[0].sets[0].seconds == 210
    assert workouts[1].exercises[1].sets[0].kind == "warmup"
    assert workouts[0].minutes == 61


def test_workout_id_is_stable_for_reimport():
    a, _ = parse_hevy_csv(CSV.encode("utf-8"))
    b, _ = parse_hevy_csv(CSV.encode("utf-8"))
    assert [w.id for w in a] == [w.id for w in b] and len({w.id for w in a}) == 2


def test_parse_accepts_english_dates_and_bom():
    text = HEADER + '"Push","30 Nov 2026, 18:19","30 Nov 2026, 19:08","","Bench Press (Barbell)",,"",0,"normal",60,8,,,\n'
    workouts, _ = parse_hevy_csv(("﻿" + text).encode("utf-8"))
    assert workouts[0].start == datetime(2026, 11, 30, 18, 19)


def test_parse_rejects_non_hevy_files():
    with pytest.raises(ValueError):
        parse_hevy_csv(b"a,b,c\n1,2,3\n")


def test_issues_flag_title_time_mismatch_and_warmup_marked_normal():
    _, issues = parse_hevy_csv(CSV.encode("utf-8"))
    text = " ".join(issues).lower()
    assert "matinal" in text  # "Treinamento Matinal" às 18:35
    assert "aquecimento" in text  # 20 kg x3 antes de 50 kg marcado como normal


@pytest.mark.parametrize("name, group", [
    ("Incline Bench Press (Smith Machine)", "peito"), ("Chest Fly (Machine)", "peito"), ("Chest Dip", "peito"),
    ("Chest Supported T Bar Row", "costas"), ("Pull Up", "costas"), ("Lat Pulldown (Cable)", "costas"),
    ("Seated Cable Row - Bar Wide Grip", "costas"), ("Rear Delt Reverse Fly (Cable)", "ombros"),
    ("Seated Overhead Press (Barbell)", "ombros"), ("Lateral Raise (Machine)", "ombros"),
    ("Triceps Dip (Weighted)", "tríceps"), ("Overhead Triceps Extension (Cable)", "tríceps"), ("Skullcrusher (Barbell)", "tríceps"),
    ("Preacher Curl (Machine)", "bíceps"), ("Hammer Curl (Dumbbell)", "bíceps"),
    ("Lying Leg Curl (Machine)", "pernas"), ("Squat (Barbell)", "pernas"), ("Seated Calf Raise", "pernas"), ("Hip Adduction (Machine)", "pernas"),
    ("Decline Crunch (Weighted)", "core"), ("Jackknife Sit Up", "core"), ("Air Bike", "cardio"), ("Exercício Desconhecido", "outros"),
])
def test_muscle_group_mapping(name, group):
    assert muscle_group(name) == group


def test_e1rm_epley():
    assert e1rm(60, 8) == pytest.approx(76.0)
    assert e1rm(None, 8) is None and e1rm(60, 0) is None


def wk(day: str, exercises: list[tuple[str, list[tuple[float | None, int]]]], hour=18) -> Workout:
    start = datetime.fromisoformat(day).replace(hour=hour)
    return Workout(
        id=day, title="t", start=start, end=start + timedelta(minutes=60),
        exercises=[ExerciseLog(name=n, sets=[SetLog(kind="normal", kg=k, reps=r) for k, r in sets]) for n, sets in exercises],
    )


def test_personal_records_use_best_estimated_1rm():
    ws = [wk("2026-10-01", [("Squat (Barbell)", [(50, 10)])]), wk("2026-10-08", [("Squat (Barbell)", [(60, 8)])])]
    pr = personal_records(ws)[0]
    assert pr["exercise"] == "Squat (Barbell)" and pr["kg"] == 60 and pr["date"] == date(2026, 10, 8)


def test_weekly_counts_include_empty_weeks():
    ws = [wk("2026-11-30", [("Pull Up", [(None, 8)])]), wk("2026-11-17", [("Pull Up", [(None, 8)])])]
    rows = weekly_counts(ws, weeks=3, today=date(2026, 12, 4))
    assert [r["sessions"] for r in rows] == [1, 0, 1]  # semanas de 16/11, 23/11 e 30/11
    assert rows[-1]["week"] == date(2026, 11, 30)


def test_alerts_flag_forgotten_group_and_stagnation():
    squat = ("Squat (Barbell)", [(60, 8)])
    bench = ("Incline Bench Press (Smith Machine)", [(50, 10)])
    ws = [wk("2026-10-13", [squat])] + [wk(d, [bench]) for d in ("2026-11-03", "2026-11-23", "2026-11-30")]
    found = alerts(ws, today=date(2026, 12, 4))
    kinds = {(a.kind, a.group or a.exercise) for a in found}
    assert ("grupo_esquecido", "pernas") in kinds
    assert ("estagnacao", "Incline Bench Press (Smith Machine)") in kinds
    assert found[0].severity == "alta"  # as mais graves primeiro


def test_alerts_quiet_when_all_is_fine():
    ws = [wk(d, [("Squat (Barbell)", [(60, 8 + i)]), ("Pull Up", [(None, 8 + i)]), ("Chest Fly (Machine)", [(50, 8 + i)]), ("Lateral Raise (Machine)", [(25, 8 + i)])])
          for i, d in enumerate(("2026-11-23", "2026-11-26", "2026-11-30"))]
    assert alerts(ws, today=date(2026, 12, 2)) == []


def test_suggest_next_adds_weight_when_reps_hit_top_of_range():
    ws = [wk("2026-11-30", [("Chest Fly (Machine)", [(50, 10)])])]
    s = suggest_next(ws, "Chest Fly (Machine)", today=date(2026, 12, 3))
    assert s["kg"] == 52.5 and s["reps"] == 8


def test_suggest_next_keeps_weight_and_asks_one_more_rep():
    ws = [wk("2026-11-30", [("Chest Fly (Machine)", [(50, 8)])])]
    s = suggest_next(ws, "Chest Fly (Machine)", today=date(2026, 12, 3))
    assert s["kg"] == 50 and s["reps"] == 9


def test_suggest_next_goes_lighter_after_long_pause():
    ws = [wk("2026-10-13", [("Squat (Barbell)", [(60, 8)])])]
    s = suggest_next(ws, "Squat (Barbell)", today=date(2026, 12, 4))
    assert s["kg"] == 55 and "pausa" in s["note"].lower()  # 90 % de 60 = 54 -> 55 (múltiplo de 2,5)


def day_slots(days: dict[str, tuple[int, int]]) -> dict[date, list[Slot]]:
    return {date.fromisoformat(d): [Slot(start=datetime.combine(date.fromisoformat(d), time(a)), end=datetime.combine(date.fromisoformat(d), time(b)))] for d, (a, b) in days.items()}


def test_weekly_plan_uses_free_days_and_starts_with_stalest_group():
    ws = [wk("2026-10-13", [("Squat (Barbell)", [(60, 8)])]), wk("2026-11-30", [("Incline Bench Press (Smith Machine)", [(50, 10)]), ("Pull Up", [(None, 8)]), ("Seated Overhead Press (Barbell)", [(45, 8)])])]
    slots = day_slots({"2026-12-07": (17, 20), "2026-12-09": (12, 14), "2026-12-11": (17, 20), "2026-12-10": (9, 10)})
    plan = weekly_plan(ws, slots, today=date(2026, 12, 5), sessions_target=3, session_minutes=60)
    assert 1 <= len(plan.sessions) <= 3
    assert plan.sessions[0].groups[0] == "pernas"  # há 53 dias sem treinar pernas
    assert all(s.date in slots for s in plan.sessions)
    assert all(timedelta(minutes=55) <= s.end - s.start <= timedelta(minutes=90) for s in plan.sessions)
    assert all(ex.sets >= 2 for s in plan.sessions for ex in s.exercises)


def test_weekly_plan_without_free_slots_says_so():
    plan = weekly_plan([], {}, today=date(2026, 12, 5))
    assert plan.sessions == [] and plan.warnings


def test_alerts_do_not_crash_when_last_session_has_no_weight():
    ws = [wk(d, [("Triceps Dip (Weighted)", [(20, 8)])]) for d in ("2026-10-01", "2026-10-08", "2026-10-15")]
    ws.append(wk("2026-11-23", [("Triceps Dip (Weighted)", [(None, 12)])]))  # passou a peso corporal
    assert isinstance(alerts(ws, today=date(2026, 11, 25)), list)  # não levanta; sem dados de carga não compara


def test_alerts_cap_stagnation_noise_to_the_longest_streaks():
    names = [f"Exercício {i} (Machine)" for i in range(6)]
    ws = [wk(d, [(n, [(50, 8)]) for n in names]) for d in ("2026-11-20", "2026-11-23", "2026-11-26", "2026-11-30")]
    stagn = [a for a in alerts(ws, today=date(2026, 12, 2)) if a.kind == "estagnacao"]
    assert len(stagn) == 3


def test_weekly_plan_respects_allowed_weekdays():
    # 7/12 segunda ... 13/12 domingo, todos livres
    slots = day_slots({f"2026-12-{d:02d}": (17, 20) for d in range(7, 14)})
    plan = weekly_plan([], slots, today=date(2026, 12, 7), sessions_target=3, session_minutes=60, allowed_weekdays={0, 2, 4, 5})
    assert len(plan.sessions) == 3
    assert all(s.date.weekday() in {0, 2, 4, 5} for s in plan.sessions)
    assert all(s.date.weekday() != 6 for s in plan.sessions)  # nunca ao domingo


def test_weekly_plan_warns_when_allowed_days_are_too_few():
    slots = day_slots({f"2026-12-{d:02d}": (17, 20) for d in range(7, 14)})
    plan = weekly_plan([], slots, today=date(2026, 12, 7), sessions_target=4, session_minutes=60, allowed_weekdays={1, 3})
    assert [s.date.weekday() for s in plan.sessions] == [1, 3]
    assert any("4 treinos" in w and "2" in w for w in plan.warnings)


def test_weekly_plan_with_no_allowed_days_explains():
    slots = day_slots({"2026-12-07": (17, 20)})
    plan = weekly_plan([], slots, today=date(2026, 12, 7), allowed_weekdays=set())
    assert plan.sessions == [] and plan.warnings
