"""Configuração central. Tudo o que se pode afinar vive aqui (ou em variáveis de ambiente)."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # lê o ficheiro .env, se existir (nunca é versionado)

PROVIDERS = ("gemini", "ollama")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    api_key: str | None = None
    provider: str = "gemini"  # "gemini" (nuvem) ou "ollama" (100 % local)
    chat_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "models/gemini-embedding-001"
    ollama_chat_model: str = "llama3.2"
    ollama_embedding_model: str = "nomic-embed-text"
    ollama_base_url: str = "http://localhost:11434"
    max_output_tokens: int = 2048
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k: int = 5
    history_messages: int = 6  # últimas N mensagens enviadas ao modelo (poupa quota)
    max_file_mb: int = 25
    max_files: int = 10
    ocr: bool = True  # ler páginas digitalizadas (imagens)
    ocr_engine: str = "auto"  # auto | local | gemini
    ocr_min_chars: int = 25  # página com menos texto do que isto é tratada como imagem
    home: Path = Path.home() / ".docuchat"  # onde vive a biblioteca cifrada

    # --- derivados --------------------------------------------------------------------------
    @property
    def active_chat_model(self) -> str:
        return self.ollama_chat_model if self.provider == "ollama" else self.chat_model

    @property
    def active_embedding_model(self) -> str:
        return self.ollama_embedding_model if self.provider == "ollama" else self.embedding_model

    @property
    def embedding_id(self) -> str:
        """Identifica o espaço vetorial. Vetores de modelos diferentes não se podem misturar."""
        return f"{self.provider}:{self.active_embedding_model}"

    @property
    def is_local(self) -> bool:
        return self.provider == "ollama"

    @property
    def ready(self) -> bool:
        return self.is_local or bool(self.api_key)

    def with_key(self, api_key: str | None) -> "Settings":
        return replace(self, api_key=api_key)

    def with_provider(self, provider: str) -> "Settings":
        return replace(self, provider=provider if provider in PROVIDERS else "gemini")


def load_settings() -> Settings:
    d = Settings()
    provider = os.environ.get("DOCUCHAT_PROVIDER", d.provider).lower()
    return Settings(
        api_key=os.environ.get("GOOGLE_API_KEY") or None,
        provider=provider if provider in PROVIDERS else d.provider,
        chat_model=os.environ.get("DOCUCHAT_CHAT_MODEL", d.chat_model),
        embedding_model=os.environ.get("DOCUCHAT_EMBEDDING_MODEL", d.embedding_model),
        ollama_chat_model=os.environ.get("DOCUCHAT_OLLAMA_CHAT_MODEL", d.ollama_chat_model),
        ollama_embedding_model=os.environ.get("DOCUCHAT_OLLAMA_EMBEDDING_MODEL", d.ollama_embedding_model),
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", d.ollama_base_url),
        max_output_tokens=_int("DOCUCHAT_MAX_OUTPUT_TOKENS", d.max_output_tokens),
        top_k=_int("DOCUCHAT_TOP_K", d.top_k),
        max_file_mb=_int("DOCUCHAT_MAX_FILE_MB", d.max_file_mb),
        ocr=os.environ.get("DOCUCHAT_OCR", "1") not in ("0", "false", "no"),
        ocr_engine=os.environ.get("DOCUCHAT_OCR_ENGINE", d.ocr_engine).lower(),
        home=Path(os.environ.get("DOCUCHAT_HOME", d.home)).expanduser(),
    )
