# Traz uma cópia do cofre do servidor para este PC (continua cifrado). Corre quando quiseres, por exemplo ao domingo.
#   .\deploy\backup-cofre.ps1 -Servidor goat -Destino D:\Backups\goat
param(
  [Parameter(Mandatory)][string]$Servidor,
  [string]$Destino = (Join-Path $HOME "Backups\personal-goat"),
  [string]$Utilizador = "ubuntu",
  [string]$Chave = "",
  [int]$Manter = 14
)
$ErrorActionPreference = "Stop"
$sshArgs = @("-o", "StrictHostKeyChecking=accept-new"); if ($Chave) { $sshArgs += @("-i", $Chave) }
$alvo = "$Utilizador@$Servidor"
New-Item -ItemType Directory -Force $Destino | Out-Null
$ficheiro = Join-Path $Destino ("cofre-{0:yyyyMMdd-HHmm}.tgz" -f (Get-Date))

ssh @sshArgs $alvo "sudo tar -czf /tmp/cofre-backup.tgz -C /var/lib/docuchat cofre && sudo chown $Utilizador /tmp/cofre-backup.tgz"
if ($LASTEXITCODE) { throw "Não consegui criar a cópia no servidor." }
scp @sshArgs "${alvo}:/tmp/cofre-backup.tgz" $ficheiro; if ($LASTEXITCODE) { throw "Não consegui trazer a cópia." }
ssh @sshArgs $alvo "rm -f /tmp/cofre-backup.tgz"

Get-ChildItem $Destino -Filter "cofre-*.tgz" | Sort-Object LastWriteTime -Descending | Select-Object -Skip $Manter | Remove-Item -Force
Write-Host "Cópia guardada em $ficheiro"
