param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
Push-Location -LiteralPath $root
try{
 $global:LASTEXITCODE=0
 & (Join-Path $root 'start-main.ps1') -NoBrowser
 if($LASTEXITCODE -and $LASTEXITCODE -ne 0){throw 'Main application startup failed'}
 $previousPreference=$ErrorActionPreference
 try{$ErrorActionPreference='Continue'; & npm.cmd --prefix (Join-Path $root 'demo-3d') run build 2>&1 | ForEach-Object {Write-Host $_};$buildExit=$LASTEXITCODE}finally{$ErrorActionPreference=$previousPreference}
 if($buildExit -ne 0){throw 'Website build failed; TV gateway was not started'}
 $python=Join-Path $root '.venv\Scripts\python.exe'
 $configText=& $python -c "import json;from pathlib import Path;from tv_server import load_config;print(json.dumps(load_config(Path('output/tv-host.json'))))"
 if($LASTEXITCODE -ne 0){throw 'TV settings are invalid'}
 $config=$configText | ConvertFrom-Json;$url='http://'+$config.bind+':'+$config.port+'/'
 $ready=$false
 try{$health=Invoke-RestMethod ($url+'tv/health') -TimeoutSec 2;$ready=$health.service -eq 'trolley-tv' -and $health.readOnly -eq $true}catch{}
 if(-not $ready){
  if(Get-NetTCPConnection -LocalPort $config.port -State Listen -ErrorAction SilentlyContinue){throw 'TV port is already in use. No process was stopped.'}
  $logs=Join-Path $root 'output\operations\logs';$null=New-Item -ItemType Directory -Path $logs -Force
  $run=Get-Date -Format 'yyyyMMdd-HHmmss'
  Start-Process -FilePath (Join-Path $root '.venv\Scripts\pythonw.exe') -ArgumentList ('"'+(Join-Path $root 'tv_server.py')+'"') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs ('tv-'+$run+'.out.log')) -RedirectStandardError (Join-Path $logs ('tv-'+$run+'.err.log'))
  $deadline=(Get-Date).AddSeconds(20)
  do{try{$health=Invoke-RestMethod ($url+'tv/health') -TimeoutSec 2;$ready=$health.service -eq 'trolley-tv' -and $health.readOnly -eq $true}catch{};if(-not $ready){Start-Sleep -Milliseconds 500}}while(-not $ready -and (Get-Date) -lt $deadline)
 }
 if(-not $ready){throw 'TV gateway did not become ready; see output/operations/logs'}
 Write-Host ('TV host ready: '+$url)
 if(-not $NoBrowser){Start-Process ($url+'?lang=th')}
}catch{Write-Error $_;exit 1}finally{Pop-Location}
