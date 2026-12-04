# Station 2: worker-confirmed departures

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

The current routine process is described in [automatic parking](AUTOMATIC-PARKING.md). Manual confirmation commands below are retained for legacy/supervisor compatibility, not required for normal automatic departures.

Workers keep scanning and recording work in their existing Excel files. The Paint observer reads saved local values without editing or recalculating that source. A separate optional writer records confirmed Station 1 parking positions in Moulding column M; see [Excel writeback](EXCEL-WRITEBACK.md). Assignments and confirmations are stored separately in Microsoft SQL Server.

1. Establish the initial parking inventory by checking the actual spaces. Unknown positions cannot be offered as free.
2. At Station 1, review a later completed Scan Mould row, reserve a confirmed available space, park the cart, then confirm placement.
3. At Station 2, open **Outgoing records**. Only **04 Paint / PAINT IAM** is monitored for departures. PAINT OE, Grind and Packing do not release spaces.
4. A new completed Paint row can propose an occupied load only when work order, material, quantity and unit match exactly. A unique active order uses the existing single-match confirmation; repeated active orders require explicit source-position selection. The observation must follow the physical placement or initial inventory check. Reservations, unresolved source-row duplicates, partial quantities, changed source rows and stale/unavailable sources remain blocked.
5. When several active loads share the work order, choose **Choose source position**. Select the actual source place from the exact eligible whole-load matches; no position is selected automatically. A single eligible option among several active same-order loads still requires this explicit choice. Partial/wrong-material loads, reservations and loads affected by incoming source-review flags are excluded.
6. Choose **Review release**, verify the cart and the actual empty space, enter your name and reason, acknowledge that no load remains, then confirm departure. The space becomes Available only after SQL commits the release, consumed source row and audit together.
7. If the connection fails, keep the same details and retry. The request ID prevents a second departure. A conflict requires closing and refreshing to review current records.

The first Paint read establishes a persistent historical baseline and creates no departure requests. Refreshing or restarting never releases spaces by itself. Saved local values can lag Excel edits or SharePoint sync; read timestamps do not prove cloud freshness.

History retains the load and assignment after release. A used Paint row and the corresponding completed Station 1 row cannot be reused for a second cart. Cancelled empty reservations can return to the incoming queue.

## Limits still requiring agreement

Partial departures, allocation across multiple loads, grouping matching materials and flagged source-row duplicates/changes require agreed rules and a dedicated review workflow. Selecting between existing eligible parked loads is supported; it does not clear any source or row-review flag. This phase blocks them instead of guessing. Staff names are self-reported audit entries; this local pilot does not provide staff login or multi-PC deployment. A supervised end-to-end trial in the real workflow is still required before relying on availability operationally.

See [Record reviews](RECORD-REVIEWS.md) for the active inspection and decision screen. Notes retain source restrictions and do not authorize parking changes.

The server rechecks the selected assignment/version and exact load under the existing SQL locks. One Paint row can close only one assignment, even when two workers choose different places. The audit records the selection method and currently eligible position labels. Internal load/assignment references do not require permanent IDs on physical carts.
