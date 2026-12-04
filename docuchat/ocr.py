"""OCR de páginas digitalizadas.

Motores (escolhidos por DOCUCHAT_OCR_ENGINE: auto | local | gemini):
- local  : RapidOCR (ONNX), corre no teu computador, nada sai daqui. Limitação: perde acentos
           portugueses (ç, ã, é…), o que prejudica as pesquisas; números e datas saem bem.
- gemini : visão do Gemini; lê bem os acentos, mas envia a imagem da página à Google.
- auto   : Gemini no modo nuvem (o texto já seria enviado à Google para criar os vetores) e
           RapidOCR no modo local.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from functools import lru_cache

from .config import Settings

OcrFn = Callable[[bytes], str]  # imagem PNG -> texto

GEMINI_PROMPT = (
    "Transcribe ALL the text in this image exactly as written, preserving line breaks, "
    "tables (use ' | ' between columns) and accents. Output only the transcription."
)


@lru_cache(maxsize=1)
def _rapid_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def local_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401

        return True
    except ImportError:
        return False


def _local_ocr(png: bytes) -> str:
    result, _ = _rapid_engine()(png)
    if not result:
        return ""
    # cada item: [caixa, texto, confiança]; ordenar por linha (y) e depois por x
    rows = sorted(result, key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))
    lines: list[str] = []
    last_y = None
    for box, text, _conf in rows:
        y = round(box[0][1] / 12)
        if last_y is not None and y == last_y:
            lines[-1] += " " + text
        else:
            lines.append(text)
        last_y = y
    return "\n".join(lines)


def _gemini_ocr(llm) -> OcrFn:
    from langchain_core.messages import HumanMessage

    def run(png: bytes) -> str:
        b64 = base64.b64encode(png).decode()
        msg = HumanMessage(
            content=[
                {"type": "text", "text": GEMINI_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]
        )
        out = llm.invoke([msg]).content
        return out if isinstance(out, str) else "".join(p.get("text", "") for p in out if isinstance(p, dict))

    return run


def make_ocr(settings: Settings, llm=None, engine: str = "auto") -> OcrFn | None:
    """Devolve a função de OCR a usar, ou None se estiver desligado/indisponível."""
    if not settings.ocr:
        return None
    cloud_ok = llm is not None and not settings.is_local
    if engine in ("auto", "gemini") and cloud_ok:
        return _gemini_ocr(llm)
    if engine in ("auto", "local") and local_available():
        return _local_ocr
    if engine == "gemini" and local_available():  # pediste Gemini mas estás em modo local: não sai nada daqui
        return _local_ocr
    return None
