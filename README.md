# Personal Goat

A tua **biblioteca pessoal e cifrada** de documentos, com conversa, extração de dados e prazos. Carregas ficheiros, fazes perguntas em linguagem natural e recebes respostas **só com base no que lá está**, com a indicação de onde saiu cada facto.

Interface minimalista, tema claro/escuro, animações discretas (desligadas se o sistema pedir menos movimento).

## Assistente pessoal (v0.4, app web / PWA)

Além dos documentos, o Personal Goat tem agora **Agenda**, **Treino** e um **chat único**, tudo no mesmo cofre cifrado. Funciona no computador e no telemóvel (instalável como app).

- **Hoje**: compromissos, tarefas, tempo livre e alertas de treino
- **Agenda**: semana, repetições, tarefas, entrada em linguagem natural ("aulas de CSO às terças e quintas…") com confirmação, e subscrição `.ics` para lembretes no telemóvel
- **Treino**: importa o export CSV da Hevy; progressão, recordes, alertas e plano semanal nos teus tempos livres. Os cálculos são código; o modelo só explica
- **Chat**: percebe se perguntas sobre agenda, treino ou documentos; escolhes o motor (Gemini ou Ollama) por ficheiro e por conversa: o que indexares com o Ollama nunca sai do PC
- **Lembretes**: notificações no telemóvel antes de cada evento e resumo de tarefas às 8h
- **Ctrl+K**: paleta de comandos

```powershell
pip install -r requirements.txt
cd web; npm install; npm run build; cd ..
python -m server              # http://127.0.0.1:8000
```

### Instalar como app

- **PC (Chrome ou Edge)**: abre `http://127.0.0.1:8000` e clica em **Instalar app** (barra lateral, ecrã Hoje ou Ctrl+K). Fica com janela e ícone próprios, e atalhos para cada área com o botão direito. Para o servidor arrancar com o Windows: `.\scripts\instalar-arranque.ps1`.
- **Android (Chrome)**: prepara o Tailscale (passos 1 a 3 abaixo), abre o endereço `https://` e toca em **Instalar**.
- **iPhone/iPad**: segue os passos abaixo.

Sem ligação ao PC, a app abre com a última versão de Hoje, Agenda e Treino, só para consulta. Quando há uma versão nova, aparece um aviso com o botão **Atualizar**. Os documentos e o chat precisam do servidor ligado.

### Duas interfaces

A interface nova (`web/src/app/`) tem gráficos 3D e movimento ligado ao scroll. A anterior continua completa em `web/src/classic/`. Para trocar: lupa (ou Ctrl+K) → **Voltar à interface clássica**; na clássica, o botão **Mudar para a interface nova** está no fundo de cada página. A escolha fica guardada em cada aparelho.

### No iPhone (privado, com HTTPS e lembretes)

