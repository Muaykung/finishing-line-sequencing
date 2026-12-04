# Reviewing saved scan records

Open **Review records** on the main parking page. Choose Station 1 / Scan Mould or Station 2 / PAINT IAM, then inspect a row. This list includes current observations even when they have already been linked to a reservation, placement or departure. It is an inspection list, not a placement or release queue.

The screen shows why the record was flagged, observed history, parking references and the latest 20 reviewer decisions. Use Earlier observations for older saved events. Historical baselines contain fingerprints rather than full old values; the screen does not reconstruct unavailable values. Observation timestamps are not scan or physical movement timestamps.

Parking references distinguish **Linked to this source row** from **Same order only — cart identity is not confirmed**. Released Paint assignments remain linked in history. Matching an order alone never proves a specific cart identity.

Record one decision with your name and a reason:

- Needs investigation: more information is needed.
- Ask supervisor: business rules or physical identification need a supervisor.
- Checked — restrictions remain: record what you checked; this does not approve a placement, departure or source reset.

Saving appends an audited SQL record with the self-reported reviewer, Windows service account and UTC timestamp. No Excel files, source flags, baselines, assignment states or availability are changed. Changed rows and competing reviewer decisions require refreshing before another note. Unchanged retries use the same UUID and return the original receipt. After success, close and reopen to see the saved decision; prior decisions are never overwritten.

## Scope and remaining work

Review notes support inspection and decisions. They do not resolve ambiguous cart identities, promote flagged rows into the placement queue, accept partial departures, reset a source baseline or automatically clear warnings. Staff names are self-reported; this local pilot has no worker login yet.

A separate [supervised live-start command](SUPERVISED-LIVE-START.md) explicitly accepts both saved snapshots as a new historical boundary, preserves prior events/notes/row metadata, and enables only later eligible work. It is disabled by default and requires source/access/inventory checks. It does not approve individual old rows or change parking/Excel cells. The TV cannot run it.

Use **Live work since start**, **Earlier history** or **All saved observations**. Earlier history retains stored event versions when their current row later changes. Historical records cannot authorize movement.

API: GET /api/reviews?source=station1|paint&scope=live|history|all&before=eventId; GET /api/reviews/{eventId}?before=eventId; POST /api/reviews/{eventId}/notes. Note fields: expectedEventId, expectedReviewVersion, decision, reportedBy, reason, requestId. Origins, JSON and request sizes use the existing loopback service restrictions.

The additive ScanReviewNotes table belongs in private database backups. Company workbooks, private source paths and extracted production rows never belong in GitHub or handover packages.
