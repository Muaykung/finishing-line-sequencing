# SQL parking foundation

Implemented 19 October 2026 (Asia/Bangkok).

## Active now

- `dbo.ParkingPositions`: 50 distinct physical positions, A1-A25 and B1-B25.
- `dbo.ParkingLoads`: independent load UUIDs, work order, material, description,
  quantity and explicit sets/pieces units. Work orders may repeat across loads.
- `dbo.ParkingAssignments`: active and ended assignments; initially one active
  assignment per position and one per load. Grouping is deferred.
- `dbo.ParkingAudit`: versioned position audit records with request identity,
  reason, reported staff identity, service account and before/after state.

Initialization creates missing objects and seeds missing positions only. It does
not reset existing position states, delete history or generate load movements.
The initial production records are 50 Needs check positions and no loads,
assignments or audit events. Unknown physical inventory is not assumed empty.

The main page reads SQL positions on load/refresh and every five seconds while
visible. It recomputes counts from validated positions rather than trusting a
supplied total. Unavailable, incomplete or malformed snapshots clear displayed
availability to Needs check; saved SQL data remains unchanged.

Initial inventory confirmations are active. Only raw Needs check positions with
the expected version and no active assignment can be confirmed. Empty checks set
Available; occupied checks create distinct load and active assignment UUIDs.
The position update, load, assignment and audit insert share one transaction.
Any audit failure rolls all changes back. A transaction-owned application lock
serializes initial confirmations, including requests repeated after a timeout.

Every write requires a request UUID, expected version, staff name and reason.
Repeating the same request returns the original receipt without extra writes;
reusing an ID with different data is rejected. Concurrent stale checks receive
409. Staff names are explicitly self-reported, not authenticated worker identity;
the Windows service account and UTC audit time are recorded separately.
An existing load's historical placement time remains unknown (PlacedAt NULL).
Worker reservations, physical placement and empty-space cancellations are active
in placements.py and PlacementClaims. Station 2 whole-load release is active; see [Release workflow](RELEASE-WORKFLOW.md).

## Parking API

- `GET /api/parking`: saved positions, active assignment details, conservative
  counts, read time, warnings and workflow capabilities (initialCheck enabled; sourceImport and placement and release enabled).
- `GET /api/parking/A1/history?before=123`: up to 20 audit records; use
  `nextBefore` for earlier records. The cursor must be a positive 64-bit integer.
- `POST /api/parking/A1/initial-check`: JSON with `expectedVersion`, `requestId`,
  `status` (available or occupied), `reportedBy`, `reason`, and `load`.
  Empty checks require load null. Occupied checks require a workOrder, positive
  decimal quantity string (up to 3 decimal places) and unit (sets or pcs), with
  optional materialCode and description. Extra fields and invalid data are rejected.
  Returns positionId, version, auditId and storage. Other parking POST routes remain
  rejected. Existing loopback/origin restrictions apply; SQL error details stay private.

The API's `checkedAt` is a database-read time, not an Excel scan timestamp or
proof of SharePoint sync freshness. SQL availability and parking connectivity
are displayed separately; the Excel source read time is shown separately from its local file-save time.

## Safety and boundaries

- Initial confirmations never modify or recalculate company workbooks. A separate
  read-only saved-record reader can fill the form; it creates no SQL movements.
- Station 1 saved-record observation is active in separate ScanSources,
  ScanSourceRows and IncomingScanEvents tables. It never changes parking state.
- Available requires a confirmation timestamp. Occupied/reserved state without
  its matching active assignment is displayed as unconfirmed with a warning.
- Ended assignments remain stored and are excluded from current occupancy.
- Placement time is a separate nullable field from assignment/reservation start;
  missing physical placement times remain Not recorded.
- Tests write synthetic loads only to generated isolated databases. Production
  receives only the additive schema and unconfirmed position seed.
- Historical camera records and their existing SQL tables are preserved.

## Next step

Complete the physical starting inventory through the implemented check form.
Then add read-only Excel import with an explicit historical baseline: the first
import must not reconstruct parking history from old workbook rows. Normal
placement suggestions, reservations and Station 2 release matching follow afterward.
