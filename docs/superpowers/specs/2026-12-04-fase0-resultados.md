# Fase 0: resultados da avaliação (Documentos, modo local)

Conjunto: 8 perguntas sobre um PDF de 24 páginas (~19 mil caracteres). Cobertura = fração de pontos-chave presentes na resposta (medida grosseira). Hardware: Ryzen 7, 16 GB, só CPU. Os textos das perguntas e respostas ficam fora do git (`eval/data/`).

| Configuração | Cobertura | Tempo médio |
|---|---|---|
| Gemini `gemini-3.5-flash-lite` (7 de 8 perguntas) | ~96 % | 2–12 s |
| `qwen3:4b` com raciocínio + `bge-m3` | 94 % | 269 s |
| `qwen3:4b-instruct` + `bge-m3` (híbrida; "inteiro" caiu em pesquisa) | 79–84 % | 71–78 s |
| `llama3.2` + `nomic-embed-text` (vetorial / híbrida) | 66 % / 62 % | 45 / 51 s |
| `llama3.2` + `bge-m3` (vetorial / híbrida) | 61 % / 60 % | 29 / 33 s |

## Leituras
- A variação entre corridas (até 40 pontos numa pergunta, ±5 na média) é maior do que as diferenças entre pesquisas: a pesquisa híbrida **não mostrou ganho mensurável** neste conjunto.
- O `qwen3:4b` instalado por omissão é a variante "thinking" e **não se consegue desligar** (testado: `reasoning=False`, `/no_think`, `think:false` na API). Usa-se a variante `qwen3:4b-instruct-2507-q4_K_M`.
- O tempo é dominado pela leitura do contexto (primeiro token aos 27–47 s).
- A corrida "documento inteiro" não foi concluída: o limite de 14 000 caracteres era inferior ao documento (19 mil) e a app recorreu à pesquisa. Ficou por medir com `DOCUCHAT_FULL_CONTEXT_CHARS=24000`.

## Decisão
Nenhuma configuração local cumpre o critério (cobertura próxima de 96 % em ≤ 60 s). Por omissão, o modo local usa `qwen3:4b-instruct` + `bge-m3` + pesquisa híbrida. **O chat do assistente usa o Gemini** (decisão do utilizador, 2026-12-05); o modo local fica como alternativa para documentos sensíveis.
