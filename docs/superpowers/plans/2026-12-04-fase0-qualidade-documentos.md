# Fase 0: qualidade do assistente de Documentos, plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Escolher com números a melhor combinação local de modelo + pesquisa para responder sobre documentos (cobertura próxima da do Gemini, tempo aceitável) e deixá-la como padrão da app.

**Architecture:** Novo `docuchat/retrieval.py` com pesquisa híbrida (BM25 + vetorial, fusão por posições) e modo "documento inteiro" com recurso à pesquisa quando não cabe. O `Assistant` passa a receber um recuperador injetável; `eval/` ganha opções e um comparador. A configuração vencedora entra em `Settings`.

**Tech Stack:** Python 3.14, LangChain (core/community FAISS), langchain-ollama, Streamlit 1.64, pytest. Sem novas dependências (BM25 implementado à mão, ~30 linhas).

**Spec:** `docs/superpowers/specs/2026-12-04-assistente-pessoal-design.md` (secção 6.1 e 10, fase 0). As fases 1 a 5 (plataforma, agenda, treino, hoje, chat único) e os extras de Documentos (níveis de privacidade, verificação de excertos) terão planos próprios.

## Global Constraints

- Local por omissão; nada novo pode enviar dados à nuvem.
- Sem custos: nenhuma dependência paga nem opção de fornecedor pago.
- Português de Portugal em textos de interface e mensagens.
- Perguntas e respostas de avaliação ficam em `eval/data/` (ignorado pelo git). Em ficheiros versionados só entram números agregados, nunca texto dos documentos.
- Os passos "Commit" são propostas: só se faz commit quando o utilizador o pedir.
- Hardware de referência: Ryzen 7, 16 GB, CPU apenas. Ollama em `http://localhost:11434`; modelos instalados: `llama3.2`, `qwen3:4b`, `nomic-embed-text`, `bge-m3`.
- Critério de decisão (spec, fase 0): configuração local com cobertura próxima da do Gemini (~96 % no conjunto atual) e tempo médio por resposta ≤ 60 s; se nenhuma cumprir, documentar o compromisso escolhido.

## Review Focus

1. PDF digitalizado ou sem texto: índice BM25 vazio não pode rebentar (devolve só resultados vetoriais).
2. Pergunta com acentos ou maiúsculas contra texto sem acentos (e o contrário): "protecao" encontra "proteção".
3. Siglas e números curtos ("ABI", "2018", "800 000"): a tokenização tem de os manter.
4. Documento maior do que o orçamento de contexto: recorre à pesquisa e avisa, nunca corta em silêncio.
5. Vários documentos selecionados: a fusão mantém `source`/`label` de cada excerto e não mistura páginas de ficheiros diferentes.

---

## File Structure

- Create `docuchat/retrieval.py`: tokenização, BM25, fusão, `HybridRetriever`, `FullContextRetriever`, `make_retriever`.
- Modify `docuchat/rag.py`: `Assistant` aceita `retriever` opcional.
- Modify `docuchat/config.py`: `retrieval`, `full_context_chars`.
- Modify `ui/views.py:55`: construir o recuperador com `make_retriever`.
- Create `eval/compare.py`, `eval/diag_reasoning.py`; modify `eval/run_eval.py`.
- Tests: `tests/test_eval.py`, `tests/test_retrieval.py`; modify `tests/test_core.py`.

### Task 1: Comparador de resultados da avaliação

**Files:**
- Create: `eval/compare.py`
- Modify: `eval/run_eval.py` (guardar `answer_chars` por pergunta)
- Test: `tests/test_eval.py`

**Interfaces:**
- Produces: `load_results(directory: Path) -> list[dict]` (cada dict é o JSON de uma corrida: `config`, `avg_score`, `avg_time`, `rows`), `render_table(results: list[dict]) -> str` (tabela Markdown ordenada por `avg_score` decrescente; colunas: configuração, cobertura média, tempo médio, uma coluna por pergunta).

