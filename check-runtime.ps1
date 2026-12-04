param([switch]$Recover,[switch]$TvHost,[switch]$Report)
$ErrorActionPreference='Stop'
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if(-not (Test-Path -LiteralPath $python)){throw 'Run setup-advisor.cmd first; the application Python environment is missing.'}
$arguments=@((Join-Path $PSScriptRoot 'runtime_monitor.py'),$(if($Report){'report'}else{'sample'}))
if($TvHost){$arguments+='--tv'}
if($Recover -and -not $Report){$arguments+='--recover'}
& $python @arguments
if($LASTEXITCODE -ne 0){throw 'Runtime check failed. Preserve output\operations\runtime-monitor and inspect the application setup.'}
if($Report){Get-Content -LiteralPath (Join-Path $PSScriptRoot 'output\operations\runtime-monitor\report.md') -ErrorAction Stop}
