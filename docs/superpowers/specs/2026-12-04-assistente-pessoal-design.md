# Assistente pessoal: documento de design

Estado: **rascunho para aprovação**. Nada disto está implementado. Escrito a 2026-12-04.

## 1. Intenção

O Docu Chat começou como um chat privado sobre PDFs e tornou-se uma biblioteca cifrada com conversa, extração de dados e prazos. O objetivo agora é torná-lo a **base de um assistente pessoal para o dia a dia**, com três áreas que partilham o mesmo núcleo e o mesmo cofre cifrado:

| Área | Para que serve |
|---|---|
| **Documentos** (existe) | consultar ficheiros, tirar dúvidas, organizar conteúdo |
| **Agenda** (nova) | aulas, reuniões, entregas, consultas, tarefas e horários de treino, num calendário próprio |
| **Treino** (novo) | acompanhar treinos (dados da Hevy), medir progresso, alertar, sugerir a semana com base na Agenda |

Um ecrã **Hoje** junta as três e um **chat único** encaminha cada pergunta para a área certa.

**Porquê:** o utilizador (estudante, treina 1 a 3 vezes por semana, não aponta a agenda em lado nenhum) quer uma única aplicação que lhe facilite o dia, em que **a privacidade vem primeiro** e as respostas são **completas e verdadeiras**. Dos dados de treino já exportados (21 treinos, set–nov 2026) resultam logo sinais úteis: sem treino de pernas há 7 semanas, cargas a recuar desde as pausas de outubro e novembro, frequência a cair.

## 2. Objetivos, não-objetivos, anti-objetivos

**Objetivos**
- Uma app que funciona **no PC e no telemóvel**, instalável, com notificações.
- Agenda própria com **entrada em linguagem natural** ("aulas de CSO às terças e quintas, 10h–12h, até 20 de janeiro").
- Treino: importar o export da Hevy, painel de progresso, alertas, plano semanal que respeita a agenda.
- Documentos mantém tudo o que já faz.
- **UI minimalista, moderna, com animações de topo**, respeitando "reduzir movimento".
- **Custo zero garantido** pela própria app (não há como gastar por engano).

**Não-objetivos (por agora)**
- Multiutilizador ou equipas.
- Ligação automática à Hevy: exige Hevy Pro, que o utilizador não tem. Fica como conector opcional futuro.
- Substituir a app da Hevy como registo de treinos (os termos da Hevy proíbem sincronização contínua para um "registador substituto"). O assistente é **treinador que complementa**.
- Aconselhamento médico ou de reabilitação.

**Anti-objetivos (seria falhanço mesmo que "funcione")**
- Dados pessoais (documentos, histórico bruto, notas) saírem do computador sem o utilizador ter escolhido.
- Números inventados pelo modelo (cargas, datas, totais).
- Qualquer caminho que possa gerar uma fatura.
- Perder dados por uma falha da app (o cofre tem de ter cópia de segurança).

## 3. Restrições

- **Hardware:** Ryzen 7, 16 GB de RAM, Radeon integrada (o Ollama corre em CPU). Medido: llama3.2 (3B) ~45 s por resposta; qwen3:4b a ~10,7 tokens/s. Leitura de prompt longo é lenta, o que penaliza o "documento inteiro no contexto".
- **Privacidade primeiro:** local por omissão; nuvem só por escolha explícita e com dados mínimos.
- **Sem custos:** só camadas gratuitas, sem cartão associado.
- **Hevy:** a API oficial (chave pessoal ou OAuth) exige Hevy Pro; os termos proíbem usar dados da Hevy para treinar modelos, incluindo os fornecedores de IA.
- **Linguagem e região:** português de Portugal; fuso Europe/Lisbon; datas do CSV da Hevy vêm em formato "30 de nov. de 2026, 18:19".
- **Base existente a reaproveitar:** `docuchat/` (cofre Fernet+scrypt, RAG, loaders, OCR, extração, Ollama/Gemini) e `eval/` (avaliação).

## 4. Abordagens consideradas

