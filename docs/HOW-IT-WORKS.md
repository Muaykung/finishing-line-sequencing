# How Trolley Studio works

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

The goal is to show which work is parked in each of 50 positions and which places are confirmed free. A1-A25 and B1-B25 belong to one shared area. Station 1 and Station 2 are scanning points.

![Shared parking workflow](images/trolley-project-flow.png)

## A normal work cycle

| Step | Worker action | Website and SQL record |
|---|---|---|
| 1 | Check a starting space physically | Confirm empty, or record the existing load; unchecked spaces stay unknown |
| 2 | Complete and save the usual Station 1 Excel scan | A later completed row appears as incoming work after the historical baseline |
| 3 | Review the cart and reserve a confirmed free place | Show the destination, for example A3; hold the space against another reservation |
| 4 | Park the correct cart and confirm it | Position becomes Occupied; physical placement time is recorded |
| 5 | Scan and save at Station 2 / PAINT IAM | Find exact eligible occupied loads; choose the actual source position if the order repeats |
| 6 | Check the cart left and the space is empty, then confirm | Close the assignment, retain history and make the position Available |

Examples such as A3 describe the flow and do not assert the current factory inventory.

## When something does not match

Carts are interchangeable. The app tracks each parked work/load by its order, material, quantity and assigned position. When several active loads share the order, the worker explicitly selects the actual source place from eligible whole-load matches; no position is preselected. Changing the choice clears the empty-space acknowledgment. One outgoing row releases only the selected assignment; other places remain occupied. Partial quantities, conflicting materials, edited/missing rows and stale data remain blocked. Open Review records to inspect observed history and parking references, then record a finding or ask a supervisor. A review note does not approve a placement, free a space or clear a source warning.

## Where data lives

Workers' saved Excel files provide inputs. Microsoft SQL Server stores parking states, load identities, source observations and audits separately. The browser displays those records; it does not invent occupancy. Last read time, local save time and physical placement time mean different things. Cloud-sync freshness is not independently verified.

The optional native Excel writer queues column M only after a worker confirms placement. It verifies the original row, makes a backup and reads the saved cell back. Locked or unwritable files remain pending; conflicts stop for review. The current PC can read the company workbook, but its write-access preflight was denied. See [Excel writeback](EXCEL-WRITEBACK.md). No private workbook or copied production rows are included in this repository.

## What the advisor can review now

Follow SETUP.md, open the main page and review the controls, schema and synthetic automated tests. Connect source paths privately on an authorized PC. Physical inventory and a supervised work cycle remain necessary before trusting availability operationally.

The application now contains only the current shared-parking workflow. Camera and animated simulation examples have been removed.
