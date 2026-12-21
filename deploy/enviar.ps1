# Envia o código para o servidor (Oracle) e reinicia-o. Corre no PC, na pasta do projeto.
#   .\deploy\enviar.ps1 -Servidor goat            (nome Tailscale ou IP)
#   .\deploy\enviar.ps1 -Servidor 1.2.3.4 -Chave $HOME\.ssh\oracle.key
param(
  [Parameter(Mandatory)][string]$Servidor,
  [string]$Utilizador = "ubuntu",
  [string]$Chave = ""
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$sshArgs = @("-o", "StrictHostKeyChecking=accept-new"); if ($Chave) { $sshArgs += @("-i", $Chave) }
$alvo = "$Utilizador@$Servidor"

Push-Location $raiz
try {
  if (git status --porcelain) { Write-Warning "Há alterações por commitar. O pacote leva só o que está no último commit (mais a interface compilada)." }
  Write-Host "→ A compilar a interface (o servidor não tem Node)"
  Push-Location web; npm run build; if ($LASTEXITCODE) { throw "A compilação da interface falhou." }; Pop-Location

  Write-Host "→ A preparar o pacote (só ficheiros versionados + interface compilada)"
  $stage = Join-Path $env:TEMP "personal-goat-stage"; $tgz = Join-Path $env:TEMP "personal-goat.tgz"
  if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
  New-Item -ItemType Directory $stage | Out-Null
  git archive --format=tar -o "$stage.tar" HEAD; if ($LASTEXITCODE) { throw "git archive falhou." }
  tar -xf "$stage.tar" -C $stage
  Copy-Item (Join-Path $raiz "web\dist") (Join-Path $stage "web\dist") -Recurse
  tar -czf $tgz -C $stage .
  Remove-Item "$stage.tar", $stage -Recurse -Force

  Write-Host "→ A enviar para $alvo"
  scp @sshArgs $tgz "${alvo}:/tmp/personal-goat.tgz"; if ($LASTEXITCODE) { throw "O envio falhou." }
  ssh @sshArgs $alvo "tar -xzf /tmp/personal-goat.tgz -C /opt/docuchat && rm /tmp/personal-goat.tgz && bash /opt/docuchat/deploy/atualizar.sh"
  if ($LASTEXITCODE) { throw "A atualização no servidor falhou." }
  Write-Host "Feito. O cofre ficou bloqueado: abre a app e volta a pôr a frase-passe."
} finally { Pop-Location }
