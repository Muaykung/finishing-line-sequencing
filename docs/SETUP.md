# Setup on Windows

For a complete procedure you can follow without Codex, use [Manual Windows setup](MANUAL-SETUP.md). It includes both validated terminal prompts and editing all four private configuration files by hand.

## Recommended: guided advisor setup

Follow [ADVISOR-QUICKSTART.md](ADVISOR-QUICKSTART.md). Double-click `setup-advisor.cmd` after IT installs the Windows prerequisites below. The script prepares the project Python/npm dependencies when missing, prompts for authoritative Moulding/Paint paths and SQL instance/database, validates connections and saves ignored local settings. It refuses reconfiguration while the API is running. Writing stays disabled unless deliberately enabled and the whole-load rule is acknowledged. It does not reset source reviews, inventory or history.

`check-connections.cmd` runs read-only checks. Install-only preparation is `setup-advisor.ps1 -InstallOnly`; `-NoLaunch` skips the optional app launch. The manual steps below remain available.

For the complete connection and operating procedure, see the [advisor integration guide](ADVISOR-INTEGRATION-GUIDE.md). Copyable placeholder configuration templates are under `docs/examples/`.

## Requirements

- Windows, Python 3.12, Node.js 24 and npm.
- Microsoft SQL Server Express, reachable as `.\SQLEXPRESS` by default, with
  Windows authentication and permission to create/use `TrolleyTrackingPilot`.
- ODBC Driver 18 for SQL Server.
- Installed Windows desktop Microsoft Excel for optional column M writeback, with an interactive Windows account and edit permission on the actual source workbook. Reading saved files alone does not require Excel automation.
- Microsoft Edge in the standard Windows installation location for the included
  browser checks. Running the application only requires a modern WebGL browser.

These are the versions/configuration used for the supplied local verification.
The frontend's installed Vite package permits Node 20.19 or Node 22.12 and above;
the recommended reproducible setup here uses Node 24.

## Install and launch

Extract the handover or clone the repository into a local folder. In PowerShell
from that folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location demo-3d
npm ci
Set-Location ..
.\start-main.cmd
```

The normal launcher starts the website (4180) and record service (4182), reusing healthy running instances. The record service creates the
dedicated SQL database/schema idempotently; an administrator may need to grant
database creation permission for first setup. It does not overwrite an existing
database. Fresh clones contain no live records, camera passwords or SQL backups.

For the current shared-parking flow, use start-main.cmd. A fresh clone starts with all positions Needs check and no private Excel source paths. Configure locally saved workbooks as described in [Excel records](EXCEL-RECORDS.md). Never mark places empty without a physical check in the real database.

The runtime Python dependency is pyodbc. Camera/marker code, print-marker dependencies, NumPy/OpenCV and Three.js are no longer part of this application. The optional workflow-image generator uses Pillow separately; prebuilt advisor images/PDFs are included.

## SQL configuration

Guided setup saves SQL values in private `output/deployment.json`, used by both the app and backup commands. Explicit environment variables take precedence. Malformed saved settings fail clearly rather than silently selecting a different database.

Default instance: `.\SQLEXPRESS`; database: `TrolleyTrackingPilot`. For a different
local SQL installation, set `TROLLEY_SQL_SERVER` and `TROLLEY_SQL_DATABASE` in the
launching environment. Do not commit local environment files or passwords.
The dedicated schema is also available as `database/schema.sql` for SSMS review.

The active backend is Microsoft SQL Server. Existing historical database tables are preserved, but new databases initialize only active parking tables. SQLite migration and camera history services were removed. Other-PC browser access and authenticated
staff roles require a separate deployment design; services currently bind to
127.0.0.1 only.

## Verify

```powershell
.\.venv\Scripts\python.exe prepare_submission.py
```

This runs all backend tests (including real, isolated SQL integration tests),
frontend units, build and Edge browser flows. It then creates a dated handover
ZIP and hash manifest. Backend verification needs permission to create/drop
databases matching `TrolleyTrackingPilot_Test_<generated id>`; production is not
used as the disposable test database. Existing camera settings are not changed
and physical camera tests are not performed.

## Operations

`backup-database.cmd` creates and verifies a new local SQL backup.
`check-operations.cmd` shows saved startup/backup/task evidence. For a deliberate
recovery rehearsal, run the following; it restores into a new generated test
database, performs integrity checks and removes that test database:

```powershell
.\.venv\Scripts\python.exe maintenance.py backup --test-restore
```

To configure the current user's sign-in startup and daily backup on a new PC:

```powershell
powershell.exe -NoProfile -File .\install-automation.ps1
```

Tasks run under the signed-in Windows account; the default daily time is 18:00
local Windows time. Configure the workstation for Bangkok time to match the
pilot's intended schedule. A clone does not install those tasks automatically.
