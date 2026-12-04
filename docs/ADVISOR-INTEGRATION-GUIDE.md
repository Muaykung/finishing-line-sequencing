# Advisor integration guide: connect the complete parking pilot

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

For the guided connection process, start with [ADVISOR-QUICKSTART.md](ADVISOR-QUICKSTART.md), `setup-advisor.cmd` and `check-connections.cmd`. The guide below remains the detailed reference.

Updated **20 October 2026 (Asia/Bangkok)**. This is the main technical handover and operating guide. Read it before connecting company files. [Advisor brief](ADVISOR-BRIEF.md) explains the business purpose; [acceptance checklist](ACCEPTANCE-CHECKLIST.md) records the real trial.

**สรุปสำหรับหน้างาน:** ระบบติดตามงานบนรถเข็นและช่องจอด A1–A25 / B1–B25 จากรายการ Excel ที่บันทึกแล้ว พนักงานต้องยืนยันจอดและยืนยันนำออก ระบบไม่ได้เห็นการเคลื่อนที่จริงด้วยกล้อง คอลัมน์ M เก็บช่องที่เคยจัดให้รายการนั้น ส่วนช่องว่างปัจจุบันให้ดูที่เว็บไซต์

## 1. What the project does and what it does not do

There is **one shared parking area**, with adjacent Lane A and Lane B, 25 fixed spaces each. A1 and B1 are parking positions, not unique carts and not separate production stations. Carts are interchangeable. The tracked assignment is **work/load + material + quantity + position**, with an internal load/assignment UUID.

The existing worker process is retained:

1. Station 1 scans/enters work in its existing Excel workflow and **saves the file**.
2. The app detects a later completed row, and a worker reviews the actual load.
3. The website suggests a confirmed free space; the worker reserves it.
4. After physically parking the cart, the worker confirms placement. SQL records occupancy and queues the original row's position for **column M**.
5. Station 2 scans/records work in its existing Paint workbook and saves it.
6. An exact eligible load match is reviewed; a worker confirms departure and the empty space. SQL marks that space available again.

The website is an event/status display, **not continuous physical tracking**. It does not know a cart moved until the relevant worker confirmation. Scanning twice does not toggle in/out. There is no camera, YOLO, GPS or permanent cart label dependency in this active workflow.

| Supported now | Still requires agreement or implementation |
|---|---|
| Saved local Excel observation; persistent historical baseline | Direct live Excel add-in/unsaved-cell or SharePoint/Graph event integration |
| 50 positions, physical initial checks, reservation and parking confirmation | Automatically determining the floor's starting inventory |
| Guarded, optional Moulding column M write after confirmation | Pop-up instructions inside the worker's Excel window |
| Exact whole-load Paint release; explicit source choice for repeated active orders | Accepting ambiguous/changed source rows or partial departures automatically |
| Thai default, English option, larger display and phone layouts | Authenticated staff roles, LAN/multi-PC deployment, production hosting |
| Audit history, idempotent request replay, backup tools | Grouping multiple assignments in one position or allocating one row across multiple carts |

The website ranks the server's confirmed free positions near an active load with the **same material code first, then the same recognized model**. When no usable nearby match exists, it keeps the existing server order (A1, B1, A2, B2, ...). Workers can choose another offered free position. This is advisory grid proximity, not measured travel distance or a manufacturing schedule. Loads remain in separate spaces, and all server version/physical-confirmation checks remain active. The physical board displays A1 → A25 and B1 → B25. See [model parking and finishing lookup](MODEL-PARKING-AND-FINISHING.md) for model identification, variant handling and finishing lookup.

**Confirmed Station 2 scope on 21 October 2026: `PAINT IAM` only.** `PAINT OE` is reference-only and does not feed departures. This matches the implemented observer. A saved historical Paint record is not a new scan or proof that a space is empty; the supervised acceptance cycle must include a new IAM observation and worker-confirmed departure.

## 2. How all parts connect

