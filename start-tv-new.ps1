param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$trolleyRoot = $PSScriptRoot
$trolleyLogFolder = Join-Path $trolleyRoot 'output\operations\logs'
$null = New-Item -ItemType Directory -Path $trolleyLogFolder -Force
$trolleyRunId = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID

function Test-Endpoint([string]$HostAddr, [int]$Port, [string]$Path, [string]$Kind) {
  try {
    $url = 'http://' + $HostAddr + ':' + $Port + $Path
    if ($Kind -eq 'web') {
      $page = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2
      return $page.StatusCode -eq 200
    }
    $data = Invoke-RestMethod $url -TimeoutSec 2
    if ($Kind -eq 'tv') {
      return $data.service -eq 'trolley-tv'
    }
    return $data.storage -eq 'sqlserver'
  } catch { return $false }
}

function Ensure-Service([string]$HostAddr, [int]$Port, [string]$Path, [string]$Kind, [scriptblock]$Launch) {
  if (Test-Endpoint $HostAddr $Port $Path $Kind) { return }
  $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  if (-not $listener) { & $Launch }
  $deadline = (Get-Date).AddSeconds(35)
  do {
    if (Test-Endpoint $HostAddr $Port $Path $Kind) { return }
    Start-Sleep -Milliseconds 400
  } while ((Get-Date) -lt $deadline)
  throw ($Kind + ' did not become ready on ' + $HostAddr + ':' + $Port)
}

$trolleyPython = Join-Path $trolleyRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $trolleyPython)) {
  $trolleyPython = Join-Path $trolleyRoot '.venv\Scripts\python.exe'
}

# 1. Backend Records API (:4182)
Ensure-Service '127.0.0.1' 4182 '/api/parking' 'records' {
  Start-Process -FilePath $trolleyPython `
    -ArgumentList ('"' + (Join-Path $trolleyRoot 'record_service.py') + '"') `
    -WorkingDirectory $trolleyRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.out.log')) `
    -RedirectStandardError (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.err.log'))
}

# 2. Modern Main Dashboard frontend-v2 (:4190)
Ensure-Service '127.0.0.1' 4190 '/' 'web' {
  $trolleyNode = (Get-Command node.exe -ErrorAction Stop).Source
  $trolleyVite = Join-Path $trolleyRoot 'frontend-v2\node_modules\vite\bin\vite.js'
  Start-Process -FilePath $trolleyNode `
    -ArgumentList ('"' + $trolleyVite + '" --host 127.0.0.1 --port 4190 --strictPort') `
    -WorkingDirectory (Join-Path $trolleyRoot 'frontend-v2') `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $trolleyLogFolder ('ui-new-' + $trolleyRunId + '.out.log')) `
    -RedirectStandardError (Join-Path $trolleyLogFolder ('ui-new-' + $trolleyRunId + '.err.log'))
}

# 3. Ensure frontend-v2/dist is built before starting TV Gateway
$distIndex = Join-Path $trolleyRoot 'frontend-v2\dist\index.html'
if (-not (Test-Path $distIndex)) {
  & npm.cmd --prefix (Join-Path $trolleyRoot 'frontend-v2') run build
  if ($LASTEXITCODE -ne 0) { throw 'Failed to build frontend-v2/dist' }
}

# 4. Read configured TV bind/port (defaults to 127.0.0.1:4185)
$tvBind = '127.0.0.1'
$tvPort = 4185
$tvConfigPath = Join-Path $trolleyRoot 'output\tv-host.json'
if (Test-Path $tvConfigPath) {
  try {
    $tvCfg = Get-Content -LiteralPath $tvConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($tvCfg.bind) { $tvBind = [string]$tvCfg.bind }
    if ($tvCfg.port) { $tvPort = [int]$tvCfg.port }
  } catch { }
}

# 5. Read-Only TV Gateway serving frontend-v2/dist (:4185)
Ensure-Service $tvBind $tvPort '/tv/health' 'tv' {
  Start-Process -FilePath $trolleyPython `
    -ArgumentList ('"' + (Join-Path $trolleyRoot 'tv_server.py') + '" --dist frontend-v2/dist') `
    -WorkingDirectory $trolleyRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $trolleyLogFolder ('tv-new-' + $trolleyRunId + '.out.log')) `
    -RedirectStandardError (Join-Path $trolleyLogFolder ('tv-new-' + $trolleyRunId + '.err.log'))
}

Write-Host 'All Trolley Tracking services are ready:'
Write-Host '  - Backend API  : http://127.0.0.1:4182'
Write-Host '  - Main Web UI  : http://127.0.0.1:4190/'
Write-Host ('  - TV Gateway   : http://' + $tvBind + ':' + $tvPort + '/?lang=th')

if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:4190/' }
