"""Diagnóstico: o raciocínio fica mesmo desligado? Compara reasoning=False/True numa pergunta curta.

Uso: python -m eval.diag_reasoning --model qwen3:4b
Só com o Ollama livre (nenhuma avaliação a correr), senão os tempos não valem.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import replace

from docuchat.config import load_settings
from docuchat.models import make_llm

PROMPT = "Explica em duas frases o que é um sistema operativo."


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen3:4b")
    args = p.parse_args()
    s = replace(load_settings().with_provider("ollama"), ollama_chat_model=args.model)
    for reasoning in (False, True):
        llm = make_llm(replace(s, ollama_reasoning=reasoning))
        t = time.perf_counter()
        msg = llm.invoke(PROMPT)
        dt = time.perf_counter() - t
        meta = getattr(msg, "response_metadata", {}) or {}
        think = (msg.additional_kwargs or {}).get("reasoning_content", "")
        print(
            f"reasoning={reasoning!s:5}  {dt:6.1f}s  eval_count={meta.get('eval_count')}  "
            f"resposta={len(msg.content)} car.  raciocínio={len(think)} car."
        )


if __name__ == "__main__":
    main()
