$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$watchdog = Join-Path $root "scripts\host-watchdog.ps1"
$taskUser = "$env:USERDOMAIN\$env:USERNAME"
$powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$watchdog`""

if (-not (Test-Path -LiteralPath $watchdog)) {
  throw "Watchdog script not found: $watchdog"
}

try {
  if (-not (Get-NetFirewallRule -DisplayName "InkScript 墨剧工坊局域网 43110" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule `
      -DisplayName "InkScript 墨剧工坊局域网 43110" `
      -Direction Inbound `
      -Action Allow `
      -Protocol TCP `
      -LocalPort 43110 `
      -Profile Any | Out-Null
  }
  if (-not (Get-NetFirewallRule -DisplayName "InkScript 墨剧工坊局域网发现 43111" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule `
      -DisplayName "InkScript 墨剧工坊局域网发现 43111" `
      -Direction Inbound `
      -Action Allow `
      -Protocol UDP `
      -LocalPort 43111 `
      -Profile Any | Out-Null
  }
} catch {
  Write-Warning "未能自动配置防火墙规则，请以管理员身份运行：$($_.Exception.Message)"
}

$action = New-ScheduledTaskAction -Execute $powershell -Argument $arguments
$principal = New-ScheduledTaskPrincipal -UserId $taskUser -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries `
  -StartWhenAvailable `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
  -MultipleInstances IgnoreNew

$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $taskUser
Register-ScheduledTask `
  -TaskName "InkScript-Autostart" `
  -Action $action `
  -Trigger $logonTrigger `
  -Principal $principal `
  -Settings $settings `
  -Description "Start InkScript after Windows logon." `
  -Force | Out-Null

$repeatTrigger = New-ScheduledTaskTrigger `
  -Once `
  -At (Get-Date).AddMinutes(1) `
  -RepetitionInterval (New-TimeSpan -Minutes 1) `
  -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask `
  -TaskName "InkScript-Watchdog-1min" `
  -Action $action `
  -Trigger $repeatTrigger `
  -Principal $principal `
  -Settings $settings `
  -Description "Check InkScript every minute and start it when stopped." `
  -Force | Out-Null

if (Get-ScheduledTask -TaskName "InkScript-Watchdog-30min" -ErrorAction SilentlyContinue) {
  Disable-ScheduledTask -TaskName "InkScript-Watchdog-30min" | Out-Null
}

Start-ScheduledTask -TaskName "InkScript-Watchdog-1min"
Write-Host "已创建：InkScript-Autostart"
Write-Host "已创建：InkScript-Watchdog-1min"
Write-Host "监控日志：$root\logs\host-watchdog.log"
