# GitHub and advisor handover

Repository: https://github.com/akkhrawin-nair/Trolley-Tracking

This is a source and documentation handover. GitHub Pages cannot run the Python record service or Microsoft SQL Server. Use the Windows setup in SETUP.md to run the complete application locally.

Start with the [guided advisor quick start](ADVISOR-QUICKSTART.md): `setup-advisor.cmd` prepares local app dependencies and connections; `check-connections.cmd` inspects them without editing business data.

For installation without Codex, use [Manual Windows setup](MANUAL-SETUP.md). It includes exact commands, private configuration examples and a two-terminal launch option.

## Advisor reading order

1. [Complete advisor integration guide](ADVISOR-INTEGRATION-GUIDE.md): full architecture, installation, mappings, private configuration, APIs, operations, troubleshooting and acceptance gates.
2. README.md: current scope, available features and limits.
3. docs/ADVISOR-BRIEF.md or docs/ADVISOR-BRIEF.pdf: business purpose and decisions.
4. docs/HOW-IT-WORKS.md: worker flow and updated illustrated diagram.
5. docs/SETUP.md and docs/OPERATOR-GUIDE.md: setup and use.
6. docs/ACCEPTANCE-CHECKLIST.md: supervised workplace validation.

The main app is the shared parking workflow. Camera pages, marker fixtures, tutorials, 3D dependencies and old simulation resources have been removed from the current app and repository. The optional guarded column M writer is implemented. Its initial live workstation write-access check was denied, and a real shared-workbook acceptance cycle remains pending. Private local demonstration copies are not included.

## What belongs in the repository

Application source, tests, SQL schema, setup scripts, synthetic public fixtures and sanitized documentation belong here. Do not add company Excel files, extracted production data, source-path configuration, SQL databases/backups, credentials or screenshots containing real work records. The updated Excel copy with column M remains private and is not part of this upload.

## Verification

Hosted CI runs frontend unit tests/build and Python syntax checks. It does not provision the local Windows SQL Server instance or perform a workplace acceptance trial. Full backend integration and Edge browser checks run on a configured Windows PC. Current local evidence is summarized in README.md and the advisor brief.

For a separately verified handover ZIP, run prepare_submission.py. It runs the checks and includes dated VERIFICATION.json, verification logs and MANIFEST.json inside that generated package. Such generated evidence files are not automatically tracked at the repository root. Never rely on stale evidence from an earlier camera-based handover.

Local Excel paths must be recreated privately after cloning. See EXCEL-RECORDS.md. Never enter simulated parking data into the real SQL database for an advisor demo.

The handover builder now checks every required source, test, font, setup script and guide before starting verification. Missing or empty required files stop the build, including a missing native Excel writer.

## Latest verification: 21 October 2026

The latest application release includes model-aware parking advice, finishing lookup, model labels on slots and a searchable overview of all 50 spaces. Its full local verification on 20 October passed **204 tests: 141 backend, 18 frontend unit and 45 browser tests**, plus the production build. Hosted CI checks frontend tests/build and Python syntax separately.

A private real-data replay was checked again at 08:13 Bangkok time on 21 October:

| Check | Result |
|---|---|
| Saved Moulding rows copied into the replay | 20 |
| Original work order, material, model and quantity vs isolated SQL | 20/20 matched |
| Individual loads checked in the rendered website | 20/20 matched |
| Stationary hold and browser reloads | Passed after 60 seconds |
| Existing SQL data checked the next day | Retained for 15.69 hours without reseeding |
| Recheck against the current saved source cells | All 20 rows still matched |
| Replay inventory | 20 occupied, 30 simulated available |
| Excel writer in the replay | Disabled; zero saved workbook writes |
| Production parking database | No change to positions or movement records |

The source values were real, but parking locations, initial free inventory and placement times were simulated in a separate generated SQL database. Historical rows were replayed as incoming work only inside that private demonstration. The data was held in place; this exercise did not perform a physical Station 2 scan or validate a factory departure. The whole workbook later had a different file hash, so the comparison checked the 20 relevant row values directly rather than claiming the complete source file remained unchanged.

Real row values, work-order identifiers, workbook paths, screenshots, captured JSON and the replay database stay local and are excluded from this repository. This summary records the findings without distributing company production data. The private replay harness is not a supported installation component.

### Remaining acceptance decisions

- Confirm authoritative aliases between numeric SAP names and explicit DB names. They currently remain separate model groups unless their material codes match for parking advice.
- Approve finishing compatibility rules and which model production wants next. The lookup locates parked work; it does not approve a manufacturing schedule.
- Connect the authorized original workbooks and resolve write access and source-review flags.
- Physically confirm initial inventory and supervise one real placement, exact-row column M update, Station 2 scan and worker-confirmed release.

These are operational acceptance steps. The held-data replay is software evidence, not completed factory acceptance.

### Confirmed IAM scope and fresh real-data check

The requester confirmed on 21 October 2026 that **Station 2 uses `PAINT IAM` only**. The existing IAM-only release observer matches this requirement. `PAINT OE` remains reference-only; its saved rows are outside this pilot's release scope. There is no pending decision to enable OE observation for this handover.

A second, newly selected 20-row Moulding sample was tested on 21 October. All 20 work orders, materials, saved model descriptions and quantities matched independently extracted Excel cells, isolated SQL records and the rendered website. All 20 stayed parked across a 60-second hold and browser reloads. The demo used a separate generated SQL database, simulated starting inventory and simulated positions/placement times. The writer was disabled, zero Excel saves were executed, and production parking positions and movement records were unchanged.

