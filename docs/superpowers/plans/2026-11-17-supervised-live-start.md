# Supervised Live Tracking Start Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an explicit, audited two-source live start that preserves historical scans and only permits subsequent eligible events in live commands.

**Architecture:** A host-only preview/apply service captures signed, expiring expected state and atomically archives/reconciles source baselines under existing SQL locks and guarded Windows read handles. Event boundaries are enforced by queue queries and command validation. The existing vanilla JavaScript review surface gains Thai/English controls, while the TV remains read-only.

**Tech Stack:** Existing Python 3.12, pyodbc/Microsoft SQL Server, PowerShell host configuration, vanilla JavaScript/Vite, Node unit tests and Playwright. No new dependencies.

**Spec:** docs/superpowers/specs/2026-11-17-supervised-live-start-design.md (approved by the user on 17 November 2026).

## Global Constraints

- Never apply a real start, clear real source flags or create real inventory just to test this feature.
- One completed Moulding row represents one complete cart load.
- Commit both sources and the audit together.
- Keep original current-event IDs for traceability; their events are excluded from live commands by the new boundary.
- Keep the high-water row at least as high as the prior high-water mark.
- No workbook data is written by the start action.
- No new dependencies, staff authentication, cloud APIs, automatic link refresh or split-load handling.
- Mutation defaults disabled; no startup/reload/restart applies a start.
- TV fixed allowlist and denial of write methods remain intact.

## Review Focus

- A server restart invalidates a preview but must not prevent exact replay of an already-committed request (Task 1 replay tests).
- A user changing only ancillary Excel columns must invalidate the file snapshot even when business fingerprints match (Task 1 hash tests).
- An old pending event submitted directly must fail even if the UI hides it (Task 2 placement/release API tests).
- Existing manually checked occupied inventory must survive the start and remain eligible only for later Paint observations (Tasks 1–2 integration tests).
- Ambiguous HTTP failure must preserve the request UUID and fields; changing details requires a fresh preview/UUID (Task 3 browser tests).

## Execution

Implement inline as requested by the user's explicit instruction to implement/test the approved design, then obtain one independent whole-branch review. Keep a plan-scoped ignored ledger. Develop in this worktree; do not edit the running application's code until verification and review pass. Existing authorization covers publication and reversible deployment, but not applying the actual live boundary.

### Task 1: Guarded snapshots and atomic audited start service

**Files:** Create `live_start_schema.py`, `live_start_files.py`, `live_start.py`, `tests/test_live_start.py`, `tests/test_live_start_files.py`; modify `scan_queue.py` initialization, `sqlserver_store.py`, `database/schema.sql`.

**Interfaces:**
- `initialize_live_start(db) -> None` creates append-only `LiveTrackingStarts` and `LiveTrackingStartRows` and adds backward-compatible `ScanSources.EventBoundary` (bigint, default 0), `ActiveStartId` (nullable UUID), `LiveStartedAt` (nullable datetimeoffset).
- `locked_sources(reader)` is a context manager yielding `{profile: parsed_saved_observation}` for Moulding/PAINT IAM while Windows read handles deny write/delete sharing. It owns/cleans only these handles; enforces existing file/ZIP limits and configured sheets.
- `LiveStartStore(database=DEFAULT_DATABASE, reader=None, settings=None, writer=None, secret=None, clock=None, file_locker=None)` provides `preview() -> dict`, `apply(payload) -> dict`, `history() -> dict`.
- Preview includes `storage`, `enabled`, `sources` (public metadata/counts), `inventory`, `blockers`, `token`, `expiresAt`. Sign canonical expected configuration identities, workbook hashes, source revisions/state and inventory/assignment digest with in-memory HMAC-SHA256. Expire after 300 seconds; no private paths/row payloads in browser output.
- Apply payload has exactly `token`, `requestId`, `reportedBy`, `reason`, `historicalOnly`, `wholeLoad`, `authoritativeSources`, `inventoryAcknowledged`. All four acknowledgments must be boolean true. Existing name/reason/UUID limits apply.
- Receipt includes `storage='sqlserver'`, `startId`, `startedAt`, both source boundaries/hashes/historical counts, `parkingChanged=false`, `workbookChanged=false`. Request UUID identifies the start; preserve exact normalized request and receipt for replay.

