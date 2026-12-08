param(
    [switch]$FixPin,
    [string]$Root = $PSScriptRoot
)
$ErrorActionPreference = 'Stop'

Write-Host '=== SharePoint / OneDrive Sync Health Check ===' -ForegroundColor Cyan

$sourcesFile = Join-Path $Root 'output\excel-sources.json'
$finishingFile = Join-Path $Root 'output\finishing-source.json'
$paths = @{}

if (Test-Path -LiteralPath $sourcesFile) {
    $src = Get-Content -LiteralPath $sourcesFile -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($prop in $src.PSObject.Properties) {
        if ($prop.Value) { $paths[$prop.Name] = [string]$prop.Value }
    }
}
if (Test-Path -LiteralPath $finishingFile) {
    $fin = Get-Content -LiteralPath $finishingFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($fin.routingWorkbook) { $paths['routing'] = [string]$fin.routingWorkbook }
}

if ($paths.Count -eq 0) {
    Write-Host '[WARN] No configured workbooks found in output\excel-sources.json' -ForegroundColor Yellow
    exit 1
}

$folders = @{}
$issues = 0
foreach ($entry in $paths.GetEnumerator()) {
    $key = $entry.Key
    $file = $entry.Value
    if (-not (Test-Path -LiteralPath $file)) {
        Write-Host ("[FAIL] {0}: Missing file -> {1}" -f $key, $file) -ForegroundColor Red
        $issues++
        continue
    }
    $item = Get-Item -LiteralPath $file
    $folders[$item.DirectoryName] = $true
    $attrs = [int]$item.Attributes
    $isReparse = ($attrs -band 0x0400) -ne 0
    $isPinned = ($attrs -band 0x00080000) -ne 0
    if ($isReparse -and -not $isPinned) {
        if ($FixPin) {
            & attrib +P -U $file | Out-Null
            Write-Host ("[FIXED] {0}: Pinned Always keep on this device -> {1}" -f $key, $item.Name) -ForegroundColor Green
        } else {
            Write-Host ("[WARN] {0}: Cloud file is NOT pinned (run with -FixPin) -> {1}" -f $key, $item.Name) -ForegroundColor Yellow
            $issues++
        }
    } else {
        Write-Host ("[OK] {0}: {1} (Size={2} bytes, Updated={3})" -f $key, $item.Name, $item.Length, $item.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')) -ForegroundColor Green
    }
}

foreach ($dir in $folders.Keys) {
    $conflicts = Get-ChildItem -LiteralPath $dir -Filter '*.xlsx' -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match "(-Copy\b|-$env:COMPUTERNAME\b|-\s*Copy\b)"
    }
    foreach ($c in $conflicts) {
        Write-Host ("[WARN] Possible SharePoint/OneDrive conflict copy found: {0}" -f $c.FullName) -ForegroundColor Yellow
        $issues++
    }
}

$od = @(Get-Process -Name OneDrive -ErrorAction SilentlyContinue)
if ($od.Count -gt 0) {
    Write-Host ("[OK] OneDrive running (PID: {0})" -f (($od | ForEach-Object Id) -join ', ')) -ForegroundColor Green
} else {
    Write-Host '[WARN] OneDrive.exe is not running in this session' -ForegroundColor Yellow
    $issues++
}

$headlessExcel = @(Get-Process -Name EXCEL -ErrorAction SilentlyContinue | Where-Object {
    $_.MainWindowHandle -eq [IntPtr]::Zero -and [string]::IsNullOrEmpty($_.MainWindowTitle)
})
if ($headlessExcel.Count -gt 0) {
    Write-Host ("[WARN] Hidden headless EXCEL.EXE found (PID: {0})" -f (($headlessExcel | ForEach-Object Id) -join ', ')) -ForegroundColor Yellow
    $issues++
} else {
    Write-Host '[OK] No hidden headless EXCEL.EXE processes' -ForegroundColor Green
}

if ($issues -gt 0) {
    Write-Host ("Completed with {0} warning(s)." -f $issues) -ForegroundColor Yellow
    exit 2
}
Write-Host 'All SharePoint / OneDrive checks passed.' -ForegroundColor Green
exit 0
