# Advisor acceptance checklist

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Review date: __________  Reviewer: __________  Git revision: __________

Automated checks establish software behavior only. This checklist records a supervised review; no item is pre-approved.

## Software and setup

- [ ] A fresh Windows setup follows SETUP.md without private data in the repository.
- [ ] The normal launcher starts the main parking page and SQL service without a camera dependency.
- [ ] The page shows exactly A1-A25 and B1-B25 and fits the intended display.
- [ ] Connection failures do not invent free spaces or discard saved SQL history.
- [ ] Audit staff, reasons, timestamps and source-row references are understandable.
- [ ] Private Excel paths and real production data stay outside GitHub.

## Supervised work cycle

- [ ] Confirm starting inventory by physically inspecting the places.
- [ ] A historical first import creates no new placement requests or departures.
- [ ] A new completed Station 1 row can reserve a confirmed free place.
- [ ] Two workers cannot reserve the same place or source row simultaneously.
- [ ] An automatically assigned destination is shown as Assigned; the system does not invent physical arrival confirmation.
- [ ] The real workbook is writable by the designated operator/service account.
- [ ] Automatic allocation queues the exact original row column M; the native writer saves it and independent readback verifies the position.
- [ ] Locked files remain pending; changed rows and conflicting M values stop without overwriting data.
- [ ] A source-row backup and saved-file readback are verified.
- [ ] On departure, SQL space becomes available while M retains the recorded historical position.
- [ ] A saved automatic Excel instruction is not cancelled or overwritten through legacy manual reservation actions.
- [ ] A later unique whole-load PAINT IAM scan releases the correct assigned load; the worker verifies the real space is empty.
- [ ] Retrying an old departure cannot free a later cart in the same place.
- [ ] Ambiguous repeated active orders stay held for review; automatic release never picks the first matching space.
- [ ] Partial quantities, unresolved duplicate source rows and changed/stale sources stay blocked.
- [ ] Review notes record findings without silently approving movement.

## Decisions before operational use

- [ ] Confirm that work/load and parking position identify the tracked assignment; agree on split quantities and grouping capacity.
- [ ] Agree on supervisor review-resolution authority and actions.
- [ ] Agree on waiting-time limits and notification requirements.
- [ ] Confirm whether authenticated staff and other-PC access are required.
- [ ] If Excel write-back is required, approve column/row matching, concurrency, permissions, backups and recovery before enabling it.

On 20 November 2026 the real host program automatically assigned 12 loads and independently verified all 12 positions saved into the original Moulding column M, with unchanged A:L row identity. This establishes host-side software saving, not visibility on the factory PC or physical movement. The approved OE/IAM routes and a genuine worker collection/PAINT IAM cycle still require evidence. See [overnight observation and recovery](OVERNIGHT-AND-RECOVERY.md).

The user has confirmed the process contract: one completed Moulding row represents one complete cart load. Split/mixed carts remain outside this contract; the real Paint scan must still match its material, whole quantity and unit.

On 20 November the controlled service-recovery check stopped only the verified owned API and TV processes, with no pending native Excel save. The registered minute task restarted both through the normal launcher and completed its healthy recheck. All parking positions, assignments, loads, claims, writer receipts and live-start history matched the pre-stop snapshot. SQL backup restore/integrity and temporary-test-database removal passed. The backend suite passed 331 tests, including the Windows inherited-output-handle regression found during this check. This verifies service recovery, not a complete PC reboot or overnight duration.

## Supervised start before the trial

- [ ] The owner confirms the current saved Moulding and PAINT IAM sources and approved original-file save access.
- [ ] At least one position is physically checked for the pilot; unchecked positions remain unavailable. Remaining inventory is checked before full-area daily reliance.
- [ ] Both stations coordinate saving/syncing/closing their workbooks temporarily.
- [ ] No active reservations/scan-linked placements or pending/review column M jobs remain.
- [ ] An authorized person follows [SUPERVISED-LIVE-START.md](SUPERVISED-LIVE-START.md), reviews both snapshots and records the explicit start receipt. Earlier scans remain history.
- [ ] Old events are absent from live queues and remain inspectable under Earlier history.