- [x] **Step 1:** Write failing tests for disabled preview/apply, malformed configuration/acknowledgments, missing sources, no checked inventory, writer access/mismatch, busy jobs and active scan claims; confirm failures because the modules/service are missing.
- [x] **Step 2:** Implement migration/defaults, read-only preview and strict payload/signed-token validation. Reads and preview never apply observations or alter source flags. Collect all actionable blockers together.
- [x] **Step 3:** Write failing tests for immutable old-row metadata snapshots, preserved event/notes links, absent rows, retained high water, two-source rollback, exact replay (including a new service secret), UUID mismatch, stale/tampered/expired token, changed file/configuration/revision/inventory and simultaneous supervisors.
- [x] **Step 4:** Implement apply under saved-scans → parking → Excel-column-M locks, revalidate expected state, hold guarded file snapshots through SQL commit, snapshot previous/baseline row metadata, reconcile rows to baseline without deleting rows/events/notes, then advance source boundaries/revisions and clear old restrictions for this explicit new start only. Permit initial occupied inventory without active scan claims. Any precommit failure rolls back all SQL changes.
- [x] **Step 5:** Add Windows sharing/cleanup tests using temporary synthetic XLSX fixtures: external writer/rename denied while handles live, locks released on parse/SQL errors, original bytes unchanged. Reuse existing ZIP test fixture builders or stdlib; no real company files. Distinguish postcommit cleanup/response failure as uncertain outcome recoverable by receipt replay.
- [x] **Step 6:** Run both new test modules and existing scan/review/writer tests; require all passing. Update canonical schema and SQL health checks; commit Task 1 with ledger evidence.

### Task 2: Enforce the live boundary in queues, commands and history

**Files:** Modify `scan_queue.py`, `placements.py`, `releases.py`, `scan_reviews.py`, `tests/test_scan_queue.py`, `tests/test_placements.py`, `tests/test_releases.py`, `tests/test_scan_reviews.py`; add focused integration cases in `tests/test_live_start.py`.

**Interfaces:**
- Queue snapshots expose `liveStartedAt` and exclude current event IDs at/below `EventBoundary` from counts/items. Default boundary 0 preserves existing behavior.
- Placement reserve/confirm and Paint departure independently validate current event ID exceeds its source boundary, including stale direct requests.
- `ReviewStore.snapshot(source, before=None, scope='live')` accepts `live|history|all`; scopes use the source event boundary and retain pagination. Detail includes `historical` and `liveStartedAt`; old notes/relationships remain inspectable.

- [x] **Step 1:** Write failing tests: old pending/review rows vanish only from live queues after start; remain visible in history; direct old placement/release requests fail; unchanged old/incomplete rows create no arrivals; new complete appended rows become pending.
- [x] **Step 2:** Add boundary filters and server-side checks without changing ordinary future duplicate/row-edit rules. Keep review notes append-only. History does not depend on an event remaining in the live queue.
- [x] **Step 3:** Test preserved manually occupied initial loads with a later qualifying Paint event, baseline row edits/incomplete completion causing fresh review, old-row-number reuse, missing/reordered rows, a second start blocked while work is active, and restart persistence.
- [x] **Step 4:** Run affected backend modules including new start integration tests; commit Task 2 with ledger evidence.

### Task 3: Host API, bilingual supervisor controls and setup documentation

**Files:** Modify `record_service.py`, `demo-3d/index.html`, `demo-3d/src/reviews-ui.js`, `demo-3d/src/parking-i18n.js`, relevant CSS, `tv-client.js`, `README.md`, `docs/RECORD-REVIEWS.md`, `docs/ACCEPTANCE-CHECKLIST.md`, package source lists/tests. Create `demo-3d/src/live-start-ui.js`, `configure-live-start.ps1`, `configure-live-start.cmd`, `docs/SUPERVISED-LIVE-START.md`, new frontend/browser tests.

**Interfaces:**
- `GET /api/live-start` returns preview, `POST /api/live-start` applies, `GET /api/live-start/history` reads latest 20 receipts. Existing loopback/origin/content-size protections apply; reject unknown query/body/methods, redact private errors. Do not add any TV proxy routes.
- Host-only ignored setting `output/supervisor-start.json` accepts exactly `{"enabled": true|false}`; missing/malformed config is disabled. Configuration script changes only this setting (no start/API/source mutations), with an explicit disable option.
- Reviews query supports `scope=live|history|all`. Frontend resets cursors on source/scope changes.
- Supervisor UI previews both sources, times, counts and all blockers; four acknowledgments and validated staff/reason; explicit confirmation; verified receipt; uncertain retries preserve UUID and fields; stale conflicts require new preview. Thai default and English option use existing translation conventions.
- TV hides the new controls and its fetch/route guards deny both preview and mutation.