```mermaid
flowchart TD
    S1[Station 1 scanner and existing Excel workflow] --> M[Saved Moulding workbook: Scan Mould]
    S2[Station 2 scanner and existing Excel workflow] --> P[Saved Paint workbook: PAINT IAM]
    M --> R[Python saved-file observers: approximately every 10 seconds]
    P --> R
    R --> DB[(Microsoft SQL Server)]
    UI[Browser dashboard on application PC: port 4180] --> API[Python API on application PC: port 4182]
    API --> DB
    DB --> API
    API --> UI
    API --> C[Worker confirms physical parking]
    C --> TX[One SQL transaction: occupied assignment and Excel outbox]
    TX --> W[Background native Excel writer]
    W --> G[Verify original row, file access and destination; make backup]
    G --> MOUT[Moulding column M: A1 or B1 etc.]
    MOUT --> V[Saved-file readback and write status]
    V --> DB
    API --> D[Worker confirms exact Paint departure and empty space]
    D --> FREE[SQL frees position; M retains recorded history]
```

### Actual connection boundary

The reader uses **locally saved/synced `.xlsx` paths** accessible to the application PC. A SharePoint web URL is not a source path. If workers edit files on different PCs, IT must provide the correct synchronized/local copies or an approved shared-file arrangement. The app does not prove that a locally synced file is the newest cloud version.

USB barcode scanners normally feed the existing station software/Excel entry workflow. This project does not configure scanner hardware, change existing Excel macros, or intercept scanner input directly. Workers continue using their current Excel process; completed saved rows are the integration boundary.

**Current deployment is one Windows PC.** The browser and API bind to 127.0.0.1. Two physical scan stations can supply two files, but two separate worker PCs cannot yet open this local UI remotely. For a supervised pilot, use the application PC with an agreed operator/confirmation arrangement. A TV connected to that PC can show the browser. A smart TV or another PC needs a separate approved network deployment design. Do not just open firewall ports or change the bind address.

GitHub contains the source and documentation. GitHub Pages cannot run the Python API, Windows Excel automation or SQL Server.

## 3. Responsibilities before connecting real work

| Person | Responsibility |
|---|---|
| Advisor/process owner | Confirm that one source row corresponds to the intended physical load, work-order rules, quantity units, slot capacity and exception handling |
| IT/workbook owner | Identify authoritative file copies, ensure local sync and edit rights, support SQL/ODBC/desktop Excel, resolve access-denial rules |
| Application maintainer | Install/configure, retain SQL and Excel backups, inspect errors, deploy verified updates, support recovery |
| Station 1 operator | Save the scan, verify actual cart quantity, reserve the displayed space, park and confirm |
| Station 2 operator | Save Paint scan, choose the correct eligible source if needed, physically verify departure/empty space and confirm |
| Supervisor | Check starting inventory, investigate flagged/missing/repeated source rows, authorize the live trial |

Staff names typed into forms are **self-reported**, not authenticated logins. The Windows service account is recorded separately. Opening the website is not proof of authorization or accurate floor inventory.

## 4. Installation on the advisor's PC

### Guided connection tool

`setup-advisor.cmd` prepares missing application dependencies and asks for two saved workbook paths, SQL instance and a dedicated database. It validates the expected sheets and checks Windows-authenticated SQL access without creating/editing production data. Existing unrelated databases and system database names are rejected. It saves private `output/deployment.json`, source/writer config and a whole-load acknowledgment; it preserves optional Grind/Packing paths. The main app and backup commands load those SQL settings, with explicit environment variables taking precedence. Configuration requires the API to be stopped. Interrupted/failed config writes are rolled back on reported file I/O failures; rerun setup after an interruption before launching the app. Never run setup concurrently with app startup.

`check-connections.cmd` is read-only: SQL/schema, saved sheets, desktop Excel registration, source write handle, whole-load acknowledgment and current observer/inventory status. It does not prove successful native saving, cloud freshness or real floor acceptance. It never clears flags or writes movement data. Factory permissions/review resolution/physical checks still need the responsible people.

### Requirements

- Windows workstation, interactive user signed in; desktop **Microsoft Excel** installed for column M writes.
- Python 3.12; Node.js 24/npm are the recommended verified setup. See the package engine requirement in `demo-3d/package.json`.
- Microsoft SQL Server Express, default instance `.\SQLEXPRESS`; ODBC Driver 18 for SQL Server; Windows authentication.
- The chosen Windows account can create/use the dedicated pilot database. Full backend tests additionally need create/drop rights for generated `TrolleyTrackingPilot_Test_*` databases.
- Saved/synced workbooks available locally. Read rights are required for both sources; write rights to the actual Moulding file are separately required for M output.
- Edge at the configured Windows path for the supplied browser tests. Ordinary UI use needs a modern browser.

