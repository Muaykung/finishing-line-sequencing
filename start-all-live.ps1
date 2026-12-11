param(
    [switch]$TvMode,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'SilentlyContinue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-HttpReady([string]$url, [int]$timeoutSec = 2) {
    try {
        $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $timeoutSec
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500)
    } catch {
        return $false
    }
}

function Wait-ForUrl([string]$label, [string]$url, [int]$maxSec) {
    $deadline = (Get-Date).AddSeconds($maxSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-HttpReady $url 2) {
            Write-Host "  [OK] $label ready ($url)" -ForegroundColor Green
            return $true
        }
        Start-Sleep -Seconds 1
    }
    Write-Host "  [WARN] $label did not respond within ${maxSec}s ($url)" -ForegroundColor Yellow
    return $false
}

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  Finishing Line Sequencing - One-Click Live Startup" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# 1. SharePoint Co-Authoring Bridge (:4189)
if (Test-HttpReady 'http://127.0.0.1:4189/status' 2) {
    Write-Host "[1/3] SharePoint Bridge (:4189) is already running." -ForegroundColor Green
} else {
    Write-Host "[1/3] Starting SharePoint Co-Authoring Bridge (:4189)..." -ForegroundColor White
    Start-Process -FilePath 'powershell.exe' -ArgumentList @(
        '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass',
        '-File', (Join-Path $root 'open-sharepoint-live.ps1'), '-KeepAlive'
    ) -WorkingDirectory $root -WindowStyle Minimized
    $null = Wait-ForUrl 'SharePoint Bridge' 'http://127.0.0.1:4189/status' 45
}

# 2. Backend Record Service (:4182)
if (Test-HttpReady 'http://127.0.0.1:4182/api/finishing/settings' 3) {
    Write-Host "[2/3] Backend Service (:4182) is already running." -ForegroundColor Green
} else {
    Write-Host "[2/3] Starting Backend Service (:4182)..." -ForegroundColor White
    $pyExe = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path $pyExe)) { $pyExe = 'python' }
    Start-Process -FilePath $pyExe -ArgumentList @(
        (Join-Path $root 'record_service.py')
    ) -WorkingDirectory $root -WindowStyle Minimized
    $null = Wait-ForUrl 'Backend Service' 'http://127.0.0.1:4182/api/finishing/settings' 25
}

# 3. Frontend Web UI (:4190)
if (Test-HttpReady 'http://127.0.0.1:4190/' 2) {
    Write-Host "[3/3] Web UI (:4190) is already running." -ForegroundColor Green
} else {
    Write-Host "[3/3] Starting Web UI (:4190)..." -ForegroundColor White
    $uiDir = Join-Path $root 'frontend-v2'
    Start-Process -FilePath 'cmd.exe' -ArgumentList @(
        '/c', 'npm.cmd', 'run', 'dev'
    ) -WorkingDirectory $uiDir -WindowStyle Minimized
    $null = Wait-ForUrl 'Web UI' 'http://127.0.0.1:4190/' 25
}

$targetUrl = if ($TvMode) { 'http://127.0.0.1:4190/?lang=th&tv=1' } else { 'http://127.0.0.1:4190/?lang=th' }
Write-Host ""
Write-Host "System Ready -> $targetUrl" -ForegroundColor Cyan

if (-not $NoBrowser) {
    Start-Process $targetUrl
}
