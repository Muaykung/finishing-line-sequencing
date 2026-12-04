# Trolley Studio TV launcher

Download **Trolley-TV-MiniPC.zip** from the [TV pilot release](https://github.com/akkhrawin-nair/Trolley-Tracking/releases/tag/tv-pilot-2026-11-18) directly on the mini PC. Extract the ZIP and open its `Trolley-TV-MiniPC` folder. If GitHub requests authentication, use an account with repository access. You can also download the repository ZIP and use its `mini-pc` folder.

Copy this whole folder to the mini PC. It needs Windows PowerShell and a supported Microsoft Edge installation; Python, SQL Server, Node and Excel stay on the stronger server PC.

1. Double-click **Check-TV-PC.cmd** on the mini PC. Note Windows version and its company-network IPv4 address. The check is read-only and uploads nothing.
2. On the stronger PC, configure the read-only TV gateway for the correct host/mini-PC addresses and obtain the scoped company-network permission described in the [TV setup guide](https://github.com/akkhrawin-nair/Trolley-Tracking/blob/main/docs/TV-DISPLAY.md).
3. Double-click **Open-Trolley-TV.cmd**. Enter the actual TV URL when prompted, such as `http://192.168.1.10:4185/` (example only). The launcher waits for the host and opens the dashboard full-screen. Alt+F4 closes it.

The saved URL and separate Edge profile are stored locally under `%LOCALAPPDATA%\TrolleyStudioTV`. To change the URL, close the existing TV window with **Alt+F4**, then run `Open-Trolley-TV.cmd -ServerUrl http://YOUR-HOST-IP:4185/ -Windowed` using the real private IPv4 address. An existing window keeps its old address until closed and reopened.

If running the PS1 directly reports that scripts are disabled, use the extracted **Open-Trolley-TV.cmd**. It starts only its adjacent bundled script with a process-scoped PowerShell execution policy. It does not save an execution-policy change for your user or machine, and company Group Policy still takes precedence. If company policy continues to block it, ask IT to approve/sign the launcher. Keep all five extracted files together.

Start with manual launches. After the connection/restart tests pass, an approved shortcut in `shell:startup` can open the display when this Windows user signs in. This does not configure automatic login or turn on the host PC remotely. Company firewall, Windows support, sleep and sign-in policies remain with IT.

## Alternative: create the fullscreen startup shortcut from PowerShell

Use this if the browser can open the working TV URL manually but the older launcher/shortcut still fails. Run it **on the mini PC**, not the application host. First move only the old Trolley startup entries from `shell:startup` to the Desktop as backups, so two entries do not compete.

Open ordinary Windows PowerShell. Replace the example URL below with the exact URL that already works in the mini PC browser, then paste the block. It detects the actual Edge installation and uses a dedicated profile, so the shortcut does not depend on the default browser's URL association or an assumed Edge path. It changes no execution policy, firewall, administrator permissions or automatic Windows login.

```powershell
$trolleyUrl = 'http://192.168.1.10:4185/?lang=th' # EXAMPLE: replace with the verified TV URL
$trolleyEdge = @(
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
  "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (!$trolleyEdge) { throw 'Microsoft Edge was not found' }
$trolleyPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'Trolley TV.lnk'
$trolleyLink = (New-Object -ComObject WScript.Shell).CreateShortcut($trolleyPath)
$trolleyLink.TargetPath = $trolleyEdge
$trolleyLink.Arguments = '--kiosk "' + $trolleyUrl + '" --edge-kiosk-type=fullscreen --no-first-run --user-data-dir="' + "$env:LOCALAPPDATA\TrolleyStudioTV\TVProfile" + '"'
$trolleyLink.Save()
Invoke-Item -LiteralPath $trolleyPath
```

The final line opens the new shortcut immediately. Check all 50 slots and the TV fit, then restart **only the mini PC**, sign in, and verify it opens automatically. Keep the application host running. Alt+F4 exits the TV window. This direct shortcut does not wait for an offline host: the host/network must already be ready. The normal bundled launcher provides the readiness wait.

If the server's DHCP address changes, update the shortcut URL and any saved launcher settings. Ask IT for an approved DHCP reservation/stable address so this is not a daily repair. Do not pick an arbitrary static company-network address.
