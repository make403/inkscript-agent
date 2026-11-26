$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$sourceElectron = Join-Path $root "node_modules\.bin\electron.cmd"
$installedDirs = @()
if ($env:INKSCRIPT_INSTALL_DIR) {
  $installedDirs += $env:INKSCRIPT_INSTALL_DIR
}
$installedDirs += (Join-Path $env:LOCALAPPDATA "Programs\inkscript-studio")
$installedDirs += (Join-Path $env:ProgramFiles "InkScript 墨剧工坊")
if (${env:ProgramFiles(x86)}) {
  $installedDirs += (Join-Path ${env:ProgramFiles(x86)} "InkScript 墨剧工坊")
}

# 已安装到自定义目录时，从卸载登记信息或当前进程里取真实路径，不再写死盘符。
$uninstallRoots = @(
  "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
)
foreach ($registryRoot in $uninstallRoots) {
  $entry = Get-ItemProperty $registryRoot -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -match "^InkScript 墨剧工坊" } |
    Select-Object -First 1
  $location = if ($entry.InstallLocation) {
    [string]$entry.InstallLocation
  } elseif ($entry.DisplayIcon) {
    Split-Path -Parent ([string]$entry.DisplayIcon).Trim('"')
  } else {
    ""
  }
  if ($location -and (Test-Path -LiteralPath $location)) {
    $installedDirs += $location
    break
  }
}
$runningApp = Get-Process -ErrorAction SilentlyContinue |
  Where-Object { $_.Path -and $_.Path -match "InkScript 墨剧工坊.*\.exe$" } |
  Select-Object -First 1
if ($runningApp) {
  $installedDirs += (Split-Path -Parent $runningApp.Path)
}

$installedDirs = $installedDirs | Where-Object { $_ } | Select-Object -Unique
$installedApp = $null
foreach ($dir in $installedDirs) {
  if (Test-Path -LiteralPath $dir) {
    $candidate = Get-ChildItem -LiteralPath $dir -File -Filter "*.exe" |
      Sort-Object Length -Descending |
      Select-Object -First 1
    if ($candidate) {
      $installedApp = $candidate.FullName
      break
    }
  }
}
$launcher = if ($installedApp) { $installedApp } else { $sourceElectron }
$launcherMode = if ($installedApp) { "installed" } else { "source" }
$installedDir = if ($installedApp) { Split-Path -Parent $installedApp } else { "" }
$connectionConfigPath = Join-Path $env:APPDATA "inkscript-studio\server-connection.json"
$userDataDir = Join-Path $env:APPDATA "inkscript-studio"
$dataDir = Join-Path $userDataDir "data"
$logDir = Join-Path $root "logs"
$logPath = Join-Path $logDir "host-watchdog.log"
$maxLogBytes = 1MB

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
if ((Test-Path -LiteralPath $logPath) -and (Get-Item -LiteralPath $logPath).Length -gt $maxLogBytes) {
  Move-Item -LiteralPath $logPath -Destination "$logPath.old" -Force
}

function Write-WatchdogLog {
  param([string]$Message)
  $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
  Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

function Get-TokenFingerprint {
  param([string]$Token)
  if (-not $Token) {
    return ""
  }
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Token)
    $hash = $sha.ComputeHash($bytes)
    return (($hash | ForEach-Object { $_.ToString("x2") }) -join "").Substring(0, 12)
  } finally {
    $sha.Dispose()
  }
}

function Test-Health {
  param([int]$Port, [string]$Token)
  $script:lastHealthError = ""
  $script:authMismatch = $false
  if (-not $Token) {
    $script:lastHealthError = "token-missing"
    return $false
  }

  for ($attempt = 1; $attempt -le 3; $attempt += 1) {
    try {
      $response = Invoke-WebRequest `
        -Uri "http://127.0.0.1:$Port/api/health" `
        -Headers @{ "x-inkscript-token" = $Token } `
        -TimeoutSec 3 `
        -UseBasicParsing
      if ($response.StatusCode -eq 200) {
        return $true
      }
    } catch {
      $script:lastHealthError = $_.Exception.Message
      if ($_.Exception.Message -match "401|Unauthorized|未经授权") {
        $script:authMismatch = $true
      }
      if ($attempt -lt 3) {
        Start-Sleep -Seconds 2
      }
    }
  }

  return $false
}

