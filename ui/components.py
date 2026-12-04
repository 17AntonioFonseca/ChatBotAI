"""Peças de interface reutilizáveis (HTML/CSS mínimo, o resto é Streamlit nativo)."""

from __future__ import annotations

from collections.abc import Sequence
import tempfile
from html import escape
from pathlib import Path

import streamlit as st

from docuchat.rag import Source

CSS_PATH = Path(__file__).with_name("styles.css")

SUGGESTIONS: dict[str, str] = {
    ":material/summarize: Resume o documento": "Faz um resumo claro e estruturado do documento.",
    ":material/key: Pontos-chave": "Quais são os 5 pontos mais importantes deste documento?",
    ":material/pin: Números e datas": "Lista os números, valores e datas mais relevantes, com o contexto de cada um.",
    ":material/help: O que não está claro?": "Que informação importante parece estar em falta ou ambígua no documento?",
}


@st.cache_resource(show_spinner=False)
def _compiled_css(theme: str) -> Path:
    """Junta variáveis do tema + folha de estilos num único ficheiro.
    (Dois st.html só-CSS na mesma página substituem-se um ao outro, e st.html ignora <style> em texto.)"""
    out = Path(tempfile.gettempdir()) / "docuchat-css"
    out.mkdir(exist_ok=True)
    target = out / f"{theme}.css"
    target.write_text(
        CSS_PATH.with_name(f"theme-{theme}.css").read_text("utf-8") + CSS_PATH.read_text("utf-8"), "utf-8"
    )
    return target


def inject_styles() -> None:
    """O Streamlit não expõe as cores do tema como variáveis CSS, por isso há um ficheiro por tema
    (espelham .streamlit/config.toml). st.html só aceita CSS vindo de ficheiros."""
    theme = "light" if st.context.theme.type == "light" else "dark"
    st.html(_compiled_css(theme))  # um ficheiro .css é embrulhado em <style> e não ocupa espaço


def escape_math(text: str) -> str:
    """O Streamlit trata $...$ como LaTeX; em documentos financeiros isso estraga valores em dólares."""
    return text.replace(r"\$", "$").replace("$", r"\$")


def hero() -> None:
    """Ecrã inicial: orbe animado + promessa de privacidade."""
    st.html(
        """
        <section class="dc-hero" aria-label="Docu Chat">
          <div class="dc-orb" aria-hidden="true"><i></i><i></i><i></i></div>
          <h1 class="dc-title">Conversa com os teus <em>documentos</em></h1>
          <p class="dc-sub">Carrega um PDF na barra lateral. As respostas vêm só do que lá está,
          com a página de onde saiu cada facto.</p>
          <ul class="dc-feats">
            <li><b>Privado</b><span>Nada é guardado em disco</span></li>
            <li><b>Com fontes</b><span>Cada resposta cita a página</span></li>
            <li><b>Com memória</b><span>Percebe perguntas de seguimento</span></li>
          </ul>
        </section>
        """
    )


def greeting(file_names: Sequence[str]) -> None:
    label = file_names[0] if len(file_names) == 1 else f"{len(file_names)} documentos"
    st.html(
        f"""
        <section class="dc-greet">
          <div class="dc-orb dc-orb--sm" aria-hidden="true"><i></i><i></i><i></i></div>
          <h2 class="dc-title dc-title--sm">Pronto. O que queres saber?</h2>
          <p class="dc-sub">A ler <b>{escape(label)}</b></p>
        </section>
        """
    )


def sources_block(sources: Sequence[Source]) -> None:
    if not sources:
        return
    pages = ", ".join(f"p. {s.page}" for s in sources)
    with st.expander(f"Fontes · {pages}", icon=":material/menu_book:", type="compact"):
        for s in sources:
            st.markdown(f"**{s.file}** · página {s.page}")
            st.caption(s.snippet)


def conversation_markdown(messages: Sequence[dict], files: Sequence[str]) -> str:
    """Exporta a conversa para Markdown (o utilizador descarrega; nada fica no servidor)."""
    lines = ["# Conversa Docu Chat", "", f"Documentos: {', '.join(files)}", ""]
    for m in messages:
        who = "Tu" if m["role"] == "user" else "Docu Chat"
        lines += [f"**{who}**", "", m["content"], ""]
        if m.get("sources"):
            lines.append("_Fontes: " + ", ".join(f"{s.file} p. {s.page}" for s in m["sources"]) + "_")
            lines.append("")
    return "\n".join(lines)