These are unsigned workplace checks. Installing the controls or passing synthetic tests does not apply the real start or satisfy them.

## Single-load trial worksheet (complete on the floor)

Prepared 20 October 2026. No real placement/departure trial has been completed. Keep the completed worksheet and any work-order identifiers private.

The user has confirmed that one completed Moulding row represents exactly one whole cart load. During the trial verify that the same material, whole quantity and unit are recorded at Paint. Record the process owner's acknowledgement for the factory handoff: Owner: __________ Date: __________.

If a row spans several carts, a cart mixes rows/products, or Paint records a partial quantity, stop this trial and agree on split/grouped-load support first. A single column M cell cannot describe several simultaneous positions reliably. Do not reduce the quantity in the reservation to make an unsupported case pass.

### Readiness gates

- [ ] Authoritative Moulding and Paint files are identified, saved and synchronized.
- [ ] Both incoming and Paint queues show monitoring, without unresolved source review restrictions.
- [ ] Workbook owner/IT confirms the app process can write column M; no protection or access policy is bypassed.
- [ ] SQL backup/recovery procedure and native Excel backup location are understood.
- [ ] One worker is at the floor and can verify the load and chosen space; the normal production scanning process is approved for this trial.
- [ ] Process owner accepts the one-row/one-whole-load contract above.

Use the current source, writer and inventory status for this trial. Host-side original M saving was verified on 20 November; factory-screen visibility and the physical whole-cart cycle remain unobserved. Review notes alone do not clear source restrictions or prove a movement.

### Record the current automatic whole-load cycle

| Step | Worker action | Expected result | Actual result / time / initials |
|---|---|---|---|
| 1 | Inspect one real empty space and save its initial check in the website | Only that checked space becomes available | __________ |
| 2 | Make the next approved Station 1 scan and save/sync Excel | A new completed incoming row appears; historical rows are not replayed | __________ |
| 3 | Verify the exact original row, work order, material, whole quantity and unit | One unambiguous cart load; original row reference retained | __________ |
| 4 | Observe the automatic assignment; do not click Reserve or Confirm placement | One available space is reserved and the exact-row column M job is queued | __________ |
| 5 | Wait for the writer; inspect the same original Excel row | M contains the chosen A/B space; website shows saved; backup exists | __________ |
| 6 | Verify the factory PC installed Excel has refreshed M | Worker sees the same destination before moving the cart | __________ |
| 7 | Check original row values/formulas and other workbook content | No unrelated data changed | __________ |
| 8 | Verify the load and move the cart to that destination | Cart is physically at the assigned place; website still says Assigned, without inventing arrival time | __________ |
| 9 | Refresh the page and verify SQL-backed status/history | Space stays held; the incoming row cannot be allocated twice | __________ |
| 10 | Perform the normal Station 2 whole-load PAINT IAM scan and save/sync original 04 | Only the uniquely matching space becomes available; M remains history; audit records scan-derived release | __________ |
| 11 | Physically inspect the original space and confirm the scan represented the whole cart leaving | No load remains; the worker process supports scan-based release. Record mismatches as failed acceptance | __________ |

Chosen space: __________  Private source-row reference: __________  M saved time: __________  Factory Excel refreshed time: __________  Physical parking time (manually observed): __________.


Stop if the file is locked, M conflicts, the source changes, a load does not match, or a physical check is uncertain. Preserve the cart's true status, document the issue and contact the supervisor/maintainer. Do not force availability, clear SQL flags, retry with altered identities or edit another row.

Trial result: PASS / FAIL / NOT RUN. Exceptions: __________. Worker: __________. Supervisor/advisor: __________. Maintainer: __________. Acceptance date/revision: __________.
