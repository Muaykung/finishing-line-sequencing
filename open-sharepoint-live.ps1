# Persistent SharePoint Co-Authoring Excel Host & Ultra-Fast Bridge (127.0.0.1:4189).
# Compiles Win32 window finder ONCE, keeps 02 & 04 open in Microsoft 365 Excel Desktop (AutoSave ON),
# snapshots live tail rows to output/live-coauthor-cache.json every ~2 seconds (~50ms per tick),
# and serves POST http://127.0.0.1:4189/write-m for instant (~80ms) Co-Authoring Column M writes!
param(
    [switch]$KeepAlive,
    [switch]$IncludeGrind,
    [int]$Port = 4189
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$baseUrl = 'https://ubru365.sharepoint.com/sites/FinishinglineSequencing/Shared%20Documents'
$files = @(
    @{ name = '02.Scan_WO_Moulding_2026.xlsx'; sheets = @('Scan Mould'); tailSpan = 200; waitSec = 6 },
    @{ name = '04.Scan_WO_PAINT_2026.xlsx'; sheets = @('PAINT IAM'); tailSpan = 500; waitSec = 6 },
    @{ name = '03.Scan_WO_GRIND_2026.xlsx'; sheets = @('COMEC OE', 'COMEC IAM'); tailSpan = 350; waitSec = 25 }
)

$outputDir = Join-Path $PSScriptRoot 'output'
$null = New-Item -ItemType Directory -Path $outputDir -Force
$cacheFile = Join-Path $outputDir 'live-coauthor-cache.json'
$sourcesFile = Join-Path $outputDir 'excel-sources.json'

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class CoAuthorExcelFinder {
    private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)] private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)] private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);
    [DllImport("oleacc.dll")] private static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint dwId, ref Guid riid, [MarshalAs(UnmanagedType.IDispatch)] out object ppvObject);

    public static List<object> GetExcelWindows() {
        var wins = new List<object>();
        Guid iid = new Guid("00020400-0000-0000-C000-000000000046");
        EnumWindows((hWnd, lParam) => {
            var sb = new StringBuilder(64);
            GetClassName(hWnd, sb, sb.Capacity);
            if (sb.ToString() == "XLMAIN") {
                IntPtr desk = FindWindowEx(hWnd, IntPtr.Zero, "XLDESK", null);
                if (desk != IntPtr.Zero) {
                    IntPtr excel7 = FindWindowEx(desk, IntPtr.Zero, "EXCEL7", null);
                    if (excel7 != IntPtr.Zero) {
                        object winObj;
                        int hr = AccessibleObjectFromWindow(excel7, 0xFFFFFFF0, ref iid, out winObj);
                        if (hr == 0 && winObj != null) { wins.Add(winObj); }
                    }
                }
            }
            return true;
        }, IntPtr.Zero);
        return wins;
    }
}
"@ -Language CSharp

function Cell-Text($val) {
    if ($null -eq $val) { return '' }
    if ($val -is [bool]) { return $(if ($val) { 'TRUE' } else { 'FALSE' }) }
    return [Convert]::ToString($val, [Globalization.CultureInfo]::InvariantCulture).Trim()
}

function Get-OpenWorkbooksMap {
    $map = @{}
    $seen = @{}
    try {
        foreach ($w in [CoAuthorExcelFinder]::GetExcelWindows()) {
            try {
                $app = $w.Application
                if ($null -eq $app) { continue }
                $h = [string]$app.Hwnd
                if ($seen.ContainsKey($h)) { continue }
                $seen[$h] = $true
                foreach ($wb in $app.Workbooks) {
                    $nm = [string]$wb.Name
                    $auto = $false
                    try { $auto = [bool]$wb.AutoSaveOn } catch {}
                    $fn = [string]$wb.FullName
                    if ((-not $auto) -and $fn.ToLowerInvariant().StartsWith('https://') -and (-not [bool]$wb.ReadOnly)) {
                        try { $wb.AutoSaveOn = $true; $auto = [bool]$wb.AutoSaveOn } catch {}
                    }
                    if ($auto -or $fn.ToLowerInvariant().StartsWith('https://')) {
                        $map[$nm.ToLowerInvariant()] = @{ wb = $wb; name = $nm; fullName = $fn; autoSaveOn = $auto; readOnly = [bool]$wb.ReadOnly }
                    }
                }
            } catch {}
        }
    } catch {}
    return $map
}

