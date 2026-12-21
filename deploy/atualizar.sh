#!/usr/bin/env bash
# Corre no servidor, depois de o código chegar a /opt/docuchat (o enviar.ps1 faz isto por ti).
set -euo pipefail
cd /opt/docuchat

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements-server.txt

sudo install -m 644 deploy/docuchat.service /etc/systemd/system/docuchat.service
sudo systemctl daemon-reload
sudo systemctl enable docuchat >/dev/null 2>&1
sudo systemctl restart docuchat   # o cofre fica bloqueado: volta a pôr a frase-passe

sleep 3
if curl -fsS http://127.0.0.1:8000/api/auth/status >/dev/null; then
  echo "Servidor a funcionar."
else
  echo "O servidor não respondeu. Vê:  sudo journalctl -u docuchat -n 50 --no-pager"; exit 1
fi