**A. Ficar no Streamlit, com páginas novas.** Menos trabalho. Mas: sem notificações, experiência fraca no telemóvel, não instalável, teto baixo para animações e design. Descartada porque o utilizador quer uso diário nos dois aparelhos e UI "de topo".

**B. Servidor Python (FastAPI) + app web instalável (PWA) em React/TypeScript. ← recomendada.**
O núcleo Python mantém-se e passa a ser servido por uma API. A interface é uma PWA (instalável, offline parcial, notificações, animações completas). O telemóvel liga-se ao PC por rede privada (Tailscale). Custo: reescrever a interface e montar a API; o PC tem de estar ligado para o telemóvel usar o assistente.

**C. App de ambiente de trabalho (Electron/Tauri).** Boa para PC, mas não resolve o telemóvel.

**Escolha:** B. A decisão foi proposta pelo assistente e o utilizador seguiu para este documento sem objeções; aprovar este documento confirma-a.

## 5. Arquitetura

```
 telemóvel / PC ──(Tailscale, HTTPS)──► servidor no PC
   PWA (React)                              FastAPI
   · UI, animações                          ├─ auth e sessão (palavra-passe do cofre)
   · cache offline do "Hoje"                ├─ módulos: documentos · agenda · treino · hoje · chat
   · Web Push                               ├─ router de motores (local / nuvem) + minimizador de dados
                                            ├─ cofre cifrado (docuchat.vault, alargado)
                                            └─ Ollama (local) · Gemini grátis (opcional)
```

- **Cofre alargado:** novos tipos `events`, `tasks`, `workouts`, `plans`, `prefs`, ao lado dos existentes. Mesmo cifrado, mesma palavra-passe, uma cópia de segurança cifrada exportável.
- **Contas feitas por código, texto feito por modelo.** Volume, séries por grupo muscular, recordes, estagnação, janelas livres, repetições de eventos: tudo código determinístico e testado. O modelo só explica, sugere e conversa. Assim os números estão sempre certos, mesmo com um modelo local pequeno.
- **Servidor** só escuta no endereço da rede privada e em localhost, nunca na rede pública.

## 6. Módulos

### 6.1 Documentos
Mantém a funcionalidade atual. Acrescenta: nível de privacidade por documento (🔒 privado = só local, ☁️ pode ir à nuvem), pesquisa híbrida (palavras-chave + vetorial), embeddings multilingues, modo "documento inteiro" para ficheiros pequenos (só se a avaliação mostrar que compensa em tempo), verificação de excertos citados.

### 6.2 Agenda
- **Modelo:** eventos (início, fim, fuso, repetição, lembrete, tipo, notas) e tarefas (prazo, estado, prioridade). Tipos: aula, reunião, entrega, consulta, treino, tarefa, pessoal.
- **Repetições e exceções** com bibliotecas provadas (regras iCalendar), não código próprio.
- **Linguagem natural:** o modelo traduz o texto em eventos estruturados; a app **mostra o resultado e pede confirmação** antes de gravar. Nada é criado sem confirmação.
- **Vistas:** dia, semana, mês, lista de tarefas. Arrastar para mover.
- **Janelas livres:** cálculo por código; alimenta o Treino.
- **Saída:** subscrição `.ics` só de leitura, para o calendário do telemóvel dar lembretes nativos. Importação de `.ics`.