function Ensure-WorkbooksOpen {
    $map = Get-OpenWorkbooksMap
    $launched = $false
    foreach ($f in $files) {
        $key = $f.name.ToLowerInvariant()
        if ($map.ContainsKey($key)) { continue }
        if (-not $launched -and $map.Count -eq 0) {
            Get-Process EXCEL -ErrorAction SilentlyContinue | Where-Object { [string]::IsNullOrEmpty($_.MainWindowTitle) } | Stop-Process -Force -ErrorAction SilentlyContinue
        }
        $url = "ms-excel:ofe|u|$baseUrl/$($f.name)"
        Write-Host "[OPEN] Launching SharePoint Co-Authoring: $($f.name)" -ForegroundColor Cyan
        Start-Process $url
        $launched = $true
        $wait = if ($f.waitSec) { [int]$f.waitSec } else { 6 }
        Start-Sleep -Seconds $wait
    }
    if ($launched) {
        Start-Sleep -Seconds 3
        $map = Get-OpenWorkbooksMap
        foreach ($entry in $map.Values) {
            try { $entry.wb.Application.WindowState = -4140 } catch {}
            break
        }
    }
    return $map
}

# Find the tail start row once for big sheets (Scan Mould) by scanning backwards from UsedRange or using 18080 floor
$sheetStartRows = @{
    '02.scan_wo_moulding_2026.xlsx|Scan Mould' = 18080
    '04.scan_wo_paint_2026.xlsx|PAINT IAM' = 2
    '03.scan_wo_grind_2026.xlsx|COMEC OE' = 27650
    '03.scan_wo_grind_2026.xlsx|COMEC IAM' = 29730
}

$script:dbWoLoaded = $false
$script:knownDbWos = New-Object 'System.Collections.Generic.Dictionary[string,int]'
$script:synced02Sigs = New-Object 'System.Collections.Generic.HashSet[string]'
$script:dbWoLastRow = 1

function Ensure-DatabaseWoIndex($map) {
    if ($script:dbWoLoaded) { return $true }
    $k03 = '03.scan_wo_grind_2026.xlsx'
    if (-not $map.ContainsKey($k03)) { return $false }
    $wb03 = $map[$k03].wb
    try {
        $ws = $wb03.Worksheets.Item('Database WO')
        $used = $ws.UsedRange
        $last = [int]($used.Row + $used.Rows.Count - 1)
        if ($last -lt 1) { $last = 1 }
        $vals = $ws.Range("A1:A${last}").Value2
        $realLast = 1
        for ($i = 1; $i -le $last; $i++) {
            $v = if ($last -eq 1) { $vals } else { $vals[$i, 1] }
            $txt = Cell-Text $v
            if ($txt -ne '') {
                $realLast = $i
                # VLOOKUP always matches the FIRST occurrence of WO from top to bottom
                if ($txt -match '^60\d{7}$' -and -not $script:knownDbWos.ContainsKey($txt)) {
                    $script:knownDbWos[$txt] = $i
                }
            }
        }
        $script:dbWoLastRow = $realLast
        $script:dbWoLoaded = $true
        Write-Host "[DB-WO SYNC] Indexed $($script:knownDbWos.Count) unique WOs in Database WO (lastRow=$realLast)" -ForegroundColor Cyan
        return $true
    } catch {
        return $false
    }
}