### Fresh clone only

```powershell
git clone https://github.com/akkhrawin-nair/Trolley-Tracking.git
Set-Location Trolley-Tracking
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location demo-3d
npm ci
Set-Location ..
```

Do not reinstall over a running workstation until its configuration and database are backed up. A fresh clone does not contain live SQL data, private source paths, credentials or the local development-only demo server. `?demo=...` is not a supported parking-data seeding option.

### Select the database before first launch

Defaults are `TROLLEY_SQL_SERVER=.\SQLEXPRESS` and `TROLLEY_SQL_DATABASE=TrolleyTrackingPilot`. Optional current PowerShell session overrides:

```powershell
$env:TROLLEY_SQL_SERVER='.\SQLEXPRESS'
$env:TROLLEY_SQL_DATABASE='TrolleyTrackingPilot'
```

Use the same intended settings for startup, backup and tests. An already-running API keeps its existing environment; changing these variables does not move that process to another database. Avoid starting a second pilot with a different database for the same parking area.

Initialize the complete schema if needed:

```powershell
.\.venv\Scripts\python.exe -c "from sqlserver_store import initialize_database; initialize_database()"
```

The normal API startup also runs this idempotent initializer. It creates missing tables/positions and does not reset existing inventory or erase source history. `sqlserver_store.py` plus the modules it initializes are the implementation authority; [database/schema.sql](../database/schema.sql) is the SSMS-readable reference.

## 5. Configure the real Excel sources privately

Example templates are in [examples/excel-sources.example.json](examples/excel-sources.example.json) and [examples/excel-writeback.example.json](examples/excel-writeback.example.json). They contain placeholder paths only. On a **fresh installation**, from the repository root:

```powershell
New-Item -ItemType Directory -Path .\output -Force | Out-Null
if ((Test-Path .\output\excel-sources.json) -or (Test-Path .\output\excel-writeback.json)) {
    throw 'Private configuration already exists. Inspect it; do not overwrite it.'
}
Copy-Item .\docs\examples\excel-sources.example.json .\output\excel-sources.json
Copy-Item .\docs\examples\excel-writeback.example.json .\output\excel-writeback.json
```

Edit the copied files to use approved, absolute local `.xlsx` paths. Stage the real files using the organization's existing sync/access procedure; do not upload them to GitHub.

`output/excel-sources.json`:

```json
{
  "station1": "C:\\FactoryData\\02.Scan_WO_Moulding_2026.xlsx",
  "grind": "C:\\FactoryData\\03.Scan_WO_GRIND_2026.xlsx",
  "paint": "C:\\FactoryData\\04.Scan_WO_PAINT_2026.xlsx",
  "packing": "C:\\FactoryData\\05.Scan_WO_Pack_Online_2026.xlsx"
}
```

Station 1 and Paint are the active inputs. Grind and Packing are optional read-only references. Exact sheet names matter:

| Source | Sheet | Fields used by the app | Role |
|---|---|---|---|
| Moulding | `Scan Mould` | C material; D quantity; E work order; F description/model | Incoming work |
| Paint | `PAINT IAM` | D work order; E material; F description; G quantity in sets | Outgoing work |
| Paint | `PAINT OE` | D work order; E material; F description; G quantity | Browse/reference only |
| Grind | `COMEC IAM`, `COMEC OE` | D description; E work order; F quantity | Browse/reference only |
| Packing | `2026` | D work order; E material; F description; G quantity | Browse/reference only |

The active observers normalize quantities to **sets**. Paint column H/pieces is not a replacement for G/sets. A completed active row requires a nine-digit `60xxxxxxx` work order, nine-digit `220xxxxxx` material code, positive quantity with up to three decimal places, and a supported description length. The app reads cached formula values; a formula error or missing cached value cannot prove completion.

**Completion is field validation, not production approval:** the observer does not use Moulding column J/Status as a readiness switch, and it does not verify that every factory processing step finished. The description may be absent. If the existing Excel Status or another field is the authoritative completion signal, agree on and implement that mapping before live use. A:L are captured for row-identity protection, not all interpreted as business inputs.

