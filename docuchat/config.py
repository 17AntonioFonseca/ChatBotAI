"""Configuração central. Tudo o que se pode afinar vive aqui (ou em variáveis de ambiente)."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

from dotenv import load_dotenv

load_dotenv()  # lê o ficheiro .env, se existir (nunca é versionado)


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    api_key: str | None
    chat_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "models/gemini-embedding-001"
    max_output_tokens: int = 2048
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 5
    history_messages: int = 6  # últimas N mensagens enviadas ao modelo (poupa quota)
    max_pdf_mb: int = 25
    max_files: int = 5

    def with_key(self, api_key: str | None) -> "Settings":
        return replace(self, api_key=api_key)


def load_settings() -> Settings:
    return Settings(
        api_key=os.environ.get("GOOGLE_API_KEY") or None,
        chat_model=os.environ.get("DOCUCHAT_CHAT_MODEL", Settings.chat_model),
        embedding_model=os.environ.get("DOCUCHAT_EMBEDDING_MODEL", Settings.embedding_model),
        max_output_tokens=_int("DOCUCHAT_MAX_OUTPUT_TOKENS", Settings.max_output_tokens),
        top_k=_int("DOCUCHAT_TOP_K", Settings.top_k),
        max_pdf_mb=_int("DOCUCHAT_MAX_PDF_MB", Settings.max_pdf_mb),
    )
