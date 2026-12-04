param([switch]$TestRestore)
$ErrorActionPreference = 'Stop'
$trolleyRoot = $PSScriptRoot
$trolleyFolder = Join-Path $trolleyRoot 'output\operations\logs'
$null = New-Item -ItemType Directory -Path $trolleyFolder -Force
$trolleyLog = Join-Path $trolleyFolder ('backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $PID + '.log')
$trolleyMutex = New-Object System.Threading.Mutex($false, 'Local\TrolleyTrackingPilot-Backup')
$trolleyAcquired = $false
try {
 try { $trolleyAcquired = $trolleyMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $trolleyAcquired = $true }
 if (-not $trolleyAcquired) { 'Another backup is already running.'; exit 0 }
 $trolleyArguments = @((Join-Path $trolleyRoot 'maintenance.py'), 'backup')
 if ($TestRestore) { $trolleyArguments += '--test-restore' }
 & (Join-Path $trolleyRoot '.venv\Scripts\python.exe') @trolleyArguments *> $trolleyLog
 if ($LASTEXITCODE -ne 0) { throw ('Backup failed. See ' + $trolleyLog) }
 Write-Output ('Verified backup complete. Status: ' + (Join-Path $trolleyRoot 'output\operations\backup-status.json'))
} catch {
 Add-Content -LiteralPath $trolleyLog -Value $_.Exception.Message
 Write-Error $_
 exit 1
} finally {
 if ($trolleyAcquired) { $trolleyMutex.ReleaseMutex() }
 $trolleyMutex.Dispose()
}
