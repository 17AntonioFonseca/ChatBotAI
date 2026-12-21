#!/usr/bin/env bash
# Prepara um servidor Ubuntu (ARM ou x86) para correr o Personal Goat.
# Corre UMA vez, a partir da tua conta (a que tem sudo):  sudo bash instalar-servidor.sh
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Corre com sudo: sudo bash $0"; exit 1; }
DONO="${SUDO_USER:-ubuntu}"   # quem vai enviar o código (não é o utilizador do serviço)

echo "→ Pacotes"
apt-get update -y
DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip unattended-upgrades

echo "→ Utilizador do serviço e pastas"
id docuchat >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/docuchat --shell /usr/sbin/nologin docuchat
install -d -o docuchat -g docuchat -m 700 /var/lib/docuchat
install -d -o docuchat -g docuchat -m 700 /var/lib/docuchat/cofre
install -d -o "$DONO" -g "$DONO" -m 755 /opt/docuchat
install -d -o root -g docuchat -m 750 /etc/docuchat

if [ ! -f /etc/docuchat/env ]; then
  echo "→ Ficheiro de configuração (a chave do Gemini preenches tu, a seguir)"
  cat > /etc/docuchat/env <<'ENV'
# Configuração do Personal Goat. Só o root e o serviço conseguem ler este ficheiro.
DOCUCHAT_HOME=/var/lib/docuchat/cofre
GOOGLE_API_KEY=
# Quanto tempo o cofre fica aberto sem atividade (segundos). Os lembretes só saem com o cofre aberto.
DOCUCHAT_IDLE_SECONDS=604800
DOCUCHAT_PUSH_SUBJECT=mailto:docuchat@example.com
ENV
  chown root:docuchat /etc/docuchat/env && chmod 640 /etc/docuchat/env
fi

echo "→ Atualizações de segurança automáticas"
dpkg-reconfigure -f noninteractive unattended-upgrades || true

# As imagens Ubuntu da Oracle trazem regras de firewall que rejeitam tudo menos o SSH.
# Aceita o tráfego que chega pela rede privada Tailscale (não abre nada à internet).
if command -v iptables >/dev/null 2>&1; then
  iptables -C INPUT -i tailscale0 -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i tailscale0 -j ACCEPT
  command -v netfilter-persistent >/dev/null 2>&1 && netfilter-persistent save || true
fi

echo
echo "Pronto. Seguinte:"
echo "  1) sudo nano /etc/docuchat/env     (cola a chave do Gemini em GOOGLE_API_KEY=)"
echo "  2) no PC: .\\deploy\\enviar.ps1 -Servidor <nome-ou-ip>"
