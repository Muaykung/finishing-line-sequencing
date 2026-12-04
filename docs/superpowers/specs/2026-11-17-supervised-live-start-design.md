# Supervised live tracking start — design for approval

Status: approved by the user on 17 November 2026 for implementation and isolated testing. No live start has been applied. Approval does not authorize applying a real boundary without the documented floor coordination and checks.

## Purpose and agreed approach

Give the person supervising the pilot a controlled way to start tracking from agreed saved Moulding and PAINT IAM snapshots. Existing scans remain historical records. Only subsequently observed eligible new work can enter the live workflow. This makes a supervised trial possible without manually approving thousands of unrelated historical warnings or discarding the audit trail.

The user selected **start from an agreed time and preserve history**. The user also confirmed **one completed Moulding row represents one complete cart load**, and approved the operational checks and implementation design below.

### Approaches considered

1. **Selected: supervised start using reviewed saved snapshots.** Preserve historical events, notes and source-row metadata, establish an explicit live boundary for both enabled sources, and manually confirm existing parked loads. This requires a short coordinated pause for the two workbooks and a new audited command. It does not validate the contents of old rows.
2. **Not selected: resolve historical records individually before starting.** Provides case-by-case decisions but requires much more owner investigation and still needs a controlled source-wide resolution command and physical inventory.

Do not erase databases, clear warnings through ad hoc SQL, disable exact-row write guards, or treat old scans as new jobs.

## Existing behavior and scope

`scan_queue.py` retains source fingerprints, detects edits/missing rows and sets a persistent source-wide review restriction. `scan_reviews.py` only appends decisions. Placement and departure require a healthy source and appropriate current events. The native writer queues column M only after worker placement confirmation. The TV gateway allows selected reads and no writes.

This change adds a supervised **start boundary**, not general row approval, corrected business data, split loads, staff authentication, camera tracking, Excel permission repair or a database reset. The original-workbook access and real floor trial remain separate acceptance items.

## Operator workflow

1. On the application PC, open **Review records → Start supervised tracking**. Thai is the default, with the existing English option. The mini-PC/TV has no start control.
2. Read a preview for **both** `station1:Scan Mould` and `paint:PAINT IAM`. Display snapshot/read times in Bangkok time, historical row counts, existing source restrictions, current physical-check counts, writer availability, and explicit blocking reasons. Do not expose private filesystem paths to the browser.
3. Confirm that these are the current authoritative locally synced sources, that existing scans will remain history, and that one Moulding row is one whole cart. Enter a reported supervisor name and a specific reason.
4. Arrange a brief pause: save/sync and close desktop access to both workbooks before applying the start. Preview alone may run while files are open. Apply refuses a busy/changing workbook; it never closes someone else's Excel or forces a lock.
5. Review the current inventory. Unconfirmed positions remain `needs-check` and unavailable. Require at least one physically confirmed position for a supervised pilot start; do not require all 50 merely to perform the first one-position trial. Clearly show partial inventory. Full daily-use acceptance still requires the remaining inventory check.
6. Explicitly confirm **Start tracking new work from these saved snapshots**. Capture an immutable receipt showing the accepted snapshots and the server-recorded application time.
7. Resume normal station work. New eligible appended rows can be offered for placement/departure. Initial parked loads are entered through the existing physical initial-check workflow. Old Paint scans cannot release them; a later qualifying Paint event and worker confirmation are required.

The operative boundary is the pair of accepted saved file snapshots, not an inferred scan timestamp. The time on the receipt is when the start was recorded. No backdated/future scheduled start is supported. Coordinating the pause is essential: the software cannot reconstruct scans that were never saved locally or prove cloud freshness.

## Availability, authority and gates

Default to disabled for mutation. Enable this control deliberately in ignored host-local settings; merely updating software, opening a preview, restarting the server or loading the TV must not apply a start.

This pilot has no staff login. The reported supervisor name is self-reported; record the Windows service account separately. The command is restricted to the existing loopback worker API and existing origin protections. The TV must reject the endpoint, and its browser must not render the control. This is a supervised host operation, not technical verification of a supervisor's identity. Role-based authentication is outside this change.

