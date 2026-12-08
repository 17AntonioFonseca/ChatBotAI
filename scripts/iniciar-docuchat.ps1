# Arranca o servidor do Docu Chat em segundo plano (só neste PC; o Tailscale expõe-no ao telemóvel com HTTPS).
$raiz = Split-Path -Parent $PSScriptRoot
$py = Join-Path $raiz ".venv\Scripts\python.exe"
$log = Join-Path $raiz "server.log"
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { exit 0 }  # já está a correr
Start-Process -FilePath $py -ArgumentList "-m", "server", "--port", "8000" -WorkingDirectory $raiz -WindowStyle Hidden -RedirectStandardError $log
