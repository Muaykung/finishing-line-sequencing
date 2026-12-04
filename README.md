# Finishing line Sequencing: shared parking and collection

The dashboard, browser title and loading screen now use **Finishing line Sequencing**. On the main PC, the top-right **Priority parameters / ตั้งค่าลำดับงาน** button opens the existing live Scheduling editor inside the dashboard. Save strategy/weights/day-window changes in that editor, then close it to refresh the display. The companion Planning website must be running locally on port 8000. A separate-tab link is provided. The TV remains read-only; source paths, Windows task names and SQL identifiers retain their existing names for compatibility.

**Taking over this project?** Read [handoff.md](handoff.md) for the current architecture, automatic Excel workflow, startup/recovery steps, verified results and remaining factory acceptance.

**Workflow updated 19 November 2026:** New completed original 02 Moulding rows receive an automatic confirmed-free space and exact column M instruction before the worker parks. A later uniquely matched complete PAINT IAM scan automatically frees that space. The website displays assigned destinations and scan-derived availability. Factory acceptance is still pending. Use current `main` source; the 18 November release ZIP predates these changes. See the [current automatic workflow](docs/AUTOMATIC-PARKING.md).

**Download the prepared packages:** [TV pilot release](https://github.com/akkhrawin-nair/Trolley-Tracking/releases/tag/tv-pilot-2026-11-18). Download **Trolley-TV-MiniPC.zip** on the mini PC, extract it, then run `Check-TV-PC.cmd`. **TrolleyStudio-Advisor.zip** contains the full application source, built website, setup guides and software-verification evidence for the application PC. The packages exclude company workbooks, live database files and private connection settings; connect those locally during setup. This is a pilot handover, with workplace acceptance still pending.

**Advisor connection setup:** Start with the [bilingual quick start](docs/ADVISOR-QUICKSTART.md). Double-click `setup-advisor.cmd` to prepare application dependencies and enter the two workbook paths / Windows-authenticated SQL connection without editing JSON. Use `check-connections.cmd` for read-only readiness checks. Factory acceptance remains separate.

**Setting up without Codex?** Follow the [standalone manual Windows setup guide](docs/MANUAL-SETUP.md): download, prerequisites, copyable PowerShell commands, SQL/Excel configuration, two-terminal launch, connection checks, troubleshooting and updates.

**TV connected to an older mini PC:** follow [TV display setup](docs/TV-DISPLAY.md). The stronger PC runs SQL/Excel and the worker application; the mini PC opens a separate read-only display. The `mini-pc` folder contains the diagnostics and full-screen browser launchers. LAN access is opt-in and restricted to configured private client addresses; no firewall changes are automatic.

Track saved work orders in one shared parking area: **Lane A, A1-A25**, beside **Lane B, B1-B25**. Station 1 and Station 2 are scanning points, not separate parking areas. Workers keep their existing Excel scanning process; Microsoft SQL Server stores parking assignments and audit history.

**Confirmed handover scope (21 October 2026): Station 2 uses `PAINT IAM` only.** `PAINT OE` remains reference-only. The automatic IAM-only release matches this scope; the real whole-cart cycle and physical departure still require factory acceptance.

The existing [workflow picture](docs/images/trolley-project-flow.png) documents the older confirmation-based flow; use the current incoming flow below for the 19 November update.

## Start and understand the project

**Advisor: start with the [complete integration guide](docs/ADVISOR-INTEGRATION-GUIDE.md).** It covers how the two scan points, saved Excel files, app, SQL Server and column M writer connect, plus installation, private configuration templates, operating steps and unresolved live-trial gates.

- [Advisor review brief](docs/ADVISOR-BRIEF.md) ([PDF](docs/ADVISOR-BRIEF.pdf)).
- [How it works](docs/HOW-IT-WORKS.md) and [operator guide](docs/OPERATOR-GUIDE.md).
- [Windows setup](docs/SETUP.md): Python, Node.js, SQL Server Express and ODBC Driver 18.
- Run `start-main.cmd`, then open http://127.0.0.1:4180/.

GitHub hosts the source and documentation. The Python service and SQL Server must run on a configured Windows PC; GitHub Pages cannot run this complete application.

## Current worker flow

1. Physically check the starting inventory. Unknown places remain **Needs check**; the app never assumes they are empty.
2. Station 1 reads later saved rows from **02.Scan_WO_Moulding_2026.xlsx / Scan Mould**. Its first read establishes history and creates no new jobs.
3. After supervised live start, the program selects a confirmed-free position automatically for each new complete, unambiguous row. It prefers the same material nearby, then the same confidently identified model, then the first free position. Each row gets its own space; loads are never merged.
4. In the same SQL transaction it reserves the space and queues the exact row's **column M** instruction. The native Excel writer saves and independently reads back the cell. Locked files retry the same assignment; conflicts stay held for review.
5. Workers read the saved A1/B1/etc. in their existing installed Excel and move the cart. No website placement click is needed. The dashboard says **Assigned**, not physically confirmed parked; pending/saved/review instructions are shown per space.
6. A later new PAINT IAM scan that uniquely matches work order, material, whole quantity and unit automatically frees its assigned space. Saved M and source chronology must be valid. Partial/duplicate/changed records stay held. The website identifies scan-derived availability; it does not claim a physical empty-space check. Original M stays as history.

**Review records** shows saved observation history, linked parking references and reviewer decisions. Notes do not clear source flags or authorize a movement.

For explicitly selected existing loads saved before the live start, the host can [queue existing incoming rows](docs/EXISTING-INCOMING-LOADS.md) without resetting history or inventory. They then use the same automatic allocator and exact-row writer; loads wait when no recorded free space is available.

The [Finishing display](docs/FINISHING-DISPLAY.md) shows which recorded cart to collect next in the bottom-left **COMEC OE** and bottom-right **COMEC IAM** panels: parking space, DB/model, work order and quantity. It reuses saved Scheduling priorities, validates the current assignment and reads explicit Excel routing. Unrouted carts stay shared; already drawn/finished/held jobs are excluded. See [Excel routing and source connection](docs/COLLECTION-QUEUES.md), including the reproducible companion reader patch. System details remain available through the compact status control.

**Supervised live start** provides a separate host-only preview and explicit confirmation for an agreed new tracking window. It preserves old events/notes/row metadata, excludes old scans from movement commands and changes no parking/Excel cells. Mutation is disabled by default; source/save-access/inventory checks remain required. See the [manual supervisor procedure](docs/SUPERVISED-LIVE-START.md). The TV cannot open or execute this control.

## Excel and private data

The reader observes saved XLSX values. An enabled native Excel writer queues the exact original Moulding row on **automatic assignment**, before physical parking. Pending, saved, paused, blocked access and review states are visible on the website. Column M is not cleared on departure. Manual legacy placement confirmation remains compatible, but automatic instructions cannot be cancelled or converted to physical confirmations through that older reservation path. See [Excel writeback setup and limits](docs/EXCEL-WRITEBACK.md). Native writable-open access and private-copy saving have been checked on the host; real original-cell save/cloud sync and worker acceptance still need the agreed trial.

Configure private local paths in ignored `output/excel-sources.json`; see [Excel records](docs/EXCEL-RECORDS.md). Do not commit workbooks, extracted production rows, database files/backups, source configuration, credentials or screenshots containing real records.

## Current components

| Component | Responsibility |
|---|---|
| `demo-3d/index.html`, `src/parking.js`, `src/parking-model.js` | Main 50-position layout, SQL status and worker actions |
| `record_service.py` on 4182 | Loopback API; localhost origin checks and validated JSON commands |
| `parking_store.py` | Initial physical inventory, positions, loads and audited assignments |
| `excel_records.py`, `scan_queue.py` | Read-only saved values, historical baseline and changed-row detection |
| `excel_writeback.py`, `write_excel_position.ps1`, `stop_excel_writer.ps1` | Exact-row M instruction outbox, native Excel guards/backup, independent saved-cell readback and owned-process timeout cleanup |
| `automatic_allocation.py`, `placements.py` | Automatic incoming assignments, nearby-product ranking, audited reservations and legacy manual compatibility |
| `automatic_release.py`, `releases.py`, `src/releases-ui.js` | Exact whole-load PAINT IAM automatic release, chronology/source guards, audit and display; legacy manual compatibility |
| `scan_reviews.py`, `src/reviews-ui.js` | Saved history and append-only reviewer decisions |
| `sqlserver_store.py`, `database/schema.sql` | Microsoft SQL Server schema and Windows authentication |

The normal launcher starts web port **4180** and record API **4182**, reusing healthy services. It does not start a camera. The worker web/API bind to localhost. The optional read-only TV gateway defaults to loopback **4185** and requires explicit configuration for LAN access. Staff names are self-reported; staff login and remote worker commands are not implemented.

## Validation

Local verification on 18 November 2026: **289 tests passed: 206 backend, 23 frontend unit and 60 browser tests**, plus the frontend production build. All retained tests cover the current parking workflow, setup, Excel integration, SQL data and recovery. Browser checks include desktop and phone layouts, concurrent commands, stale data, supervised start and safe retry behavior, plus the read-only TV gateway. They do not prove real floor inventory, native original-workbook saving, overnight operation or workplace scan timing.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
Set-Location demo-3d
npm test
npm run build
npm run test:browser
```

See [acceptance checklist](docs/ACCEPTANCE-CHECKLIST.md) and [remaining work](docs/PARKING-WORKFLOW.md). `prepare_submission.py` runs the checks and creates an allowlisted handover ZIP.

## Overnight observation and recovery

Install the current automation with `install-automation.ps1 -TvHost` on the configured application PC. The runtime task samples service health every minute and can invoke the normal launcher after two failed service checks. Its private report observes the actual 18:00-06:00 Bangkok window; it does not declare a future night passed. Run `check-runtime.cmd` to read the result. See [setup, recovery limits and factory acceptance](docs/OVERNIGHT-AND-RECOVERY.md).

## Before operational use

- Complete the real starting inventory and a supervised reserve/park/scan/release cycle.
- Validate source-position selection for repeated active orders; agree on partial departures and grouping capacity.
- Apply an authorized supervised live start after its checks; historical notes remain documentation, while individual ambiguous-row corrections still require the process owner's decision.
- Validate the implemented guarded column M writer against the actual company workbook, including app-process permissions, save/close access windows and recovery.
- Agree on waiting-time limits and availability notifications; plan authenticated multi-PC deployment if needed.

Camera code, tutorials, marker fixtures and old simulation/3D pages were removed from the application and handover. Existing SQL history and private recovery backups are preserved; startup no longer imports old SQLite records or reads camera journals.

### Source-position choice

Outgoing work now offers an explicit position chooser when several active loads share a work order. No candidate is preselected. After the worker selects and physically checks the source place, the server revalidates that exact assignment/version; the other matching places remain occupied. Partial quantities and source/row review flags remain blocked. See [Release workflow](docs/RELEASE-WORKFLOW.md).

Historical source-position chooser verification (19 October 2026): **183 backend tests, 77 frontend unit tests and 86 browser tests passed**; production build passed. Desktop and phone chooser layouts were inspected. The main records service was restarted and the running outgoing screen passed a read-only browser check. Tests used isolated databases and mocked browser data, not live parking assignments. A real supervised workflow trial remains outstanding.

## Thai and English interface

Thai is the default language. Use the language selector in the main page header to choose ไทย or English. An explicit English choice is retained until changed. The choice is retained on refresh; direct links can use `?lang=th` or `?lang=en`. The active shared-parking dashboard, initial checks, incoming work, reservations, departures and record-review screens support both languages. Work-order numbers, material codes, position IDs and stored API statuses stay unchanged. Existing product descriptions and worker-entered notes retain their original text. Dates use Bangkok time and Gregorian years in both languages. Close any open worker dialog before switching languages.

The main parking interface uses locally bundled Sarabun (regular, medium, semibold and bold), sourced from [Google Fonts](https://github.com/google/fonts/tree/main/ofl/sarabun). Its SIL Open Font License is included at `demo-3d/src/fonts/OFL-Sarabun.txt`. No external font connection is needed when using the website.

Visual branding reference: [Bendix Thailand](https://www.bendix.co.th/th-th). The active parking interface uses its cyan/charcoal/white direction, with the public Bendix logo saved locally as demo-3d/src/bendix-logo.svg. Green and amber retain their parking-status meanings.

### Whole-load rule and real-floor trial

Reservations require one completed Excel row to represent one complete cart load and one parking position. The form keeps the row quantity read-only; the API rejects partial/excess quantities. The process owner must confirm this matches factory practice before live use. Split/grouped loads are not supported.

The [acceptance checklist](docs/ACCEPTANCE-CHECKLIST.md#single-load-trial-worksheet-complete-on-the-floor) includes an unsigned step-by-step worksheet. Real acceptance is still pending: authoritative-file access, source-review resolution, physical initial inventory and a supervised placement → original column M save → Paint departure cycle. Automated tests do not replace these checks.

## Model parking and finishing lookup

The current dashboard shows identified models, suggests a confirmed free space near the same material or model, and provides a read-only finishing lookup with map highlights and oldest-placement ordering. Loads and product variants remain separate. Numeric SAP names and explicit DB names are not assumed to be aliases. See [model parking and finishing](docs/MODEL-PARKING-AND-FINISHING.md) for rules and limits.

### Details for every parking space

Each reserved/occupied slot shows its recognized model (or `?` if unidentified). Hover or focus to access the full accessible name; click to inspect the load details. **All slot details / รายละเอียดทุกช่อง** opens a searchable 50-space overview with states, work orders, materials, full descriptions, quantities and placement times. Exact position searches such as B1 show that one slot. This overview is read-only, updates with the parking snapshot and clears old load details if the connection fails.

### Latest private real-data verification

On 21 October 2026, all 20 copied Moulding rows still matched the original work-order, material, model and quantity values after a 15.69-hour hold in an isolated SQL database, without reseeding. All 20 rendered load details and browser reloads were checked. Parking positions and times were simulated; Excel writing was disabled and production parking records were unchanged. See the [sanitized verification summary and remaining factory acceptance steps](docs/GITHUB.md#latest-verification-21-october-2026). Company data and the private replay database are not published.

A second, fresh 20-row sample on 21 October also passed source-cell, SQL, rendered-detail and 60-second reload/hold comparisons. The selected Moulding values stayed unchanged, no Excel writes were performed, and production parking records stayed unchanged. This sample did not exercise a new IAM departure; saved OE history is outside the confirmed release scope.
