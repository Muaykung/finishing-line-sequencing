param([string]$ServerUrl,[int]$WaitSeconds=180,[switch]$Windowed,[switch]$ValidateOnly)
$ErrorActionPreference='Stop'
function Resolve-TrolleyTvUrl([string]$Value){
 $uri=$null
 if(-not [uri]::TryCreate($Value,[UriKind]::Absolute,[ref]$uri)){throw 'Enter a full URL such as http://192.168.1.10:4185/'}
 $ip=$null
 if($uri.Scheme -ne 'http' -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or $uri.AbsolutePath -ne '/' -or -not [Net.IPAddress]::TryParse($uri.Host,[ref]$ip)){throw 'Use the private IPv4 TV host URL, with no credentials, path or query'}
 $bytes=$ip.GetAddressBytes()
 if($bytes.Length -ne 4 -or -not ($bytes[0] -eq 10 -or $bytes[0] -eq 127 -or ($bytes[0] -eq 192 -and $bytes[1] -eq 168) -or ($bytes[0] -eq 172 -and $bytes[1] -ge 16 -and $bytes[1] -le 31))){throw 'Use a company private IPv4 address'}
 if($uri.Port -lt 1024 -or $uri.Port -in @(4180,4182)){throw 'Use the TV gateway port, normally 4185'}
 return $uri.AbsoluteUri
}
try{
 $folder=Join-Path $env:LOCALAPPDATA 'TrolleyStudioTV';$settings=Join-Path $folder 'display.json'
 if(-not $ServerUrl -and (Test-Path -LiteralPath $settings)){$ServerUrl=(Get-Content -LiteralPath $settings -Raw | ConvertFrom-Json).serverUrl}
 if(-not $ServerUrl){$ServerUrl=Read-Host 'TV server URL (example http://192.168.1.10:4185/)'}
 $url=Resolve-TrolleyTvUrl $ServerUrl
 if($ValidateOnly){@{serverUrl=$url;readOnly=$true} | ConvertTo-Json -Compress;exit 0}
 if($WaitSeconds -lt 5 -or $WaitSeconds -gt 900){throw 'WaitSeconds must be between 5 and 900'}
 $edgeCandidates=@(${env:ProgramFiles(x86)},$env:ProgramFiles,$env:LOCALAPPDATA) | Where-Object {$_} | ForEach-Object {Join-Path $_ 'Microsoft\Edge\Application\msedge.exe'}
 $edge=$edgeCandidates | Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1
 if(-not $edge){throw 'Microsoft Edge was not found. Ask IT to install an approved supported browser/Windows setup.'}
 $null=New-Item -ItemType Directory -Path $folder -Force
 @{serverUrl=$url} | ConvertTo-Json | Set-Content -LiteralPath $settings -Encoding UTF8
 Write-Host ('Waiting for Trolley Studio at '+$url)
 $deadline=(Get-Date).AddSeconds($WaitSeconds);$ready=$false
 do{
  try{$health=Invoke-RestMethod -Uri ($url+'tv/health') -TimeoutSec 3 -UseBasicParsing;$ready=$health.service -eq 'trolley-tv' -and $health.readOnly -eq $true -and $health.backendAvailable -eq $true}catch{$ready=$false}
  if(-not $ready){Start-Sleep -Seconds 2}
 }while(-not $ready -and (Get-Date) -lt $deadline)
 if(-not $ready){throw 'The TV server is not ready. Check the host PC, network, allowed client IP and IT firewall rule; run this launcher again when ready.'}
 $profile=Join-Path $folder 'EdgeProfile'
 $existing=Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" -ErrorAction SilentlyContinue | Where-Object {$_.CommandLine -and $_.CommandLine.Contains($profile)}
 if($existing){Write-Host 'The dedicated Trolley TV browser is already running. If its address or display mode changed, close that window with Alt+F4 and run this launcher again. Saved settings apply to the next launch.';exit 0}
 $arguments=@('--no-first-run',('--user-data-dir="'+$profile+'"'))
 if($Windowed){$arguments+=@('--new-window',($url+'?lang=th'))}else{$arguments+=@('--kiosk',($url+'?lang=th'),'--edge-kiosk-type=fullscreen')}
 Start-Process -FilePath $edge -ArgumentList $arguments
 Write-Host 'TV dashboard opened. Alt+F4 closes the full-screen window. No backend software is needed on this mini PC.'
}catch{Write-Host ('Trolley TV: '+$_.Exception.Message) -ForegroundColor Red;exit 1}
