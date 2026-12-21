"""Cofre cifrado em disco.

Tudo o que é guardado (documentos, vetores, conversas, extrações) é cifrado com Fernet
(AES-128-CBC + HMAC). A chave deriva da palavra-passe com scrypt; a palavra-passe nunca é
gravada. Se a perderes, os dados não se recuperam (é de propósito).
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .errors import DocuChatError

META_FILE = "vault.json"
KINDS = ("docs", "vecs", "chats", "extractions", "events", "tasks", "workouts", "prefs")  # docs = metadados; vecs = blocos + vetores
MIN_PASSPHRASE = 8
_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_SCRYPT = {"n": 2**15, "r": 8, "p": 1}


class VaultError(DocuChatError):
    pass


class WrongPassphraseError(VaultError):
    pass


def _derive_key(passphrase: str, salt: bytes, params: dict) -> bytes:
    raw = Scrypt(salt=salt, length=32, **params).derive(passphrase.encode("utf-8"))
    return base64.urlsafe_b64encode(raw)


def _atomic_write(path: Path, data: bytes) -> None:
    """Escreve num ficheiro temporário e só depois substitui (nunca fica meio escrito)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


_CACHE_ITEM_MAX = 2_000_000  # itens maiores (vetores de documentos grandes) não ficam em memória
_CACHE_TOTAL_MAX = 64_000_000