For this second sample, the saved Paint snapshot contained no exact whole-load IAM matches, two OE reference matches and no saved Paint order reference for 18 loads. These are point-in-time historical observations, not new departure events. The Paint workbook changed during the overall check, so its reference read was repeated using a stable in-memory saved-file snapshot. The Moulding sample values remained unchanged. No spaces were released.

This confirms the data/parking/display portion for the sampled rows. A new IAM scan and physical worker confirmation still belong in the real factory acceptance trial. Before operational sign-off, complete original workbook access, initial inventory and the whole-load/model/finishing process decisions described above. No original workbook values, identifiers, screenshots or replay database files are included in this update.

## Mini-PC TV extension: 16 November 2026

The stronger application PC retains SQL, Excel integration and worker commands. A separate opt-in read-only TV gateway serves the production build to an explicitly allowed private mini-PC IPv4 address. The `mini-pc` folder contains diagnostics and a full-screen Edge launcher; no backend installation is needed on that display PC. See [TV setup and device-test checklist](TV-DISPLAY.md).

Local verification passed **217 tests: 151 backend, 18 frontend unit and 48 browser tests**, plus the production build. New tests cover denied commands/clients, URL/config guards, asset boundaries, proxy-independent loopback reads, older-Windows Edge discovery, hidden write controls and browser recovery through the gateway. Browser checks use synthetic loopback data. Launcher URL validation and PowerShell syntax were checked; the actual mini PC, full-screen startup, LAN/firewall path and TV performance are not yet verified. The default gateway remains loopback-only and no firewall change was made.

The 16 November host preflight found SQL/schema and desktop Excel available, but the configured original Moulding workbook path was missing. Column M access/whole-load readiness remained pending or blocked. Reconnect the approved source and complete operational checks before claiming live-data or factory readiness; the TV extension does not bypass these restrictions.

## Downloadable handover: 17 November 2026

The [TV pilot release](https://github.com/akkhrawin-nair/Trolley-Tracking/releases/tag/tv-pilot-2026-11-18) provides `Trolley-TV-MiniPC.zip`, `TrolleyStudio-Advisor.zip` and `SHA256SUMS.txt`. The small ZIP contains only the five mini-PC launcher/diagnostic/README files. The complete package includes all required public source files, the production website build and the latest packaged verification evidence. Dependencies and private deployment settings are configured separately; this is not a self-contained Windows installer.

After the initial 16 November preflight, the requester confirmed the relocated synced Moulding file as authoritative. Its local reader/writer paths were updated with a configuration backup. Both required sheets then passed read-only checks. No Excel cells were saved, no source review flags/baselines were reset, and no parking positions were invented. Column M write access remained blocked, both observers required review, the whole-load process decision remained pending and all 50 spaces awaited physical inventory checks. Actual mini-PC Windows/network details, LAN/TV performance, startup recovery and the supervised real workflow still require acceptance. The private path change is not included in GitHub or either download.

## Mini-PC CMD policy fix: 17 November 2026

The revised CMD launches only its adjacent bundled PowerShell script using a process-scoped execution policy. This fixes a local Restricted-policy launch failure without saving a CurrentUser/LocalMachine policy change or overriding company Group Policy. A regression test reproduces the old failure, validates the fixed CMD, and verifies that a later shell still inherits Restricted. Full local verification passed **218 tests: 152 backend, 18 frontend unit and 48 browser**, plus the production build. This supersedes the earlier 217-test software evidence; mini-PC restart/sign-in and the live factory acceptance steps remain separate. Download the corrected mini-PC ZIP from the release linked above and test it manually before adding its shortcut to Startup.

## Application-PC TV startup: 17 November 2026

The requester confirmed the mini-PC dashboard opens automatically after its restart/sign-in. The application-PC automation installer now accepts `-TvHost`, selecting the existing TV host launcher inside the owned Start task and retaining TV mode during later updates. Exact task-action ownership for both task names is checked before either task is changed; foreign executables, additional actions and unexpected arguments are refused. The signed-in-user model, limited run level and backup task remain part of the deployment. Full local software verification passed **221 tests: 155 backend, 18 frontend unit and 48 browser**, plus the production build. A real application-PC reboot/sign-in, extended runtime, original column M write acceptance and the supervised factory workflow remain acceptance steps. See TV-DISPLAY.md for setup.

On the application PC, the existing Start task XML was backed up and only its action changed to `start-tv-host.ps1 -NoBrowser`. Running that real scheduled task completed with result zero and healthy TV/backend status. The backup task XML, start-task principal/triggers/settings and service listener identities were independently compared and remained unchanged. This validates task execution in the current signed-in session; it does not complete the application-PC reboot/sign-in or 24-hour test. Private task XML and host configuration stay local.


## Supervised live start — 18 November 2026

The host-only control preserves earlier observations as history and establishes an explicit boundary for both Moulding and PAINT IAM. It is disabled by default; updating or restarting never starts live tracking. See [SUPERVISED-LIVE-START.md](SUPERVISED-LIVE-START.md) for source checks, enabling, explicit confirmation, receipt recovery and the separate real floor trial. One completed Moulding row is confirmed to represent one whole cart load. Current-source confirmation, original workbook saving, physical inventory and overnight acceptance remain separate.

Fresh local verification passed 289 tests (206 backend, 23 frontend unit, 60 browser) and the production build. The release ZIP contains verification logs and a SHA-256 manifest. Historical counts above describe their dated builds.
