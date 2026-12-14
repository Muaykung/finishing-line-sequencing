# Live SharePoint Co-Authoring Bridge via already-open Microsoft 365 Excel Desktop.
# Enumerates ALL visible/minimized Excel Desktop windows via AccessibleObjectFromWindow (OBJID_NATIVEOM)
# so it always finds SharePoint Co-Authoring workbooks even if multiple Excel instances exist.
param(
    [Parameter(Mandatory=$true)][ValidateSet('list','read_tail','write_m','verify_m')][string]$Action,
    [string]$WorkbookName = '',
    [string]$Sheet = '',
    [int]$StartRow = 2,
    [int]$Row = 0,
    [string]$Position = ''
)
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class ExcelWindowFinder {
    private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)] private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)] private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);
    [DllImport("oleacc.dll")] private static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint dwId, ref Guid riid, [MarshalAs(UnmanagedType.IDispatch)] out object ppvObject);

    public static List<object> GetExcelWindows() {
        var wins = new List<object>();
        Guid iid = new Guid("00020400-0000-0000-C000-000000000046"); // IDispatch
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
                        if (hr == 0 && winObj != null) {
                            wins.Add(winObj);
                        }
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

function Get-AllExcelApps() {
    $list = @()
    $seen = @{}
    try {
        $wins = [ExcelWindowFinder]::GetExcelWindows()
        foreach ($w in $wins) {
            try {
                $app = $w.Application
                if ($null -ne $app) {
                    $h = [string]$app.Hwnd
                    if (-not $seen.ContainsKey($h)) {
                        $seen[$h] = $true
                        $list += $app
                    }
                }
            } catch {}
        }
    } catch {}
    if ($list.Count -eq 0) {
        try {
            $rot = [Runtime.InteropServices.Marshal]::GetActiveObject('Excel.Application')
            if ($null -ne $rot) { $list += $rot }
        } catch {}
    }
    return $list
}

function Find-OpenWorkbook([string]$name) {
    foreach ($xl in (Get-AllExcelApps)) {
        try {
            foreach ($wb in $xl.Workbooks) {
                if ([string]$wb.Name -ieq $name) {
                    return $wb
                }
            }
        } catch {}
    }
    return $null
}

$apps = Get-AllExcelApps
if ($apps.Count -eq 0) {
    @{ ok = $false; reason = 'excel-not-running' } | ConvertTo-Json -Compress
    exit 0
}

try {
    if ($Action -eq 'list') {
        $items = @()
        $seen = @{}
        foreach ($xl in $apps) {
            try {
                foreach ($wb in $xl.Workbooks) {
                    $nm = [string]$wb.Name
                    $fn = [string]$wb.FullName
                    $k = "$nm|$fn"
                    if ($seen.ContainsKey($k)) { continue }
                    $seen[$k] = $true
                    $auto = $false
                    try { $auto = [bool]$wb.AutoSaveOn } catch {}
                    $items += @{
                        name = $nm
                        fullName = $fn
                        autoSaveOn = $auto
                        readOnly = [bool]$wb.ReadOnly
                    }
                }
            } catch {}
        }
        @{ ok = $true; workbooks = $items } | ConvertTo-Json -Depth 4 -Compress
        exit 0
    }

    $wb = Find-OpenWorkbook $WorkbookName
    if ($null -eq $wb) {
        @{ ok = $false; reason = 'workbook-not-open' } | ConvertTo-Json -Compress
        exit 0
    }
    $auto = $false
    try { $auto = [bool]$wb.AutoSaveOn } catch {}

    if ($Action -eq 'read_tail') {
        $ws = $wb.Worksheets.Item($Sheet)
        $used = $ws.UsedRange
        $lastRow = [int]($used.Row + $used.Rows.Count - 1)
        if ($lastRow -lt $StartRow) {
            @{ ok = $true; autoSaveOn = $auto; lastRow = $lastRow; rows = @() } | ConvertTo-Json -Compress
            exit 0
        }
        if (($lastRow - $StartRow) -gt 200) {
            $lastRow = $StartRow + 200
        }
        $rng = $ws.Range("A${StartRow}:M${lastRow}")
        $vals = $rng.Value2
        $forms = $rng.Formula
        $rowCount = $lastRow - $StartRow + 1
        $cols = @('A','B','C','D','E','F','G','H','I','J','K','L','M')
        $outRows = New-Object System.Collections.ArrayList
        for ($i = 1; $i -le $rowCount; $i++) {
            # Fast skip rows where C, D, E, F, G are all blank (pre-filled date template rows)
            if ($rowCount -eq 1) {
                if ($null -eq $vals[1,3] -and $null -eq $vals[1,4] -and $null -eq $vals[1,5] -and $null -eq $vals[1,6] -and $null -eq $vals[1,7]) { continue }
            } else {
                if ($null -eq $vals[$i,3] -and $null -eq $vals[$i,4] -and $null -eq $vals[$i,5] -and $null -eq $vals[$i,6] -and $null -eq $vals[$i,7]) { continue }
            }
            $rnum = $StartRow + $i - 1
            $cells = @{}
            $hasAny = $false
            for ($c = 1; $c -le 13; $c++) {
                if ($rowCount -eq 1) {
                    $v = $vals[1, $c]
                    $f = $forms[1, $c]
                } else {
                    $v = $vals[$i, $c]
                    $f = $forms[$i, $c]
                }
                $colLetter = $cols[$c - 1]
                $fStr = $null
                if ($f -is [string] -and $f.StartsWith('=')) {
                    $fStr = $f.Substring(1)
                }
                if ($null -eq $v -or ([string]$v -eq '')) {
                    $cells[$colLetter] = @{ type = 'blank'; value = ''; formula = $fStr }
                } elseif ($v -is [double] -or $v -is [int] -or $v -is [decimal] -or $v -is [long] -or $v -is [float]) {
                    $hasAny = $true
                    $txt = [Convert]::ToString($v, [Globalization.CultureInfo]::InvariantCulture)
                    $cells[$colLetter] = @{ type = 'number'; value = $txt; formula = $fStr }
                } else {
                    $txt = Cell-Text $v
                    if ($txt -ne '') { $hasAny = $true }
                    $cells[$colLetter] = @{ type = $(if ($txt -eq '') { 'blank' } else { 'text' }); value = $txt; formula = $fStr }
                }
            }
            if ($hasAny) {
                $null = $outRows.Add(@{ row = $rnum; cells = $cells })
            }
        }
        @{ ok = $true; autoSaveOn = $auto; lastRow = $lastRow; startRow = $StartRow; rows = $outRows } | ConvertTo-Json -Depth 6 -Compress
        exit 0
    }

    if ($Action -eq 'verify_m') {
        $ws = $wb.Worksheets.Item($Sheet)
        $val = Cell-Text $ws.Range("M${Row}").Value2
        @{ ok = $true; value = $val; matches = ($val -ceq $Position) } | ConvertTo-Json -Compress
        exit 0
    }

    if ($Action -eq 'write_m') {
        $job = [Console]::In.ReadToEnd() | ConvertFrom-Json
        $targetRow = [int]$job.row
        $targetPos = [string]$job.position
        if ($targetRow -lt 2 -or $targetRow -gt 1048576 -or $targetPos -notmatch '^(A([1-9]|1[0-9]|20)|[BC]([1-9]|1[0-6]))$') {
            @{ ok = $true; status = 'review'; reason = 'invalid-job' } | ConvertTo-Json -Compress
            exit 0
        }
        if ($wb.ReadOnly) {
            @{ ok = $true; status = 'pending'; reason = 'workbook-locked' } | ConvertTo-Json -Compress
            exit 0
        }
        $ws = $wb.Worksheets.Item([string]$job.sheet)
        if ($ws.ProtectContents) {
            @{ ok = $true; status = 'review'; reason = 'sheet-protected' } | ConvertTo-Json -Compress
            exit 0
        }
        $exp = $job.record
        $woActual = Cell-Text $ws.Range("E${targetRow}").Value2
        $matActual = Cell-Text $ws.Range("C${targetRow}").Value2
        $descActual = Cell-Text $ws.Range("F${targetRow}").Value2
        $qtyText = Cell-Text $ws.Range("D${targetRow}").Value2
        $expDesc = if ($null -eq $exp.description) { '' } else { ([string]$exp.description).Trim() }
        if ($woActual -cne [string]$exp.workOrder -or $matActual -cne [string]$exp.materialCode -or $descActual -cne $expDesc) {
            @{ ok = $true; status = 'review'; reason = 'row-changed' } | ConvertTo-Json -Compress
            exit 0
        }
        try {
            $qActual = [decimal]::Parse($qtyText, [Globalization.CultureInfo]::InvariantCulture)
            $qExp = [decimal]::Parse([string]$exp.quantity, [Globalization.CultureInfo]::InvariantCulture)
            if ($qActual -ne $qExp) {
                @{ ok = $true; status = 'review'; reason = 'row-changed' } | ConvertTo-Json -Compress
                exit 0
            }
        } catch {
            @{ ok = $true; status = 'review'; reason = 'row-changed' } | ConvertTo-Json -Compress
            exit 0
        }

        $cellM = $ws.Range("M${targetRow}")
        $hdrM = $ws.Range('M1')
        if ($cellM.MergeCells -or $cellM.HasFormula -or $hdrM.MergeCells -or $hdrM.HasFormula) {
            @{ ok = $true; status = 'review'; reason = 'destination-in-use' } | ConvertTo-Json -Compress
            exit 0
        }
        $curM = Cell-Text $cellM.Value2
        $curH = Cell-Text $hdrM.Value2
        $hdrTh1 = -join ([char[]]@(0x0E0A,0x0E48,0x0E2D,0x0E07,0x0E08,0x0E2D,0x0E14)) # ช่องจอด
        $hdrTh2 = -join ([char[]]@(0x0E15,0x0E33,0x0E41,0x0E2B,0x0E19,0x0E48,0x0E07,0x0E08,0x0E2D,0x0E14)) # ตำแหน่งจอด
        if ($curH -and $curH -cnotin @($hdrTh1, 'Parking position', $hdrTh2)) {
            @{ ok = $true; status = 'review'; reason = 'column-m-in-use' } | ConvertTo-Json -Compress
            exit 0
        }
        if ($curM -and $curM -cne $targetPos) {
            @{ ok = $true; status = 'review'; reason = 'position-conflict' } | ConvertTo-Json -Compress
            exit 0
        }
        if (-not $curH) {
            $hdrM.Value2 = $hdrTh1
        }
        if ($curM -cne $targetPos) {
            $cellM.Value2 = $targetPos
        }
        if (-not $auto) {
            $wb.Save()
        }
        $verifyM = Cell-Text $ws.Range("M${targetRow}").Value2
        if ($verifyM -cne $targetPos) {
            @{ ok = $true; status = 'pending'; reason = 'save-not-verified' } | ConvertTo-Json -Compress
            exit 0
        }
        @{ ok = $true; status = 'saved'; cell = "M${targetRow}"; position = $targetPos; coauthor = $auto } | ConvertTo-Json -Compress
        exit 0
    }
} catch {
    @{ ok = $false; reason = $_.Exception.Message } | ConvertTo-Json -Compress
    exit 0
}
