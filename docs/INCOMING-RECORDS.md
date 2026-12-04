# Station 1 saved-record observations

Implemented 19 October 2026, Asia/Bangkok.

The records service reads the configured **Station 1 / Scan Mould** worksheet
approximately every 10 seconds. It reads saved locally synced values, not an open
Excel session. The main page reads the SQL queue every 10 seconds while visible.
Open **Incoming work → View incoming records** for details and source timestamps.
The dialog is a snapshot; use Refresh incoming records while it remains open.

## Historical baseline

The first successful read is persisted in SQL Server as a historical baseline.
It creates no pending work, reservations, placements or departures. Baseline
rows include partial records with meaningful material, quantity, description or
order fields, including missing orders. Empty/zero-only formatted template rows
are excluded. Restarting, rereading or replaying the file preserves the baseline.

The observer reads the complete worksheet, rather than the browser's latest
100-row browsing window. Baseline storage contains row fingerprints, order keys
when valid, origin/completion flags and source identity. It does not reconstruct
historical physical parking positions.

## Later observations

- A genuinely new, appended completed row becomes pending worker review. Complete
  currently requires a nine-digit 60-series order, nine-digit 220-series material,
  positive sets quantity with up to 3 decimal places, and description length
  compatible with the load form. Cached formula errors or missing values do not
  count as completion. The description may be absent.
- A newly observed incomplete row waits. It may become pending when completed.
  Completing a row from the historical baseline instead requires review.
- Repeated work orders require review. If a later repeat makes an earlier pending
  observation ambiguous, both are flagged. An order number does not identify a cart.
- Existing row edits, missing rows, insertions among previously observed rows and
  replacement of the configured source file raise a persistent source review flag.
  They never silently reset the baseline. Later records under that flag require
  review rather than being treated as unambiguous new work.
- Each changed/missing-row event remains in SQL history. The current queue uses
  the latest event for each observed row. Pagination returns 50 items plus a cursor;
  counts cover the complete queue. Baseline-only rows do not appear as new work.

No row automatically occupies, reserves or releases a parking space. Worker-reviewed reservations, placement and exact whole-load PAINT IAM departures are active. Excel quantities can be whole-order
totals; actual cart contents and physical position still require worker confirmation.
Row/event observation time is not the original scan time or a physical arrival time.

## SQL and service boundaries

Additive tables: `ScanSources`, `ScanSourceRows`, `IncomingScanEvents`. Source
checkpoints, row changes and events commit in one transaction under a SQL
application lock. Event failure rolls the checkpoint back, allowing a safe retry.
Source path identity is hashed; full paths remain in private local configuration.
The three tables must remain in private database backups, not GitHub exports.

`GET /api/incoming?before=123` returns the current queue and source state. The
route rejects writes and filesystem parameters, and uses the existing loopback
and origin restrictions. There is no baseline reset endpoint. Source/row review resolution remains a
later implementation step. Active claims and released incoming rows are excluded from unclaimed queue
counts; their source events and changes remain stored.

Unreadable/changing files retain previous SQL observations and display a source
error. A successful read more than 45 seconds old is shown as unavailable. Last
successful read, local file-save time and baseline time are distinct. SharePoint
sync freshness is not independently verified. The observer opens the source
only for reading: no edits, saves, recalculation, macros or external-link execution. The separate confirmation-only column M writer is described in [Excel writeback](EXCEL-WRITEBACK.md); its status does not change the observer into a live Excel session.

Station 1 provides incoming work. PAINT IAM is separately observed for outgoing exact whole-load matches after its own historical baseline. PAINT OE, Grind and Packing remain browsing references and do not release positions. See [Release workflow](RELEASE-WORKFLOW.md).

## Worker placement

See [Worker placement](PLACEMENT-WORKFLOW.md) for the active suggestion,
reservation, physical confirmation and cancellation flow. Unambiguous current
pending rows can be reviewed and reserved; source/row review flags block actions.
Station 2 releases require a worker confirmation. Source/row review resolution remains later work.

See [Record reviews](RECORD-REVIEWS.md) for the active inspection and decision screen. Notes retain source restrictions and do not authorize parking changes.
