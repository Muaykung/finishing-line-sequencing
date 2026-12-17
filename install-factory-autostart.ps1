param(
    [switch]$Uninstall,
    [switch]$SkipPowerConfig
)

$ErrorActionPreference = 'Stop'
$taskName = 'TrolleyTracking-FinishingLineSequencing-AutoStart'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $root 'start-all-live.ps1'

Write-Host '=============================================================' -ForegroundColor Cyan
Write-Host '  Finishing Line Sequencing - Factory PC Auto-Start Setup' -ForegroundColor Cyan
Write-Host '=============================================================' -ForegroundColor Cyan

if ($Uninstall) {
    $existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Host "[OK] Removed Scheduled Task: $taskName" -ForegroundColor Green
    } else {
        Write-Host "[INFO] Scheduled Task not found: $taskName" -ForegroundColor Yellow
    }
    exit 0
}

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Missing launcher script: $launcher"
}

$currentUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$actionArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -NoBrowser"
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $actionArgs -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -AtLogOn -User $currentUser
$trigger.Delay = 'PT15S'

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew

$principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description 'Auto-starts Finishing line Sequencing (SharePoint Bridge :4189, API :4182, Web UI :4190, TV Gateway :4185) at Windows logon.' `
    -Force | Out-Null

Write-Host "[OK] Registered Scheduled Task: $taskName" -ForegroundColor Green
Write-Host "     User   : $currentUser"
Write-Host "     Trigger: At Windows logon (+15s delay)"
Write-Host "     Script : $launcher -NoBrowser"

if (-not $SkipPowerConfig) {
    try {
        & powercfg /change standby-timeout-ac 0 | Out-Null
        & powercfg /change hibernate-timeout-ac 0 | Out-Null
        Write-Host '[OK] Power settings updated: AC Sleep = Never, AC Hibernate = Never' -ForegroundColor Green
    } catch {
        Write-Host '[WARN] Could not update powercfg (set Sleep = Never manually in Windows Settings)' -ForegroundColor Yellow
    }
}

$tvCfgFile = Join-Path $root 'output\tv-host.json'
if (Test-Path -LiteralPath $tvCfgFile) {
    try {
        $tvCfg = Get-Content -LiteralPath $tvCfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $tvUrl = "http://$($tvCfg.bind):$($tvCfg.port)/?lang=th"
        Write-Host ""
        Write-Host "Mini PC TV Kiosk URL -> $tvUrl" -ForegroundColor Cyan
        Write-Host "Edge Kiosk Command   -> msedge.exe --kiosk `"$tvUrl`" --edge-kiosk-type=fullscreen" -ForegroundColor Gray
    } catch {}
}

Write-Host ""
Write-Host 'Factory PC auto-start setup complete. Reboot or log off/on to verify.' -ForegroundColor Green
