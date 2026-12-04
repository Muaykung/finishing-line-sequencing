param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$trolleyRoot = $PSScriptRoot
$trolleyLogFolder = Join-Path $trolleyRoot 'output\operations\logs'
$null = New-Item -ItemType Directory -Path $trolleyLogFolder -Force
$trolleyRunId = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID
$trolleyLog = Join-Path $trolleyLogFolder ('startup-' + $trolleyRunId + '.log')
$trolleyMutex = New-Object System.Threading.Mutex($false, 'Local\TrolleyTrackingPilot-Launcher')
$trolleyAcquired = $false
function Write-TrolleyLog([string]$Message) {
 Add-Content -LiteralPath $trolleyLog -Value ((Get-Date -Format o) + ' ' + $Message)
}
function Test-TrolleyEndpoint([int]$Port, [string]$Path, [string]$Kind) {
 try {
  if ($Kind -eq 'web') {
   $trolleyPage = Invoke-WebRequest ('http://127.0.0.1:' + $Port + $Path) -UseBasicParsing -TimeoutSec 2
   return $trolleyPage.StatusCode -eq 200 -and $trolleyPage.Content -match 'Finishing line Sequencing|Trolley Studio'
  }
  $trolleyData = Invoke-RestMethod ('http://127.0.0.1:' + $Port + $Path) -TimeoutSec 2
  if ($Kind -eq 'records') { return $trolleyData.storage -eq 'sqlserver' }
  return $false
 } catch { return $false }
}
function Ensure-TrolleyService([int]$Port,[string]$Path,[string]$Kind,[scriptblock]$Launch) {
 if (Test-TrolleyEndpoint $Port $Path $Kind) { Write-TrolleyLog ($Kind + ': reused healthy service'); return }
 $trolleyListener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
 if (-not $trolleyListener) { Write-TrolleyLog ($Kind + ': starting'); & $Launch }
 else { Write-TrolleyLog ($Kind + ': port in use; waiting without starting a duplicate') }
 $trolleyDeadline = (Get-Date).AddSeconds(35)
 do {
  if (Test-TrolleyEndpoint $Port $Path $Kind) { Write-TrolleyLog ($Kind + ': ready'); return }
  Start-Sleep -Milliseconds 400
 } while ((Get-Date) -lt $trolleyDeadline)
 throw ($Kind + ' did not become ready on port ' + $Port + '. Existing processes were not stopped. See ' + $trolleyLogFolder)
}
try {
 try { $trolleyAcquired = $trolleyMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $trolleyAcquired = $true }
 if (-not $trolleyAcquired) { Write-TrolleyLog 'Another launcher is already starting the app.'; return }
 $trolleyPython = Join-Path $trolleyRoot '.venv\Scripts\pythonw.exe'
 Ensure-TrolleyService 4182 '/api/parking' 'records' {
  Start-Process -FilePath $trolleyPython -ArgumentList ('"' + (Join-Path $trolleyRoot 'record_service.py') + '"') -WorkingDirectory $trolleyRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.out.log')) -RedirectStandardError (Join-Path $trolleyLogFolder ('records-' + $trolleyRunId + '.err.log'))
 }
 Ensure-TrolleyService 4180 '/' 'web' {
  $trolleyNode = (Get-Command node.exe -ErrorAction Stop).Source
  $trolleyVite = Join-Path $trolleyRoot 'demo-3d\node_modules\vite\bin\vite.js'
  Start-Process -FilePath $trolleyNode -ArgumentList ('"' + $trolleyVite + '" --host 127.0.0.1 --port 4180 --strictPort') -WorkingDirectory (Join-Path $trolleyRoot 'demo-3d') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $trolleyLogFolder ('web-' + $trolleyRunId + '.out.log')) -RedirectStandardError (Join-Path $trolleyLogFolder ('web-' + $trolleyRunId + '.err.log'))
 }
 @{ status='ready'; checkedAt=(Get-Date -Format o); database='Microsoft SQL Server'; log=$trolleyLog } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $trolleyRoot 'output\operations\startup-status.json') -Encoding UTF8
 Write-TrolleyLog 'All services ready.'
 if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:4180/' }
} catch {
 Write-TrolleyLog ('FAILED: ' + $_.Exception.Message)
 @{ status='failed'; checkedAt=(Get-Date -Format o); error=$_.Exception.Message; log=$trolleyLog } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $trolleyRoot 'output\operations\startup-status.json') -Encoding UTF8
 Write-Error $_
 exit 1
} finally {
 if ($trolleyAcquired) { $trolleyMutex.ReleaseMutex() }
 $trolleyMutex.Dispose()
}
