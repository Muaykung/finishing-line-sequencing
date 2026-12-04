# Manual Windows setup / ติดตั้งและเชื่อมต่อด้วยตนเอง

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Updated 21 October 2026. This guide works without Codex. You need the project files, a Windows PC, the installed prerequisites and access to the actual saved workbooks.

For the optional stronger-PC server plus mini-PC/TV arrangement added in November, see [TV display setup](TV-DISPLAY.md). That guide adds a read-only display connection; the worker/API installation below remains on the stronger PC.

**Scope:** one application PC, Microsoft SQL Server, one shared 50-space parking area, Station 1 `Scan Mould`, and Station 2 **`PAINT IAM` only**. The website runs on the PC; GitHub stores the source and guides. A new installation does not include another PC's SQL records or the private real-data demo.

**ภาษาไทย:** ทำตามขั้นตอนด้านล่างได้โดยไม่ใช้ Codex จุดสแกน 1 ใช้ไฟล์ Moulding / `Scan Mould` จุดสแกน 2 ใช้ไฟล์ Paint / `PAINT IAM` ตำแหน่งว่างจริงต้องให้พนักงานตรวจสอบก่อนใช้งาน

## 1. Prepare the PC

Ask IT to install these project prerequisites:

| Requirement | Used for |
|---|---|
| Windows and a signed-in Windows user | Runs the application and desktop Excel automation |
| Python 3.12, including the `py` launcher | Python API and SQL integration |
| Node.js 24 with npm | Website dependencies and development server |
| SQL Server Express, or the agreed SQL instance | Dedicated parking database |
| Microsoft ODBC Driver 18 for SQL Server | Python-to-SQL connection |
| Licensed desktop Microsoft Excel | Optional guarded column M writing |
| A modern browser | Main website; supplied browser tests use Windows Edge |

Use compatible 64-bit Python and ODBC installations. Install Python/Node from approved vendor packages; resolve installation restrictions with IT. Dependency installation also needs an approved package-network connection.

The Windows account must be able to connect to SQL using **Windows authentication**. For a new database it needs creation rights, or IT must create a dedicated empty database first and grant the required schema/data permissions. Use `TrolleyTrackingPilot`; do not point the app at an unrelated factory or SQL system database.

Open PowerShell and check:

```powershell
py -3.12 --version
node --version
npm.cmd --version
```

Expect Python 3.12.x and Node 24.x. If Python 3.12 is missing, a different Python version does not satisfy `py -3.12`. After installing Python/Node, reopen PowerShell so PATH changes take effect.

For the default SQL Express instance, IT can check its service with:

```powershell
Get-Service -Name 'MSSQL$SQLEXPRESS'
```

It should be running. Another instance can have a different service name. You do not need to configure SQL passwords for this Windows-authenticated project.

## 2. Download and locate the project

