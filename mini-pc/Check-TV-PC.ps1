$ErrorActionPreference='Stop'
try{
 Write-Host 'Run this on the mini PC. Read-only local diagnostics; nothing is uploaded.'
 Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber | Format-List
 Get-CimInstance Win32_ComputerSystem | Select-Object @{Name='RAM_GB';Expression={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Format-List
 Get-CimInstance Win32_Processor | Select-Object Name | Format-List
 Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -notlike '127.*' -and $_.AddressState -eq 'Preferred'} | Select-Object InterfaceAlias,IPAddress | Format-Table
 Write-Host 'Copy the Windows version and company-network IPv4 address into the chat. Check with IT if more than one address is shown.'
}catch{Write-Host $_.Exception.Message;exit 1}
