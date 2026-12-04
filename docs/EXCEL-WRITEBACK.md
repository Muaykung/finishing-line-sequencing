# Column M parking instructions - current incoming workflow

Updated 19 November 2026. After supervised live start, each eligible new completed **02.Scan_WO_Moulding_2026.xlsx / Scan Mould** row automatically receives a confirmed-free parking space. The reservation and durable column M job are committed together, **before** the worker moves the cart. One row represents one whole cart load. No website placement click is needed.

Workers follow the saved position in their existing installed Excel. The website shows **Assigned** with waiting/saved/review status per slot. It cannot observe physical arrival. A local verified save is not proof that SharePoint or the factory PC has refreshed the new value.

The service rechecks saved observations and allocations about every 10 seconds; native Excel saves can take longer, and writes are serialized. A full area waits for a confirmed-free space. Same material/model grouping never puts two loads into one slot. Historical rows, repeated work orders, missing identities, source restrictions and unknown spaces are not automatically allocated.

**Station 2 release is automatic:** a later new unique whole-load PAINT IAM scan can free its matching space, with saved M and chronology/source guards. It does not clear M or edit either workbook. Invalid instructions stay held. See [automatic parking](AUTOMATIC-PARKING.md).

## Worker flow

1. Save a new completed Moulding scan row. The observer reads saved files about every ten seconds; unsaved Excel edits are not scan events. Existing rows establish the baseline, not new arrivals.
2. After live start, the program reserves a confirmed-free position and queues the exact row's column M instruction in the same SQL transaction. It does not claim physical arrival.
3. The background writer attempts a queued row about every ten seconds. Wait for a verified saved instruction; workers read column M in installed Excel and move the cart. Pending, saved, paused, blocked access and review are shown on the website.
4. Save the later complete PAINT IAM scan. A unique exact match automatically frees its space; mismatches stay held. Column M remains the historical assigned destination. Verify the real factory cycle separately.

Keep Excel to one added field: **M = ช่องจอด**, containing A1–A25 or B1–B25. Other status and instructions belong on the website.

## Local setup

Windows desktop Excel, SQL Server and an interactive Windows user session are required. The adapter creates its own hidden Excel process and does not attach to the worker's existing Excel window. This is not an unattended Windows service or a Microsoft 365 cloud integration.

Keep normal read paths in ignored `output/excel-sources.json`. Explicitly enable the writer in ignored `output/excel-writeback.json`:

```json
{"enabled": true, "station1": "C:\\your-approved-folder\\02.Scan_WO_Moulding_2026.xlsx"}
```

Both configurations must resolve to the same original Station 1 path captured with the scan. Do not put real paths or workbooks in GitHub. Missing, malformed or disabled writer settings cause no Excel writes. Restart `start-main.cmd` after upgrading code; settings are read again for subsequent attempts.

The Windows user must have edit permission on the actual source workbook. Save and close a workbook held open elsewhere; the writer does not bypass a read-only attribute, file lock, SharePoint permission or sheet protection. Read permission does not prove write permission. Check access on the actual host and perform an agreed original-cell save/sync trial before factory acceptance.

## Guards and recovery

- Automatic assignment queues an instruction in the same transaction as reservation. Legacy manual placement confirmation also queues its original job. Viewing, initial inventory checks and historical rows never queue writes.
- New completed observations capture original A:L cell values and formulas. Before saving, the writer compares these details, exact row number, order, material, quantity and description. Reordered/edited rows stop for review. Older observations without this identity stop for review rather than guessing. Do not sort, insert, delete or repurpose source rows while work is queued.
- Identical work orders are not sufficient to locate a row. The writer never searches for another matching work order and never replaces an existing different M value or formula. Unsupported M headers and merged destination cells stop for review.
- External links are not refreshed; macros and events are disabled. Native refresh connections and known volatile formulas stop for review because their cached values cannot be guaranteed unchanged by opening/saving. Workbook calculation mode and calculate-on-save settings are not overridden. Shared formulas are checked using their captured base and Excel’s own R1C1 conversion. Volatile defined names are also checked.
- A private original-file backup is created at `output/excel-backups/<assignment UUID>.xlsx` before the first new value is saved. Keep these private and manage retention with the workbook owner.
- Saved means the native save succeeded and a separate saved-XLSX readback verified the M value. A crash after saving replays the same value safely. Failed or locked writes stay pending and retain the same reserved space. Conflicts stop for review; no physical placement is claimed. Automatic instructions are rechecked against current source-row events, A:L identity and the subsequently observed M cell. Changed/deleted/ambiguous rows or a cleared/replaced/formula M revoke the instruction and keep the space held; the last verified save time is retained as history.
- A writer timeout cleans up only its recorded, newly created Excel PID after verifying the process name and start time. Other Excel windows are never closed.
- Review entries do not automatically retry or clear themselves. A supervisor/developer must inspect the source and queued identity before resolving them; the existing record-review notes do not authorize overwriting source cells.

The HTTP status endpoint `/api/excel-writeback` exposes only counts, enabled/access state and the last successful write time. It accepts no client write commands and returns no workbook path or copied row data.
