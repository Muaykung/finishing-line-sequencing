$ErrorActionPreference='Stop'
Write-Output 'Trolley pilot operations'
foreach($name in @('startup-status.json','backup-status.json','automation-status.json','runtime-monitor\latest.json','runtime-monitor\report.json')){
 $file=Join-Path $PSScriptRoot ('output\operations\'+$name)
 Write-Output ('--- '+$name+' ---')
 if(Test-Path -LiteralPath $file){Get-Content -LiteralPath $file}else{Write-Output 'No status recorded yet.'}
}
Get-ScheduledTask -TaskName 'TrolleyTrackingPilot-*' -ErrorAction SilentlyContinue | ForEach-Object {
 $info=$_ | Get-ScheduledTaskInfo
 [pscustomobject]@{Task=$_.TaskName;State=$_.State;LastRun=$info.LastRunTime;LastResult=$info.LastTaskResult;NextRun=$info.NextRunTime}
} | Format-Table -AutoSize