class Vault:
    def __init__(self, root: Path, key: bytes):
        self.root = Path(root)
        self._fernet = Fernet(key)
        # Cache do conteúdo já decifrado. Cada entrada só vale enquanto o ficheiro não mudar (data e tamanho),
        # por isso alterações feitas por outro processo são vistas, e uma adulteração continua a ser detetada.
        self._cache: dict[Path, tuple[int, int, str]] = {}
        self._cache_bytes = 0

    # ------------------------------------------------------------------ ciclo de vida
    @staticmethod
    def exists(root: Path) -> bool:
        return (Path(root) / META_FILE).is_file()

    @classmethod
    def create(cls, root: Path, passphrase: str) -> "Vault":
        root = Path(root)
        if cls.exists(root):
            raise VaultError("Já existe uma biblioteca nesta pasta.")
        if len(passphrase) < MIN_PASSPHRASE:
            raise VaultError(f"A palavra-passe deve ter pelo menos {MIN_PASSPHRASE} caracteres.")
        salt = os.urandom(16)
        key = _derive_key(passphrase, salt, _SCRYPT)
        meta = {
            "version": 1,
            "kdf": "scrypt",
            "params": _SCRYPT,
            "salt": base64.b64encode(salt).decode(),
            "check": Fernet(key).encrypt(b"docuchat-vault").decode(),
        }
        _atomic_write(root / META_FILE, json.dumps(meta).encode())
        for kind in KINDS:
            (root / kind).mkdir(parents=True, exist_ok=True)
        return cls(root, key)

    @classmethod
    def unlock(cls, root: Path, passphrase: str) -> "Vault":
        root = Path(root)
        try:
            meta = json.loads((root / META_FILE).read_text("utf-8"))
            salt = base64.b64decode(meta["salt"])
            key = _derive_key(passphrase, salt, meta["params"])
            Fernet(key).decrypt(meta["check"].encode())
        except InvalidToken:
            raise WrongPassphraseError("Palavra-passe errada.") from None
        except (OSError, KeyError, ValueError) as exc:
            raise VaultError("Não consegui abrir a biblioteca (ficheiro em falta ou danificado).") from exc
        return cls(root, key)

    # ------------------------------------------------------------------ objetos cifrados
    def _path(self, kind: str, obj_id: str) -> Path:
        if kind not in KINDS or not _ID.match(obj_id):
            raise VaultError("Identificador inválido.")
        return self.root / kind / f"{obj_id}.bin"

    def put(self, kind: str, obj_id: str, obj: dict) -> None:
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        path = self._path(kind, obj_id)
        _atomic_write(path, self._fernet.encrypt(payload))
        self._forget(path)

    def _forget(self, path: Path) -> None:
        old = self._cache.pop(path, None)
        if old:
            self._cache_bytes -= len(old[2])

    def get(self, kind: str, obj_id: str) -> dict:
        path = self._path(kind, obj_id)
        try:
            st = path.stat()
            hit = self._cache.get(path)
            if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
                return json.loads(hit[2])
            text = self._fernet.decrypt(path.read_bytes()).decode("utf-8")
        except FileNotFoundError:
            self._forget(path)
            raise VaultError("Item não encontrado.") from None
        except InvalidToken:
            self._forget(path)
            raise VaultError("Um ficheiro da biblioteca está danificado ou foi alterado.") from None
        if len(text) <= _CACHE_ITEM_MAX:
            if self._cache_bytes + len(text) > _CACHE_TOTAL_MAX:
                self._cache.clear(); self._cache_bytes = 0
            self._forget(path)
            self._cache[path] = (st.st_mtime_ns, st.st_size, text)
            self._cache_bytes += len(text)
        return json.loads(text)

    def ids(self, kind: str) -> list[str]:
        folder = self.root / kind
        if kind not in KINDS or not folder.is_dir():
            return []
        return sorted(p.stem for p in folder.glob("*.bin"))

    def delete(self, kind: str, obj_id: str) -> None:
        path = self._path(kind, obj_id)
        path.unlink(missing_ok=True)
        self._forget(path)

    # ------------------------------------------------------------------ manutenção
    def change_passphrase(self, old: str, new: str) -> "Vault":
        if len(new) < MIN_PASSPHRASE:
            raise VaultError(f"A nova palavra-passe deve ter pelo menos {MIN_PASSPHRASE} caracteres.")
        Vault.unlock(self.root, old)  # confirma a antiga
        salt = os.urandom(16)
        key = _derive_key(new, salt, _SCRYPT)
        fresh = Fernet(key)
        # 1.º recifra tudo em memória (se algo falhar, nada foi alterado)
        staged = []
        for kind in KINDS:
            for obj_id in self.ids(kind):
                staged.append((self._path(kind, obj_id), fresh.encrypt(json.dumps(self.get(kind, obj_id)).encode())))
        for path, data in staged:
            _atomic_write(path, data)
        meta = {
            "version": 1, "kdf": "scrypt", "params": _SCRYPT,
            "salt": base64.b64encode(salt).decode(),
            "check": fresh.encrypt(b"docuchat-vault").decode(),
        }
        _atomic_write(self.root / META_FILE, json.dumps(meta).encode())
        return Vault(self.root, key)

    def wipe(self) -> None:
        """Apaga a biblioteca (dados e metadados). Só toca no que o cofre criou, nunca noutras coisas
        que existam na mesma pasta."""
        for kind in KINDS:
            shutil.rmtree(self.root / kind, ignore_errors=True)
        (self.root / META_FILE).unlink(missing_ok=True)
        try:
            self.root.rmdir()  # só remove a pasta se ficou vazia
        except OSError:
            pass


class MemoryVault:
    """Mesma interface do Vault, mas só em memória: modo 'sessão temporária' (nada vai para disco)."""

    persistent = False

    def __init__(self):
        self._data: dict[str, dict[str, dict]] = {k: {} for k in KINDS}

    def put(self, kind: str, obj_id: str, obj: dict) -> None:
        self._data[kind][obj_id] = json.loads(json.dumps(obj, ensure_ascii=False))  # cópia isolada

    def get(self, kind: str, obj_id: str) -> dict:
        try:
            return json.loads(json.dumps(self._data[kind][obj_id]))
        except KeyError:
            raise VaultError("Item não encontrado.") from None

    def ids(self, kind: str) -> list[str]:
        return sorted(self._data.get(kind, {}))

    def delete(self, kind: str, obj_id: str) -> None:
        self._data[kind].pop(obj_id, None)

    def wipe(self) -> None:
        self._data = {k: {} for k in KINDS}


Vault.persistent = True
