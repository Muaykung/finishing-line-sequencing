# Advisor review brief

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Updated 20 October 2026, Asia/Bangkok. Scope: a local software pilot for a shared parking area driven by existing saved Excel scan records.

For exact connection steps, configuration templates, file/SQL/API maps and operational limits, start with the [complete advisor integration guide](ADVISOR-INTEGRATION-GUIDE.md).

## Business purpose

Help staff find parked work, identify confirmed available positions and keep an auditable record of reservations, placement and departure. Potential reductions in searching and waiting still need workplace measurement; no measured ROI, accuracy or time-saving claim is made.

## Actual layout and inputs

- One parking area, two adjacent lanes: A1-A25 and B1-B25 (50 places).
- Station 1: 02.Scan_WO_Moulding_2026.xlsx, Scan Mould.
- Station 2: 04.Scan_WO_PAINT_2026.xlsx, PAINT IAM.
- Grind, Packing and PAINT OE are reference sources, not departure triggers.

## Available for review

The main page shows all positions and their SQL states. Starting places require a physical check. Later saved Station 1 rows can request a confirmed free place; a worker reserves, parks and confirms placement. Later Paint rows can propose an exact whole-load departure. When several active loads share the order, the worker chooses the actual source position from eligible matches; nothing is preselected. Only that selected assignment is released. The worker must confirm the space is physically empty before release.

The first read establishes historical baselines without creating old jobs or departures. Unresolved duplicate source rows, changed rows, partial quantities, missing data and stale sources remain blocked. Review records shows observation history, parking links and audited reviewer decisions. Carts are interchangeable: tracking follows the parked work/load, its order, material, quantity and assigned position. Internal load references distinguish assignments without permanent labels on carts. Matching an order alone does not identify its source place; notes do not clear restrictions.

SQL transactions, version checks and UUID receipts protect against overlapping commands and uncertain retries. Staff names are self-reported, with the Windows service account recorded separately.

## Excel status

The application includes an optional confirmation-only Excel outbox. After physical placement is confirmed, it queues the exact original Moulding row and writes only the parking position to column M using installed Windows Excel. It verifies original A:L values/formulas, creates a private backup and independently reads the saved M cell back. Reservations do not write. Departures free SQL availability while M retains its historical position. Pending, saved, paused, blocked-access and review states are visible in Thai and English. See EXCEL-WRITEBACK.md.

The full SQL-to-native-Excel-to-Paint-release cycle passed using a synthetic workbook and isolated database. The configured original company workbook remains unmodified: Windows explicitly denies write access. An owner/IT access change and a supervised trial remain prerequisites for live write acceptance.

Private workbooks, database contents, local paths and real-data screenshots are excluded from GitHub. Another PC needs its own SQL setup and private source configuration.

## Evidence and limitations

Local software checks on 20 October 2026: 141 Python backend tests, 18 frontend unit tests, 45 parking browser tests and the production build passed. These validate software behavior, not physical inventory, live Excel entry timing or SharePoint sync freshness.

The application runs on localhost. Worker authentication, other-PC deployment, live shared-file write acceptance and supervisor resolution of flagged source records remain outstanding. The previous camera, marker and simulation features have been removed from this version.

## Decisions and next actions

1. Confirm the actual starting inventory and supervise one full work cycle.
2. Validate the explicit source-position choice for repeated active orders; define rules for split quantities or partial departures.
3. Define the supervisor authority and rules for accepting changed or ambiguous records.
4. Agree on grouping identifiers/capacity and meaningful waiting-time limits.
5. Resolve the shared workbook write-access denial, then validate the guarded column M update and recovery process during the supervised trial.
6. Review deployment/access needs, then complete the acceptance checklist.
