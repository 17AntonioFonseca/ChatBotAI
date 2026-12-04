# Docu Chat

Conversa privada com os teus PDFs. Carregas um ou mais documentos, fazes perguntas em linguagem natural e recebes respostas **só com base no que lá está**, com a página de onde saiu cada facto.

Interface minimalista, tema claro/escuro, animações discretas (e desligadas se o sistema pedir menos movimento).

## Funcionalidades

- **Vários PDFs** numa só conversa (até 5, 25 MB cada)
- **Citações com página** em cada resposta, mais um painel de fontes com o excerto
- **Memória de conversa**: perguntas de seguimento ("e a AWS?") são reescritas antes de pesquisar
- **Respostas em streaming**, no idioma da pergunta
- **Privacidade**: os PDFs vivem só em memória (nunca em disco), o índice expira ao fim de 2 h, e o botão *Apagar tudo* esquece tudo já
- **Erros legíveis** (quota, chave inválida, PDF digitalizado, ficheiro grande demais) em vez de tracebacks
- Exportar a conversa em Markdown

## Começar

Requer Python 3.11+ e uma chave gratuita do [Google AI Studio](https://aistudio.google.com/apikey).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # e preenche GOOGLE_API_KEY
streamlit run streamlit_app.py
```

Sem PDF à mão? Clica em **Experimentar com um exemplo** (um comunicado de resultados público, em `samples/`).

## Como funciona

```
PDF ─► texto por página ─► blocos (1000 car., 200 de sobreposição) ─► embeddings Gemini ─► índice FAISS (memória)

pergunta ─► [reescrita com o histórico] ─► pesquisa MMR (top 5) ─► Gemini responde só com esse contexto ─► streaming + fontes
```

```
streamlit_app.py     orquestração da interface
docuchat/            lógica sem Streamlit (testável)
  config.py            definições e variáveis de ambiente
  pdf.py               leitura por página, blocos, hash do conteúdo
  rag.py               reescrita, pesquisa, prompt, streaming, fontes
  models.py            único sítio que fala com o Gemini
  errors.py            erros de domínio -> mensagens humanas
ui/                  estilos (CSS por tema) e componentes visuais
tests/               pytest (sem chamadas à API)
```

## Privacidade, a sério

Os PDFs não são gravados em disco nem enviados por inteiro. Mas, para pesquisar e responder, **os excertos relevantes e as tuas perguntas são enviados à API Gemini da Google**. Se precisas de 100 % local, o caminho é trocar `docuchat/models.py` por embeddings e um modelo locais (ex.: Ollama); a restante lógica não muda.

## Configuração

Tudo é opcional exceto `GOOGLE_API_KEY`. Ver [.env.example](.env.example) para modelo, tamanho máximo, número de passagens, etc.

## Testes

```powershell
pip install -r requirements-dev.txt
pytest
```

## Ideias para a frente

OCR para PDFs digitalizados · outros formatos (Word, web, e-mail) · índice persistente e cifrado · modelo local · autenticação para partilhar com uma equipa.

## Licença

MIT