1. Open [akkhrawin-nair/Trolley-Tracking](https://github.com/akkhrawin-nair/Trolley-Tracking).
2. Select **Code → Download ZIP** and extract it.
3. For the commands below, put the extracted project at `C:\TrolleyStudio`. If you use another folder, replace that path. An extracted ZIP can add another folder level: use the folder that actually contains `requirements.txt`, `start-main.cmd` and `demo-3d`.
4. Open PowerShell in that project folder.

```powershell
Set-Location -LiteralPath 'C:\TrolleyStudio'
Get-ChildItem README.md, requirements.txt, start-main.cmd
```

All three files should be listed. If not, correct the current folder before continuing. Use a fresh folder for a new PC; preserve an existing installation's private configuration and SQL backups during an upgrade.

Git is optional. If Git is installed, this is an alternative to downloading a ZIP, using a destination that does not already exist:

```powershell
git clone https://github.com/akkhrawin-nair/Trolley-Tracking.git C:\TrolleyStudio
Set-Location -LiteralPath 'C:\TrolleyStudio'
```

## 3. Install the application dependencies

Run each command from the project folder. No virtual-environment activation is needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix .\demo-3d ci
```

Check Python dependencies and the SQL driver:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import pyodbc; print(pyodbc.drivers())"
```

`pip check` should report no broken requirements, and the driver list must include `ODBC Driver 18 for SQL Server`.

If an installation command fails, resolve the error before continuing. A company proxy/firewall may need IT approval. `npm.cmd` avoids relying on a PowerShell `npm.ps1` wrapper.

## 4. Prepare the two real workbook paths

Use the authoritative saved `.xlsx` files available to the application account through the organization's approved local/shared/sync process. A SharePoint website URL is not a filesystem path. Files available only as cloud placeholders may need to be made available locally first.

| Role | Workbook | Exact worksheet |
|---|---|---|
| Station 1 / incoming | `02.Scan_WO_Moulding_2026.xlsx` | `Scan Mould` |
| Station 2 / outgoing | `04.Scan_WO_PAINT_2026.xlsx` | `PAINT IAM` |

Example paths below use a placeholder folder. Replace them with real accessible paths on this PC:

```powershell
Test-Path -LiteralPath 'C:\FactoryData\02.Scan_WO_Moulding_2026.xlsx'
Test-Path -LiteralPath 'C:\FactoryData\04.Scan_WO_PAINT_2026.xlsx'
```

Both should return `True`. The app reads saved values; unsaved Excel edits are not new scan events. `PAINT OE`, Grind and Packing are reference-only for this pilot.

The process owner must confirm **one completed Moulding row = one whole cart load = one position**. Split loads and partial departures require a different agreed workflow. Agree which fields mean the job is ready; the reader currently validates saved identifying fields and quantity rather than interpreting Excel's Status column as production approval.

## 5. Configure the connections in the terminal

For manual installation with validated prompts, run:

```powershell
.\.venv\Scripts\python.exe .\connection_setup.py --interactive
```

The app/API must be stopped before reconfiguration. On a new installation, configure before launching it. If you previously started the two manual terminals described in step 6, use Ctrl+C in those terminals first, after pending writes finish.

Answer the prompts:

| Prompt | Enter |
|---|---|
| SQL Server | Usually `.\SQLEXPRESS`; otherwise the instance supplied by IT |
| Dedicated pilot database | `TrolleyTrackingPilot`, or the agreed dedicated database |
| Moulding workbook path (02) | Full actual saved path to the Moulding file |
| Paint workbook path (04) | Full actual saved path to the Paint file |
| Whole-cart decision | `YES` only after the process owner confirms the whole-load rule |
| Enable automatic M writes | Leave blank initially for read-only Excel operation, or enter `ENABLE` when approved and ready for the guarded write trial |

The prompts validate the saved worksheets and SQL connection, then save local settings under ignored `output/`. This setup does not edit Excel cells, move carts, reset inventory or clear source-review flags. If the SQL database does not exist, SQL creation rights are checked; the normal API launch initializes the database/schema.

For column M writing, the workbook owner must approve column M and the account must have edit access. Desktop Excel and an interactive signed-in session are required. The writer can add the approved M1 header when blank and write the confirmed space to the exact original row's M cell; read [column M setup and guards](EXCEL-WRITEBACK.md).

If you prefer editing configuration files yourself instead of using the prompts, use [the fully manual JSON alternative](#fully-manual-json-alternative) below.

## 6. Start the website and API

The normal launcher is:

```powershell
.\start-main.cmd
```

It starts the API on **4182** and website on **4180** and reuses healthy processes. It initializes the dedicated SQL schema without resetting existing records.

Open **http://127.0.0.1:4180/?lang=th** on the same PC. English is available in the header. This localhost deployment does not make the website accessible from another PC or smart TV; a display physically connected to this PC can show its browser.

### Fully manual server launch: two PowerShell windows

You can run the services directly instead of using the launcher. Use these windows only when the same ports are not already being served by this project.

**Window 1: API**

```powershell
Set-Location -LiteralPath 'C:\TrolleyStudio'
.\.venv\Scripts\python.exe .\record_service.py
```

**Window 2: website**

```powershell
Set-Location -LiteralPath 'C:\TrolleyStudio'
npm.cmd --prefix .\demo-3d run dev
```

Leave both windows open while using the app. Ctrl+C stops the service in that window. Direct launch avoids the launcher script, but optional native Excel writing still needs the approved PowerShell/Excel automation environment. Ask IT to resolve script-policy restrictions; this guide does not change machine security policy.

## 7. Check the connections

In another PowerShell window at the project folder:

```powershell
.\.venv\Scripts\python.exe .\connection_setup.py --check
```

Or double-click `check-connections.cmd`. It reads readiness information and does not edit business data. Exit code 0 means connection checks are ready; 2 means checks are pending/failed; 1 indicates a setup/check exception. Read the named check instead of treating every pending result as a crashed website.

Useful read-only API checks while the API is running:

```powershell
Invoke-RestMethod 'http://127.0.0.1:4182/api/health'
Invoke-RestMethod 'http://127.0.0.1:4182/api/excel-writeback'
```

Confirm the website opens, SQL is available, both saved sources can be read, and the writer is either intentionally paused or ready for the approved trial. On a new database the 50 positions begin **Needs check**. A successful connection check does not witness factory work; `readyForFactoryUse` is not an automated acceptance certificate.

## 8. Complete one supervised real cycle

1. Physically inspect the starting inventory. Confirm a genuinely empty space using **Check this space**. Record existing parked loads where needed.
2. Let the first saved workbook reads establish history. They do not turn historical rows into new arrivals or departures.
3. Save a new approved complete Moulding row after the baseline. Review the incoming work and full quantity in the website.
4. Reserve a suggested/other confirmed free space, physically park the cart, then confirm placement.
5. If the writer is enabled, check that the exact original Moulding row's M cell contains the chosen space and the website reports **Saved**. **Pending** is not proof of an Excel save.
6. Save a later matching `PAINT IAM` scan. Confirm the correct load has left and the space is actually empty before confirming departure.
7. Confirm only that position becomes available. Column M keeps the historical position; current occupancy comes from SQL.

Use the [acceptance worksheet](ACCEPTANCE-CHECKLIST.md#single-load-trial-worksheet-complete-on-the-floor) for worker/advisor sign-off. Confirm model aliases and finishing compatibility with the process owner. Nearby model advice and the finishing lookup do not approve the manufacturing schedule or combine different loads into one space.

## Fully manual JSON alternative

This section replaces step 5 only. Stop this project's API before changing settings. Preserve any existing `output/` configuration; the following examples are for a fresh installation.

Create the folder:

```powershell
New-Item -ItemType Directory -Path .\output -Force | Out-Null
```

Use Notepad to create these four UTF-8 files. Enable filename extensions in File Explorer so `.json` files do not accidentally become `.json.txt`. Forward slashes in the path examples are accepted on Windows and avoid JSON backslash escaping. Replace `C:/FactoryData/` with the real approved folder.

**`output/deployment.json`**

```json
{
  "server": ".\\SQLEXPRESS",
  "database": "TrolleyTrackingPilot"
}
```

**`output/excel-sources.json`**

```json
{
  "station1": "C:/FactoryData/02.Scan_WO_Moulding_2026.xlsx",
  "paint": "C:/FactoryData/04.Scan_WO_PAINT_2026.xlsx"
}
```

**`output/excel-writeback.json`**

```json
{
  "enabled": false,
  "station1": "C:/FactoryData/02.Scan_WO_Moulding_2026.xlsx"
}
```

**`output/connection-decisions.json`**

```json
{
  "wholeLoadConfirmed": false
}
```

These initial examples deliberately leave writing and the whole-load decision unconfirmed. After the process owner confirms the rule, record `wholeLoadConfirmed: true` with the actual confirmation time as `recordedAt`, or rerun the validated interactive prompts to record that decision. Enable writing by setting `enabled` to `true` only when the rule, workbook owner approval and write access are established. The writer's `station1` path must identify the same original file as the reader's path.

Explicit `TROLLEY_SQL_SERVER` / `TROLLEY_SQL_DATABASE` environment variables override JSON settings. Inspect unexpected overrides with:

```powershell
Get-ChildItem Env:TROLLEY_SQL_*
```

Correct conflicting overrides with the maintainer/IT before launching. All four configuration files remain private and must not be uploaded to GitHub.

## Troubleshooting without Codex

| Symptom | What to check |
|---|---|
| `py -3.12` cannot find Python | Install Python 3.12 with the launcher; reopen the terminal |
| `node`/`npm.cmd` not found | Install Node.js 24 with npm; reopen the terminal |
| `npm ci` or pip fails | Correct project folder, installed version and approved package-network access |
| Missing ODBC driver | Install matching ODBC Driver 18; rerun the Python driver-list command |
| SQL connection fails | SQL service/instance name, Windows account access and dedicated database rights |
| Missing workbook/sheet | Actual locally available path, filename and exact `Scan Mould` / `PAINT IAM` sheet |
| Setup says API already running | Stop only this project's verified API process before reconfiguring |
| Website port already occupied | Identify the existing process; reuse the correct project or stop only its verified service |
| Old rows do not appear as incoming jobs | First reads establish a historical baseline; test a later new saved complete row |
| All spaces need checking | Normal fresh state; confirm physical inventory rather than inventing free spaces |
| Excel writing paused | Writer disabled intentionally; enable only for the approved trial |
| Column M pending/blocked | Save/close conflicting workbook sessions; ask the owner/IT for edit rights; keep the queued assignment |
| Source or writer needs review | Inspect the changed/ambiguous source with the supervisor; review notes do not clear the restriction |
| Browser opens but data unavailable | API window/log, SQL connection and source checks; frontend and API are separate processes |

To identify a listener before stopping anything, use:

```powershell
Get-NetTCPConnection -LocalPort 4180,4182 -State Listen |
  Select-Object LocalPort, OwningProcess
```

Use Task Manager's Details/command-line view to confirm the PID belongs to `record_service.py` or this project's Vite process in the intended project folder. Do not stop every Python/Node process on the PC. Launcher logs are under `output/operations/logs/`.

## Later launches, updates and backup

- Later launches: double-click `start-main.cmd`, or use the two manual terminal windows.
- Before updating an existing installation: finish pending writes, preserve private `output/` settings and run `backup-database.cmd`. Keep the backup and company data private.
- Stop the verified project services, update source using your chosen Git/ZIP method while preserving private data, and reinstall dependencies if their files changed. Restart both services and rerun connection checks. The launcher reuses healthy processes, so a code update needs an actual API restart.
- A new PC does not inherit another PC's parking history by downloading GitHub. If history must move, have the maintainer/IT perform an approved SQL backup/restore and verify the target connection. Avoid two independent databases claiming to represent the same physical parking area.
- See [the integration guide](ADVISOR-INTEGRATION-GUIDE.md) for recovery and operating boundaries, and [GitHub handover notes](GITHUB.md) for verification evidence.

The [guided quick start](ADVISOR-QUICKSTART.md) remains available if you prefer `setup-advisor.cmd` to perform dependency preparation and configuration prompts. Both paths run without Codex.
