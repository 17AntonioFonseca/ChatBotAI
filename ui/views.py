"""As três vistas principais: Conversa, Extrair e Prazos."""

from __future__ import annotations

import time
import traceback
from dataclasses import asdict

import streamlit as st

from docuchat.config import Settings
from docuchat.errors import explain_error
from docuchat.extract import KINDS, deadlines, extract, to_dataframe, to_xlsx
from docuchat.library import Library
from docuchat.rag import Assistant, to_sources
from docuchat.retrieval import make_retriever
from ui import components as ui
from ui import services

USER, BOT = ":material/person:", ":material/auto_awesome:"


def _show_error(exc: BaseException) -> None:
    st.error(explain_error(exc), icon=":material/error:")
    with st.expander("Detalhes técnicos", type="compact"):
        st.code("".join(traceback.format_exception(exc)), language="text")


# ---------------------------------------------------------------------------- conversa
def _pick_suggestion() -> None:
    choice = st.session_state.get("suggestion")
    if choice:
        st.session_state.pending = ui.SUGGESTIONS[choice]
    st.session_state.suggestion = None


def chat_view(library: Library, settings: Settings, selected: list[str]) -> None:
    chat = st.session_state.chat
    messages = chat["messages"] if chat else []

    typed = st.chat_input("Pergunta algo sobre os documentos selecionados…", submit_mode="disable", max_chars=2000)
    question = st.session_state.pending or typed
    st.session_state.pending = None

    if not selected:
        st.info("Seleciona pelo menos um documento na barra lateral.", icon=":material/checklist:")
        return

    try:
        with st.spinner("A preparar a pesquisa…"):
            store = services.get_store(library, selected, settings)
            llm = services.get_llm(settings)
            retriever = make_retriever(settings, library, selected, store)
    except Exception as exc:  # noqa: BLE001
        _show_error(exc)
        return
    assistant = Assistant(
        store, llm, top_k=settings.top_k, history_messages=settings.history_messages, retriever=retriever
    )

    if not messages and not question:
        names = {m.id: m.name for m in library.docs()}
        scope = names[selected[0]] if len(selected) == 1 else f"{len(selected)} ficheiros"
        ui.greeting(len(selected), scope)
        st.pills("Sugestões", list(ui.SUGGESTIONS), key="suggestion", on_change=_pick_suggestion, label_visibility="collapsed")

    for m in messages:
        with st.chat_message(m["role"], avatar=USER if m["role"] == "user" else BOT):
            st.markdown(ui.escape_math(m["content"]))
            if m["role"] == "assistant":
                ui.sources_block(m.get("sources", []))

    if not question:
        return

    history = list(messages)
    with st.chat_message("user", avatar=USER):
        st.markdown(ui.escape_math(question))
    with st.chat_message("assistant", avatar=BOT):
        started = time.perf_counter()
        try:
            with st.status(":shimmer[A pensar]", type="compact") as status:
                if history:
                    with st.status("A perceber a pergunta", type="step"):
                        standalone = assistant.standalone_question(history, question)
                        st.caption(standalone)
                else:
                    standalone = question
                with st.status("A procurar nos documentos", type="step"):
                    docs = assistant.retrieve(standalone)
                    if getattr(retriever, "used_fallback", False):
                        st.caption("Documento demasiado grande para ler inteiro: usei a pesquisa.")
                    sources = [asdict(s) for s in to_sources(docs)]
                    st.caption(" · ".join(f"{s['file']} {s['label']}" for s in sources))
                status.update(label=f"Encontrei {len(sources)} passagens em {time.perf_counter() - started:.1f}s", state="complete")

            raw: list[str] = []

            def tokens():
                for piece in assistant.stream_answer(docs, history, question):
                    raw.append(piece)
                    yield ui.escape_math(piece)

            st.write_stream(tokens())
            answer = "".join(raw)  # guardamos o texto original; o escape é só de visualização
            ui.sources_block(sources)
        except Exception as exc:  # noqa: BLE001
            _show_error(exc)
            st.stop()

    if chat is None:
        chat = library.new_chat(selected)
        st.session_state.chat = chat
    chat["doc_ids"] = list(selected)
    chat["messages"] += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer, "sources": sources},
    ]
    library.save_chat(chat)
    st.rerun()  # reabilita a caixa de escrita e atualiza a barra lateral


