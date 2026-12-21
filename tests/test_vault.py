import pytest

from docuchat.vault import MemoryVault, Vault, VaultError, WrongPassphraseError


def test_roundtrip_and_files_are_encrypted(tmp_path):
    v = Vault.create(tmp_path, "uma-frase-segura")
    v.put("chats", "abc", {"msg": "segredo-muito-especial"})
    assert v.get("chats", "abc") == {"msg": "segredo-muito-especial"}
    raw = (tmp_path / "chats" / "abc.bin").read_bytes()
    assert b"segredo-muito-especial" not in raw  # nada legível em disco


def test_unlock_with_right_and_wrong_passphrase(tmp_path):
    Vault.create(tmp_path, "uma-frase-segura").put("docs", "d1", {"a": 1})
    assert Vault.unlock(tmp_path, "uma-frase-segura").get("docs", "d1") == {"a": 1}
    with pytest.raises(WrongPassphraseError):
        Vault.unlock(tmp_path, "outra-frase-errada")


def test_short_passphrase_rejected(tmp_path):
    with pytest.raises(VaultError, match="pelo menos"):
        Vault.create(tmp_path, "curta")


def test_cannot_create_twice(tmp_path):
    Vault.create(tmp_path, "uma-frase-segura")
    with pytest.raises(VaultError):
        Vault.create(tmp_path, "uma-frase-segura")


def test_tampering_is_detected(tmp_path):
    v = Vault.create(tmp_path, "uma-frase-segura")
    v.put("chats", "abc", {"x": 1})
    f = tmp_path / "chats" / "abc.bin"
    data = bytearray(f.read_bytes())
    data[len(data) // 2] ^= 0x01
    f.write_bytes(bytes(data))
    with pytest.raises(VaultError, match="danificado"):
        v.get("chats", "abc")


@pytest.mark.parametrize("bad", ["../x", "a/b", "", "a" * 200, "a b"])
def test_ids_cannot_escape_the_folder(tmp_path, bad):
    v = Vault.create(tmp_path, "uma-frase-segura")
    with pytest.raises(VaultError):
        v.put("chats", bad, {})


def test_change_passphrase_keeps_data(tmp_path):
    v = Vault.create(tmp_path, "frase-antiga-1")
    v.put("chats", "c1", {"t": "olá"})
    v2 = v.change_passphrase("frase-antiga-1", "frase-nova-22")
    assert v2.get("chats", "c1") == {"t": "olá"}
    with pytest.raises(WrongPassphraseError):
        Vault.unlock(tmp_path, "frase-antiga-1")
    assert Vault.unlock(tmp_path, "frase-nova-22").get("chats", "c1") == {"t": "olá"}


def test_change_passphrase_requires_old_one(tmp_path):
    v = Vault.create(tmp_path, "frase-antiga-1")
    with pytest.raises(WrongPassphraseError):
        v.change_passphrase("errada-errada", "frase-nova-22")


def test_wipe_only_removes_vault_files(tmp_path):
    v = Vault.create(tmp_path, "uma-frase-segura")
    v.put("docs", "d", {})
    (tmp_path / "meu-ficheiro-importante.txt").write_text("não tocar")
    v.wipe()
    assert (tmp_path / "meu-ficheiro-importante.txt").exists()
    assert not Vault.exists(tmp_path) and not (tmp_path / "docs").exists()


def test_memory_vault_same_interface_and_isolated_copies():
    m = MemoryVault()
    obj = {"a": [1]}
    m.put("chats", "x", obj)
    obj["a"].append(2)  # alterar o original não afeta o guardado
    assert m.get("chats", "x") == {"a": [1]}
    assert m.ids("chats") == ["x"]
    m.delete("chats", "x")
    assert m.ids("chats") == []


class CountingFernet:
    """Conta quantas vezes se decifra, para provar que a cache evita trabalho repetido."""

    def __init__(self, inner):
        self.inner, self.decrypts = inner, 0

    def encrypt(self, data):
        return self.inner.encrypt(data)

    def decrypt(self, token):
        self.decrypts += 1
        return self.inner.decrypt(token)


def test_repeated_reads_decrypt_only_once(tmp_path):
    v = Vault.create(tmp_path / "lib", "uma-frase-segura")
    v.put("tasks", "a", {"title": "A"})
    v._fernet = CountingFernet(v._fernet)
    for _ in range(5):
        assert v.get("tasks", "a") == {"title": "A"}
    assert v._fernet.decrypts == 1


def test_cache_sees_own_writes_and_returns_independent_copies(tmp_path):
    v = Vault.create(tmp_path / "lib", "uma-frase-segura")
    v.put("tasks", "a", {"title": "A", "tags": []})
    first = v.get("tasks", "a")
    first["tags"].append("mexi")  # alterar o resultado não pode estragar a cache
    assert v.get("tasks", "a") == {"title": "A", "tags": []}
    v.put("tasks", "a", {"title": "B", "tags": []})
    assert v.get("tasks", "a")["title"] == "B"


def test_cache_sees_changes_made_by_another_process(tmp_path):
    root = tmp_path / "lib"
    v = Vault.create(root, "uma-frase-segura")
    v.put("tasks", "a", {"title": "A"})
    assert v.get("tasks", "a")["title"] == "A"
    other = Vault.unlock(root, "uma-frase-segura")  # ex.: a interface antiga a gravar na mesma pasta
    other.put("tasks", "a", {"title": "Mudou noutro sítio"})
    assert v.get("tasks", "a")["title"] == "Mudou noutro sítio"
    other.delete("tasks", "a")
    with pytest.raises(VaultError):
        v.get("tasks", "a")
