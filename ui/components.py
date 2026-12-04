"""Peças de interface reutilizáveis (HTML/CSS mínimo, o resto é Streamlit nativo)."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from html import escape
from pathlib import Path

import streamlit as st

CSS_PATH = Path(__file__).with_name("styles.css")

SUGGESTIONS: dict[str, str] = {
    ":material/summarize: Resume": "Faz um resumo claro e estruturado do que está selecionado.",
    ":material/key: Pontos-chave": "Quais são os 5 pontos mais importantes?",
    ":material/pin: Números e datas": "Lista os números, valores e datas mais relevantes, com o contexto de cada um.",
    ":material/event: Prazos": "Que prazos, datas-limite ou renovações aparecem, e quando?",
}


@st.cache_resource(show_spinner=False)
def _compiled_css(theme: str, wide: bool) -> Path:
    """Junta variáveis do tema + folha de estilos num único ficheiro.
    (Dois st.html só-CSS na mesma página substituem-se um ao outro, e st.html ignora <style> em texto.)"""
    out = Path(tempfile.gettempdir()) / "docuchat-css"
    out.mkdir(exist_ok=True)
    target = out / f"{theme}{'-wide' if wide else ''}.css"
    css = CSS_PATH.with_name(f"theme-{theme}.css").read_text("utf-8") + CSS_PATH.read_text("utf-8")
    if wide:  # tabelas precisam de mais largura do que a conversa
        css += "\n.stMainBlockContainer { max-width: 68rem; }\n"
    target.write_text(css, "utf-8")
    return target


def inject_styles(wide: bool = False) -> None:
    """O Streamlit não expõe as cores do tema como variáveis CSS, por isso há um ficheiro por tema
    (espelham .streamlit/config.toml). st.html só aceita CSS vindo de ficheiros."""
    theme = "light" if st.context.theme.type == "light" else "dark"
    st.html(_compiled_css(theme, wide))  # um ficheiro .css é embrulhado em <style> e não ocupa espaço


def escape_math(text: str) -> str:
    """O Streamlit trata $...$ como LaTeX; em documentos financeiros isso estraga valores em dólares."""
    return text.replace(r"\$", "$").replace("$", r"\$")


def hero(title: str = "Conversa com os teus <em>documentos</em>", sub: str | None = None) -> None:
    """Ecrã inicial: orbe animado + promessa de privacidade."""
    sub = sub or (
        "Carrega ficheiros na barra lateral. As respostas vêm só do que lá está, "
        "com a página de onde saiu cada facto."
    )
    st.html(
        f"""
        <section class="dc-hero" aria-label="Docu Chat">
          <div class="dc-orb" aria-hidden="true"><i></i><i></i><i></i></div>
          <h1 class="dc-title">{title}</h1>
          <p class="dc-sub">{sub}</p>
          <ul class="dc-feats">
            <li><b>Cifrado</b><span>A biblioteca só abre com a tua palavra-passe</span></li>
            <li><b>Com fontes</b><span>Cada resposta cita a página</span></li>
            <li><b>Tudo à mão</b><span>PDF, Word, Excel, digitalizados</span></li>
          </ul>
        </section>
        """
    )


def greeting(count: int, scope: str) -> None:
    st.html(
        f"""
        <section class="dc-greet">
          <div class="dc-orb dc-orb--sm" aria-hidden="true"><i></i><i></i><i></i></div>
          <h2 class="dc-title dc-title--sm">Pronto. O que queres saber?</h2>
          <p class="dc-sub">A ler <b>{escape(scope)}</b> · {count} {'documento' if count == 1 else 'documentos'}</p>
        </section>
        """
    )


def doc_card(name: str, detail: str) -> None:
    st.html(f'<div class="dc-doc"><span>{escape(name)}</span><span>{escape(detail)}</span></div>')


def sources_block(sources: Sequence[dict]) -> None:
    if not sources:
        return
    with st.expander(f"Fontes ({len(sources)})", icon=":material/menu_book:", type="compact"):
        for s in sources:
            st.markdown(f"**{s['file']}** · {s['label']}")
            st.caption(s["snippet"])


def conversation_markdown(messages: Sequence[dict], title: str) -> str:
    """Exporta a conversa para Markdown (o utilizador descarrega; nada fica no servidor)."""
    lines = [f"# {title}", ""]
    for m in messages:
        who = "Tu" if m["role"] == "user" else "Docu Chat"
        lines += [f"**{who}**", "", m["content"], ""]
        if m.get("sources"):
            lines += ["_Fontes: " + ", ".join(f"{s['file']} {s['label']}" for s in m["sources"]) + "_", ""]
    return "\n".join(lines)