- [ ] **Step 1: Write the failing tests** in `tests/test_eval.py`: `test_score_counts_covered_points` (`score("A abstração e a proteção", [["abstra"],["multiplex"],["proteç","protec"]]) == (2/3, [True, False, True])`), `test_norm_strips_accents_and_case` (`norm("PROTEÇÃO") == "protecao"`), `test_render_table_orders_by_score` (duas corridas sintéticas com `avg_score` 0.5 e 0.9; a linha da 0.9 aparece primeiro; contém "90 %"), `test_load_results_ignores_non_json` (pasta temporária com um `.json` válido e um `.log`; devolve 1).
- [ ] **Step 2: Run** `pytest tests/test_eval.py -v`. Expected: FAIL (`eval.compare` inexistente).
- [ ] **Step 3: Implement** `load_results` e `render_table` em `eval/compare.py`; em `run_eval.py` acrescentar `"answer_chars": len(answer)` a cada linha de `rows`. Acrescentar `python -m eval.compare` como ponto de entrada que imprime a tabela de `eval/data/results`.
- [ ] **Step 4: Run** `pytest tests/test_eval.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `eval: comparador de resultados` (só quando o utilizador pedir).

### Task 2: Diagnosticar o `qwen3:4b` lento

**Files:**
- Create: `eval/diag_reasoning.py`
- Modify (se o diagnóstico o exigir): `docuchat/models.py:22-40`

**Interfaces:**
- Produces: `eval/diag_reasoning.py` com `main()` que, para `reasoning` em `(False, True)`, corre a mesma pergunta curta ("Explica em duas frases o que é um sistema operativo.") e imprime tempo, `eval_count` (de `response_metadata`, se existir), nº de caracteres da resposta e se `additional_kwargs` traz texto de raciocínio.

- [ ] **Step 1: Implement** o script com `make_llm(settings)` + `.model_copy(update={"reasoning": r})` e `llm.invoke(...)`. Correr só com o Ollama livre (nenhuma avaliação a decorrer): `python -m eval.diag_reasoning --model qwen3:4b`.
- [ ] **Step 2: Interpretar.** Resultado esperado se `reasoning=False` funciona: `eval_count` baixo (dezenas de tokens) e sem raciocínio. Se continuar a gastar centenas de tokens, o parâmetro não chega ao modelo.
- [ ] **Step 3: Corrigir se necessário** em `make_llm`: tentar, por esta ordem, `think=False` via `ChatOllama` (se a versão instalada o aceitar; ver `ChatOllama.model_fields`), ou acrescentar `/no_think` ao fim do prompt de sistema quando o modelo local começa por `qwen3`. Registar a escolha no cabeçalho do script.
- [ ] **Step 4: Verify** `pytest tests/test_core.py::test_factories_build_the_right_classes -v` (PASS) e repetir o diagnóstico: com a correção, `eval_count` com `reasoning=False` é menos de um quarto do de `reasoning=True`.
- [ ] **Step 5: Commit** `models: raciocínio desligado também no qwen3` (a pedido).

### Task 3: Pesquisa híbrida

**Files:**
- Create: `docuchat/retrieval.py`
- Test: `tests/test_retrieval.py`

**Interfaces:**
- Produces:
  - `tokenize(text: str) -> list[str]`: minúsculas, sem acentos (NFKD), tokens `[a-z0-9]+` com 2 ou mais caracteres.
  - `bm25_scores(query_tokens: list[str], corpus_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]` (Okapi; corpus vazio devolve `[]`).
  - `reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[int]` (ids ordenados por soma de `1/(k+posição)`).
  - `class HybridRetriever` com `__init__(self, docs: Sequence[Document], store: FAISS, k: int, fetch_k: int | None = None)` e `invoke(self, query: str) -> list[Document]`. Une os `fetch_k` melhores do BM25 e da pesquisa vetorial (`store.similarity_search`), identifica cada excerto por `(source, label, hash do texto)` e devolve os `k` melhores após a fusão.
- Consumes: `Document` (langchain_core), `FAISS`.

- [ ] **Step 1: Write the failing tests** em `tests/test_retrieval.py`: `test_tokenize_keeps_acronyms_and_digits` (`tokenize("A ABI mudou em 2018!") == ["abi", "mudou", "em", "2018"]`; o "A" de 1 caractere cai); `test_tokenize_strips_accents` (`tokenize("Proteção") == ["protecao"]`); `test_bm25_ranks_exact_term_first` (corpus de 3 textos, o que contém "abi" tem a maior pontuação para a consulta `["abi"]`); `test_bm25_empty_corpus` (`== []`); `test_rrf_prefers_items_in_both_rankings` (`reciprocal_rank_fusion([[1,2,3],[3,1,4]])[0] == 1`); `test_hybrid_finds_acronym_missed_by_vectors` (índice com `DeterministicFakeEmbedding(size=32)`, 6 excertos, só um contém "ABI"; `HybridRetriever(...).invoke("ABI")[0]` é esse); `test_hybrid_works_with_empty_text_docs` (todos os excertos vazios, não levanta); `test_hybrid_keeps_source_per_document` (dois ficheiros, os resultados preservam `metadata["source"]` correto).
- [ ] **Step 2: Run** `pytest tests/test_retrieval.py -v`. Expected: FAIL (módulo inexistente).
- [ ] **Step 3: Implement** as funções e a classe em `docuchat/retrieval.py`. BM25 simples com IDF `log(1 + (N - n + 0.5)/(n + 0.5))`.
- [ ] **Step 4: Run** `pytest tests/test_retrieval.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** `retrieval: pesquisa híbrida BM25 + vetorial` (a pedido).

