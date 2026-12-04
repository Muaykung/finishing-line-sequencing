# Operator guide: shared parking

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

## Start

Run start-main.cmd and open http://127.0.0.1:4180/. Confirm SQL Server and parking records are connected. The map shows one shared area with two lanes. On desktop each lane runs from 1 to 25 left-to-right; phones use readable vertical columns.

## Establish starting inventory

Select a Needs check position and choose Check this space. Inspect the actual place. Record empty, or an existing load with its work order and actual quantity. Enter your name and reason and acknowledge the physical check. Initial checks do not invent an old arrival time. Never use fake availability in the real database.

## Station 1: follow the automatic Excel destination

1. Continue the existing Moulding scan process and save/sync original 02 Excel. One completed row must represent one whole cart load.
2. After the supervisor has started live tracking, the program automatically reserves a confirmed-free space and queues that exact row's column M instruction. No website reserve or placement click is required.
3. Wait until the original Excel row shows the assigned A1/B1/etc. Confirm the worker's installed Excel has refreshed that value. The website must show Saved, not pending or review, before relying on the instruction.
4. Verify the work order, material and full quantity, then move the cart to the space recorded in column M. The dashboard shows Assigned; it does not prove physical arrival.
5. If the area is full, a row is ambiguous, or Excel is locked, keep the cart in its approved waiting location and ask the supervisor. Do not invent a space or overwrite a different M value. A later changed row or changed M puts an instruction under review and keeps its space held.

## Station 2: scan and save the complete load

1. Move the complete cart load onward using the normal factory process and scan/save it in original **04 / PAINT IAM**.
2. A new later scan uniquely matching work order, material, full quantity and unit automatically frees only its linked space. No website departure click is required. The recorded M instruction must already be valid and saved; older scans cannot release later loads.
3. The dashboard identifies availability based on the PAINT IAM scan. It does not physically inspect the space. The advisor must verify that the normal Station 2 scan means the whole cart has left the parking place during the real trial.
4. Partial, duplicate, ambiguous, changed or stale records keep spaces held for review. A later correction revokes a scan-derived free status if the space has not been reused; newer assignments are never overwritten. Do not force a release or guess a source position.
5. Column M remains the historical destination. The automatic release does not edit either workbook.

## Review a record

Choose Review records, select the scan point and inspect the row. Read the observed history and parking references. Same order only does not prove the cart identity. Record Needs investigation, Ask supervisor or Checked with your name and finding. Notes do not clear warnings or approve movement. Close and reopen after saving to read the new decision.

## Connection or conflict

Keep entered details after a connection failure. Retrying unchanged details reuses the same request ID. A conflict requires closing and refreshing to review current records. Do not infer availability from an old receipt; read the refreshed map. If a source is unavailable or needs review, investigate before using its records.

## Excel notification status

The enabled native Excel writer inserts the assigned location into column M of the **same original 02 workbook row**, before the cart moves. Pending means wait, Saved means locally verified cell readback, and Review means stop and ask the supervisor. Saved does not prove SharePoint or the factory PC has refreshed the new cell. Confirm that propagation during the incoming floor trial.

See PLACEMENT-WORKFLOW.md, RELEASE-WORKFLOW.md and RECORD-REVIEWS.md for safeguards and remaining limitations.

## Thai and English interface

Thai is the default language. Use the language selector in the main page header to choose ไทย or English. An explicit English choice is retained until changed. The choice is retained on refresh; direct links can use `?lang=th` or `?lang=en`. The active shared-parking dashboard, initial checks, incoming work, reservations, departures and record-review screens support both languages. Work-order numbers, material codes, position IDs and stored API statuses stay unchanged. Existing product descriptions and worker-entered notes retain their original text. Dates use Bangkok time and Gregorian years in both languages. Close any open worker dialog before switching languages.


Column M: after confirming parking, check the separate Excel write status on the main page. A saved SQL placement does not prove Excel saved. If access is blocked, save/close the workbook and ask its owner to check edit permissions. Do not sort source rows while updates are pending. See [writeback setup and limits](EXCEL-WRITEBACK.md).
