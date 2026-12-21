# Personal Goat num servidor sempre ligado (Oracle Cloud, gratuito)

Objetivo: a app (web e telemóvel) funcionar com o PC desligado. O servidor corre numa máquina gratuita da Oracle, só acessível pela tua rede privada Tailscale. O cofre continua cifrado com a tua frase-passe.

> Nota: estes scripts foram escritos e verificados quanto à sintaxe e às dependências (todas têm versão para Linux ARM), mas ainda não foram corridos numa máquina Oracle real. Se algum passo falhar, diz o erro e corrige-se.

## Parte 1 — Conta e máquina (tu, no site da Oracle)

1. Cria a conta em https://www.oracle.com/cloud/free/ . Pedem um cartão só para verificar a identidade; não é cobrado se ficares dentro dos limites gratuitos. Escolhe uma **região de origem europeia** (não se pode mudar depois).
2. **Compute → Instances → Create instance**:
   - Imagem: **Canonical Ubuntu 24.04** (versão ARM / aarch64).
   - Forma: **Ampere → VM.Standard.A1.Flex**, **2 OCPU e 12 GB** (é o limite mais baixo que a Oracle diz garantir).
   - Rede: aceita a rede nova por omissão, com IP público (só para a instalação inicial).
   - Chave SSH: gera no PC com `ssh-keygen -t ed25519 -f $HOME\.ssh\oracle` e cola o conteúdo de `oracle.pub`.
   - Disco: 50 GB chega.
   - Se disser "Out of capacity", tenta outro domínio de disponibilidade ou outra hora.
3. Guarda o **IP público** da instância.

## Parte 2 — Preparar o servidor (tu, no PowerShell, na pasta do projeto)

```powershell
scp -i $HOME\.ssh\oracle .\deploy\instalar-servidor.sh ubuntu@<IP>:~
ssh -i $HOME\.ssh\oracle ubuntu@<IP> "sudo bash instalar-servidor.sh"
```

Depois entra no servidor e instala o Tailscale (instalador oficial):

```powershell
ssh -i $HOME\.ssh\oracle ubuntu@<IP>
```
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --hostname=goat      # abre o link que aparece e entra com a mesma conta
sudo nano /etc/docuchat/env            # cola a chave do Gemini em GOOGLE_API_KEY=
exit
```

## Parte 3 — Enviar a app

Faz commit do que tiveres pendente (o pacote leva o último commit) e corre:

```powershell
.\deploy\enviar.ps1 -Servidor <IP> -Chave $HOME\.ssh\oracle
```

Depois, no servidor, expõe a app só à tua rede privada:

```powershell
ssh -i $HOME\.ssh\oracle ubuntu@<IP> "sudo tailscale serve --bg 8000"
```

O comando mostra o endereço `https://goat.<a-tua-rede>.ts.net`. Abre-o no PC: deve aparecer o ecrã de criar o cofre.

## Parte 4 — Passar o teu cofre atual

1. Pára o servidor local (o programa na porta 8000) e remove o arranque automático:
   ```powershell
   .\scripts\instalar-arranque.ps1 -Remover
   ```
2. Copia o cofre (já cifrado):
   ```powershell
   .\deploy\migrar-cofre.ps1 -Servidor goat
   ```
   (se o `goat` ainda não resolver, usa o IP e `-Chave`.)
3. Abre o endereço novo e usa a tua frase-passe de sempre.

## Parte 5 — No iPhone

O endereço mudou, por isso o iOS trata-o como outra app:
1. Remove o ícone antigo e abre o endereço novo no Safari, com o Tailscale ligado.
2. Partilhar → **Adicionar ao ecrã principal**.
3. Na Agenda aparece o cartão **Ativar lembretes** (só aparece enquanto não estiverem ativos). Toca nele.

## Parte 6 — Fechar o SSH à internet

Quando o acesso pelo Tailscale estiver a funcionar (`ssh ubuntu@goat` sem usar o IP público), na consola da Oracle remove a regra que permite a porta 22 a partir de `0.0.0.0/0` (**Networking → a tua rede → Security List**). Ficas sem nenhuma porta aberta à internet.

## Dia a dia

| Quero… | Comando |
| --- | --- |
| Atualizar a app | `git commit` e depois `.\deploy\enviar.ps1 -Servidor goat` |
| Cópia de segurança | `.\deploy\backup-cofre.ps1 -Servidor goat` (guarda em `~\Backups\personal-goat`, mantém as últimas 14) |
| Ver erros | `ssh ubuntu@goat "sudo journalctl -u docuchat -n 50 --no-pager"` |

Depois de cada atualização ou reinício do servidor, o cofre fica bloqueado: abre a app e põe a frase-passe. Enquanto estiver bloqueado, os lembretes não saem. Por omissão, o cofre só bloqueia sozinho após 7 dias sem uso (`DOCUCHAT_IDLE_SECONDS` em `/etc/docuchat/env`).

## Limites a conhecer

- A Oracle pode parar máquinas gratuitas que estejam quase sem uso durante 7 dias (menos de 20% de CPU). Se acontecer, o `enviar.ps1` e o `migrar-cofre.ps1` servem para montar tudo noutro sítio (outra conta, ou um aparelho teu em casa) em minutos.
- Os ficheiros privados (Ollama) só funcionam com um Ollama acessível. No servidor não está instalado; por agora, o chat sobre esses ficheiros fica indisponível.