**Supported load contract:** This version enforces one completed Excel row = one whole cart load = one position. The reservation form displays the saved quantity read-only; the API rejects smaller or larger quantities without consuming the source row or position. Numerically equal decimal forms are accepted. This is a software restriction, not a verified claim about factory practice. The advisor/process owner must confirm it before live use. If one order row spans several carts, stop and design split allocation first. Partial departures and grouping several loads in one position are not implemented.

The source path is hashed into the persistent source identity. Replacing, moving or repointing a live source can require review. Do not change configuration to a different copy just to dismiss an error, and do not delete the SQL baseline to restart it as if it were new.

## 6. Enable column M only after checking access

`output/excel-writeback.json` starts disabled:

```json
{
  "enabled": false,
  "station1": "C:\\FactoryData\\02.Scan_WO_Moulding_2026.xlsx"
}
```

The writer path must be the **same original Station 1 path** used by the reader. Before enabling, the owner must approve M1/header and the corresponding M data cells, backup storage, account access and the physical workflow. Then change `enabled` to `true` locally. This is explicit configuration, not a browser permission button.

The writer uses installed desktop Excel in its own hidden process. It disables macros/events and external-link updates, verifies the captured original A:L values/formulas (including supported shared formulas), and refuses a different destination value/formula, merged cell or unsupported header. It creates a private original-file backup and verifies the saved M cell through a separate XLSX readback.

Only the matching **M row**, and **M1 when empty**, are authorized output. M contains A1/B1/etc.; statuses, clocks and instructions stay on the website. Departure does **not** erase M: this column is historical. Use the website/SQL to identify current free spaces.

| Condition | Result / response |
|---|---|
| Reserve, browse, initial inventory check, or empty-reservation cancellation | No M write is queued |
| Confirm physical parking | Placement and one outbox entry commit together in SQL |
| Workbook busy, inaccessible or native save unavailable | Placement remains saved; write stays pending and retries |
| Changed row, missing original row identity, conflicting M or protected/unsupported destination | Stops for review; no conflicting cell is overwritten |
| Native refresh connections or known volatile formulas/defined names | Stops for review; these workbooks need a separate approved integration |
| Save succeeded and separate readback matched M | Outbox shows saved |
| Crash after save but before acknowledgment | Same position can be safely verified again on retry |

The native writer needs a window in which it can obtain exclusive write access. If staff keep the workbook open continuously, this design may not deliver timely M output. Agree on save/close windows or commission a coauthoring-aware/add-in integration; do not treat this limitation as solved by this pilot.

New observations capture the original row identity. Older queued observations without it stop for review; they are not silently backfilled. Sorting/inserting/deleting/reusing rows while updates are pending can invalidate identity. The app never searches another row by work order alone.

The presence of your user account's edit access does not prove that the app's actual process/token can write. Check the app status. An explicit Windows deny overrides an allow. IT must resolve access rules; this project does not alter file ACLs, remove protection or bypass SharePoint policy. The 20 October workstation check reported read access but denied a write handle. This is a deployment observation, not a claim that the account lacks all access.

Full guard details: [EXCEL-WRITEBACK.md](EXCEL-WRITEBACK.md).

## 7. Start the complete application and inspect status

From the configured repository root:

```powershell
.\start-main.cmd
```

Open **http://127.0.0.1:4180/?lang=th**. English is an option; `?lang=en` selects it explicitly. Dates are Bangkok time with Gregorian years. Sarabun fonts are bundled locally.

The launcher starts/reuses the API on **4182** and Vite on **4180**, with hidden helper windows. Logs are in ignored `output/operations/logs/`; startup evidence is `output/operations/startup-status.json`. A healthy existing process is reused, so code upgrades need a controlled API restart; just opening the launcher does not reload already-imported Python modules. Identify the process owning the intended port before stopping it. Never kill all Python, Node or Excel processes.

Read-only diagnostic commands:

