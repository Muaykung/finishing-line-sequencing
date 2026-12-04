# Starting supervised live tracking

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

This accepts an agreed pair of **saved local Moulding and PAINT IAM snapshots** as a new tracking boundary. Earlier scans remain history. It does not approve old data, move a cart, change parking, repair Excel permissions or write any Excel cell.

Use the **application/server PC**. The TV/mini-PC cannot preview or execute this action. Mutation is disabled by default; updating software, reading a preview or restarting never applies a start automatically.

## Prepare the floor trial

1. The owner confirms the exact authoritative Moulding and Paint files and local sync. Local reads and observer timestamps do not prove cloud freshness. Station 2 uses **PAINT IAM only**.
2. Confirm **one completed Moulding row = one complete cart load**, with matching material, whole quantity and unit at Paint. Split loads/partial departures are not supported.
3. Resolve approved native save access to the original Moulding workbook. A successful preflight is not yet proof of a native save or cloud sync; verify those in the actual placement trial.
4. Physically check at least one position using the existing initial-check workflow. This permits a small supervised pilot. All unchecked positions stay unavailable; check the rest before relying on the full area for everyday use.
5. Record existing parked loads from physical inventory, including their actual position, work order, material, whole quantity and unit. Matching a work order or model alone does not identify a cart load.
6. Complete active reservations/scan-linked placements and pending/review column M jobs. They block another start. Explicit initial-inventory occupied loads without scan claims are allowed and preserved.
7. Agree a short pause at both stations: save, allow sync to finish and close desktop access to both workbooks. Apply holds read handles that prevent writes/renames during its SQL transaction. Busy files cause refusal; the app never closes a worker's Excel or forces a lock.

## Enable the control on the host

In the application folder, double-click **configure-live-start.cmd**, or run:

```powershell
.\configure-live-start.cmd
```

This only enables the control in ignored `output/supervisor-start.json`. It applies no start and changes no source restrictions, inventory or Excel cells. To disable further starts:

```powershell
.\configure-live-start.cmd -Disable
```

The wrapper's PowerShell policy option is process-scoped; it changes no saved Windows policy and cannot override enforced company policy. If execution is blocked, ask IT for an approved method. Keep host settings out of GitHub. Restarting solely to toggle this setting is unnecessary.

## Preview and confirm explicitly

1. On the normal website choose **ตรวจสอบรายการ / Review records** → **เริ่มติดตามงานรอบใหม่ / Start supervised tracking**.
2. Read both source cards, saved-local times and historical row counts. Check private host source settings if the file locations are ambiguous. Resolve every listed blocker; a preview never clears them.
3. Check the physical-inventory count. A partial check does not make other spaces empty.
4. Enter the reported supervisor name and reason. Confirm all four acknowledgments: historical-only older scans, one row/one whole cart, current authoritative sources and physically checked inventory.
5. Choose **ตรวจทานก่อนเริ่มติดตาม / Review final confirmation**. Nothing has been applied yet.
6. Read the final confirmation, then choose **ยืนยันเริ่มติดตาม / Confirm live start**. Wait for the verified receipt before resuming station work.

The receipt's server time is displayed in Bangkok time and records acceptance of those saved snapshots, not an inferred physical scan time. Backdated or scheduled starts are not supported. Changed files/paths/source revisions/inventory require a new preview. The action is serialized with observers, parking checks and the column M writer.

The preview identifies each existing source restriction and the column M access preflight. A passing access check does not certify a successful native save. The confirmed receipt and recorded history show the start ID, both source event boundaries, historical row counts and full SHA-256 hashes. Returning to edit before sending reloads both sources and clears all acknowledgments; review and confirm them again.

A known file-sharing conflict is rejected before the start can commit: close both Excel workbooks, wait for saving/sync and read a fresh preview. It is distinct from an uncertain server response below. Observations and read errors that began before a concurrent start are discarded and retried in the next poll.

## Uncertain outcome or restart

A lost connection or unverified receipt means the start **may already have committed**. Keep the same details and choose **ส่งคำยืนยันเดิมอีกครั้ง / Retry same start request**. The same UUID returns its original receipt without another start, including after preview expiry, a server restart or later writer activity.

Closing/reopening the dialog in the same page retains an uncertain request. **View recorded starts** reads the latest 20 receipts and can confirm a matching one. Do not reload while the result is uncertain. If reloaded, check start history/name/time/reason before preparing any new start.

An unapplied preview expires after five minutes or a server restart. Reusing a UUID with changed details is rejected. No automatic undo or clearing of a recorded start is offered.

## Work after the boundary

- Existing rows remain a historical baseline. **ประวัติก่อนเริ่มติดตาม / Earlier history** retains their stored event versions/notes even when current rows later change. Earlier baseline values may have been fingerprints only; the app does not invent unavailable values.
- **งานหลังเริ่มติดตาม / Live work since start** contains current events after the boundary. **All saved observations** includes event versions. Observation counts are not cart counts.
- New eligible appended Moulding rows automatically reserve a confirmed-free position and queue the exact original column M cell together. Wait for saved/read-back M and its arrival on the factory Excel screen, then move the whole load. No website placement click is required; the displayed state is Assigned, not physically confirmed parked.
- A later unique complete PAINT IAM scan automatically releases its matched assignment. Captured Paint file-save and observation times must follow the saved M instruction (or initial inventory/placement check for occupied loads). Partial, repeated, changed or stale records stay held. Column M remains history.
- Completing an incomplete row that existed at the start does not silently create an arrival. Future edits, missing rows and repeated orders retain review rules; this start is not a permanent exemption.

The existing writer still requires exclusive access and an exact A–L row identity. Desktop coauthoring may keep its job pending until the workbook is available. This control does not remove that limitation or certify 24-hour factory acceptance.

## Audit and authority

SQL stores append-only `LiveTrackingStarts` receipts and `LiveTrackingStartRows` previous/baseline metadata snapshots. Prior fingerprints, event IDs, notes, assignments, initial loads and audit entries are preserved. Original initialization `BaselineAt` stays separate from `LiveStartedAt`. Include both new tables in the existing database backup.

Each new start also stores explicit per-source before/after metadata in `LiveTrackingStarts.SourceStates`, including prior errors, saved/read/attempt timestamps, revisions and previous active start references. These audit values are committed with both source transitions; existing audit entries are not rewritten. Precommit rollback occurs while the guarded workbook handles still deny writes.

The pilot has no staff login or technical supervisor-role verification. Names are self-reported; the Windows service account is recorded separately. Restrict application-PC access to authorized staff and follow company approval procedures.

Host API: `GET /api/live-start`, `POST /api/live-start`, `GET /api/live-start/history`. No supervisor route is available through the TV gateway. Do not clear flags or alter boundaries with ad hoc SQL.

## Separate real acceptance

After the approved start, complete the [whole-load floor worksheet](ACCEPTANCE-CHECKLIST.md#single-load-trial-worksheet-complete-on-the-floor): new whole load, automatic reservation, exact original M-cell save/readback, factory Excel refresh, then physical parking at that destination. Then perform the normal whole-load Station 2 PAINT IAM scan and verify only the matching space is automatically freed. Physically inspect the result; the website labels it scan-derived, not physically checked. Also check application-PC sign-in startup, TV reconnection and overnight operation. Isolated automated tests do not complete those factory steps.
