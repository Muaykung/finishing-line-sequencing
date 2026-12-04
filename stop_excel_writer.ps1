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
   $parkingOwned.Kill()
   if(-not $parkingOwned.WaitForExit(5000)){throw 'Owned Excel process did not exit'}
  }
 } finally {$parkingOwned.Dispose()}
}