### Task 4: Documento inteiro, fábrica de recuperadores e integração

**Files:**
- Modify: `docuchat/retrieval.py`, `docuchat/rag.py:96-115`, `docuchat/config.py`, `ui/views.py:55`, `eval/run_eval.py`
- Test: `tests/test_retrieval.py`, `tests/test_core.py`

**Interfaces:**
- Produces:
  - `class FullContextRetriever`: `__init__(self, library: Library, doc_ids: Sequence[str], max_chars: int, fallback)`; `invoke(query) -> list[Document]` devolve `library.full_docs(doc_ids)` se o total de caracteres ≤ `max_chars`, senão `fallback.invoke(query)`; atributo `used_fallback: bool` com o resultado da última chamada.
  - `make_retriever(settings: Settings, library: Library, doc_ids: Sequence[str], store: FAISS, *, mode: str | None = None) -> Retriever`, com `mode` em `"vector" | "hybrid" | "full"` (omissão: `settings.retrieval`). `Retriever` é um `Protocol` com `invoke(query: str) -> list[Document]`.
  - `Settings.retrieval: str = "hybrid"` (env `DOCUCHAT_RETRIEVAL`, valores inválidos voltam ao omissão) e `Settings.full_context_chars: int = 14000` (env `DOCUCHAT_FULL_CONTEXT_CHARS`).
  - `Assistant.__init__(self, store, llm, top_k=5, history_messages=6, retriever: Retriever | None = None)`; `retrieve` usa `retriever` se existir, senão o MMR atual.
- Consumes: `Library.load_chunks`, `Library.full_docs` (já existe).