```powershell
Invoke-RestMethod http://127.0.0.1:4182/api/health
Invoke-RestMethod http://127.0.0.1:4182/api/excel/sources
Invoke-RestMethod http://127.0.0.1:4182/api/incoming
Invoke-RestMethod http://127.0.0.1:4182/api/placements
Invoke-RestMethod http://127.0.0.1:4182/api/releases
Invoke-RestMethod http://127.0.0.1:4182/api/excel-writeback
```

These responses may include production records; keep diagnostic output private. A SQL health result does not prove source freshness, available parking, a saved Excel update or physical departure.

| UI/endpoint status | Meaning |
|---|---|
| Parking `needs-check` / รอตรวจสอบ | Physical starting position is unconfirmed; not available for reservation |
| `available` / ช่องว่าง | A saved check or release records the position free |
| `reserved` / จองไว้ | Held for a load; not yet confirmed parked |
| `occupied` / มีรถเข็นจอด | Worker-confirmed saved occupancy |
| Source `monitoring` | Saved-file observer is operating; not proof of cloud freshness |
| Source `review` | Persistent source restriction; later rows cannot bypass it |
| Source `unavailable` | Read failed or last successful read is over 45 seconds old |
| Excel enabled, access blocked / รอสิทธิ์เขียนไฟล์ Excel | Writer configured, but app cannot obtain the source write handle |
| Excel pending / รอเขียนลง Excel | SQL confirmation exists, but M is not yet verified saved |
| Excel saved / เขียนลง Excel แล้ว | Saved M was independently verified; not a new occupancy count |
| Excel review / ต้องตรวจรายการ | Source/destination needs investigation; no automatic overwrite |

Backend observers and the writer run approximately every ten seconds. The visible page checks parking/write status about every five seconds; incoming/outgoing queues about every ten seconds when their dialogs are closed. Open dialogs are review snapshots and may require their Refresh button. This is polling plus sync/save latency, not an instant scan-event stream.

## 8. Carry out one real acceptance cycle

Use [ACCEPTANCE-CHECKLIST.md](ACCEPTANCE-CHECKLIST.md); do not mark any step complete from automated tests alone.

1. IT/owner confirms which Moulding/Paint files are authoritative, source columns and write access. The app must be able to read them; M output requires a real successful write trial.
2. A worker physically checks at least one actual space and records that initial check in the website. Record genuinely occupied spaces with verified load details. Do not bulk-invent 50 empty spaces.
3. Let both observers establish the historical baseline. Existing rows are history, not new scans. Resolve any source flags through an agreed supervisor/maintainer procedure before continuing.
4. Perform an approved real new scan at Station 1 and save/sync the workbook. Verify the new completed row and source timestamps on the website.
5. Check the actual cart contents and quantity, reserve a confirmed free space, and note the displayed position. The operator may choose another confirmed available space.
6. Physically park the correct cart. Enter the worker name/reason and confirm parking. The website should show occupied; the Excel status is a separate result.
7. Allow file access for the writer. Verify that M of the **same original row** contains the displayed position, that its backup exists, and that unrelated row data/formulas were preserved. Inspect the real workbook, not a demo copy or downloaded stale snapshot.
8. At Station 2, perform the later scan/save. Verify order, material, sets quantity and the proposed source position. Repeated eligible active orders require an explicit source choice; no candidate is preselected.
9. Confirm only when the load has actually departed and the original space is empty. Check that only that space becomes available, history remains, and M retains its recorded position.
10. Record results, exception behavior and sign-off. Do not simulate missing movements to make the trial appear complete.

If nobody is on the floor, stop before physical checks. As of this handover, the intern was away from the floor; real starting inventory and real end-to-end acceptance were not completed. The latest preparation check found both Station 1 and Paint sources had review flags for changed/missing rows. These were not automatically cleared.

## 9. Troubleshooting and recovery boundaries

