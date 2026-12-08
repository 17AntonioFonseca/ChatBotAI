"""Estado do servidor: cofre aberto, sessões e fábricas de modelos. Um só utilizador, vários aparelhos."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable

from docuchat.config import Settings
from docuchat.errors import DocuChatError
from docuchat.library import Library
from docuchat.models import make_embeddings, make_llm
from docuchat.vault import Vault, VaultError

MAX_FAILURES = 5
PENALTY_SECONDS = 30


class Throttled(DocuChatError):
    """Demasiadas tentativas de palavra-passe."""


class AppState:
    def __init__(self, settings: Settings, llm_factory=None, embeddings_factory=None, idle_seconds: int = 1800, clock: Callable[[], float] = time.monotonic):
        self.settings = settings
        self.idle_seconds = idle_seconds
        self.clock = clock
        self._llm_factory = llm_factory or make_llm
        self._emb_factory = embeddings_factory or make_embeddings
        self.vault: Vault | None = None
        self.sessions: dict[str, float] = {}
        self._failures = 0
        self._blocked_until = 0.0
        self._lock = threading.RLock()

    # ---------------------------------------------------------------- sessões
    @property
    def exists(self) -> bool:
        return Vault.exists(self.settings.home)

    def _open(self, vault: Vault) -> str:
        with self._lock:
            self.vault = vault
            token = secrets.token_urlsafe(32)
            self.sessions[token] = self.clock()
            self._failures = 0
            return token

    def create(self, passphrase: str) -> str:
        return self._open(Vault.create(self.settings.home, passphrase))

    def unlock(self, passphrase: str) -> str:
        with self._lock:
            if self.clock() < self._blocked_until:
                raise Throttled("Demasiadas tentativas. Espera alguns segundos e tenta de novo.")
            try:
                return self._open(Vault.unlock(self.settings.home, passphrase))
            except VaultError:
                self._failures += 1
                if self._failures >= MAX_FAILURES:
                    self._blocked_until = self.clock() + PENALTY_SECONDS
                    self._failures = 0
                raise

    def lock(self) -> None:
        with self._lock:
            self.vault = None
            self.sessions.clear()

    def valid(self, token: str | None) -> bool:
        with self._lock:
            if self.vault is None or token not in self.sessions:
                return False
            if self.clock() - self.sessions[token] > self.idle_seconds:
                self.lock()
                return False
            self.sessions[token] = self.clock()
            return True

    # ---------------------------------------------------------------- recursos
    def settings_for(self, provider: str | None = None) -> Settings:
        """Definições para um motor concreto (gemini | ollama). Sem indicação, o motor por omissão."""
        return self.settings.with_provider(provider) if provider else self.settings

    def library(self, provider: str | None = None) -> Library:
        return Library(self.vault, self.settings_for(provider))

    def llm(self, provider: str | None = None):
        s = self.settings_for(provider)
        self._need_model(s)
        return self._llm_factory(s)

    def embeddings(self, provider: str | None = None):
        s = self.settings_for(provider)
        self._need_model(s)
        return self._emb_factory(s)

    @staticmethod
    def _need_model(settings: Settings) -> None:
        if not settings.ready:
            raise DocuChatError("Falta a chave do Gemini (GOOGLE_API_KEY) ou escolhe o modo local (DOCUCHAT_PROVIDER=ollama).")