- [ ] **Step 1: Write the failing tests:** `test_full_context_returns_every_page` (documento pequeno: `invoke("x")` devolve tantos `Document` como páginas e `used_fallback is False`); `test_full_context_falls_back_when_too_big` (`max_chars=10`: devolve o resultado do `fallback` e `used_fallback is True`); `test_make_retriever_modes` (os três modos devolvem objetos com `invoke`; modo inválido levanta `ValueError`); `test_assistant_uses_injected_retriever` (retriever falso devolve um `Document` conhecido; `Assistant.retrieve` devolve esse); `test_load_settings_reads_retrieval` (`DOCUCHAT_RETRIEVAL=full` → `retrieval == "full"`; `DOCUCHAT_RETRIEVAL=xx` → `"hybrid"`).
- [ ] **Step 2: Run** `pytest tests/test_retrieval.py tests/test_core.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** o acima. Em `ui/views.py:55` construir `retriever = make_retriever(settings, library, selected, store)` e passá-lo ao `Assistant`; quando `retriever` for `FullContextRetriever` e `used_fallback` for verdadeiro, mostrar `st.caption("Documento demasiado grande para ler inteiro: usei a pesquisa.")` no passo "A procurar nos documentos". Em `eval/run_eval.py` substituir `--mode` por `--retrieval vector|hybrid|full`, usar `make_retriever` e registar `retrieval` no nome da configuração.
- [ ] **Step 4: Run** `pytest -q`. Expected: tudo PASS (72 testes atuais + os novos).
- [ ] **Step 5: Commit** `rag: recuperador injetável, híbrido e documento inteiro` (a pedido).

### Task 5: Correr a matriz de avaliação e decidir

**Files:**
- Create: `docs/superpowers/specs/2026-12-04-fase0-resultados.md` (só números agregados)
- Modify: `docuchat/config.py` (valores por omissão), `.env.example`

**Interfaces:** Consumes `python -m eval.run_eval` (opções `--model`, `--embed`, `--retrieval`, `--ctx`, `--think`) e `python -m eval.compare`.

- [ ] **Step 1: Run** em sequência, sem mais nada a usar o Ollama, para o PDF de CSO (`C:/Users/anton/Downloads/T1V2.pptx.pdf`), com `--ctx 12288` nos modos `full`: `{llama3.2, qwen3:4b} × {vector, hybrid, full}` com `bge-m3`, mais `llama3.2 + nomic-embed-text + hybrid`. Em cada uma, guardar o log em `eval/data/`.
- [ ] **Step 2: Verificar a lentidão do `qwen3:4b`** depois da Task 2: tempo médio por resposta deve ter descido de ~250 s para dezenas de segundos; se não, anotar e excluir o modelo.
- [ ] **Step 3: Se nenhuma configuração cumprir** o critério de decisão (cobertura próxima de ~96 % e ≤ 60 s), acrescentar `qwen2.5:7b` e `qwen3:8b` (`ollama pull`) com a melhor pesquisa encontrada e repetir.
- [ ] **Step 4: Run** `python -m eval.compare` e ler as respostas guardadas das perguntas com menor cobertura, para confirmar que a medida de palavras-chave não está a penalizar respostas boas (ajustar `points` em `eval/data/questions.json` se for o caso e repetir só essa corrida).
- [ ] **Step 5: Decidir e registar:** escrever `2026-12-04-fase0-resultados.md` (tabela configuração × cobertura × tempo, a configuração escolhida e o compromisso, se houver); atualizar `Settings` (`ollama_chat_model`, `ollama_embedding_model`, `retrieval`, `ollama_num_ctx` se o modo `full` vencer) e `.env.example`. Nota: mudar o modelo de embeddings obriga a *Reindexar* os documentos já guardados.
- [ ] **Step 6: Commit** `fase 0: resultados da avaliação e configuração local por omissão` (a pedido).

### Task 6: Documentação, versão e verificação final

**Files:**
- Modify: `docuchat/__init__.py` (`__version__ = "0.4.0"`), `DOCUMENTACAO.txt`, `README.md`, `tests/test_app.py` (se o texto da interface mudou)

- [ ] **Step 1: Atualizar** `DOCUMENTACAO.txt` (histórico 0.4.0; secção de pesquisa: híbrida e documento inteiro; resultados da avaliação sem texto de documentos; nova variável de ambiente; aviso de *Reindexar* se o embedding mudou) e o `README.md` (modo local, modelos recomendados, contagem de testes).
- [ ] **Step 2: Run** `pytest -q`. Expected: todos PASS.
- [ ] **Step 3: Verificar na app** (Streamlit em modo local): conversar com o PDF de CSO com a configuração escolhida; a pergunta sobre "funções de um sistema operativo" responde com as três funções e cita páginas; num documento grande (concatenar dois PDFs) aparece o aviso de recurso à pesquisa.
- [ ] **Step 4: Commit** `docs: fase 0 (v0.4.0)` (a pedido).