| Symptom | Check / permitted next step |
|---|---|
| Browser cannot open 4180 | Run launcher; inspect startup logs and port ownership; verify Node/npm install |
| SQL unavailable | SQL instance running, ODBC installed, launching Windows identity/rights, environment matches intended DB; inspect API log |
| Read sources missing | Valid JSON, absolute local paths, exact sheet names, file saved/synced and readable by app account |
| New scan not shown | Saved file vs unsaved window, baseline vs genuinely new row, valid fields/cached values, sync delay, source freshness/review state |
| No available spaces | Physical starting inventory unconfirmed, or positions already reserved/occupied; do not force counts |
| Placement saved but M empty | Check enabled/access/pending/review separately; save/close file when appropriate; ask owner/IT about permissions |
| Paint cannot release | Source flags, historical/reused row, wrong material/quantity/unit, partial load, reservation not occupied, source time before placement, or incoming row changed |
| Duplicate work order | Distinguish source duplicate requiring review from multiple already-validated parked assignments; only the latter use the eligible position chooser |
| Unknown outcome after timeout | Keep same request details/UUID and retry or refresh to inspect. Do not issue a new movement just to dismiss the error |
| File moved, sorted, row removed or replaced | Preserve original files/history, investigate with owner and maintainer; no baseline-reset or auto-accept button exists |
| Review note marked checked but action still blocked | Expected: notes document findings; they do not clear source/outbox restrictions |

**Review resolution is not implemented as a general supervisor command.** Missing/changed rows must be investigated against the saved source and history. Document the authorized correction/migration procedure with the maintainer before operational use. Do not directly set SQL flags to zero, delete source observations or purge claims just to make the UI green. Outbox review jobs do not automatically retry after someone changes the file.

### Read-only SQL diagnostics for the maintainer

In SSMS, select the intended pilot database first. These queries do not change state. Their output includes operational identifiers and must stay private:

```sql
SELECT State, COUNT(*) AS PositionCount
FROM dbo.ParkingPositions GROUP BY State;

SELECT SourceKey, BaselineAt, LastReadAt, ReviewRequired, LastError
FROM dbo.ScanSources;

SELECT AssignmentId, PositionId, RowNumber, State, Attempts,
       LastError, LastAttemptAt, WrittenAt
FROM dbo.ExcelPositionWrites ORDER BY CreatedAt DESC;
```

For a local permission investigation, the owner/IT can inspect `Get-Acl -LiteralPath <approved-workbook-path>` and the identity running the API. Do not publish the ACL output and do not change permissions through a troubleshooting script without the owner's authorization.

### Backup and recovery

```powershell
.\backup-database.cmd
.\check-operations.cmd
# Deliberate rehearsal: restores into a separate generated test database.
.\.venv\Scripts\python.exe maintenance.py backup --test-restore
```

SQL backups are unique `COPY_ONLY`/`CHECKSUM` files in the SQL Server default backup folder. `output/operations/backup-status.json` records verification evidence; it is not the backup itself. The rehearsal uses a separate generated test database and removes that test copy; it does not restore over live parking. The backup includes the database; also check active parking, source queues, claims, release usage, reviews and Excel outbox when approving a real restore procedure. The rehearsal verifies integrity and reports counts for all 11 active workflow tables; real operational recovery still needs approval.

Excel originals made by the writer are separately stored in `output/excel-backups/`. Back up private source configuration and agreed workbook/sync settings separately. SQL `.bak` files do not contain the Excel files or local JSON configuration. Restoration of live data is an IT-supervised procedure: reconcile physical inventory and any M writes/consumed scan rows before resuming. Do not run two active writers against divergent restored databases.

The dashboard checks backup presence through SQL Server using `RESTORE HEADERONLY`, so the application account does not need direct access to SQL Server's protected backup directory. It accepts only the configured database and server, an application backup filename in the server's default local backup folder, and a matching undamaged copy-only backup header with checksums. Results are cached for at most 30 seconds and rechecked when the backup receipt changes. Missing or unreadable backups remain unconfirmed; the existing 36-hour freshness limit and failed-backup warnings still apply. Header inspection confirms presence and backup type, while checksum verification and the separate restore rehearsal provide the recovery evidence. Do not broaden folder permissions to make the dashboard indicator green.

Optional sign-in startup/daily backup: `powershell.exe -NoProfile -File .\install-automation.ps1`. It creates current-user interactive tasks, with a default 18:00 daily backup and sign-in attempts. Configure Windows for Bangkok time. It does not turn this into an unattended Windows service; Excel requires the intended signed-in desktop user.

## 10. Source and database map for the maintainer

