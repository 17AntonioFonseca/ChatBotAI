# Cria uma tarefa que arranca o Docu Chat sempre que inicias sessão no Windows.
# Para remover: .\scripts\instalar-arranque.ps1 -Remover
param([switch]$Remover)
$nome = "DocuChat"
if ($Remover) { Unregister-ScheduledTask -TaskName $nome -Confirm:$false; "Removido."; exit 0 }
$script = Join-Path $PSScriptRoot "iniciar-docuchat.ps1"
$acao = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$gatilho = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$def = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Settings $def -Description "Docu Chat (servidor local)" -Force | Out-Null
"Tarefa '$nome' criada: o servidor arranca com o Windows."