### 6.3 Treino
- **Importação** do CSV da Hevy (novo export cobre o histórico todo; reimportar não duplica: chave = início do treino + título). Normaliza o formato de datas em português e sinaliza anomalias (séries de aquecimento marcadas como normais, "dips" com 0 kg, títulos que não batem com a hora).
- **Painel:** frequência semanal, séries efetivas por grupo muscular, força estimada por exercício, recordes pessoais.
- **Alertas** (regras determinísticas): grupo muscular sem treino há N dias, estagnação (mesma carga e repetições em 3 ou mais treinos), pausa longa, volume baixo por exercício.
- **Plano semanal:** o código escolhe quais janelas da Agenda usar e que grupos treinar (com base em alertas e descanso); o modelo escreve o plano e explica. A progressão de carga tem **limites fixos no código** (por exemplo, subidas pequenas e graduais; regresso mais leve após pausas longas). O modelo não os pode ultrapassar.
- **Mapa exercício → grupo muscular:** tabela curada no projeto; exercícios desconhecidos vão para uma lista de "por classificar" que o utilizador confirma.
- **Aviso:** conselho de treino geral. Dor ou lesão: recomenda procurar um profissional.
- **Conector Hevy (futuro, opcional):** leitura via chave pessoal, se o utilizador vier a ter Pro. Respeita os termos (sem treino de modelos, sem espelhar como registador).

### 6.4 Hoje e chat único
- **Hoje:** agenda do dia, treino previsto, entregas e prazos próximos, alertas relevantes. Abre-se de manhã, funciona offline.
- **Chat único:** classifica a pergunta ("o que tenho amanhã?", "o que diz o contrato?", "como vai o supino?") e chama a área certa. Em caso de dúvida, pergunta. Ações que alteram dados passam sempre por confirmação.
- **Voz (fase posterior):** transcrição local (Whisper), para registar treinos e eventos a falar. O áudio nunca sai do PC.

## 7. Motores e privacidade

| Área | Motor por omissão | O que pode sair do PC |
|---|---|---|
| Documentos | local (Ollama) | nada, salvo documentos marcados ☁️ |
| Treino | nuvem gratuita (Gemini), com local como alternativa | só um **resumo calculado pelo código** (números e tipos, sem nomes, sem texto livre) |
| Agenda | nuvem gratuita para planeamento, local para entrada em linguagem natural | só blocos de tempo e tipos, sem títulos, pessoas, locais ou notas |
| Sem internet, limite diário atingido ou nuvem desligada | local | nada |

**Regras de dados mínimos:** existe uma camada única (`minimizador`) por onde passa tudo o que vai à nuvem. Só aceita estruturas já reduzidas. Texto livre (notas, títulos) nunca a atravessa. Há um registo local do que foi enviado, para o utilizador auditar.

**Regras de custo zero:**
- Lista fechada de fornecedores gratuitos no código; não existe opção para um fornecedor pago.
- Só chaves de contas sem faturação associada.
- Contador diário interno: a app para antes do limite gratuito e passa a local.
- **A verificar antes de implementar:** os termos atuais da camada gratuita do Gemini (uso de dados para melhoria de produto, limites diários) e se existe forma de excluir pedidos do treino. O Grok fica de fora (API paga, créditos grátis ligados a partilha de dados).
- Outros fornecedores gratuitos só entram se passarem a avaliação e as mesmas regras.

**Modelo local:** a escolha (3B, 4B, 7B ou 8B) decide-se pela avaliação. Resultado parcial: ver secção 11.

## 8. Segurança

- Entrada com a palavra-passe do cofre; sessão com limite de inatividade (proposta: 30 min) e bloqueio manual. A chave só vive na memória do servidor.
- Acesso externo só por rede privada (Tailscale); HTTPS (necessário para PWA instalável e notificações).
- Pedidos autenticados em todas as rotas; proteção contra CSRF e limites de tentativas.
- Notificações com **conteúdo mínimo** ("Treino às 18h", nunca títulos sensíveis), porque o serviço de entrega de notificações do navegador é de terceiros.
- Texto vindo de documentos, e-mails ou ficheiros importados é sempre tratado como dados, nunca como instruções.
- Cópia de segurança cifrada exportável; teste de restauro.

## 9. Interface

**Princípios:** minimalista; uma ação principal por ecrã; tipografia cuidada; modo claro e escuro; movimento com sentido (transições entre ecrãs, entrada de listas, gráficos que se desenham, arrastar e largar com física suave) e **desligado com "reduzir movimento"**; teclado primeiro no PC (paleta Ctrl+K, pesquisa global); toque primeiro no telemóvel; contraste e foco visíveis (WCAG AA).

