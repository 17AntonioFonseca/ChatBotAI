"""Avaliação do Docu Chat: mede qualidade, tempo e páginas recuperadas por configuração.

Uso (a partir da raiz do projeto):
    python -m eval.run_eval --pdf C:/caminho/doc.pdf --provider ollama --model llama3.2 --retrieval hybrid
    python -m eval.run_eval --pdf ... --provider gemini
As perguntas ficam em eval/data/questions.json (fora do git). Cada pergunta tem "points":
lista de pontos-chave; cada ponto é uma lista de alternativas (basta uma estar na resposta).
A pontuação é a fração de pontos cobertos. É uma medida grosseira: lê também as respostas.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

from docuchat.config import load_settings
from docuchat.library import Library
from docuchat.loaders import SourceFile
from docuchat.models import make_embeddings, make_llm
from docuchat.rag import Assistant
from docuchat.retrieval import make_retriever
from docuchat.vault import MemoryVault

DATA = Path(__file__).parent / "data"


def norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def score(answer: str, points: list[list[str]]) -> tuple[float, list[bool]]:
    a = norm(answer)
    hits = [any(norm(alt) in a for alt in alts) for alts in points]
    return sum(hits) / len(hits), hits


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--pdf", required=True)
    p.add_argument("--provider", default="ollama", choices=["ollama", "gemini"])
    p.add_argument("--model", help="modelo de chat (omissão: o das definições)")
    p.add_argument("--embed", help="modelo de embeddings (omissão: o das definições)")
    p.add_argument("--retrieval", default="hybrid", choices=["vector", "hybrid", "full"], help="vector = MMR; hybrid = BM25 + vetorial; full = documento inteiro se couber")
    p.add_argument("--think", action="store_true", help="ativar o raciocínio (modelos que o têm)")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--ctx", type=int, default=None, help="num_ctx do Ollama")
    p.add_argument("--only", type=int, nargs="*", help="ids de perguntas a correr")
    p.add_argument("--label", default="")
    args = p.parse_args()

    s = load_settings().with_provider(args.provider)
    s = replace(s, top_k=args.k, ocr=False)
    if args.model:
        s = replace(s, **({"ollama_chat_model": args.model} if s.is_local else {"chat_model": args.model}))
    if args.embed:
        s = replace(s, **({"ollama_embedding_model": args.embed} if s.is_local else {"embedding_model": args.embed}))
    if args.ctx:
        s = replace(s, ollama_num_ctx=args.ctx)
    if not s.ready:
        raise SystemExit("Sem chave do Gemini (GOOGLE_API_KEY).")

    pdf = Path(args.pdf)
    f = SourceFile(pdf.name, pdf.read_bytes())
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    if args.only:
        questions = [q for q in questions if q["id"] in args.only]

    llm = make_llm(s)
    if s.is_local:
        llm = llm.model_copy(update={"reasoning": bool(args.think)})
    emb = make_embeddings(s)

    t0 = time.perf_counter()
    lib = Library(MemoryVault(), s)
    meta = lib.add(f, emb)
    t_index = time.perf_counter() - t0
    store = lib.build_store([meta.id], emb)
    retriever = make_retriever(s, lib, [meta.id], store, mode=args.retrieval)
    bot = Assistant(store, llm, top_k=s.top_k, retriever=retriever)

    name = f"{s.provider}:{s.active_chat_model}|{s.active_embedding_model}|{args.retrieval}|think={args.think}|k={s.top_k}"
    print(f"\n== {name}  (indexação {t_index:.1f}s, {meta.chunks} blocos, ctx={s.ollama_num_ctx if s.is_local else '-'})")

    rows = []
    for q in questions:
        t = time.perf_counter()
        docs = bot.retrieve(q["question"])
        t_ret = time.perf_counter() - t
        pages = sorted({d.metadata.get("page") for d in docs})
        first = None
        out: list[str] = []
        for attempt in range(4):  # erros transitórios (503, quota) não deitam abaixo a avaliação
            first, out = None, []
            try:
                for piece in bot.stream_answer(docs, [], q["question"]):
                    if first is None:
                        first = time.perf_counter() - t
                    out.append(piece)
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 3:
                    out = [f"[ERRO: {type(e).__name__}]"]
                    break
                time.sleep(8 * (attempt + 1))
        total = time.perf_counter() - t
        answer = re.sub(r"<think>.*?</think>", "", "".join(out), flags=re.S).strip()
        sc, hits = score(answer, q["points"])
        rows.append({"id": q["id"], "score": sc, "hits": hits, "ttft": first, "total": total, "pages": pages, "answer": answer, "answer_chars": len(answer), "retrieval_s": t_ret})
        print(f"  Q{q['id']}: {sc:.0%} {''.join('✓' if h else '✗' for h in hits)}  1.º token {first or 0:.1f}s  total {total:.1f}s  págs {'todas' if args.retrieval == 'full' and not getattr(retriever, 'used_fallback', False) else pages}")

    avg = sum(r["score"] for r in rows) / len(rows)
    avg_t = sum(r["total"] for r in rows) / len(rows)
    print(f"  MÉDIA: {avg:.0%}   tempo médio {avg_t:.1f}s")

    out_dir = DATA / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", (args.label or name).lower()).strip("-")[:60]
    (out_dir / f"{stamp}-{slug}.json").write_text(
        json.dumps({"config": name, "avg_score": avg, "avg_time": avg_t, "index_s": t_index, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
