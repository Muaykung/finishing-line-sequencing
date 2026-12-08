param([Parameter(Mandatory=$true)][string]$Receipt)
$ErrorActionPreference='Stop'
# Only the specific headless Excel instance created by this writer invocation.
if(-not(Test-Path -LiteralPath $Receipt)){exit 0}
$parkingReceipt=Get-Content -LiteralPath $Receipt -Raw|ConvertFrom-Json
if([int]$parkingReceipt.id -lt 100){exit 1}
$parkingOwned=$null
try{$parkingOwned=[Diagnostics.Process]::GetProcessById([int]$parkingReceipt.id)}catch [ArgumentException]{}
if($null -ne $parkingOwned){
 try {
  # Pin the OS process before checking identity; never resolve a reused PID
  # again between validation and termination.
  $null=$parkingOwned.Handle
  if($parkingOwned.ProcessName -ieq 'EXCEL' -and $parkingOwned.StartTime.ToUniversalTime().Ticks.ToString() -ceq [string]$parkingReceipt.startTicks){
   # Allow Excel's Quit() to finish cleanly (and flush OneDrive FileCoAuth handoff)
   # before forcing termination.
   if(-not $parkingOwned.WaitForExit(5000)){
    $parkingOwned.Kill()
    if(-not $parkingOwned.WaitForExit(5000)){throw 'Owned Excel process did not exit'}
   }
  }
 } finally {$parkingOwned.Dispose()}
}
# Reap any headless helper EXCEL.EXE spawned during this COM writeback
# (e.g. Office 365 / OneDrive background helpers) without touching visible user Excel windows.
$receiptTicks=[int64]0
if([int64]::TryParse([string]$parkingReceipt.startTicks,[ref]$receiptTicks)){
 $minTicks=$receiptTicks - [TimeSpan]::FromSeconds(5).Ticks
 foreach($proc in @(Get-Process -Name 'EXCEL' -ErrorAction SilentlyContinue)){
  try {
   if($proc.HasExited){continue}
   if($proc.MainWindowHandle -ne [IntPtr]::Zero -or -not [string]::IsNullOrEmpty($proc.MainWindowTitle)){continue}
   if($proc.StartTime.ToUniversalTime().Ticks -lt $minTicks){continue}
   if(-not $proc.WaitForExit(2000)){
    $proc.Kill()
    $null=$proc.WaitForExit(3000)
   }
  } catch {
  } finally {
   try{$proc.Dispose()}catch{}
  }
 }
}