**Esboço do ecrã "Hoje" (telemóvel):**

```
┌───────────────────────────┐
│  Bom dia, António         │
│  Qui, 4 dez               │
│                           │
│  AGORA   10:00 Aula CSO   │
│  A SEGUIR 18:00 Treino    │
│          pernas · 55 min  │
│                           │
│  ⚠ Pernas há 7 semanas    │
│  📅 Entrega sexta (2 dias)│
│                           │
│  [ Falar / escrever…  ⌘K ]│
└───────────────────────────┘
 Hoje · Agenda · Treino · Docs
```

**Pilha técnica proposta (a fechar no plano):** React + TypeScript (Vite), biblioteca de animação para React, componentes acessíveis sem estilo imposto, gráficos SVG próprios ou biblioteca leve. FastAPI no servidor.

## 10. Fases e critério de conclusão

0. **Documentos:** terminar a avaliação e escolher modelo e pesquisa. *Feito quando:* há uma configuração local com cobertura próxima da do Gemini e tempo aceitável, ou uma decisão documentada sobre o compromisso.
1. **Plataforma:** FastAPI + PWA, login, cofre, Documentos migrado, nova UI, acesso pelo telemóvel por Tailscale. *Feito quando:* o utilizador conversa com os seus documentos no telemóvel e no PC.
2. **Agenda:** eventos, repetições, linguagem natural com confirmação, `.ics`. *Feito quando:* o utilizador regista a semana real e vê os lembretes no telemóvel.
3. **Treino:** importar CSV, painel, alertas, plano semanal sobre a Agenda. *Feito quando:* o export atual produz os alertas esperados (pernas, estagnação, pausas) e o plano respeita as janelas livres.
4. **Hoje e notificações.**
5. **Chat único** e voz local.

Cada fase termina com testes e demonstração antes da seguinte.

## 11. Estado da avaliação de modelos (Documentos), parcial

Conjunto: 8 perguntas sobre um PDF de 24 páginas; cobertura = pontos-chave presentes na resposta (medida grosseira). Resultados até agora:

| Configuração | Cobertura | Tempo médio |
|---|---|---|
| Gemini (7 de 8 perguntas) | ~96 % | 2–12 s |
| llama3.2 + nomic-embed-text | 66 % | 45 s |
| llama3.2 + bge-m3 | 61 % | 29 s |
| qwen3:4b + bge-m3 (5 de 8) | ~95 % | 170–340 s |

Leituras provisórias: trocar o embedding não melhorou o 3B (diferença dentro do ruído de 8 perguntas); o 4B responde bem mas **demorou minutos por resposta**, mesmo com o raciocínio pedido como desligado, o que tem de ser investigado (o limite de 2048 tokens sugere que gastou o orçamento a escrever). Nada disto está concluído.

## 12. Decisões minhas a confirmar

- PWA + FastAPI em vez de Streamlit.
- Agenda própria com subscrição `.ics` só de leitura, em vez de integrar Google Calendar.
- Nuvem gratuita (Gemini) só para Treino e planeamento da Agenda, com resumos calculados por código.
- Sessão com limite de inatividade de 30 min.
- Plano de treino com limites de progressão fixos no código.
- Mapa exercício → grupo muscular curado à mão.

## 13. Por verificar na fase 1 (riscos técnicos)

- HTTPS por Tailscale e instalação da PWA no telemóvel do utilizador (e no iOS, se aplicável: notificações exigem a app instalada no ecrã inicial).
- Subscrição `.ics` por rede privada no calendário nativo do telemóvel.
- Notificações Web Push e que conteúdo mínimo passa pelo serviço do navegador.
- Termos e limites atuais do Gemini gratuito.

## 14. Fica ao critério de quem constrói

Estrutura de pastas, nomes dos módulos e das rotas da API, escolha das bibliotecas de calendário, gráficos e animação, esquema exato dos registos no cofre, regras concretas de alertas (limiares), desenho visual detalhado dentro dos princípios da secção 9.
