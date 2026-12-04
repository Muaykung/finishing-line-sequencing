# Connecting Excel to the next-cart panels

## Data flow

1. The existing Scheduling reader snapshots saved **02 Moulding**, **03 Grinding** and **05 Packing** into its SQL source model. Moulding establishes work, Grinding marks it drawn, Packing marks it finished.
2. Saved planning strategy and planner decisions rank waiting work. Holds/review items do not become pickup recommendations.
3. Trolley selects jobs tied to current recorded parking assignments. Unknown/unregistered physical carts cannot be located automatically.
4. Explicit Excel routing determines OE or IAM. Each line's earliest eligible recorded cart appears first. Unrouted carts stay shared.
5. Later saved Grinding scans remove jobs from collection. This **does not release parking**; release continues through the separate PAINT IAM workflow.

Example display: **COMEC IAM → B12 → DB1234 → WO 601234567 → 60 sets**. Location comes from the SQL assignment, not an invented cart serial number. This is a collection recommendation, not a machine command or sensor reading.

## Explicit routing fields

Configure `routingWorkbook` in [Finishing setup](FINISHING-DISPLAY.md). Existing fields in `WIP Finishing.xlsx`:

| Worksheet | Required columns | Meaning |
|---|---|---|
| `process` | A: `Material Number`; D: `Grinding line` | Exact material → `OE` or `IAM` |
| `CalSheet` (optional) | A: `WO`; I: `SAP`; AA: `Helper` | Exact WO **and** material → `OE` or `IAM` |

The order route must match its material. Conflicting routes/duplicates, Common, blanks and unknown values do not choose a machine. Missing routing leaves waiting carts in the shared list; stale planning clears all recommendations. Historical COMEC scans and DB/model names never establish compatibility.

The routing/master-data owner maintains approved values in that existing workbook. Trolley only reads it. Do not guess routes to populate an empty panel.

## Current synced folder and companion reader patch

Both applications must read the same current originals. A similarly named OneDrive folder such as `Production - Documents (1)` can contain old copies. Verify filenames, saved times and metadata. Do not reset SQL or rename/delete company folders to force a match.

[`integrations/finishing-live-excel.patch`](../integrations/finishing-live-excel.patch) updates the separate **FMPT_Digital WO_App** reader. Prepared against source commit `990fba0303b3a517bb5798fde6ac87bbd9ce6997`, it is already installed on the original pilot host. On another installation:

1. Back up normal configuration and inspect Git status. From **that application's repository**, run `git apply --check "C:\path\to\Trolley-Tracking\integrations\finishing-live-excel.patch"`. If already applied/conflicting, inspect rather than forcing.
2. Apply the checked patch with `git apply` and the same path. Run its `tools/tests/test_excel_preview.py` tests according to its setup manual. The patch contains only code/tests/documentation.
3. Create its ignored `runtime/excel-source.json`:

   ```json
   {
     "sourceDir": "C:\\Users\\YOUR_USER\\COMPANY\\Production - Documents"
   }
   ```

4. Restart only its normal source supervisor using its setup manual. Let normal reading/sync import current records; preserve settings, decisions and history. Do not start duplicate supervisors or stop worker Excel.
5. Configure Trolley's originals/routing path and restart its normal service. Check Finishing/routing in System status. The mini PC only needs its TV browser.

The patched reader falls back to a read-only Windows handle with read/write/delete sharing when open Excel blocks a normal Python copy. It copies into a private temporary snapshot and keeps stability checks. It does not disable Office protection, change permissions or write workbooks. Actual access denials remain errors.

## Acceptance

- Verify the next cart's line, DB/model, WO, quantity/unit and space against saved originals and current parking.
- Verify a saved Grinding scan removes it from pickup; do not equate that with PAINT IAM release or physical departure.
- Verify missing/conflicting routes stay shared; held/finished work is not offered.
- Verify release/move/stale sources remove old actions. Current source refresh restores recommendations.
- Check the physical cart before collection, especially when location is an assigned Excel destination.

Tests use isolated synthetic records. An empty live queue can be correct: registered carts may already be drawn, held, finished or absent from source data. No fake carts, routes or free parking are created to demonstrate a queue.
