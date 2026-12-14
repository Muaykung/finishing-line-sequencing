# Application adapter: write only the confirmed parking position, using an owned Excel instance.
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$parkingExcel=$null;$parkingBook=$null;$parkingSheet=$null;$parkingOwnsExcel=$false
$parkingCell=$null;$parkingHeader=$null;$parkingSourceCell=$null
$parkingResult=@{status='pending';reason='excel-unavailable'}
function Cell-Text($cell){return [Convert]::ToString($cell.Value2,[Globalization.CultureInfo]::InvariantCulture).Trim()}
try {
 $parkingJob=[Console]::In.ReadToEnd()|ConvertFrom-Json
 $parkingRow=[int]$parkingJob.row;$parkingPosition=[string]$parkingJob.position
 if($parkingRow -lt 2 -or $parkingRow -gt 1048576 -or $parkingPosition -notmatch '^(A([1-9]|1[0-9]|20)|[BC]([1-9]|1[0-6]))$' -or $parkingJob.sheet -cne 'Scan Mould' -or [IO.Path]::GetExtension($parkingJob.path) -ine '.xlsx'){throw 'invalid-job'}
 # Do not ask Excel to open an OS-locked file: some Excel versions can wait on a hidden prompt.
 try{$parkingProbe=[IO.File]::Open([string]$parkingJob.path,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None);$parkingProbe.Dispose()}catch{throw 'workbook-locked'}
 $parkingExistingExcel=@(Get-Process EXCEL -ErrorAction SilentlyContinue | ForEach-Object Id)
 $parkingExcel=New-Object -ComObject Excel.Application
 Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class ParkingExcelWindow { [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint id); }'
 $parkingExcelPid=[uint32]0;$null=[ParkingExcelWindow]::GetWindowThreadProcessId([IntPtr]$parkingExcel.Hwnd,[ref]$parkingExcelPid)
 if($parkingExcelPid -lt 100 -or $parkingExcelPid -in $parkingExistingExcel){throw 'excel-instance-not-isolated'}
 $parkingOwnsExcel=$true
 if($parkingJob.processReceipt){$parkingOwnedProcess=Get-Process -Id $parkingExcelPid;@{id=$parkingExcelPid;startTicks=$parkingOwnedProcess.StartTime.ToUniversalTime().Ticks.ToString()}|ConvertTo-Json -Compress|Set-Content -LiteralPath $parkingJob.processReceipt -Encoding UTF8}
 $parkingExcel.Visible=$false;$parkingExcel.DisplayAlerts=$false;$parkingExcel.AskToUpdateLinks=$false
 $parkingExcel.AutomationSecurity=3;$parkingExcel.EnableEvents=$false
 # UpdateLinks=0, ReadOnly=false. Excel owns the file lock; a busy workbook is NOT forced open.
 $parkingBook=$parkingExcel.Workbooks.Open([string]$parkingJob.path,0,$false,[Type]::Missing,'','',$true,[Type]::Missing,[Type]::Missing,$false,$false,[Type]::Missing,$false)
 if($parkingBook.ReadOnly){throw 'workbook-locked'}
 $parkingSheet=$parkingBook.Worksheets.Item('Scan Mould')
 if($parkingSheet.ProtectContents){throw 'sheet-protected'}
 $parkingExpected=$parkingJob.record
 if($null -eq $parkingExpected.sourceCells -or @($parkingExpected.sourceCells.PSObject.Properties).Count -ne 12){throw 'row-identity-missing'}
 foreach($parkingColumn in 'A','B','C','D','E','F','G','H','I','J','K','L'){
  $parkingOriginal=$parkingExpected.sourceCells.$parkingColumn
  if($null -eq $parkingOriginal){throw 'row-identity-missing'}
  $parkingSourceCell=$parkingSheet.Range("$parkingColumn$parkingRow")
  if($parkingOriginal.shared){
   if(-not $parkingSourceCell.HasFormula -or -not $parkingOriginal.shared.base -or -not $parkingOriginal.shared.formula){throw 'row-changed'}
   try{$parkingSharedR1C1=$parkingExcel.ConvertFormula(('='+[string]$parkingOriginal.shared.formula),1,-4150,[Type]::Missing,$parkingSheet.Range([string]$parkingOriginal.shared.base))}catch{throw 'shared-formula-unsupported'}
   if([string]$parkingSourceCell.FormulaR1C1 -cne [string]$parkingSharedR1C1){throw 'row-changed'}
  }
  elseif($parkingOriginal.formula){if(-not $parkingSourceCell.HasFormula -or [string]$parkingSourceCell.Formula -cne ('='+[string]$parkingOriginal.formula)){throw 'row-changed'}}
  elseif($parkingSourceCell.HasFormula){throw 'row-changed'}
  $parkingActual=Cell-Text $parkingSourceCell
  if($parkingOriginal.type -eq 'number'){
   try{$parkingOriginalNumber=[decimal]::Parse([string]$parkingOriginal.value,[Globalization.CultureInfo]::InvariantCulture);$parkingActualNumber=[decimal]::Parse($parkingActual,[Globalization.CultureInfo]::InvariantCulture)}catch{throw 'row-changed'}
   if([Math]::Abs($parkingOriginalNumber-$parkingActualNumber) -gt [decimal]'0.000000001'){throw 'row-changed'}
  }elseif($parkingActual -cne ([string]$parkingOriginal.value).Trim()){throw 'row-changed'}
 }
 if((Cell-Text $parkingSheet.Range("E$parkingRow")) -cne [string]$parkingExpected.workOrder -or (Cell-Text $parkingSheet.Range("C$parkingRow")) -cne [string]$parkingExpected.materialCode -or (Cell-Text $parkingSheet.Range("F$parkingRow")) -cne ([string]$parkingExpected.description).Trim()){throw 'row-changed'}
 $parkingQuantity=[decimal]::Parse((Cell-Text $parkingSheet.Range("D$parkingRow")),[Globalization.CultureInfo]::InvariantCulture)
 if($parkingQuantity -ne [decimal]::Parse([string]$parkingExpected.quantity,[Globalization.CultureInfo]::InvariantCulture)){throw 'row-changed'}
 $parkingCell=$parkingSheet.Range("M$parkingRow");$parkingHeader=$parkingSheet.Range('M1')
 if($parkingCell.MergeCells -or $parkingCell.HasFormula -or $parkingHeader.MergeCells -or $parkingHeader.HasFormula){throw 'destination-in-use'}
 $parkingCurrent=Cell-Text $parkingCell;$parkingTitle=Cell-Text $parkingHeader
 if($parkingTitle -and $parkingTitle -cnotin @('ช่องจอด','Parking position','ตำแหน่งจอด')){throw 'column-m-in-use'}
 if($parkingCurrent -and $parkingCurrent -cne $parkingPosition){throw 'position-conflict'}
 if($parkingCurrent -cne $parkingPosition -or -not $parkingTitle){
  $parkingBackupRoot=[IO.Path]::GetFullPath([string]$parkingJob.backupDirectory)
  $null=New-Item -ItemType Directory -Path $parkingBackupRoot -Force
  $parkingBackup=Join-Path $parkingBackupRoot (([guid]$parkingJob.assignmentId).ToString()+'.xlsx')
  if(-not (Test-Path -LiteralPath $parkingBackup)){Copy-Item -LiteralPath $parkingJob.path -Destination $parkingBackup -ErrorAction Stop}
  if(-not $parkingTitle){$parkingHeader.Value2='ช่องจอด'}
  $parkingCell.Value2=$parkingPosition
  $parkingBook.Save()
 }
 if((Cell-Text $parkingCell) -cne $parkingPosition){throw 'save-not-verified'}
 $parkingResult=@{status='saved';cell="M$parkingRow";position=$parkingPosition}
} catch {
 $parkingCode=$_.Exception.Message
 if($parkingCode -in @('row-changed','row-identity-missing','shared-formula-unsupported','destination-in-use','column-m-in-use','position-conflict','sheet-protected','invalid-job')){$parkingResult=@{status='review';reason=$parkingCode}}
 elseif($parkingCode -eq 'workbook-locked'){$parkingResult=@{status='pending';reason='workbook-locked'}}
} finally {
 # Quit closes this isolated instance's workbook. Explicit Workbook.Close can
 # hang on a synced SharePoint workbook after Save has already completed.
 # DisplayAlerts=false discards any unsaved error-path changes on Quit.
 if($null -ne $parkingExcel -and $parkingOwnsExcel){try{$parkingExcel.Quit()}catch{}}
 foreach($parkingObject in @($parkingSourceCell,$parkingCell,$parkingHeader,$parkingSheet,$parkingBook,$parkingExcel)){if($null -ne $parkingObject){try{$null=[Runtime.InteropServices.Marshal]::FinalReleaseComObject($parkingObject)}catch{}}}
 [GC]::Collect();[GC]::WaitForPendingFinalizers()
}
$parkingResult|ConvertTo-Json -Compress
