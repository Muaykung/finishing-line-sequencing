# TV display: server PC plus mini PC

This deployment keeps SQL, saved Excel observation, column M automation and worker actions on the stronger Windows application PC. The mini PC runs only Edge to display the existing dashboard through a separate **read-only gateway**. AnyDesk/Quick Assist are not required for normal display use.

The application PC must remain powered on, awake, connected and signed into the approved Windows account. Native Excel automation requires that interactive session. The mini-PC launcher cannot remotely power on, sign into or start a stopped application PC.

## Stage 1: identify and prepare the mini PC

On the mini PC, download **Trolley-TV-MiniPC.zip** from the [TV pilot release](https://github.com/akkhrawin-nair/Trolley-Tracking/releases/tag/tv-pilot-2026-11-18), extract it and open the `Trolley-TV-MiniPC` folder. Sign into an authorized GitHub account if requested. Alternatively, copy the repository's `mini-pc` folder using an approved share/USB transfer. No Python, Node, SQL or Excel installation is needed there. A supported Windows/browser installation, Windows PowerShell and Microsoft Edge are needed. Verify the old PC's Windows version with IT; its hardware specification alone does not establish OS/browser support or actual TV performance.

Double-click **`Check-TV-PC.cmd` on the mini PC**. It displays Windows version, RAM, CPU and local IPv4 addresses without changing settings or uploading anything. Identify its company-network IPv4 address. Both PCs need a permitted network path; being connected to the same Wi-Fi name does not prove peer connections are allowed.

Ask IT for stable/reserved IPv4 addresses for both devices. Address changes require updating the host allowlist and the mini-PC URL.

## Stage 2: local host test before network exposure

From the application project's folder on the stronger PC:

```powershell
npm.cmd --prefix .\demo-3d run build
.\start-tv-host.cmd
```

With no TV settings file, the gateway listens only on `127.0.0.1:4185`. It serves the built website, not the Vite development server. The normal worker screen remains on loopback 4180 and API on loopback 4182. SQL is not exposed for the TV.

Open **http://127.0.0.1:4185/?lang=th** on the host for a local check. The header must say TV/read-only. Click slot details, model filters and finishing lookup. Confirm writes are not available. Use `http://127.0.0.1:4185/tv/health` to check the gateway and backend state separately.

The gateway rejects POST/PUT/PATCH/DELETE and serves only selected GET routes. Hiding write controls is a convenience; the HTTP gateway independently enforces read-only access. A failed API read uses the existing app's unconfirmed/cleared-data behavior and polling retries.

Current original-workbook access and process sign-off still matter. A working TV connection does not establish that incoming Excel files are readable or that a physical placement/departure happened. Resolve source reviews and workbook access through the existing procedures; do not reset inventory or source flags for a display test.

## Stage 3: configure the LAN connection

First stop only this project's verified TV gateway process, using its PID/command line in Task Manager. Do not stop every Python/Node process. Keep the existing worker API's loopback/origin restrictions unchanged.

The following addresses are **examples**, not your devices' addresses:

```powershell
.\.venv\Scripts\python.exe .\tv_server.py --configure --bind 192.168.1.10 --client 192.168.1.20
```

Replace `192.168.1.10` with the host PC's private IPv4 and `192.168.1.20` with the mini PC's IPv4. This saves ignored `output/tv-host.json` only; it does not start a listener or change firewall rules. Wildcard binding and an empty LAN client list are rejected. The host and configured mini PC can read the TV gateway. Configuration changes require a verified gateway restart.

Ask IT to permit inbound **TCP 4185 to the host from that mini-PC IPv4 only**, on the approved company network/profile. Do not disable Windows Firewall, expose SQL/API ports, open router/Internet ports or relax the worker API's origin checks. If client isolation or company policy blocks the connection, IT must approve and configure the network path.

Restart using `start-tv-host.cmd`. Open `http://HOST-IP:4185/tv/health` from the mini PC. The response should identify `trolley-tv`, `readOnly: true` and `backendAvailable: true`. A 403 means client/host/network configuration needs checking; a 503 means the backend is not ready; connection failure can indicate firewall, isolation, wrong IP or a stopped host.

## Stage 4: mini-PC full-screen launcher

Double-click **`Open-Trolley-TV.cmd`** in the copied folder. On first use, enter the approved host URL, for example `http://192.168.1.10:4185/`. Use your actual host address. The launcher:

- Validates a private IPv4 HTTP TV URL and remembers it under that mini-PC user's `%LOCALAPPDATA%\TrolleyStudioTV\display.json`.
- Waits up to three minutes for a recognized, healthy read-only gateway.
- Opens Edge full-screen using a dedicated local profile; it does not need your normal browser profile or credentials.
- Reports an existing dedicated TV browser instead of deliberately opening another instance.
- Does not install software, start remote programs, change firewall/sleep settings, store remote-login passwords or change machine security policy.

The CMD invokes its adjacent PS1 with `-ExecutionPolicy Bypass` for that PowerShell process only. This handles a local process/user default that otherwise rejects the bundled unsigned script, without saving a user/machine policy change. It cannot override company Group Policy. If execution remains blocked, IT must approve/sign the launcher; do not change Group Policy. Extract the ZIP before launching and keep the companion files together. This per-process behavior is covered by a Windows regression test that verifies a later shell retains its original Restricted process policy. See [Microsoft execution-policy behavior](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies/).

Alt+F4 closes the full-screen window. For a normal window during setup:

```powershell
.\Open-Trolley-TV.cmd -Windowed
```

To change the remembered URL after the host address changes, first close the existing Trolley TV window with **Alt+F4**, then run:

```powershell
.\Open-Trolley-TV.cmd -ServerUrl http://192.168.1.10:4185/ -Windowed
```

An already-open dedicated browser keeps its current address and display mode. The launcher saves the new URL for the next launch and tells you to close the old window and run it again; it does not interrupt other Edge windows.

If the host is not ready, the launcher shows a clear error rather than pretending the dashboard loaded. Resolve it and run the launcher again. After a loaded dashboard loses backend connectivity, its existing polling clears unconfirmed load data and retries. Test a full network/server outage separately on the actual mini PC; a completely unreachable page at first load cannot show the app's reconnect state.

## Startup and TV settings

Start with manual launches. After both-device tests pass, configure the application PC's existing Trolley automation to include the TV gateway:

```powershell
.\install-automation.ps1 -TvHost
```

This selects `start-tv-host.ps1 -NoBrowser` in the existing `TrolleyTrackingPilot-Start` task, keeping one application startup entry. Run it as the approved signed-in application account. Supply the existing `-BackupAt HH:mm` if your backup schedule differs from the default 18:00. The installer also manages the project backup task; it checks both occupied task names before making changes and refuses unknown executables, extra actions or unexpected arguments. Later installer runs retain an already-selected TV mode. Removal recognizes either owned main-only or TV action.

For a PC without that automation, a per-user Startup shortcut is an alternative. Use one application startup method. The mini PC uses its own per-user Startup shortcut:

| PC | Shortcut target |
|---|---|
| Application PC, if not using its scheduled startup task | `start-tv-host.cmd -NoBrowser` in the actual application folder |
| Mini PC | `Open-Trolley-TV.cmd` in its copied `mini-pc` folder |

These are per-user sign-in launches. Creating a shortcut or task does not make either device log in automatically. Ask IT about the approved sign-in, sleep and display-power policy. Do not configure automatic login/password storage as part of this guide. The TV host launcher reuses healthy existing services; no broad process termination or worker-API exposure is needed.

For the mini PC, first keep the extracted launcher folder in a permanent location such as Documents. Right-click its working `Open-Trolley-TV.cmd`, choose **Create shortcut**, then copy that shortcut. In File Explorer's address bar, enter `shell:startup`, press Enter and paste the shortcut there. Double-click the shortcut to test it before testing a Windows sign-out/sign-in. Use a shortcut to the launcher, not a copied CMD separated from its PS1. The host must already be running; the mini-PC launcher waits up to three minutes for it. [Microsoft Startup-folder instructions](https://support.microsoft.com/en-us/windows/experience/startup-boot/configure-startup-applications-in-windows).

Connect the TV over HDMI, verify Windows display resolution/scaling, and use Edge's full-screen view. Test actual legibility and CPU/RAM use on the older mini PC. Company operating-system/browser support and network permission remain IT decisions.

## Acceptance checklist

- [ ] Host local worker UI and SQL health pass; original Excel-source problems are visible and not bypassed.
- [ ] Host-local TV page loads, reads data and cannot save a parking/review/release command.
- [ ] Mini PC reaches only the approved TV address; an unapproved device is rejected.
- [ ] All 50 slots and model/slot-detail dialogs are readable on the real TV.
- [ ] A normal host-side recorded update appears through polling without a manual page reload.
- [ ] Backend interruption clears stale load claims; data recovers after restoration.
- [ ] Reboot/sign-in startup is checked on both machines without duplicate application/browser instances.
- [ ] LAN/HDMI/CPU/RAM performance is measured on the actual devices and accepted by the advisor.

Local synthetic tests do not sign off this checklist. The live plant placement → original column M → new PAINT IAM scan → physical departure trial remains a separate acceptance step.
