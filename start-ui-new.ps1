param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$trolleyRoot = $PSScriptRoot
$trolleyLogFolder = Join-Path $trolleyRoot 'output\operations\logs'
$null = New-Item -ItemType Directory -Path $trolleyLogFolder -Force
$trolleyRunId = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID

function Test-Endpoint([int]$Port, [string]$Path, [string]$Kind) {
  try {
    if ($Kind -eq 'web') {
      $page = Invoke-WebRequest ('http://127.0.0.1:' + $Port + $Path) -UseBasicParsing -TimeoutSec 2
      return $page.StatusCode -eq 200
    }
    $data = Invoke-RestMethod ('http://127.0.0.1:' + $Port + $Path) -TimeoutSec 2
    return $data.storage -eq 'sqlserver'
  } catch { return $false }
}

function Ensure-Service([int]$Port, [string]$Path, [string]$Kind, [scriptblock]$Launch) {
  if (Test-Endpoint $Port $Path $Kind) { return }
  $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  if (-not $listener) { & $Launch }
  $deadline = (Get-Date).AddSeconds(35)
  do {
    if (Test-Endpoint $Port $Path $Kind) { return }
    Start-Sleep -Milliseconds 400
  } while ((Get-Date) -lt $deadline)
  throw ($Kind + ' did not become ready on port ' + $Port)
}

$trolleyPython = Join-Path $trolleyRoot '.venv\Scripts\pythonw.exe'
Ensure-Service 4182 '/api/parking' 'records' {
  Start-Process -FilePath $trolleyPython -ArgumentList ('"' + (Join-Path $trolleyRoot 'record_service.py') + '"') -WorkingDirectory $trolleyRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.out.log')) -RedirectStandardError (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.err.log'))
}

Ensure-Service 4190 '/' 'web' {
  $trolleyNode = (Get-Command node.exe -ErrorAction Stop).Source
  $trolleyVite = Join-Path $trolleyRoot 'frontend-v2\node_modules\vite\bin\vite.js'
  Start-Process -FilePath $trolleyNode -ArgumentList ('"' + $trolleyVite + '" --host 127.0.0.1 --port 4190 --strictPort') -WorkingDirectory (Join-Path $trolleyRoot 'frontend-v2') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $trolleyLogFolder ('ui-new-' + $trolleyRunId + '.out.log')) -RedirectStandardError (Join-Path $trolleyLogFolder ('ui-new-' + $trolleyRunId + '.err.log'))
}

if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:4190/' }