| File/module | Responsibility |
|---|---|
| `start-main.cmd`, `start-main.ps1` | Start/reuse verified local web/API processes; startup logs |
| `demo-3d/index.html`, `src/parking.js`, `src/parking-model.js` | Position display, initial checks, saved-record/incoming/reservation interactions and write status |
| `src/releases-ui.js`, `src/reviews-ui.js` | Worker departure choice/confirmation and observation review notes |
| `src/parking-i18n.js`, `src/parking-th.js`, `src/fonts/` | Thai/English labels and local Sarabun fonts |
| `record_service.py` | Loopback HTTP routing and background observers/writer |
| `sqlserver_store.py` | Windows-auth SQL connections, active parking schema initialization and health checks |
| `parking_store.py` | Physical inventory, loads, assignments, position versions and audit |
| `excel_records.py` | Saved ZIP/XML values and original A:L row identity; read-only reader |
| `scan_queue.py` | Baselines, source path identity, fingerprints, later observation events and review restrictions |
| `placements.py` | Confirmed-free suggestions, reservation, parking confirmation and empty-reservation cancellation |
| `excel_writeback.py` | Confirmation-only durable outbox, configuration, retry and saved-M readback |
| `write_excel_position.ps1`, `stop_excel_writer.ps1` | Owned native Excel write/backup, row/formula guards and identity-checked timeout cleanup |
| `releases.py` | Exact whole-load match, explicit repeated-order source choice and consumed Paint row |
| `scan_reviews.py` | Append-only reviewer decisions; not a flag-reset module |
| `maintenance.py`, `backup-database.*`, `install-automation.ps1` | Backup/recovery checks and current-user automation |
| `prepare_submission.py`, `tests/`, `demo-3d/tests/` | Verification and allowlisted handover packaging |

| SQL table(s) | Meaning / link |
|---|---|
| `ParkingPositions` | 50 physical places, state/version/confirmation timestamps |
| `ParkingLoads` | Work order/material/description/quantity/unit, internal LoadId |
| `ParkingAssignments` | LoadId ↔ PositionId, reservation/placement/end state and timestamps |
| `ParkingAudit` | Worker/service identity, reason, request UUID, before/after state and receipt |
| `ScanSources` | Workbook path hash, baseline, freshness and persistent review flags |
| `ScanSourceRows` | SourceKey + RowNumber, original/new status, fingerprint and CurrentEventId |
| `IncomingScanEvents` | Immutable observation payloads and changed/missing row history |
| `PlacementClaims` | AssignmentId ↔ original source row/event; prevents double claims/reuse |
| `ReleaseUses` | Paint row/event consumed by one departed assignment/request |
| `ScanReviewNotes` | Versioned append-only decisions tied to observation history |
| `ExcelPositionWrites` | One confirmed assignment's original row, source identity, target position and pending/saved/review state |

Retired camera/metadata tables, if already present in an existing database, are preserved as historical data. This version does not create or use them, import SQLite metadata, or read camera journals. Fresh databases contain only the 11 active tables above.

### Transaction and replay rules

SQL serializes conflicting changes with application/row locks, expected versions and request UUIDs. A reservation consumes the active row once; physical confirmation inserts the M job in the same SQL transaction. File writing occurs later; **SQL placement success is not Excel-save success**. The writer serializes its jobs and replays the same already-saved value safely. Departure atomically closes the assignment/claim, consumes its Paint row and frees the position. Never infer current availability from an old receipt rather than refreshed state.

### API reference

