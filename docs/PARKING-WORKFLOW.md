# Parking workflow and remaining work

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Updated 20 October 2026, Asia/Bangkok.

## Current main page

Open `start-main.cmd`, then http://127.0.0.1:4180/.
One shared area contains horizontal Lane A above Lane B on desktop, numbered
1 to 25 from left to right. Small screens retain two vertical lanes. These are 50 physical positions, not cart IDs.
Selecting a position shows its current setup status. Only the selected label is
remembered by the browser; no occupancy is invented or saved locally.

All positions initially say Needs check. Available, Reserved and Occupied are
zero confirmed records, not a statement that there are no carts in the factory.
SQL parking records are connected. Use **Check this space** after physically inspecting an unchecked position.
Record an empty space, or an existing load with work order, quantity and unit.
Each check requires a staff name, note and explicit physical-check acknowledgment.
**History** shows the saved audit entries. Existing confirmed places cannot be
overwritten through this initial-check form. The check time is not an invented
historical arrival time; existing loads have no claimed placement time.

The SQL health label checks only service availability. The separate parking connection label confirms whether the saved parking
snapshot could be read. Reservations and physical placement confirmations are active. Worker-confirmed Station 2 exact whole-load release is active for PAINT IAM. Saved Excel records can now be read from configured local workbooks. The
reader does not write or recalculate workbooks. The separate optional writer saves only the guarded original column M position after physical placement confirmation.

The small reload animation supports reduced motion and offers a retry if page
startup fails. Use Workflow & next steps for the remaining work inside the app.

## Data boundary

Saved Excel values are inputs. The optional guarded writer may save only the agreed column M position in the exact original Moulding row after physical confirmation. It requires deliberate configuration, app write access, identity checks and backup/readback verification. Other workbook data is not an application editing surface. Microsoft SQL Server owns parking positions, internal load identities, reservations and confirmation audits.
Do not publish real workbook copies, private source paths or extracted production
records to GitHub.

## Current scan mapping

- Station 1: the supplied screenshot matches `02.Scan_WO_Moulding_2026.xlsx`,
  sheet `Scan Mould`, with work order, material and quantity.
- Station 2: the supplied screenshot is `04.Scan_WO_PAINT_2026.xlsx`, sheet
  `PAINT IAM`. `PAINT OE` has compatible fields; confirm whether both lanes
  serve the same parking area before activating both sources.
- 03 Grind and 05 Packing provide process context. Their scans must not
  independently clear a position for this workflow.

First import establishes a baseline. Old saved rows must not create placements
or release new assignments. Repeated work-order numbers do not uniquely identify
a physical load; uncertain matches and partial departures require confirmation.
Source saving and SharePoint sync can delay updates. Show the last successful
read and distinguish local readability from proven cloud freshness.

## Work remaining, in order

1. Complete the physical starting inventory using the implemented initial-check
   form. SQL writes are atomic, version checked, audited and safe to retry.
   Staff names are self-reported; this local app has no worker sign-in yet.
2. Station 1 saved-record observation is implemented with a persistent historical
   baseline, completion rules, replay protection and edit/duplicate review flags.
   Review the incoming queue; confirm which Station 2 records serve this area.
3. Station 1 suggestions, concurrent reservations, physical placement confirmation
   and empty-space cancellation are implemented. Complete the physical inventory
   and review incoming work before using them in the workplace.
4. Station 2 exact whole-load matching and physical release confirmations are implemented. Existing exact whole-load matches can be selected explicitly by source position. Partial departures and source-row review flags remain blocked pending agreed review rules. See [Release workflow](RELEASE-WORKFLOW.md).
5. Source freshness, availability notices, agreed waiting-time alerts and
   operator history/reports.
6. End-to-end software checks, a supervised workflow trial, and updated GitHub
   explanation, screenshots and handover materials.

Initially suggest empty positions only. Grouping matching work into an occupied
position is deferred until the advisor agrees on the grouping field, cart/slot
capacity and partial-release rules. Display order does not set allocation priority.

## Current scope

The application contains only the Excel/SQL shared-parking workflow. Retired camera, marker, tutorial and simulation resources have been removed. Existing historical data and private recovery backups are preserved.

See [SQL parking foundation](SQL-PARKING-FOUNDATION.md) for the active parking
API and its verification boundaries.

See [saved Excel records](EXCEL-RECORDS.md) for the active read-only reader and its limitations.

See [Incoming records](INCOMING-RECORDS.md) for Station 1 observation and source review boundaries.

See [Worker placement](PLACEMENT-WORKFLOW.md) for the active reservation and confirmation flow.
