"""Chat único: percebe o que se pede e encaminha para Agenda, Treino, Documentos ou conversa geral."""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from docuchat.agenda import TZ, WEEKDAYS, expand, parse_events
from docuchat.errors import explain_error
from docuchat.rag import to_lc_messages
from docuchat.training import llm_summary, weekly_plan

from .app import authed
from .routes_docs import _provider, answer_from_docs, engine_of, line
from .routes_today import today_summary
from .routes_training import _slots_for_week
from .state import AppState
from .stores import Stores

router = APIRouter(prefix="/api")

Intent = Literal["agenda_create", "agenda_ask", "training_ask", "training_plan", "docs_ask", "general"]


class IntentChoice(BaseModel):
    intent: Intent


CLASSIFY_PROMPT = """Classifica o pedido do utilizador numa categoria:
- agenda_create: marcar/criar/lembrar um evento, aula, reunião, entrega ou compromisso
- agenda_ask: perguntas sobre o que tem marcado, horários, tempo livre, tarefas
- training_plan: pedir um plano ou sugestão de treinos para a semana
- training_ask: perguntas sobre treino, ginásio, exercícios, progressão, cargas
- docs_ask: perguntas sobre o conteúdo dos documentos do utilizador{docs_hint}
- general: qualquer outra conversa
Pedido: {text}"""

_CREATE = re.compile(r"\b(marca|marcar|agenda|agendar|adiciona|adicionar|cria|criar|lembra-me|lembrar-me|regista)\b", re.I)
_TIME = re.compile(r"\b(\d{1,2}\s?(h|:\d{2})|amanhã|hoje|segunda|terça|quarta|quinta|sexta|sábado|domingo|dia \d{1,2}|semana)\b", re.I)
_PLAN = re.compile(r"\b(plano|planeia|planear|planeamento)\b", re.I)
_TRAIN = re.compile(r"\b(treino|treinos|treinar|ginásio|supino|agachamento|peso|cargas?|músculo|hevy|séries|repetições|pernas|peito|costas)\b", re.I)
_AGENDA = re.compile(r"\b(tenho|agenda|horário|livre|compromissos?|aulas?|reuniões|reunião|entregas?|tarefas?|marcado)\b", re.I)
_DOCS = re.compile(r"\b(documento|documentos|pdf|ficheiro|contrato|relatório|segundo o|no texto|resume|resumo)\b", re.I)


def heuristic_intent(text: str, has_docs: bool) -> str:
    if _CREATE.search(text) and _TIME.search(text):
        return "agenda_create"
    if _PLAN.search(text) and _TRAIN.search(text):
        return "training_plan"
    if _DOCS.search(text) and has_docs:
        return "docs_ask"
    if _TRAIN.search(text):
        return "training_ask"
    if _AGENDA.search(text) or re.search(r"\bamanhã\b|\bhoje\b", text, re.I):
        return "agenda_ask"
    return "docs_ask" if has_docs and len(text) > 40 else "general"


def classify(llm, text: str, has_docs: bool) -> str:
    try:
        prompt = CLASSIFY_PROMPT.format(text=text, docs_hint="" if has_docs else " (não tem documentos)")
        return llm.with_structured_output(IntentChoice).invoke(prompt).intent
    except Exception:  # noqa: BLE001 - sem saída estruturada ou falha de rede: regras simples
        return heuristic_intent(text, has_docs)


def _stream_llm(llm, system: str, history: list[dict], question: str) -> Iterator[dict]:
    messages = [("system", system), *[(m.type if m.type != "human" else "human", m.content) for m in to_lc_messages(history[-6:])], ("human", question)]
    for chunk in llm.stream(messages):
        text = chunk.content if isinstance(chunk.content, str) else "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in chunk.content)
        if text:
            yield {"type": "token", "text": text}


BASE = "És o assistente pessoal do utilizador. Responde em português de Portugal, de forma clara e curta. Hoje é {weekday}, {today}."


