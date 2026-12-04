# Worker reservation and placement

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Implemented 19 October 2026, Asia/Bangkok.

## Worker steps

1. Physically check starting inventory through **Check this space**. An unchecked
   space is never offered as free. Existing occupied loads keep their separate
   initial-check workflow; historical Excel rows do not become new incoming work.
2. Open **Incoming work → View incoming records**. For a later completed pending
   record select **Review & reserve**. Review flags and unhealthy/stale Station 1
   sources block reservations and require investigation.
3. Check the work order and the complete quantity on the cart. This version
   enforces **one completed Excel row = one whole cart load = one position**.
   The reservation quantity is read-only in the form, and the API rejects any
   quantity different from the saved row without consuming the row or space.
   Numerically equal decimal forms are accepted. If Excel contains a whole-order
   total spanning several carts, stop and ask the supervisor. Split allocation
   and grouped loads need a separate workflow. The process owner must confirm
   this software contract matches actual factory practice before the live trial.
4. Accept the suggested confirmed free position or choose another from the list.
   Suggestions sort by position number, then lane (A1, B1, A2, B2...). The worker
   makes the final selection. No confirmed free positions means no reservation.
5. Enter the worker name/check note and acknowledge the cart details. Reserve the
   space. It becomes **Reserved**; its placement time remains unknown.
6. Park the correct cart, open **Reservations**, select **Confirm parked at A1**,
   enter the worker check and acknowledge physical placement. It becomes
   **Occupied**, and SQL records the actual confirmation time separately from
   reservation start. Reports must not treat reservation time as arrival time.

## Cancellation and source changes

Cancel only a reservation whose space is physically empty. Cancellation requires
an explicit physical check, worker name, reason and current position version.
It closes the assignment/claim, retains its load and audit history, and makes the
space available. The source row returns to the incoming queue only according to
its current event state. A currently valid pending row can be reserved again.

An occupied placement cannot be cancelled as an empty reservation. If the source
changes, disappears, repeats ambiguously or becomes unavailable, confirmation is
blocked; the reservation remains held. Keep it held while a cart is physically
there. Source/row review resolution is a later workflow; do not use cancellation
to bypass review on an occupied space. No reservation expires automatically.

## SQL and API

The additive `PlacementClaims` table binds an active assignment to its observed
source row and event. A filtered unique index prevents two active claims on one
incoming row. Existing unique active position/load indexes prevent overlap.
Reserved and placed claims retain exclusive row use until cancellation or the
release command closes the claim. Released incoming rows stay consumed permanently; cancelled empty reservations can return to the queue.

All commands serialize with the observer and parking checks, validate the current
source event and expected position version, and commit position/load/assignment/
claim/audit changes atomically. Failed audit insertion rolls the transaction back.
Each request needs a UUID. Retrying unchanged details returns the saved receipt;
reusing the UUID for different data/action is rejected. After a network error,
retry the same details or refresh to inspect the saved reservation. Reloading a
page loses its unsaved form but never deletes a committed reservation.

- `GET /api/placements`: confirmed free positions and active reservations with
  source-confirmation eligibility. A suggestion is not a reservation.
- `POST /api/placements/reserve`: eventId, positionId, expectedVersion, whole source-row
  quantity string, physicalChecked true, reportedBy, reason, requestId.
- `POST /api/placements/{assignmentId}/confirm` or `/cancel`: expectedVersion,
  physicalChecked true, reportedBy, reason, requestId.

All routes keep the existing loopback and origin restrictions; writes require
JSON. Staff names are self-reported, not authenticated worker identities. The
Windows service account, before/after state and time are recorded separately in
`ParkingAudit`. Placement endpoints commit SQL only; a confirmed placement also creates an optional Excel outbox job. The separate guarded writer handles column M. No private rows/configuration belong in GitHub or handover ZIPs.

## Remaining

Station 2 exact whole-load releases are active; see [Release workflow](RELEASE-WORKFLOW.md). Row/source review resolution, agreed multi-cart/split and grouping rules, and a supervised workplace trial remain. A physical cart must not be inferred to have left from an Excel
row edit, deletion, timeout or a reservation cancellation attempt.

See [Record reviews](RECORD-REVIEWS.md) for the active inspection and decision screen. Notes retain source restrictions and do not authorize parking changes.


## Excel position output

Confirmed placements now enqueue an optional guarded write to column M. Reservations do not write. The SQL placement and Excel result are separate statuses: a locked/unwritable file stays pending; a changed source row stops for review. See [Excel writeback](EXCEL-WRITEBACK.md).
