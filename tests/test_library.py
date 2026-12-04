import numpy as np
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from docuchat.errors import DocuChatError
from docuchat.library import Library, embed_texts
from docuchat.loaders import SourceFile
from docuchat.vault import MemoryVault, Vault

EMB = DeterministicFakeEmbedding(size=16)


@pytest.fixture(params=["memory", "encrypted"])
def lib(request, settings, tmp_path):
    vault = MemoryVault() if request.param == "memory" else Vault.create(tmp_path / "v", "uma-frase-segura")
    return Library(vault, settings)


def test_add_lists_and_dedupes(lib, sample_pdf):
    meta = lib.add(sample_pdf, EMB)
    assert meta.name == "amazon.pdf" and meta.units == 4 and meta.chunks > 0
    again = lib.add(sample_pdf, EMB)  # mesmo conteúdo: não duplica
    assert again.id == meta.id and len(lib.docs()) == 1


def test_search_uses_stored_vectors_without_calling_embeddings_again(lib, sample_pdf):
    lib.add(sample_pdf, EMB)

    class Boom(DeterministicFakeEmbedding):
        def embed_documents(self, texts):
            raise AssertionError("não devia voltar a calcular vetores dos documentos")

    store = lib.build_store([m.id for m in lib.docs()], Boom(size=16))
    hits = store.as_retriever(search_kwargs={"k": 3}).invoke("net sales")
    assert len(hits) == 3 and hits[0].metadata["source"] == "amazon.pdf" and hits[0].metadata["label"].startswith("p. ")


def test_scope_to_selected_documents(lib, sample_pdf):
    other = SourceFile("notas.txt", "As férias começam em agosto e acabam em setembro.".encode())
    a, b = lib.add(sample_pdf, EMB), lib.add(other, EMB)
    store = lib.build_store([b.id], EMB)
    assert {d.metadata["source"] for d in store.as_retriever(search_kwargs={"k": 4}).invoke("férias")} == {"notas.txt"}
    assert a.id != b.id


def test_tags_and_remove(lib, sample_pdf):
    meta = lib.add(sample_pdf, EMB)
    lib.set_tags(meta.id, [" Finanças ", "finanças", "2025"])
    assert lib.get_meta(meta.id).tags == ("2025", "finanças") and lib.all_tags() == ["2025", "finanças"]
    lib.remove(meta.id)
    assert lib.docs() == []


def test_model_mismatch_is_reported_and_reembed_fixes_it(lib, sample_pdf, settings):
    meta = lib.add(sample_pdf, EMB)
    lib.settings = settings.with_provider("ollama")  # outro espaço vetorial
    with pytest.raises(DocuChatError, match="Reindexar"):
        lib.load_chunks([meta.id])
    lib.reembed(meta.id, EMB)
    assert lib.get_meta(meta.id).embedding_id == lib.settings.embedding_id
    lib.load_chunks([meta.id])  # já não falha


def test_chats_roundtrip_and_title(lib):
    chat = lib.new_chat(["d1"])
    chat["messages"] = [{"role": "user", "content": "Quanto subiram as vendas?"}, {"role": "assistant", "content": "13%"}]
    lib.save_chat(chat)
    assert lib.chats()[0]["title"] == "Quanto subiram as vendas?"
    assert lib.load_chat(chat["id"])["messages"][1]["content"] == "13%"
    lib.delete_chat(chat["id"])
    assert lib.chats() == []


def test_extractions_roundtrip(lib):
    rid = lib.save_extraction({"doc_name": "f.pdf", "kind": "invoice", "data": {"total": 10.0}})
    assert lib.extractions()[0]["id"] == rid
    lib.delete_extraction(rid)
    assert lib.extractions() == []


def test_full_text_has_labels(lib, sample_pdf):
    meta = lib.add(sample_pdf, EMB)
    assert lib.full_text(meta.id, max_chars=500).startswith("[p. 1]")


def test_vectors_survive_reopen(settings, tmp_path, sample_pdf):
    root = tmp_path / "v"
    Library(Vault.create(root, "uma-frase-segura"), settings).add(sample_pdf, EMB)
    reopened = Library(Vault.unlock(root, "uma-frase-segura"), settings)
    docs, vectors = reopened.load_chunks([reopened.docs()[0].id])
    assert len(docs) == vectors.shape[0] and vectors.shape[1] == 16 and vectors.dtype == np.float32


# ---------- embeddings em lotes com retry ----------
def test_embed_texts_retries_on_quota_then_succeeds():
    calls = {"n": 0}

    class Flaky(DeterministicFakeEmbedding):
        def embed_documents(self, texts):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            return super().embed_documents(texts)

    waits = []
    out = embed_texts(Flaky(size=8), ["a", "b"], sleep=waits.append)
    assert out.shape == (2, 8) and len(waits) == 1


def test_embed_texts_does_not_retry_real_errors():
    class Bad(DeterministicFakeEmbedding):
        def embed_documents(self, texts):
            raise ValueError("texto inválido")

    with pytest.raises(ValueError):
        embed_texts(Bad(size=8), ["a"], sleep=lambda s: None)


def test_embed_texts_batches_and_reports_progress():
    seen, msgs = [], []

    class Spy(DeterministicFakeEmbedding):
        def embed_documents(self, texts):
            seen.append(len(texts))
            return super().embed_documents(texts)

    embed_texts(Spy(size=4), [str(i) for i in range(70)], batch=32, progress=msgs.append)
    assert seen == [32, 32, 6] and msgs[-1].endswith("70/70 blocos")