Base: `http://127.0.0.1:4182`. The intended browser origins are `http://127.0.0.1:4180` and `http://localhost:4180`; cross-site requests are rejected. Read-only local diagnostic tools may have no Origin header. These checks are not staff authentication. JSON is required for POST; the supported request body is bounded. Private filesystem paths are supplied only through local configuration, never browser parameters.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health` | SQL/backup evidence, not full workflow readiness |
| GET | `/api/parking` | All saved positions |
| POST | `/api/parking/{position}/initial-check` | Audited physical initial inventory check |
| GET | `/api/parking/{position}/history?before=...` | Position audit pagination |
| GET | `/api/excel/sources` | Configured filenames/sheets, not absolute paths |
| GET | `/api/excel/records?source=station1&sheet=Scan%20Mould` | Browse latest 100 valid saved rows |
| GET | `/api/incoming?before=...` | Current later Station 1 events; queue pages of 50 |
| GET | `/api/placements` | Available positions and held reservations |
| POST | `/api/placements/reserve` | Reserve exact incoming event/version/space and actual quantity |
| POST | `/api/placements/{assignment}/confirm` | Physically parked confirmation; SQL + M outbox |
| POST | `/api/placements/{assignment}/cancel` | Physically empty reservation cancellation only |
| GET | `/api/releases?before=...` | Paint queue, eligibility and position choices |
| POST | `/api/releases/{event}/confirm` | Physically checked departure of selected assignment |
| GET | `/api/excel-writeback` | Enabled/access/counts/last write time; no write command |
| GET | `/api/reviews?source=station1` or `source=paint` | Observations for review; optional `before` |
| GET | `/api/reviews/{event}?before=...` | Row history, notes, source status and linked assignments |
| POST | `/api/reviews/{event}/notes` | Versioned investigate/escalate/checked note; no flag reset |

Reservation body fields: `eventId`, `positionId`, `quantity` (decimal string), `expectedVersion`, `requestId` (UUID), `reportedBy`, `reason`, `physicalChecked: true`. Confirmation/cancellation use only the last five fields. Departure adds `assignmentId`; repeated-order selection also requires `positionSelected: true`. Use actual IDs/versions returned by the API and actual worker acknowledgment; do not fabricate IDs or physical checks for a demo in the real database. Review-note bodies are defined in [RECORD-REVIEWS.md](RECORD-REVIEWS.md).

Typical errors: 400 invalid data, 403 origin restriction, 409 stale/conflicting state, 415 non-JSON body, 503 unavailable service or uncertain outcome. Retry an uncertain request with the **same UUID and same details**; a 409 requires refreshing/reviewing state. There is no supported API for blindly freeing an occupied cart, resetting historical baselines, clearing source flags or forcing an Excel overwrite.

## 11. Verification and advisor handover

Software evidence from the 20 October verified build: **141 backend tests, 18 frontend unit tests, 45 browser checks and build passed**. The complete SQL → native Excel M → simulated Paint → confirmed release cycle passed with a synthetic workbook and isolated SQL database. Native tests also checked changed/duplicate rows, original values/formulas, shared-formula comparison, calculation settings, backups, file locks and idempotent replay. These are software checks, not completed real-floor acceptance. Retired camera/simulation tests were removed with those features; the complete browser suite now covers only the active parking page. Regression coverage now verifies unexpected native JSON becomes a retryable writer error, malformed responses do not prevent a subsequent call, pending writes recover on the next tick, partial reservation quantities leave the source/space untouched, and visible blocked/pending Excel warnings fit 1280×720 and 1366×768 in Thai and English.

On a configured test PC:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
Set-Location demo-3d
npm test
npm run build
npm exec playwright test tests/parking.spec.js
Set-Location ..
```

The backend suite creates/removes isolated generated test databases; it needs SQL rights. Browser tests mock business data and exercise the main page; they do not prove that an actual shared Excel file saved. The complete current browser suite is `npm run test:browser` (45 checks). `prepare_submission.py` runs the packaging verification flow and writes a dated ZIP, logs, manifest and verification evidence. Hosted CI does not provision local SQL Server or conduct a workplace trial.

Keep company workbooks, extracted rows, SQL data/backups, local configuration, tokens and real-data screenshots private. Only placeholder config examples are public. Use one agreed Git revision for advisor acceptance; record the revision and actual trial date/signatures in the checklist. A GitHub push is not deployment on a factory PC and does not satisfy operational sign-off.

### Three immediate live-trial gates, and broader production scope

1. Resolve app-process write access to the original Moulding workbook.
2. Supervisor confirms current sources and applies the guarded [live-start procedure](SUPERVISED-LIVE-START.md) at an agreed pause, preserving earlier observations as history. Individual ambiguous-row corrections still need the process owner.
3. Physically establish starting inventory and perform the real cycle above.

These are the next **pilot acceptance gates**, not a promise that no additional engineering remains. Two-worker-PC operation/authentication, frequent Excel coauthoring, individual row-resolution commands, split/grouped loads, deployment hardening and workplace-tested recovery require additional design/verification if the factory needs them. Assign an owner and acceptance decision for each before everyday reliance.
