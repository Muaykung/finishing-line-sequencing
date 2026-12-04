# Finishing line Sequencing — project handoff

## Display name and advisor parameters update · 20 November 2026

The webpage is now named **Finishing line Sequencing**. The main-PC header has **Priority parameters / ตั้งค่าลำดับงาน**, which embeds the existing Scheduling page on loopback port 8000 and links to its actual strategy selector. The advisor can change oldest-first, earliest-finish or balanced strategy, age/finish weights and finish-window days using the existing form, validation, version conflict protection and save history. Save in that editor, then close the window to request fresh priorities. No second parameter store or new settings-write API was introduced. TV editing stays disabled. Existing installation folders, task names and SQL identities retain their original names.

Excel speed evidence: the earlier 12-load backlog took **74–320 seconds from queued assignment to saved original M**, including retry/lock delays. This is a historical batch measurement, not a single-load guarantee or a measurement of the worker PC's cloud refresh. The current reader/writer loops have ten-second idle waits in addition to reading, checking, native Excel saving and OneDrive sync. A7/A8 are written only after genuine eligible loads are allocated to them. A busy/locked original or source review can delay an instruction; do not bypass checks to promise instant writes. This UI update does not change the writer cadence or erase pending/history records.

Prepared: **20 November 2026 · Asia/Bangkok**  
Verified application revision: **`31c051b424d145707cf0c141465b5b1f8f21036a`**  
Repository: [akkhrawin-nair/Trolley-Tracking](https://github.com/akkhrawin-nair/Trolley-Tracking)

This document describes the current automatic Excel workflow. Earlier camera, simulator and website-confirmation designs are historical. **Software verification is complete for the checks recorded below; factory acceptance and the overnight result remain pending.** Counts and results here are dated observations, not a live inventory.

## 1. Purpose and agreed process

The project tells factory workers **where to park a completed cart load** and **which recorded cart to collect next**. It tracks loads and assigned spaces; it does not require a unique permanent identity for every physical cart.

- One shared parking area has two adjacent lanes: **A1–A25 and B1–B25**, 50 spaces total. The dashboard numbers each lane from 1 to 25 horizontally.
- **Station 1 and Station 2 are scan points**, not two separate parking areas.
- The user confirmed **one completed Moulding Excel row equals one complete cart load and one space**. Split loads and mixed/grouped carts are outside this contract.
- Workers keep their installed Excel scanning workflow. The program automatically chooses a recorded available space and writes the instruction into the exact original Moulding row's **column M**.
- The website displays assignments and collection guidance. Workers do not need to click a website placement confirmation in the current automatic flow.
- A later uniquely matched **whole-load PAINT IAM scan** automatically releases the assignment. Physical inventory still depends on the factory process being followed.
- Thai is the default language; English is available. Cameras and visual detection are not dependencies.

## 2. Architecture and machine responsibilities

| Component | Responsibility |
|---|---|
| Main/server Windows PC | Runs Trolley, Microsoft SQL Server, OneDrive/file synchronization, installed Excel automation, and the companion Finishing Scheduling processes |
| Main website · `127.0.0.1:4180` | Dashboard and host-side setup/review controls |
| Python API · `127.0.0.1:4182` | Reads saved scans, allocates/releases loads, serves SQL state and drives the guarded Excel writer |
| Microsoft SQL Server | Durable positions, loads, assignments, source observations, writer jobs and audit history; Windows authentication |
| TV gateway · configured host address, port `4185` | Serves the built website and an allowlisted read-only API to the mini PC |
| Mini PC + TV | Runs Edge/fullscreen startup only; no local SQL, Excel writer, Python or Node installation is needed |
| Separate Finishing Scheduling application | Reads Moulding/Grinding/Packing, maintains its SQL planning model and supplies ranked waiting work |

The configured pilot app folder is `C:\Trolley Tracking Pilot`. The companion application is `FMPT_Digital WO_App`, separate from this repository. Its normal web entry is port 8000; the retired port-8050 prototype is not used.

**The main PC must remain powered, awake, connected and signed in to the authorized Windows account.** The monitor can be switched off and the screen locked. Signing out, sleeping or shutting down interrupts the required session/services. The mini PC cannot power on or sign into the main PC.

The API and worker website remain on loopback. Only the read-only TV gateway uses the approved LAN configuration. Staff authentication and remote worker write commands are not implemented. GitHub hosts source/documentation, not this running backend.

## 3. Excel sources and automatic movement

| Source | Use | Trolley writes? |
|---|---|---|
| `02.Scan_WO_Moulding_2026.xlsx` · `Scan Mould` | Completed incoming load; WO, material, model, quantity/unit and exact source row | **Column M only**, through the enabled native writer |
| `03.Scan_WO_GRIND_2026.xlsx` | Finishing work drawn/collected; removes eligible work from pickup recommendations | No |
| `04.Scan_WO_PAINT_2026.xlsx` · **`PAINT IAM` only** | Later whole-load Station 2 match; releases the assigned position | No |
| `05.Scan_WO_Pack_Online_2026.xlsx` | Finished work; excluded from collection recommendations | No |
| `WIP Finishing.xlsx` | Approved material/WO routing to OE or IAM | No |

Both applications must read the same authoritative saved originals. Similar OneDrive folders can contain different copies. Confirm private paths and source metadata rather than relying on the filename alone. Unsaved Excel typing is not an incoming saved record.

### Incoming load

1. The supervised live start establishes an agreed tracking boundary and preserves earlier history. Do not repeat it to fix an ordinary connection problem.
2. The reader observes a new completed, unambiguous Moulding row after that boundary.
3. The allocator chooses a recorded available space, preferring nearby identical material, then a confidently identified matching model, then the first free space. Each load keeps its own assignment.
4. One SQL transaction reserves the space and queues the exact-row M instruction.
5. The native Excel writer revalidates the original row, backs up the source, writes the assigned A/B space, saves and independently reads it back. A lock retries the same job; a conflicting M/source row is held for review.
6. The worker sees the saved M destination in the factory's installed Excel and parks that load there.

**Assigned/reserved means an instruction has been allocated, not that the software observed physical arrival.** A saved instruction is also distinct from a pending/review writer job. Unknown starting inventory must not be treated as physically empty without a check.

### Departure

A genuine later PAINT IAM observation must uniquely match the load's WO, material, complete quantity and unit, with valid saved-M and source chronology. Only that assignment is released. Duplicate/partial/ambiguous/stale records remain held. Column M remains as historical evidence after release.

**A Grinding scan can remove a collection recommendation without freeing parking.** PAINT OE is reference-only under the agreed release scope. No fake scans or manual database resets are needed for ordinary operation.

## 4. COMEC OE / IAM collection panels

- COMEC OE is at the lower left; COMEC IAM is at the lower right.
- Each recommends eligible recorded loads for its approved line, showing space, DB/model, WO and quantity. Saved Scheduling strategy and planner decisions determine priority.
- Drawn, finished, held, missing and invalidly linked assignments are excluded.
- Work without approved routing remains in the shared/unassigned list. A customer, DB/model name or historical scan does not establish machine compatibility.
- Stale/updating source data clears recommendations until the saved-source checks agree again. An empty/unavailable panel is not evidence that no factory carts exist.

Approved routing is read from the existing workbook:

| Sheet | Fields |
|---|---|
| `process` | A: Material Number; D: Grinding line (`OE` or `IAM`) |
| `CalSheet` | A: WO; I: SAP/material; AA: Helper (`OE` or `IAM`) |

**Outstanding:** nine current material routes were blank and no matching current WOs supplied an explicit choice. The user does not know these routes. The production/master-data owner must approve them; none were invented. The exact material decision list is held privately, outside GitHub.

See [collection connections and routing](docs/COLLECTION-QUEUES.md) and [Finishing display](docs/FINISHING-DISPLAY.md). The repository includes the reproducible companion-reader patch and application instructions; check whether it is already applied before using it.

## 5. Starting and checking the existing installation

Run these from the actual application folder, using the normal authorized Windows account:

| Task | Entry point |
|---|---|
| Start main website/API | `start-main.cmd` |
| Start main services plus TV gateway | `start-tv-host.cmd` |
| Check SQL/source connections | `check-connections.cmd` |
| Read startup/backup/task status | `check-operations.cmd` |
| Read overnight report | `check-runtime.cmd` |
| Create and verify SQL backup | `backup-database.cmd` |

Normal launchers reuse healthy services. Keep original 02 closed in desktop Excel **on the server PC** while the native writer operates; the factory PC retains its normal Excel workflow. Do not close another worker's application or kill all Python/Excel processes to clear a lock.

For scheduled startup, backup and monitoring:

```powershell
Set-Location 'C:\Trolley Tracking Pilot'
.\install-automation.ps1 -TvHost
```

| Scheduled task | Purpose |
|---|---|
| `TrolleyTrackingPilot-Start` | Normal main/TV launcher after Windows sign-in |
| `TrolleyTrackingPilot-Backup` | Verified backup at sign-in and the configured daily time |
| `TrolleyTrackingPilot-Runtime` | Minute-by-minute service observation and guarded recovery |

Tasks use the signed-in account with limited privileges. Two consecutive service failures can invoke the normal launcher, with a five-minute cooldown. File locks, stale sources, missing routes and review rows are warnings; the checker does not forcibly close Excel, change permissions, restart SQL or release parking.

On the mini PC, run its working `Open-Trolley-TV.cmd`/Startup shortcut. Its remembered URL must use the current server IPv4 address and port **4185**. If the server address changes, update the approved host/client configuration and remembered launcher URL. The browser/OS sign-in startup is separate from main-PC startup.

## 6. Private configuration and moving to another PC

Local settings live under ignored `output/`, including:

- `deployment.json` — SQL instance/database.
- `excel-sources.json` — authoritative source paths.
- `excel-writeback.json` — explicitly enabled original Moulding column-M writer.
- `finishing-source.json` — companion project/PHP/routing workbook paths.
- `tv-host.json` — approved TV bind/client configuration.

The companion reader has its own ignored `runtime/excel-source.json` for its authoritative source directory. The mini-PC launcher stores its URL under `%LOCALAPPDATA%\TrolleyStudioTV\display.json`.

For a fresh installation:

1. Use current GitHub `main`. The prepared **18 November release ZIP predates the current automatic/recovery changes**.
2. Follow [manual Windows setup](docs/MANUAL-SETUP.md) or [advisor quick start](docs/ADVISOR-QUICKSTART.md). The verified environment uses Python 3.12, Node 24/npm, SQL Server Express, ODBC Driver 18 and installed desktop Excel for writing.
3. Configure authorized originals, SQL and the native writer locally. A fresh clone contains no live inventory or private configuration.
4. Connect/configure the companion Scheduling reader as documented; Trolley alone cannot manufacture its planning data.
5. Configure the restricted TV gateway and mini-PC fullscreen launcher using [TV display setup](docs/TV-DISPLAY.md). Check actual addresses and permitted connectivity.
6. Check source synchronization, writer access, inventory and the supervised start before processing real work. Preserve existing SQL history when updating an existing installation.

Company workbooks, production screenshots/rows, database dumps/backups, credentials and private configuration must remain outside the public repository. Transfer authorized settings/history through the company's approved method.

## 7. Verification completed on 20 November

| Check | Recorded result |
|---|---|
| Backend regression suite | **331 tests passed** |
| Runtime/launcher/package focused checks | **35 passed**; package checks after acceptance-document update: **10 passed** |
| Original Excel writer | **12 assigned positions saved/read back in original 02 column M**, with exact source-row identity and A:L unchanged |
| Dated parking snapshot | 38 available, 12 assigned/reserved, 0 occupied, 0 needs-check; no pending/review writer jobs |
| Existing incoming reviews | Seven held review items preserved; these are separate from writer failures |
| SQL backup recovery | COPY_ONLY/checksum backup verified; isolated restore and integrity check passed; temporary test database removed |
| Automatic service recovery | Verified owned API/TV processes stopped with no pending native save; scheduled monitor restarted them and completed a healthy recheck |
| Persistence | Positions, loads, assignments, claims, writer receipts and live-start history matched before/after the recovery test |
| Following scheduled check | Completed successfully without another outage |
| Rendered main/TV smoke checks | All 50 spaces, selectable recorded details, no overflow/runtime/framework errors or write requests at 1920×1080 and compact TV 1366×768 |

The first recovery run exposed inherited Windows output handles keeping the observer open. The fix redirects launcher standard handles while retaining normal private service logs; a regression and a second live recovery run verified it.

**Collection freshness limitation at the last UI check:** changing source Excel files left Finishing updating/stale; recommendations were withheld. That check verified the recovered pages and stale-data behavior, not fresh OE/IAM recommendations. Do not treat earlier fresh-feed evidence as a new live pass.

Private detailed evidence and the exact route decision list are retained by the maintainer. Counts above must not be used to overwrite later genuine production activity.

## 8. Remaining acceptance — in order

| Item | Status / next action | Responsible person |
|---|---|---|
| Approved OE/IAM routes | Pending: supply the nine material decisions through the established routing source, then verify the correct panel | Production/master-data owner |
| Fresh collection result | Pending at last check: let the companion reader catch up and verify current metadata, eligible loads and routing | Maintainer + production owner |
| One real worker cycle | **NOT RUN**: nobody available at the scan point during software verification | Advisor + factory worker |
| Overnight observation | Prepared; result requires real elapsed time | Maintainer/advisor |
| Full PC restart acceptance | Controlled service restart passed; whole-PC sign-in/Office/OneDrive recovery is a separate observation | Maintainer/advisor |

### One-cart factory trial

1. Identify one real completed Moulding row and its recorded available destination. Check the actual space and load.
2. Observe automatic allocation and saved column M for the exact WO/material/whole quantity/unit.
3. On the factory PC's installed Excel, verify the same original row shows the same M destination.
4. Park that load in the instructed space; record the worker/time. The website's assignment is not physical sensing.
5. After approved routing and a fresh collection result, verify the correct COMEC panel/space and collect that load.
6. Perform the genuine later whole-load **PAINT IAM** scan through normal work.
7. Verify exactly that assignment is released once, M remains history, unrelated assignments remain intact, and the real space is empty before reuse.

Keep results private. Use the unsigned [acceptance worksheet](docs/ACCEPTANCE-CHECKLIST.md). Do not insert fake scans, reset all spaces, replay historical scans or change quantities to force a pass.

### Overnight report

The installed observation window is **20 November 18:00 → 21 November 06:00 Bangkok**. At handoff preparation it had not completed. Keep the main PC powered, signed in and awake; chat, terminals and the browser can be closed once the background services/tasks are running.

After the window, run `check-runtime.cmd`. Private results are under `output/operations/runtime-monitor/`: `latest.json`, daily JSONL, `state.json`, `report.json` and `report.md`. Review service coverage, gaps, outages, recoveries and operational warnings. The report requires at least 95% minute coverage and no sampling gap over three minutes to call the observation complete; completion is not factory acceptance. An empty night also does not prove new-load processing.

The first observation window is retained across restarts. For another night, preserve the previous report/state and follow [overnight and recovery procedures](docs/OVERNIGHT-AND-RECOVERY.md); do not edit timestamps to manufacture a result.

## 9. Troubleshooting and change discipline

| Symptom | First checks |
|---|---|
| TV cannot connect | Main PC awake/signed in; current server IPv4; gateway health at `/tv/health`; client allowlist; approved firewall path; remembered mini-PC URL |
| No M instruction visible | Exact original row and writer pending/saved/review state; source sync; actual edit/save access; server-side desktop Excel lock |
| Finishing panel unavailable | Companion reader/sync processes, saved-source metadata, source update/health state and current eligible assignments |
| OE/IAM panel empty but shared work exists | Approved route may be blank/conflicting; request owner decision rather than assigning a guessed line |
| Space not released | Genuine later PAINT IAM row; exact WO/material/whole quantity/unit; saved-M and chronology guards; duplicate/partial/source reviews |
| Service down after sign-in | Scheduled task account/action/result; normal startup logs; SQL availability; run the normal launcher once and inspect readiness |

Read `check-operations.cmd`, runtime reports, `output/operations/logs/` and the application's per-row review information before making changes. Preserve evidence. A browser-side editable workbook does not prove the local native writer can save the original; use the verified writer/readback result.

Before updates, record the deployed revision and take a verified backup. Apply only reviewed code/config changes; never replace a running original workbook wholesale or restore an old SQL snapshot over newer real work. Stop only a verified owned service when necessary, preserve its configuration/history, and use the normal launcher afterward.

For code changes, run relevant tests. The backend command is:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

SQL integration tests use generated isolated test databases and require their permitted create/drop access. Frontend changes additionally need `npm test`, `npm run build` and `npm run test:browser` from `demo-3d`. Tests establish software behavior; record actual factory results separately.

## 10. Further reading

- [Advisor integration guide](docs/ADVISOR-INTEGRATION-GUIDE.md)
- [Current automatic parking workflow](docs/AUTOMATIC-PARKING.md)
- [Original Excel writeback guards and recovery](docs/EXCEL-WRITEBACK.md)
- [Routing and companion reader connection](docs/COLLECTION-QUEUES.md)
- [TV deployment](docs/TV-DISPLAY.md)
- [Overnight and service recovery](docs/OVERNIGHT-AND-RECOVERY.md)
- [Factory acceptance checklist](docs/ACCEPTANCE-CHECKLIST.md)