def chat_export(chat: dict | None) -> None:
    if chat and chat["messages"]:
        st.download_button("Descarregar conversa", ui.conversation_markdown(chat["messages"], chat["title"]),
                           file_name="conversa-docu-chat.md", mime="text/markdown", icon=":material/download:")


# ---------------------------------------------------------------------------- extrair
def extract_view(library: Library, settings: Settings, selected: list[str]) -> None:
    st.subheader("Extrair dados")
    st.caption("Transforma faturas e contratos numa tabela que podes exportar. Só usa o que está escrito; o resto fica vazio.")
    kind = st.segmented_control("Tipo de documento", list(KINDS), format_func=lambda k: KINDS[k].label,
                                default="invoice", key="kind") or "invoice"
    names = {m.id: m.name for m in library.docs()}

    if st.button(f"Extrair dos {len(selected)} selecionados", icon=":material/table_convert:", disabled=not selected):
        llm = services.get_llm(settings)
        bar = st.progress(0.0, text="A extrair…")
        for i, doc_id in enumerate(selected, start=1):
            bar.progress((i - 1) / len(selected), text=f"A extrair de {names[doc_id]}…")
            try:
                data = extract(llm, library.full_text(doc_id), kind)
                for old in library.extractions():  # re-extrair substitui o anterior
                    if old["doc_id"] == doc_id and old["kind"] == kind:
                        library.delete_extraction(old["id"])
                library.save_extraction({"doc_id": doc_id, "doc_name": names[doc_id], "kind": kind, "data": data})
            except Exception as exc:  # noqa: BLE001
                st.error(f"{names[doc_id]}: {explain_error(exc)}", icon=":material/error:")
        bar.empty()

    records = library.extractions()
    df = to_dataframe(records, kind)
    if df.empty:
        st.info("Ainda sem extrações deste tipo.", icon=":material/info:")
        return
    st.dataframe(df, hide_index=True, width="stretch")
    c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="center")
    c1.download_button("CSV", df.to_csv(index=False).encode("utf-8-sig"), "extracao.csv", "text/csv",
                       icon=":material/download:", width="stretch")
    c2.download_button("Excel", to_xlsx(df), "extracao.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/download:", width="stretch")
    shown = [r for r in records if r["kind"] == kind]
    pick = c3.selectbox("Remover linha", [r["id"] for r in shown], index=None, placeholder="Remover linha…",
                        format_func=lambda i: next(r["doc_name"] for r in shown if r["id"] == i), label_visibility="collapsed")
    if pick:
        library.delete_extraction(pick)
        st.rerun()


# ---------------------------------------------------------------------------- prazos
def deadlines_view(library: Library) -> None:
    st.subheader("Prazos")
    st.caption("Vencimentos de faturas e fins de contrato, a partir das extrações. Extrai primeiro na vista «Extrair».")
    items = deadlines(library.extractions())
    if not items:
        st.info("Sem prazos ainda. Extrai faturas ou contratos para os ver aqui.", icon=":material/event:")
        return
    late = [i for i in items if i["dias"] < 0]
    soon = [i for i in items if 0 <= i["dias"] <= 30]
    a, b, c = st.columns(3)
    a.metric("Passados", len(late))
    b.metric("Próximos 30 dias", len(soon))
    c.metric("Total", len(items))

    def state(d: int) -> str:
        return f"há {-d} dia(s)" if d < 0 else ("hoje" if d == 0 else f"em {d} dia(s)")

    import pandas as pd

    df = pd.DataFrame(
        [{"Data": i["data"], "Quando": state(i["dias"]), "Prazo": i["prazo"], "Documento": i["documento"], "Tipo": i["tipo"]} for i in items]
    )
    st.dataframe(df, hide_index=True, width="stretch")