Apply requires all of the following, rechecked by the server:

- The feature is enabled and all required acknowledgments/name/reason/request UUID are valid.
- Both configured source files are readable, have the expected enabled sheets and match the reviewed preview identities, hashes and SQL revisions. A changed configured path must produce a fresh preview, never an implicit source substitution.
- There are no active reservations or active scan-linked placements, no pending/review Excel outbox jobs, and no conflicting in-flight writer. Existing physically confirmed **initial-inventory** occupied loads without scan claims are allowed and unchanged.
- At least one position has an explicit physical confirmation; every `needs-check` position remains unavailable. The inventory/version summary matches the preview so another worker's check forces a refresh.
- Column M writing is enabled, its configured target matches Moulding, and the existing no-save write-access preflight succeeds. A successful preflight is not represented as a successful native save or SharePoint sync.
- Both file snapshots remain stable under the apply operation's guarded read handles. Unknown/unsupported sources, too-large/invalid workbooks, stale previews or database errors fail closed with actionable retry guidance.

A source review flag may be set before apply; resolving that restriction for **future observations after the accepted boundary** is the purpose of this command. A historical duplicate or incomplete row does not have to be declared correct to be excluded as historical. Ordinary future duplicate, changed-row and missing-row rules still apply.

## Preserving data and establishing the boundary

Add an append-only `LiveTrackingStarts` audit with a unique request UUID, normalized request data, reported name, service account, reason, application time, both source identities/hashes, revisions, high rows, and before/after source metadata. Add immutable per-row start snapshots containing the previous `ScanSourceRows` metadata and the accepted baseline metadata. Preserve previous fingerprints even when the new baseline differs. Initial baselines already lacked full old values; do not invent them.

Add an active start reference and event boundary to each `ScanSources` row with backward-compatible defaults that preserve today's behavior until an explicit start is applied. Keep the original initialization `BaselineAt`; expose the new `liveStartedAt` separately.

Within one SQL transaction:

1. Revalidate the request and exact replay. For a repeated UUID with identical normalized details, return the original receipt without applying anything again, even if subsequent observations advanced the source. Reject the same UUID with different details.
2. Take application locks in the existing compatible order: saved scans, parking initial checks, then Excel column M. Do not update source SQL rows while waiting for the writer lock. Revalidate current configuration, inventory, source revisions and outbox/assignment gates.
3. Acquire read-access handles to both configured workbooks that deny write/delete sharing, read the accepted snapshots from those handles, and retain the handles through commit/rollback. If another app holds an incompatible handle, return a busy conflict. No workbook data is written. Revalidate hashes and parse the expected sheets using the existing saved-value reader/normalization rules.
4. Capture the current maximum event ID as the boundary. Snapshot all existing and accepted source-row metadata into the start audit, retaining absent/tombstoned rows and old current-event links. Do not delete any source rows, events, notes, assignments or outbox entries.
5. Reconcile current row metadata to the accepted snapshots and mark these rows as historical baseline rows. Rows no longer present stay absent. Keep the high-water row at least as high as the prior high-water mark to prevent reusing older row numbers as new arrivals. Keep original current-event IDs for traceability; their events are excluded from live commands by the new boundary.
6. Advance source revisions, set accepted file identities/hashes/read times, clear the old source-wide review restriction/error for this accepted start, and reference the immutable start receipt. Do not change parking position states/versions, initial loads, claims or Excel cells.
7. Commit both sources and the audit together, then release file handles and locks. A failure rolls everything back. A lost HTTP response is recovered by retrying the same UUID/details.

The file handles are part of the source-start adapter, not a replacement for the native writer's existing lock checks. Any inability to obtain/release them must stop the operation and surface an error. Handle/process cleanup may only affect resources owned by this operation.

## Subsequent observations and history