function Sync-DatabaseWoFrom02($map, $tail02Rows) {
    if (-not $tail02Rows -or $tail02Rows.Count -eq 0) { return }
    $k03 = '03.scan_wo_grind_2026.xlsx'
    if (-not $map.ContainsKey($k03) -or $map[$k03].readOnly) { return }
    if (-not (Ensure-DatabaseWoIndex $map)) { return }
    $toSync = @()
    foreach ($r in $tail02Rows) {
        # Only sync live rows (18095+) so we never overwrite historical 2026 rows
        if ([int]$r.row -lt 18095) { continue }
        $c = $r.cells
        $wo = [string]$c['E'].value
        $mat = [string]$c['C'].value
        $qty = [string]$c['D'].value
        $desc = [string]$c['F'].value
        if ($wo -match '^60\d{7}$' -and $mat -match '^220\d{6}$' -and $qty -match '^\d+(\.\d+)?$') {
            $sig = "$wo|$mat|$desc|$qty"
            if (-not $script:synced02Sigs.Contains($sig)) {
                $toSync += @{ wo = $wo; mat = $mat; desc = $desc; qty = $qty; sig = $sig }
            }
        }
    }
    if ($toSync.Count -eq 0) { return }
    try {
        $ws = $map[$k03].wb.Worksheets.Item('Database WO')
        $today = (Get-Date).ToString('dd.MM.yyyy')
        foreach ($m in $toSync) {
            if ($script:knownDbWos.ContainsKey($m.wo)) {
                $rn = $script:knownDbWos[$m.wo]
                $cur = $ws.Range("B${rn}:E${rn}").Value2
                $curMat = Cell-Text $cur[1, 1]
                $curDesc = Cell-Text $cur[1, 2]
                $curQty = Cell-Text $cur[1, 4]
                $needMat = ($curMat -ne [string]$m.mat)
                $needDesc = ($m.desc -and ($curDesc -cne [string]$m.desc))
                $needQty = ($curQty -ne [string]$m.qty)
                if ($needMat -or $needDesc -or $needQty) {
                    $updArr = New-Object 'object[,]' 1, 4
                    $updArr[0, 0] = if ($needMat) { [double]$m.mat } else { $cur[1, 1] }
                    $updArr[0, 1] = if ($needDesc) { [string]$m.desc } else { $cur[1, 2] }
                    $updArr[0, 2] = if ($cur[1, 3]) { $cur[1, 3] } else { $today }
                    $updArr[0, 3] = if ($needQty) { [double]$m.qty } else { $cur[1, 4] }
                    $ws.Range("B${rn}:E${rn}").Value2 = $updArr
                    Write-Host "[DB-WO SYNC] Updated WO $($m.wo) (Desc=$($m.desc), Qty=$($m.qty)) -> Database WO row $rn" -ForegroundColor Green
                }
            } else {
                $rn = $script:dbWoLastRow + 1
                $rowArr = New-Object 'object[,]' 1, 9
                $rowArr[0, 0] = [double]$m.wo
                $rowArr[0, 1] = [double]$m.mat
                $rowArr[0, 2] = [string]$m.desc
                $rowArr[0, 3] = $today
                $rowArr[0, 4] = [double]$m.qty
                $rowArr[0, 5] = 'SET'
                $rowArr[0, 6] = ''
                $rowArr[0, 7] = ''
                $rowArr[0, 8] = 'TROLLEY_SYNC'
                $ws.Range("A${rn}:I${rn}").Value2 = $rowArr
                $script:dbWoLastRow = $rn
                $script:knownDbWos[$m.wo] = $rn
                Write-Host "[DB-WO SYNC] Added WO $($m.wo) (Desc=$($m.desc), Qty=$($m.qty)) -> Database WO row $rn" -ForegroundColor Green
            }
            $null = $script:synced02Sigs.Add($m.sig)
        }
    } catch {
        Write-Host "[DB-WO SYNC WARN] $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

function Read-SheetTail($wb, [string]$sheetName, [int]$startRow, [int]$span) {
    $ws = $wb.Worksheets.Item($sheetName)
    $used = $ws.UsedRange
    $usedLast = [int]($used.Row + $used.Rows.Count - 1)
    if ($usedLast -lt $startRow) {
        return @{ startRow = $startRow; lastRow = $usedLast; rows = @() }
    }
    $endRow = [Math]::Min($usedLast, $startRow + $span)
    $rng = $ws.Range("A${startRow}:M${endRow}")
    $vals = $rng.Value2
    $rowCount = $endRow - $startRow + 1
    $cols = @('A','B','C','D','E','F','G','H','I','J','K','L','M')
    $outRows = New-Object System.Collections.ArrayList
    $highestDataRow = $startRow
    for ($i = 1; $i -le $rowCount; $i++) {
        $v3 = if ($rowCount -eq 1) { $vals[1,3] } else { $vals[$i,3] }
        $v4 = if ($rowCount -eq 1) { $vals[1,4] } else { $vals[$i,4] }
        $v5 = if ($rowCount -eq 1) { $vals[1,5] } else { $vals[$i,5] }
        $v6 = if ($rowCount -eq 1) { $vals[1,6] } else { $vals[$i,6] }
        $v7 = if ($rowCount -eq 1) { $vals[1,7] } else { $vals[$i,7] }
        # Skip rows where C..G are all blank or Excel #N/A error (-2146826246)
        $hasReal = $false
        foreach ($tv in @($v3,$v4,$v5,$v6,$v7)) {
            if ($null -ne $tv -and ([string]$tv -ne '') -and ([string]$tv -ne '-2146826246')) { $hasReal = $true; break }
        }
        if (-not $hasReal) { continue }
        $rnum = $startRow + $i - 1
        # Only advance highestDataRow when WO column (D or E) has a real 9-digit WO
        $woCand1 = Cell-Text $v4
        $woCand2 = Cell-Text $v5
        if ($woCand1 -match '^60\d{7}$' -or $woCand2 -match '^60\d{7}$') {
            $highestDataRow = $rnum
        }
        $cells = @{}
        for ($c = 1; $c -le 13; $c++) {
            $v = if ($rowCount -eq 1) { $vals[1, $c] } else { $vals[$i, $c] }
            $colLetter = $cols[$c - 1]
            if ($null -eq $v -or ([string]$v -eq '')) {
                $cells[$colLetter] = @{ type = 'blank'; value = ''; formula = $null }
            } elseif ($v -is [double] -or $v -is [int] -or $v -is [decimal] -or $v -is [long] -or $v -is [float]) {
                $cells[$colLetter] = @{ type = 'number'; value = [Convert]::ToString($v, [Globalization.CultureInfo]::InvariantCulture); formula = $null }
            } else {
                $txt = Cell-Text $v
                $cells[$colLetter] = @{ type = $(if ($txt -eq '') { 'blank' } else { 'text' }); value = $txt; formula = $null }
            }
        }
        $null = $outRows.Add(@{ row = $rnum; cells = $cells })
    }
    return @{ startRow = $startRow; lastRow = $highestDataRow; rows = $outRows }
}

function Write-ColumnM($map, $job) {
    $wbKey = [IO.Path]::GetFileName([string]$job.path).ToLowerInvariant()
    if (-not $map.ContainsKey($wbKey)) {
        return @{ ok = $false; reason = 'workbook-not-open' }
    }
    $entry = $map[$wbKey]
    $wb = $entry.wb
    $targetRow = [int]$job.row
    $targetPos = [string]$job.position
    if ($targetRow -lt 2 -or $targetRow -gt 1048576 -or $targetPos -notmatch '^(A([1-9]|1[0-9]|20)|[BC]([1-9]|1[0-6]))$') {
        return @{ ok = $true; status = 'review'; reason = 'invalid-job' }
    }
    if ($wb.ReadOnly) {
        return @{ ok = $true; status = 'pending'; reason = 'workbook-locked' }
    }
    $ws = $wb.Worksheets.Item([string]$job.sheet)
    if ($ws.ProtectContents) {
        return @{ ok = $true; status = 'review'; reason = 'sheet-protected' }
    }
    $exp = $job.record
    $woActual = Cell-Text $ws.Range("E${targetRow}").Value2
    $matActual = Cell-Text $ws.Range("C${targetRow}").Value2
    $descActual = Cell-Text $ws.Range("F${targetRow}").Value2
    $qtyText = Cell-Text $ws.Range("D${targetRow}").Value2
    $expDesc = if ($null -eq $exp.description) { '' } else { ([string]$exp.description).Trim() }
    if ($woActual -cne [string]$exp.workOrder -or $matActual -cne [string]$exp.materialCode -or $descActual -cne $expDesc) {
        return @{ ok = $true; status = 'review'; reason = 'row-changed' }
    }
    try {
        $qActual = [decimal]::Parse($qtyText, [Globalization.CultureInfo]::InvariantCulture)
        $qExp = [decimal]::Parse([string]$exp.quantity, [Globalization.CultureInfo]::InvariantCulture)
        if ($qActual -ne $qExp) {
            return @{ ok = $true; status = 'review'; reason = 'row-changed' }
        }
    } catch {
        return @{ ok = $true; status = 'review'; reason = 'row-changed' }
    }
    $cellM = $ws.Range("M${targetRow}")
    $hdrM = $ws.Range('M1')
    if ($cellM.MergeCells -or $cellM.HasFormula -or $hdrM.MergeCells -or $hdrM.HasFormula) {
        return @{ ok = $true; status = 'review'; reason = 'destination-in-use' }
    }
    $curM = Cell-Text $cellM.Value2
    $curH = Cell-Text $hdrM.Value2
    $hdrTh1 = -join ([char[]]@(0x0E0A,0x0E48,0x0E2D,0x0E07,0x0E08,0x0E2D,0x0E14))
    $hdrTh2 = -join ([char[]]@(0x0E15,0x0E33,0x0E41,0x0E2B,0x0E19,0x0E48,0x0E07,0x0E08,0x0E2D,0x0E14))
    if ($curH -and $curH -cnotin @($hdrTh1, 'Parking position', $hdrTh2)) {
        return @{ ok = $true; status = 'review'; reason = 'column-m-in-use' }
    }
    if ($curM -and $curM -cne $targetPos) {
        return @{ ok = $true; status = 'review'; reason = 'position-conflict' }
    }
    if (-not $curH) { $hdrM.Value2 = $hdrTh1 }
    if ($curM -cne $targetPos) { $cellM.Value2 = $targetPos }
    if (-not $entry.autoSaveOn) { $wb.Save() }
    $verifyM = Cell-Text $ws.Range("M${targetRow}").Value2
    if ($verifyM -cne $targetPos) {
        return @{ ok = $true; status = 'pending'; reason = 'save-not-verified' }
    }
    return @{ ok = $true; status = 'saved'; cell = "M${targetRow}"; position = $targetPos; coauthor = $entry.autoSaveOn }
}

$script:snapTickCount = 0
$script:lastSheetTails = @{}

function Write-SnapshotCache($map) {
    $script:snapTickCount++
    $readGrind = ($script:snapTickCount -le 2) -or (($script:snapTickCount % 4) -eq 0)
    $snap = @{
        updatedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
        updatedIso = (Get-Date).ToUniversalTime().ToString('o')
        workbooks = @{}
        sheets = @{}
    }
    foreach ($f in $files) {
        $key = $f.name.ToLowerInvariant()
        if (-not $map.ContainsKey($key)) { continue }
        $entry = $map[$key]
        $snap.workbooks[$key] = @{
            name = $entry.name
            fullName = $entry.fullName
            autoSaveOn = $entry.autoSaveOn
            readOnly = $entry.readOnly
        }
        $isGrind = ($key -eq '03.scan_wo_grind_2026.xlsx')
        foreach ($sh in $f.sheets) {
            $sKey = "$key|$sh"
            if ($isGrind -and (-not $readGrind) -and $script:lastSheetTails.ContainsKey($sKey)) {
                $snap.sheets[$sKey] = $script:lastSheetTails[$sKey]
                continue
            }
            $sRow = if ($sheetStartRows.ContainsKey($sKey)) { $sheetStartRows[$sKey] } else { 2 }
            try {
                $tail = Read-SheetTail $entry.wb $sh $sRow $f.tailSpan
                $snap.sheets[$sKey] = $tail
                $script:lastSheetTails[$sKey] = $tail
                # Only auto-advance Scan Mould when it grows past 160 rows; keep COMEC OE / COMEC IAM anchored!
                if ($sh -eq 'Scan Mould' -and $sRow -gt 2 -and ($tail.lastRow - $sRow) -gt 160) {
                    $sheetStartRows[$sKey] = $tail.lastRow - 60
                }
            } catch {}
        }
    }
    $tmp = "$cacheFile.tmp"
    $json = $snap | ConvertTo-Json -Depth 7 -Compress
    [IO.File]::WriteAllText($tmp, $json, [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $tmp -Destination $cacheFile -Force
    $s02Key = '02.scan_wo_moulding_2026.xlsx|Scan Mould'
    if ($snap.sheets.ContainsKey($s02Key)) {
        Sync-DatabaseWoFrom02 $map $snap.sheets[$s02Key].rows
    }
}

$active = Ensure-WorkbooksOpen
Write-Host '=== Active SharePoint Co-Authoring Workbooks ===' -ForegroundColor Cyan
foreach ($entry in $active.Values) {
    Write-Host (" - {0} | AutoSave={1} | ReadOnly={2}" -f $entry.name, $entry.autoSaveOn, $entry.readOnly)
}
Write-SnapshotCache $active

if (-not $KeepAlive) { exit 0 }

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
$listener.Start()
Write-Host "[DAEMON] Ultra-fast SharePoint Co-Authoring Bridge listening on http://127.0.0.1:$Port/" -ForegroundColor Green

$lastSnap = [DateTime]::UtcNow
$lastMapRefresh = [DateTime]::UtcNow
$lastHeal = [DateTime]::UtcNow
$pendingCtx = $listener.BeginGetContext($null, $null)

try {
    while ($true) {
        if ($pendingCtx.AsyncWaitHandle.WaitOne(150)) {
            $ctx = $listener.EndGetContext($pendingCtx)
            $pendingCtx = $listener.BeginGetContext($null, $null)
            $respObj = @{ ok = $false; reason = 'not-found' }
            $statusCode = 404
            $needPostWriteSnap = $false
            try {
                $path = $ctx.Request.Url.AbsolutePath
                if ($path -eq '/status') {
                    $active = Get-OpenWorkbooksMap
                    $lastMapRefresh = [DateTime]::UtcNow
                    $wbs = @{}
                    foreach ($kv in $active.GetEnumerator()) {
                        $wbs[$kv.Key] = @{ name = $kv.Value.name; autoSaveOn = $kv.Value.autoSaveOn; readOnly = $kv.Value.readOnly }
                    }
                    $respObj = @{ ok = $true; workbooks = $wbs }
                    $statusCode = 200
                } elseif ($path -eq '/write-m' -and $ctx.Request.HttpMethod -eq 'POST') {
                    $reader = New-Object IO.StreamReader($ctx.Request.InputStream, [Text.UTF8Encoding]::new($false))
                    $body = $reader.ReadToEnd()
                    $reader.Dispose()
                    $job = $body | ConvertFrom-Json
                    if (-not $active -or -not $active.ContainsKey('02.scan_wo_moulding_2026.xlsx')) {
                        $active = Get-OpenWorkbooksMap
                        $lastMapRefresh = [DateTime]::UtcNow
                    }
                    $respObj = Write-ColumnM $active $job
                    $statusCode = 200
                    $needPostWriteSnap = $true
                }
            } catch {
                $respObj = @{ ok = $false; reason = $_.Exception.Message }
                $statusCode = 500
            }
            $bytes = [Text.UTF8Encoding]::new($false).GetBytes(($respObj | ConvertTo-Json -Depth 6 -Compress))
            $ctx.Response.StatusCode = $statusCode
            $ctx.Response.ContentType = 'application/json; charset=utf-8'
            $ctx.Response.ContentLength64 = $bytes.Length
            $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
            $ctx.Response.OutputStream.Close()
            if ($needPostWriteSnap) {
                $needPostWriteSnap = $false
                try {
                    Write-SnapshotCache $active
                    $lastSnap = [DateTime]::UtcNow
                } catch {}
            }
        }

        $now = [DateTime]::UtcNow
        if (($now - $lastHeal).TotalSeconds -ge 60) {
            $lastHeal = $now
            # Only auto-reopen if Excel process is gone; never relaunch while user is typing/scanning (RPC_E_CALL_REJECTED)
            $excelRunning = $null -ne (Get-Process -Name 'EXCEL' -ErrorAction SilentlyContinue)
            if (-not $excelRunning) {
                $active = Ensure-WorkbooksOpen
                $lastMapRefresh = $now
            }
        }
        if (($now - $lastSnap).TotalSeconds -ge 0.5) {
            try {
                if (-not $active -or $active.Count -lt 3 -or ($now - $lastMapRefresh).TotalSeconds -ge 10) {
                    $active = Get-OpenWorkbooksMap
                    $lastMapRefresh = $now
                }
                if ($active.Count -gt 0) {
                    Write-SnapshotCache $active
                }
            } catch {
                try { $active = Get-OpenWorkbooksMap; $lastMapRefresh = $now } catch {}
            }
            $lastSnap = $now
        }
    }
} finally {
    try { $listener.Stop(); $listener.Close() } catch {}
}
