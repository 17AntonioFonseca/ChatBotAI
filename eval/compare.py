"""Compara as corridas guardadas em eval/data/results numa tabela Markdown.

Uso: python -m eval.compare
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_DIR = Path(__file__).parent / "data" / "results"


def load_results(directory: Path) -> list[dict]:
    """Lê todos os .json de uma pasta (ignora o resto)."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json"))]


def _pct(x: float) -> str:
    return f"{round(x * 100)} %"


def render_table(results: list[dict]) -> str:
    """Tabela Markdown, da melhor cobertura para a pior."""
    ordered = sorted(results, key=lambda r: r["avg_score"], reverse=True)
    n = max((len(r["rows"]) for r in ordered), default=0)
    head = ["configuração", "cobertura", "tempo médio"] + [f"P{i + 1}" for i in range(n)]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in ordered:
        cells = [r["config"].replace("|", "/"), _pct(r["avg_score"]), f"{r['avg_time']:.0f} s"]
        cells += [_pct(row["score"]) for row in r["rows"]] + [""] * (n - len(r["rows"]))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    print(render_table(load_results(DEFAULT_DIR)))


if __name__ == "__main__":
    main()
