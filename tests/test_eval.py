import json

from eval.compare import load_results, render_table
from eval.run_eval import norm, score


def test_score_counts_covered_points():
    pts = [["abstra"], ["multiplex"], ["proteç", "protec"]]
    assert score("A abstração e a proteção", pts) == (2 / 3, [True, False, True])


def test_norm_strips_accents_and_case():
    assert norm("PROTEÇÃO") == "protecao"


def _run(config, avg_score, avg_time, scores):
    return {
        "config": config, "avg_score": avg_score, "avg_time": avg_time,
        "rows": [{"id": i + 1, "score": s, "total": avg_time} for i, s in enumerate(scores)],
    }


def test_render_table_orders_by_score():
    table = render_table([_run("fraca", 0.5, 40, [0.5, 0.5]), _run("forte", 0.9, 20, [1.0, 0.8])])
    lines = table.splitlines()
    assert lines[2].startswith("| forte")
    assert "90 %" in lines[2] and "50 %" in lines[3]


def test_load_results_ignores_non_json(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(_run("x", 0.1, 1, [0.1])), encoding="utf-8")
    (tmp_path / "b.log").write_text("ruído", encoding="utf-8")
    assert len(load_results(tmp_path)) == 1


def test_render_table_keeps_columns_when_config_has_pipes():
    row = render_table([_run("ollama:llama3.2|bge-m3|rag", 0.5, 10, [0.5])]).splitlines()[2]
    assert row.count("|") == 5  # 4 células => 5 barras; os "|" do nome não contam
