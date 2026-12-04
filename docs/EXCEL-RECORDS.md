# Saved Excel scan records

Implemented 19 October 2026, Asia/Bangkok.

Open the main app at http://127.0.0.1:4180/ and select **Excel records**.
Choose a workbook/sheet; the last 100 rows with a valid work order and positive
quantity are displayed in descending worksheet row order. Search applies to
those 100 displayed rows, not the entire workbook. Same-order occurrences count
valid rows across the selected sheet. Missing/invalid quantities are excluded
and their count is displayed. These are saved values, not verified new scan events.

## Use a row for initial inventory

Select a physically unchecked parking space before opening Excel records.
**Use details for A1** fills its occupied-space initial check. It does not save
an assignment. Verify that the load is really there, adjust the quantity to the
actual cart (Excel may contain a whole-order total), enter the checker name and
confirm the physical check before saving. Existing confirmed spaces cannot be
overwritten through this form. Repeated work orders do not identify a cart.

The local source setup includes Station 1 Moulding, Grind reference sheets,
Station 2 Paint IAM/OE, and Packing reference. Paint OE is readable for review;
it has not been activated as a release source. Grind and Packing cannot release
parking spaces. Browsing any saved row never occupies, reserves or releases a space.

## Configuration and data boundary

Keep absolute source paths only in local ignored `output/excel-sources.json`:

```json
{
  "station1": "C:\\your-local-folder\\02.Scan_WO_Moulding_2026.xlsx",
  "grind": "C:\\your-local-folder\\03.Scan_WO_GRIND_2026.xlsx",
  "paint": "C:\\your-local-folder\\04.Scan_WO_PAINT_2026.xlsx",
  "packing": "C:\\your-local-folder\\05.Scan_WO_Pack_Online_2026.xlsx"
}
```

Only configured source IDs and known sheets are accepted over HTTP. Browser
requests cannot provide filesystem paths. Absolute paths are not returned.
No workbook copies, source configuration, rows or source data belong in GitHub
or submission packages. Configuration is private and must be recreated on a
different PC. The server requires read access to the locally saved/synced files.

- `GET /api/excel/sources`: configured names, allowed sheets and file timestamps.
- `GET /api/excel/records?source=station1&sheet=Scan%20Mould`: current saved values.
- Excel POST requests are rejected. Existing loopback and origin rules apply.

The reader opens XLSX ZIP/XML with read-only file handles. It reads cached cell
values; it never opens Excel, recalculates formulas, runs macros, follows links,
or saves a workbook. The read time and local file-save time are distinct. Saved
values can be old and SharePoint sync freshness is not independently verified.
Use **Reload saved rows** after later saves/syncs; this is not an automatic
live scan monitor. Failed reads clear the displayed rows and retain SQL inventory.

## Incoming work observation

The separate Station 1 observer now persists a historical baseline and later row
observations in SQL Server. This browsing API remains read-only and historical.
See [Incoming records](INCOMING-RECORDS.md) for the active observer and its limits.
Worker reservations, physical placement and exact whole-load PAINT IAM release confirmations are active. The command endpoints save SQL records; physical placement confirmation also queues the optional separate column M writer. The saved-record browsing API remains read-only. See [Excel writeback](EXCEL-WRITEBACK.md) and the [complete integration guide](ADVISOR-INTEGRATION-GUIDE.md).
