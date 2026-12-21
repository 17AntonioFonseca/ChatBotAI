# Copia o teu cofre (já cifrado) deste PC para o servidor. Faz-se UMA vez.
#   .\deploy\migrar-cofre.ps1 -Servidor goat
# Antes: pára o servidor local e remove o arranque automático (.\scripts\instalar-arranque.ps1 -Remover),
# para não ficares com dois cofres a divergir.
param(
  [Parameter(Mandatory)][string]$Servidor,
  [string]$Utilizador = "ubuntu",
  [string]$Chave = "",
  [switch]$Substituir
)
$ErrorActionPreference = "Stop"
$sshArgs = @("-o", "StrictHostKeyChecking=accept-new"); if ($Chave) { $sshArgs += @("-i", $Chave) }
$alvo = "$Utilizador@$Servidor"
$origem = if ($env:DOCUCHAT_HOME) { $env:DOCUCHAT_HOME } else { Join-Path $HOME ".docuchat" }

if (-not (Test-Path (Join-Path $origem "vault.json"))) { throw "Não encontrei um cofre em $origem." }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
  throw "O servidor local ainda está a correr (porta 8000). Pára-o primeiro, para a cópia ficar completa."
}

$existe = ssh @sshArgs $alvo "sudo test -f /var/lib/docuchat/cofre/vault.json && echo sim || echo nao"
if ($existe -match "sim" -and -not $Substituir) {
  throw "O servidor já tem um cofre. Para o substituir (fica uma cópia de segurança), junta -Substituir."
}

$tgz = Join-Path $env:TEMP "cofre.tgz"
tar -czf $tgz -C $origem .
Write-Host "→ A enviar o cofre cifrado ($([math]::Round((Get-Item $tgz).Length/1MB,1)) MB)"
scp @sshArgs $tgz "${alvo}:/tmp/cofre.tgz"; if ($LASTEXITCODE) { throw "O envio falhou." }
Remove-Item $tgz -Force

$passos = @(
  "set -e",
  "sudo systemctl stop docuchat 2>/dev/null || true",
  "if sudo test -f /var/lib/docuchat/cofre/vault.json; then sudo rm -rf /var/lib/docuchat/cofre.anterior; sudo mv /var/lib/docuchat/cofre /var/lib/docuchat/cofre.anterior; fi",
  "sudo install -d -o docuchat -g docuchat -m 700 /var/lib/docuchat/cofre",
  "sudo tar -xzf /tmp/cofre.tgz -C /var/lib/docuchat/cofre",
  "sudo chown -R docuchat:docuchat /var/lib/docuchat/cofre",
  "sudo chmod 700 /var/lib/docuchat/cofre",
  "rm /tmp/cofre.tgz",
  "sudo systemctl start docuchat"
)
ssh @sshArgs $alvo ($passos -join "; ")
if ($LASTEXITCODE) { throw "A instalação do cofre no servidor falhou." }
Write-Host "Feito. Abre a app pelo endereço do servidor e usa a tua frase-passe de sempre."
Write-Host "Depois de confirmares que está tudo lá, apaga a cópia antiga do PC se quiseres."
