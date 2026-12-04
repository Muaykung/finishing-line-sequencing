[CmdletBinding()]
param([string]$ProjectRoot=$PSScriptRoot,[switch]$Disable)
$ErrorActionPreference='Stop'
$startRoot=[IO.Path]::GetFullPath($ProjectRoot)
if(-not(Test-Path -LiteralPath (Join-Path $startRoot 'record_service.py') -PathType Leaf)){throw 'Choose the Trolley Studio application folder.'}
$startOutput=Join-Path $startRoot 'output'
$null=New-Item -ItemType Directory -Path $startOutput -Force
$startSetting=Join-Path $startOutput 'supervisor-start.json'
$startTemporary=Join-Path $startOutput ('supervisor-start.'+[guid]::NewGuid().ToString('N')+'.tmp')
try {
 @{enabled=(-not $Disable.IsPresent)}|ConvertTo-Json|Set-Content -LiteralPath $startTemporary -Encoding UTF8
 Move-Item -LiteralPath $startTemporary -Destination $startSetting -Force
} finally {
 if(Test-Path -LiteralPath $startTemporary){Remove-Item -LiteralPath $startTemporary -Force}
}
if($Disable){Write-Output 'Supervisor start control disabled.'}else{Write-Output 'Supervisor start control enabled on this application PC.'}
Write-Output 'No live start was applied. Parking records, source restrictions and Excel files are unchanged.'
