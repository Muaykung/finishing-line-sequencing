param([switch]$InstallOnly,[switch]$NoLaunch)
$ErrorActionPreference='Stop'
$trolleyRoot=$PSScriptRoot
function Invoke-TrolleyInstall([string]$Executable,[string[]]$Arguments,[string]$FailureMessage) {
 # Windows PowerShell can promote native stderr (including successful pip notices)
 # into errors. Preserve diagnostics and judge the install by its actual exit code.
 $trolleyPreviousPreference=$ErrorActionPreference
 try {
  $ErrorActionPreference='Continue'
  & $Executable @Arguments 2>&1 | ForEach-Object { Write-Host $_ }
  $trolleyInstallExit=$LASTEXITCODE
 } finally { $ErrorActionPreference=$trolleyPreviousPreference }
 if($trolleyInstallExit -ne 0){throw $FailureMessage}
}
try {
 Write-Host 'Trolley Studio - advisor setup' -ForegroundColor Cyan
 Write-Host 'This prepares application dependencies and local connections. It does not install SQL Server, Excel or ODBC, edit company workbooks, or approve floor inventory.'
 $trolleyNode=(Get-Command node.exe -ErrorAction Stop).Source
 $trolleyVersion=[version]((& $trolleyNode -p 'process.versions.node').Trim())
 if($trolleyVersion -lt [version]'22.12.0'){throw 'Install Node.js 24 (recommended), then rerun setup.'}
 $trolleyNpm=(Get-Command npm.cmd -ErrorAction Stop).Source
 $trolleyPython=Join-Path $trolleyRoot '.venv\Scripts\python.exe'
 if(-not (Test-Path -LiteralPath $trolleyPython)){
  Write-Host 'Creating the project Python environment...'
  Push-Location $trolleyRoot
  try { & py -3.12 -m venv .venv; if($LASTEXITCODE -ne 0){throw 'Install Python 3.12 with the Windows py launcher, then rerun setup.'} }
  finally { Pop-Location }
 }
 & $trolleyPython -c 'import importlib.util,sys;sys.exit(0 if all(importlib.util.find_spec(name) for name in sys.argv[1:]) else 1)' pyodbc
 if($LASTEXITCODE -ne 0){
  Write-Host 'Installing the pinned Python application dependencies...'
  Invoke-TrolleyInstall -Executable $trolleyPython -Arguments @('-m','pip','--disable-pip-version-check','install','-r',(Join-Path $trolleyRoot 'requirements.txt')) -FailureMessage 'Python dependency installation failed. Check the network/package policy and rerun setup.'
 }
 if(-not (Test-Path -LiteralPath (Join-Path $trolleyRoot 'demo-3d\node_modules\vite\bin\vite.js'))){
  Write-Host 'Installing locked website dependencies...'
  Push-Location (Join-Path $trolleyRoot 'demo-3d')
  try { Invoke-TrolleyInstall -Executable $trolleyNpm -Arguments @('ci','--no-audit','--no-fund') -FailureMessage 'Website dependency installation failed. Check the network/package policy and rerun setup.' }
  finally { Pop-Location }
 }
 if($InstallOnly){Write-Host 'Application dependencies are available. Run setup again to connect workbooks and SQL.';exit 0}
 & $trolleyPython (Join-Path $trolleyRoot 'connection_setup.py') --interactive
 if($LASTEXITCODE -ne 0){throw 'Connections were not saved. Resolve the displayed setup issue and rerun.'}
 Write-Host 'Connections saved. Existing source-review restrictions and parking records were not reset.' -ForegroundColor Green
 if(-not $NoLaunch){
  $trolleyLaunch=Read-Host 'Start the main application now? Type START, or press Enter to finish'
  if($trolleyLaunch -ceq 'START'){ & (Join-Path $trolleyRoot 'start-main.ps1'); if(-not $?){throw 'Application launch failed; inspect startup logs.'} }
 }
 & $trolleyPython (Join-Path $trolleyRoot 'connection_setup.py') --check
 if($LASTEXITCODE -eq 1){throw 'Connection check could not complete.'}
 Write-Host 'Pending checks need advisor/IT/worker action. See docs\ADVISOR-QUICKSTART.md and the acceptance checklist.'
 exit 0
} catch {
 Write-Host ('Setup stopped: '+$_.Exception.Message) -ForegroundColor Red
 Write-Host 'Required: Python 3.12, Node.js 24/npm, SQL Server Express, ODBC Driver 18, and desktop Excel for column M writing.'
 exit 1
}
