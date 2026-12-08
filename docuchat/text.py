"""Extrai o texto de uma resposta de modelo (string ou lista de blocos, como no Gemini)."""

from __future__ import annotations


def text_of(content, strip: bool = True) -> str:
    """Só o texto visível: ignora assinaturas, raciocínio e outros blocos que não sejam texto."""
    if content is None:
        return ""
    if isinstance(content, str):
        out = content
    else:
        out = "".join(
            p if isinstance(p, str) else p.get("text", "") if isinstance(p, dict) and p.get("type", "text") == "text" else ""
            for p in content
        )
    return out.strip() if strip else out