def _agenda_context(s: Stores, now: datetime) -> str:
    start = datetime.combine(now.date(), datetime.min.time())
    occ = expand(s.events(), start, start + timedelta(days=14))
    rows = [f"- {WEEKDAYS[o.start.weekday()]} {o.start:%d/%m %H:%M}–{o.end:%H:%M}: {o.title} ({o.kind})" for o in occ] or ["(sem compromissos)"]
    tasks = [f"- {t.title}" + (f" (até {t.due:%d/%m})" if t.due else "") for t in s.tasks() if not t.done] or ["(sem tarefas)"]
    return "Compromissos dos próximos 14 dias:\n" + "\n".join(rows) + "\nTarefas por fazer:\n" + "\n".join(tasks)


def run(state: AppState, question: str, history: list[dict], doc_ids: list[str], now: datetime, provider: str | None = None) -> Iterator[dict]:
    provider = provider or state.settings.provider
    s, llm = Stores(state.vault), state.llm(provider)
    # só os documentos do motor escolhido: os privados (Ollama) nunca vão ao Gemini
    usable = [m.id for m in state.library(provider).docs() if engine_of(m) == provider]
    has_docs = bool(usable)
    intent = classify(llm, question, has_docs)
    yield {"type": "intent", "intent": intent}
    system = BASE.format(weekday=WEEKDAYS[now.weekday()], today=now.date().isoformat())
    if intent == "agenda_create":
        events, warnings = parse_events(llm, question, now)
        yield {"type": "drafts", "events": [e.model_dump(mode="json") for e in events], "warnings": warnings}
        yield {"type": "token", "text": f"Encontrei {len(events)} evento(s). Confirma para os guardar na agenda." if events else "Não consegui perceber a data ou a hora. Diz-me o dia e a hora?"}
    elif intent == "agenda_ask":
        yield from _stream_llm(llm, system + "\nResponde só com base nesta agenda.\n" + _agenda_context(s, now), history, question)
    elif intent in ("training_ask", "training_plan"):
        workouts = s.workouts()
        if not workouts:
            yield {"type": "token", "text": "Ainda não tenho treinos. Importa o export da Hevy no separador Treino."}
            return
        if intent == "training_plan":
            prefs = s.prefs()
            plan = weekly_plan(workouts, _slots_for_week(s, now.date()), now.date(), prefs["sessions_target"], prefs["session_minutes"], set(prefs["training_days"]))
            yield {"type": "plan", "plan": plan.model_dump(mode="json")}
            facts = f"Plano calculado: {plan.model_dump(mode='json')}"
        else:
            facts = f"Dados de treino: {llm_summary(workouts, now.date())}"
        yield from _stream_llm(llm, system + "\nÉs treinador pessoal prudente. Usa só estes números, não inventes.\n" + facts, history, question)
    elif intent == "docs_ask" and has_docs:
        ids = [i for i in doc_ids if i in usable] or usable
        yield from answer_from_docs(state, ids, question, history, provider)
    else:
        yield from _stream_llm(llm, system, history, question)


@router.post("/assistant")
def assistant(body: dict = Body(...), state: AppState = Depends(authed)):
    question = str(body.get("question", "")).strip()
    if not question:
        raise HTTPException(400, "Escreve uma mensagem.")
    history = [m for m in body.get("history", []) if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
    try:
        now = datetime.fromisoformat(body["today"]) if body.get("today") else datetime.now(TZ).replace(tzinfo=None)
    except ValueError:
        raise HTTPException(422, "Data inválida.")

    def stream() -> Iterator[str]:
        try:
            for event in run(state, question, history, list(body.get("doc_ids", [])), now, _provider(body.get("provider"))):
                yield line(event)
        except Exception as exc:  # noqa: BLE001
            yield line({"type": "error", "message": explain_error(exc)})
            return
        yield line({"type": "done"})

    return StreamingResponse(stream(), media_type="application/x-ndjson")