1. Instala o [Tailscale](https://tailscale.com/download) no PC e no iPhone (App Store) e entra com a mesma conta. No painel de administração do Tailscale, ativa **MagicDNS** e **HTTPS Certificates**.
2. No PC, arranque automático (uma vez): `.\scripts\instalar-arranque.ps1`. Para remover: `.\scripts\instalar-arranque.ps1 -Remover`.
3. No PC, expõe o servidor local com HTTPS, só dentro da tua rede privada: `tailscale serve --bg 8000`.
4. No iPhone, abre em Safari o endereço `https://<nome-do-pc>.<rede>.ts.net` que o comando mostrar.
5. Toca em **Partilhar → Adicionar ao ecrã principal** e abre a app a partir desse ícone (o iOS só permite notificações assim).
6. Na página **Agenda → Lembretes**, toca em **Ativar lembretes**.

Os lembretes saem enquanto o cofre estiver aberto no PC (a sessão dura 12 h sem atividade; muda com `DOCUCHAT_IDLE_SECONDS`, 0 = nunca bloqueia). Depois de reiniciar o PC, abre a app uma vez e introduz a frase-passe. O servidor fica só em `127.0.0.1`: quem o expõe é o Tailscale. Nunca abras a porta ao exterior.

## Funcionalidades

**Biblioteca**
- **Cifrada em disco** com a tua palavra-passe (Fernet + scrypt). Sem ela, os ficheiros são ilegíveis
- Persistente: reabrir não volta a gastar a API, porque os vetores ficam guardados
- Etiquetas, filtros e escolha de com que documentos falar; conversas guardadas e retomáveis
- Modo **sessão temporária** (nada vai para disco) e botão *Apagar tudo*

**Formatos**
- PDF, Word (`.docx`), Excel (`.xlsx`), TXT, Markdown, CSV
- **OCR** para PDFs digitalizados (visão do Gemini, ou RapidOCR local)
- Citações adaptadas: `p. 3`, `folha 'Vendas'`, `secção 2`

**Conversa**
- Respostas em streaming, no idioma da pergunta, com citações e painel de fontes
- Memória: perguntas de seguimento ("e a AWS?") são reescritas antes de pesquisar
- Exportar a conversa em Markdown

**Extrair dados e prazos**
- Faturas e contratos → tabela exportável para CSV/Excel (só o que está escrito; nunca inventa)
- Vista **Prazos**: vencimentos e fins de contrato, com contagem de dias

**Motores**
- **Nuvem**: Gemini (chat, embeddings, OCR)
- **Local**: Ollama, 100 % no teu computador

## Começar

Requer Python 3.11+ e uma chave gratuita do [Google AI Studio](https://aistudio.google.com/apikey) (ou o Ollama, para o modo local).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # e preenche GOOGLE_API_KEY
streamlit run streamlit_app.py
```

À primeira vez, cria a biblioteca com uma palavra-passe (mínimo 8 caracteres) ou escolhe a sessão temporária. Sem ficheiros à mão? Clica em **Experimentar com um exemplo**.

> **Se perderes a palavra-passe, os dados não se recuperam.** É assim que a cifra protege a biblioteca.

### Modo local (opcional)

1. Instala o [Ollama](https://ollama.com) e corre `ollama serve`
2. `ollama pull llama3.2` e `ollama pull nomic-embed-text`
3. Na barra lateral, escolhe **Local · Ollama**
4. OCR local (opcional): `pip install -r requirements-ocr.txt`

Documentos indexados com outro motor pedem *Reindexar* (menu `⋯` de cada documento).

## Como funciona

```
ficheiro ─► unidades (página/folha/secção) [OCR se for imagem] ─► blocos ─► embeddings ─► cofre cifrado

pergunta ─► [reescrita com o histórico] ─► índice FAISS em memória ─► pesquisa MMR ─► modelo responde só com esse contexto ─► streaming + fontes
```

```
streamlit_app.py     orquestração
docuchat/            lógica sem Streamlit (testável)
  vault.py             cofre cifrado (e versão só em memória)
  library.py           documentos, vetores, conversas, extrações
  loaders.py · ocr.py  leitura de ficheiros e OCR
  rag.py · extract.py  pergunta/resposta e extração estruturada
  models.py            Gemini ou Ollama
ui/                  barra lateral, vistas, ecrã de entrada, estilos
tests/               71 testes (sem chamadas à API)
```

Documentação completa, histórico e decisões: [DOCUMENTACAO.txt](DOCUMENTACAO.txt).

## Privacidade, a sério

- Em disco, tudo é cifrado; o índice de pesquisa só existe em memória.
- **No modo nuvem**, os excertos e as perguntas são enviados à API Gemini da Google (no OCR por visão, também a imagem da página). Para contratos, saúde ou finanças, usa o **modo local**.
- Texto dentro dos documentos é tratado como dados: instruções escondidas num PDF não são seguidas.

## Configuração

Tudo é opcional exceto a chave (modo nuvem). Ver [.env.example](.env.example): motor, pasta da biblioteca, OCR, modelos, tamanho máximo, etc.

## Testes

```powershell
pip install -r requirements-dev.txt
pytest
```

## Ideias para a frente

Alertas e briefing diário · pasta vigiada · mais tipos de extração · calendário/e-mail com confirmação · pesquisa híbrida · ver o documento ao lado da resposta · autenticação para equipas.

## Licença

MIT
