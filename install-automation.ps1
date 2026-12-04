param([string]$BackupAt='18:00',[switch]$Remove,[switch]$TvHost)
$ErrorActionPreference='Stop'
$trolleyRoot=$PSScriptRoot
$trolleyAccount=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$trolleyHour=[datetime]::ParseExact($BackupAt,'HH:mm',[System.Globalization.CultureInfo]::InvariantCulture)
$trolleyPowerShell=Join-Path $PSHOME 'powershell.exe'
$trolleyMainScript=Join-Path $trolleyRoot 'start-main.ps1'
$trolleyTvScript=Join-Path $trolleyRoot 'start-tv-host.ps1'
function Get-TrolleyArguments([string]$Script,[string]$Extra){return '-NoProfile -NonInteractive -WindowStyle Hidden -File "'+$Script+'"'+$Extra}
$trolleyExistingStart=Get-ScheduledTask -TaskName 'TrolleyTrackingPilot-Start' -ErrorAction SilentlyContinue
$trolleyUseTvHost=[bool]($TvHost -or ($trolleyExistingStart -and $trolleyExistingStart.Actions.Arguments -eq (Get-TrolleyArguments $trolleyTvScript ' -NoBrowser')))
$trolleyDefinitions=@(
 @{Name='TrolleyTrackingPilot-Start';Script=$(if($trolleyUseTvHost){$trolleyTvScript}else{$trolleyMainScript});Extra=' -NoBrowser'},
 @{Name='TrolleyTrackingPilot-Backup';Script=(Join-Path $trolleyRoot 'backup-database.ps1');Extra=''},
 @{Name='TrolleyTrackingPilot-Runtime';Script=(Join-Path $trolleyRoot 'check-runtime.ps1');Extra=$(if($trolleyUseTvHost){' -Recover -TvHost'}else{' -Recover'})}
)
$trolleyExisting=@{}
# Validate every occupied name before registering/removing any task.
foreach($definition in $trolleyDefinitions){
 $existing=if($definition.Name -eq 'TrolleyTrackingPilot-Start'){$trolleyExistingStart}else{Get-ScheduledTask -TaskName $definition.Name -ErrorAction SilentlyContinue}
 $allowedScripts=if($definition.Name -eq 'TrolleyTrackingPilot-Start'){@($trolleyMainScript,$trolleyTvScript)}else{@($definition.Script)}
 $allowedArguments=@($allowedScripts | ForEach-Object {Get-TrolleyArguments $_ $definition.Extra})
 if($definition.Name -like '*Runtime'){$allowedArguments=@((Get-TrolleyArguments $definition.Script ' -Recover'),(Get-TrolleyArguments $definition.Script ' -Recover -TvHost'))}
 if($existing -and (@($existing.Actions).Count -ne 1 -or $existing.Actions.Execute -ine $trolleyPowerShell -or $existing.Actions.Arguments -notin $allowedArguments)){throw ('Task name is already used by another action: '+$definition.Name)}
 $trolleyExisting[$definition.Name]=$existing
}
$trolleyResult=@()
foreach($definition in $trolleyDefinitions){
 $existing=$trolleyExisting[$definition.Name]
 if($Remove){if($existing){Unregister-ScheduledTask -TaskName $definition.Name -Confirm:$false};continue}
 $arguments=Get-TrolleyArguments $definition.Script $definition.Extra
 $action=New-ScheduledTaskAction -Execute $trolleyPowerShell -Argument $arguments -WorkingDirectory $trolleyRoot
 $logon=New-ScheduledTaskTrigger -AtLogOn -User $trolleyAccount
 $logon.Delay=if($definition.Name -like '*Backup'){'PT60S'}else{'PT15S'}
 $triggers=@($logon)
 if($definition.Name -like '*Backup'){$triggers+=New-ScheduledTaskTrigger -Daily -At $trolleyHour}
 if($definition.Name -like '*Runtime'){$triggers+=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)}
 $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 3)
 $principal=New-ScheduledTaskPrincipal -UserId $trolleyAccount -LogonType Interactive -RunLevel Limited
 $task=New-ScheduledTask -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Trolley pilot: current-user startup / verified SQL Server backup. No stored password.'
 $registered=Register-ScheduledTask -TaskName $definition.Name -InputObject $task -Force
 $trolleyResult+=@{task=$registered.TaskName;state=[string]$registered.State;account=$trolleyAccount}
}
$trolleyStatus=@{configuredAt=(Get-Date -Format o);enabled=(-not $Remove);tvHostEnabled=($trolleyUseTvHost -and -not $Remove);runtimeMonitorEnabled=(-not $Remove);backupTime=$BackupAt;account=$trolleyAccount;tasks=$trolleyResult;note='Runs while this Windows account is signed in. Runtime observation repeats each minute; two failed service checks can invoke the normal launcher. No forced Excel, SQL or process termination. Backup also attempted at sign-in.'}
$null=New-Item -ItemType Directory -Path (Join-Path $trolleyRoot 'output\operations') -Force
$trolleyStatus | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $trolleyRoot 'output\operations\automation-status.json') -Encoding UTF8
$trolleyStatus | ConvertTo-Json -Depth 5