$mutex = New-Object System.Threading.Mutex($false, "Global\InkScriptHostWatchdog")
if (-not $mutex.WaitOne(0)) {
  exit 0
}

try {
  $processMarkers = if ($installedDir) {
    @($installedDir)
  } else {
    @(
      (Join-Path $root "node_modules\electron\dist\electron.exe"),
      (Join-Path $root "node_modules\.bin\electron.cmd"),
      (Join-Path $root "server\index.mjs")
    )
  }
  $rootProcesses = Get-CimInstance Win32_Process | Where-Object {
    if ($_.ProcessId -eq $PID -or $_.Name -in @("powershell.exe", "pwsh.exe")) {
      return $false
    }
    $commandLine = $_.CommandLine
    return [bool]($commandLine -and ($processMarkers | Where-Object { $commandLine -like "*$_*" }))
  }
  $rootProcessIds = @($rootProcesses | ForEach-Object { [int]$_.ProcessId })
  $main = if ($rootProcessIds.Count -gt 0) {
    Get-Process -Id $rootProcessIds -ErrorAction SilentlyContinue | Where-Object {
      $_.MainWindowHandle -ne 0
    }
  }
  $healthy = $false
  $port = 43110
  $token = ""
  if (Test-Path -LiteralPath $connectionConfigPath) {
    try {
      $config = Get-Content -LiteralPath $connectionConfigPath -Raw | ConvertFrom-Json
      if ($config.port) {
        $port = [int]$config.port
      } else {
        $port = 43110
      }
      $token = [string]$config.token
    } catch {
      Write-WatchdogLog "WARN invalid connection config: $($_.Exception.Message)"
    }
  }
  $healthy = Test-Health -Port $port -Token $token

  if ($script:authMismatch) {
    Write-WatchdogLog "AUTH_MISMATCH config=$connectionConfigPath token=$((Get-TokenFingerprint $token)) pids=$($rootProcesses.ProcessId -join ',')"
    exit 0
  }

  if ($main -and $healthy) {
    Write-WatchdogLog "RUNNING main=$($main.Id -join ',') health=ok"
    exit 0
  }

  if ($healthy -and -not $main) {
    Write-WatchdogLog "RESTART reason=no-main health=ok"
  }

  $recentProcesses = $rootProcesses | Where-Object {
    $_.CreationDate -and ([datetime]$_.CreationDate) -gt (Get-Date).AddSeconds(-90)
  }
  if (-not $healthy -and $recentProcesses) {
    Write-WatchdogLog "WAITING reason=startup-grace health=false error=$script:lastHealthError config=$connectionConfigPath token=$((Get-TokenFingerprint $token)) pids=$($recentProcesses.ProcessId -join ',')"
    exit 0
  }

  $orphans = $rootProcesses | Where-Object {
    $_.Name -in @("electron.exe", "node.exe")
  }
  if ($orphans) {
    Write-WatchdogLog "CLEANUP pids=$($orphans.ProcessId -join ',')"
    $orphans | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
  }

  if (-not (Test-Path -LiteralPath $launcher)) {
    Write-WatchdogLog "ERROR launcher not found: $launcher"
    exit 1
  }

  $env:INKSCRIPT_DESKTOP_DATA_DIR = $dataDir
  if ($installedApp) {
    Start-Process -FilePath $launcher -WorkingDirectory $installedDir -WindowStyle Hidden
  } else {
    Start-Process -FilePath $launcher -ArgumentList ".", "--user-data-dir=$userDataDir" -WorkingDirectory $root -WindowStyle Hidden
  }
  Write-WatchdogLog "STARTED launcher=$launcherMode health_before=$healthy main_before=$([bool]$main)"
} catch {
  Write-WatchdogLog "ERROR $($_.Exception.Message)"
  exit 1
} finally {
  $mutex.ReleaseMutex()
  $mutex.Dispose()
}