- [x] **Step 1:** Add failing HTTP tests for new endpoint validation, scope filtering, multiple/repeated queries, cross-origin requests and private-error redaction; implement routing/service wiring and configuration script.
- [x] **Step 2:** Add failing browser tests for default Thai and English flow, all blockers visible, two-source preview and explicit apply, malformed receipt handling, lost response → same UUID retry, changed details → new preview/UUID, source/inventory conflict, Escape/focus/scroll behavior and history pagination/source switches.
- [x] **Step 3:** Implement the smallest existing-style dialog/module and history scope changes; no redesign or new dependencies. Add responsive scroll rules and all Thai/English copy. Hide/deny supervisor controls in TV mode.
- [x] **Step 4:** Validate rendered desktop and mobile flow with Playwright (Browser plugin not available), capture private screenshots, inspect console/overlay/page identity, and run frontend unit/browser tests plus production build.
- [x] **Step 5:** Update advisor setup/manual configuration, source-start receipt meaning, file pause/close requirement, partial inventory and separate original-file/floor acceptance boundaries. Ensure handover packaging includes all new runtime/config/docs files and excludes private evidence/settings. Commit Task 3 with ledger evidence.

### Task 4: Whole-branch verification, review, publication and guarded rollout

**Files:** Verification/packaging scripts only if the feature requires inclusion changes; update this plan's checkboxes and approved design's implementation notes as applicable.

**Interfaces:** Consume all prior tasks. Production schema migration may add backward-compatible columns/tables but must not apply a start or clear any flag. Host configuration remains disabled by default.

- [x] **Step 1:** Run the existing complete backend suite with generated isolated test DBs, frontend unit/browser suites and production build; inspect logs and resolve any failures with a reproducing test.
- [x] **Step 2:** Obtain one fresh-context whole-branch reviewer explicitly required by the execution skill; fix Important/Critical findings with failing-then-passing regressions and rerun affected/full checks. Preserve rulings/minors in the ledger.
- [x] **Step 3:** Verify a clean diff, package contents, no private workbook/config/credentials in tracked files, and no changes to live parking/source restrictions. Merge/publish to the authorized personal GitHub repository and verify exact remote revision/checks.
- [x] **Step 4:** Back up and copy only verified public runtime files to the application directory; keep private source/SQL settings, source data and history intact. Restart only recognized app processes if safe, run migration defaults and inspect health, writer/flags/inventory plus rendered read-only preview. Do not enable/apply the real start. If deployment timing could interrupt normal worker activity, leave tested code packaged and report that specific limitation.
- [x] **Step 5:** Refresh advisor/mini-PC packages if public runtime/docs changed, publish a new immutable release rather than replacing old assets, and verify hashes/download metadata. Report what is implemented/tested/deployed and remaining physical/access checks without claiming real acceptance.

## Completion evidence — 18 November 2026

All 289 isolated software checks passed (206 backend, 23 frontend unit, 60 browser), with the production build. One independent whole-branch review was completed; all Critical/Important findings were reproduced and corrected. The reviewed runtime and all required handover sources were published in commit 8ec03d4 and the immutable tv-pilot-2026-11-18 release; GitHub frontend/build and Python syntax jobs passed. Release asset sizes and SHA-256 hashes matched.

The verified public files were backed up and deployed locally after a verified COPY_ONLY database backup. Read-only UI/SQL checks confirmed unchanged parking, private settings and source restrictions, zero real starts, default event boundaries and disabled start controls. No real source start or workbook cell write was performed. The existing TV configuration refers to an address no longer assigned to the host; no private network settings were changed. The local worker website works; TV LAN addressing must be aligned separately.

Execution decisions: user approval covered inline implementation, publication and reversible deployment; no extra per-task reviewer was used. Windows PowerShell bookkeeping replaced unavailable Bash helpers, affecting bookkeeping format only. A postcommit cleanup/response error remains uncertain and is recovered by the original UUID. Receipt name/reason mismatch was treated as Important because a verified audit display must identify the actual request. Original-file access, current-source confirmation, physical inventory/start/trial and overnight acceptance remain operational gates. Publication/deployment were verified by the implementer after the read-only code review. No deferred minor findings remain.