- An unchanged old row, including an incomplete row at the start, does not become a new job. Completing/editing a baseline row later retains the existing review behavior; staff must not silently reclassify it as an arrival.
- New rows above the retained high-water mark follow the existing completeness/duplicate rules. Ordinary valid new rows create pending events after the active event boundary.
- Old missing/reordered/replaced rows remain visible in history. Future changes to baseline rows can trigger a fresh source restriction; the start is not a permanent waiver.
- Queue lists and placement/release command validation must independently enforce the boundary. Hiding an old event in the UI is insufficient; a direct stale-event API request must also fail.
- Release matching stays whole-work-order/material/quantity/unit matching with physical confirmation and the existing explicit position chooser. Never infer an exit from a missing Excel row.
- Review UI distinguishes **Live work since start** from **Earlier history**. Both histories remain inspectable with original event IDs, notes and source-row relationships. Historical notes remain notes; they cannot promote a row or authorize a movement.
- History details explicitly show whether an event is before the active start and whether earlier full values were unavailable. Preserve pagination and avoid mixing page cursors between filters/sources.
- Restarts retain the active boundary and do not rebaseline again. A second start is another explicit audited operation with the same guards. It is blocked while active scan-linked work or pending writer jobs exist.

## UI and failure behavior

Use a distinct supervisor dialog on the existing main site. Preview is read-only. Show all blockers together; e.g. **Excel saving is blocked** and **No parking position physically checked** must both remain visible. Preserve entered name/reason and the request UUID across uncertain retries. If inputs change, create a new UUID; on a source/inventory conflict require a new preview and confirmation. No optimistic success and no one-click clear-warning icon.

An apply receipt must report no parking change/no workbook write, the accepted start ID/time, both source boundaries and preserved-history counts. Validate it before showing success. If the response is lost, explain that the action may have applied and offer an identical safe retry/readback. No private source paths, raw workbook rows or credentials in browser errors.

Preview endpoints and start history are host-only for this first change. The TV may show the normal queue's resulting start time/status, but it cannot preview private source controls or execute any start mutation. Keep the TV's fixed allowlist and denial of all write methods.

## Verification and rollout

Implement against isolated SQL databases and synthetic workbook copies. Never apply a real start, clear real source flags or create real inventory just to test this feature.

Required checks cover:

- Existing schema migration preserves behavior until apply, and start audit/row snapshots preserve old fingerprints/events/notes.
- Start archives both saved snapshots atomically, advances the boundary once, and leaves parking/outbox/Excel bytes unchanged.
- Historical pending/review events and incomplete-at-start rows cannot be replayed as arrivals/departures; later valid appends can be processed normally.
- Direct placement/release attempts using old event IDs fail even if an old event's kind is pending.
- Active reservations/scan-linked placements and pending/review writer jobs block; explicitly recorded initial occupied inventory is retained and can use a later qualifying Paint scan.
- Stale preview hashes/revisions/paths/inventory, write-locked files, invalid sheets, lost responses, UUID replay/mismatch, simultaneous supervisors and injected mid-transaction failures behave as specified.
- File/process handle cleanup is bounded and owned, including errors and timeouts; user Excel sessions are untouched.
- Thai/English dialog wording, keyboard/focus behavior, partial inventory warnings, phone scrolling, uncertain retries and history pagination work in the rendered site.
- The TV still has no write path, no new proxy routes for supervisor commands, and hides controls.
- Run the existing appropriate backend/frontend/browser suite and production build before preparing publication/deployment.

After design approval: write the implementation plan, implement/test/review, publish the code/documentation, and deploy without applying a live start. Apply the real boundary only later with explicit floor coordination, current source confirmation, writable Moulding and an actual checked position. Then perform the real one-load column M/PAINT IAM trial and the separately scheduled startup/overnight checks.

## Builder discretion

Choose exact table/column/helper names, compact JSON shapes, efficient batch inserts, expiry duration for short-lived previews, existing-style CSS and test fixtures. Preserve the invariants above and document these implementation choices. Do not add new dependencies, an authentication system, cloud APIs, automatic link refresh, split-load handling or physical cart assumptions without a separate decision.
