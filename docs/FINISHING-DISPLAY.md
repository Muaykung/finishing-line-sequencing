# Excel-driven Finishing collection display

The enlarged parking board and bottom **COMEC OE / COMEC IAM** panels tell workers which recorded cart to collect next. They reuse Production Hub / Finishing Scheduling's saved strategy and planner decisions, selecting eligible current parking assignments. They never modify scheduling settings, Excel, parking assignments or the PAINT IAM release policy.

- **#1 red**, **#2 amber**, **#3 yellow** are the first three eligible carts currently located in parking, in saved Scheduling order. Their original full-plan ranks remain in card descriptions. A cart outside Scheduling's global top three can be next among the carts actually available in parking.
- Each line panel shows the next cart's space, DB/model, work order and quantity, followed by up to two more carts. Clicking locates the space; it does not send a movement command.
- Explicit OE/IAM routing comes from the configured routing workbook. Missing, Common or conflicting routes stay in one shared list marked **Line not assigned**. Historical scans/model names are not machine-routing rules.
- Already drawn, finished, held, review and missing-source jobs are excluded. A recorded COMEC Grinding scan can appear as context below a panel, without claiming that machine is currently running it.
- Only occupied assignments or automatic assignments with a saved column M instruction qualify. Assigned spaces are labelled as Excel destinations requiring a physical check.
- Exact assignment ID, WO, material, quantity and unit must still match current parking. A release/move removes an old card even before the Scheduling feed refreshes.
- System status retains Excel write warnings/source information. Thai is default; English remains available.

## Main Windows PC configuration

Create ignored `output/finishing-source.json`:

```json
{
  "projectRoot": "C:\\Finishing Scheduling\\FMPT_Digital WO_App",
  "phpExe": "C:\\Finishing Scheduling\\.tools\\php\\php.exe",
  "routingWorkbook": "C:\\Finishing Scheduling\\WIP Finishing.xlsx"
}
```

The complete Scheduling application, private configuration, SQL Server database, PHP SQL driver and normal source-sync workers must already work. See [collection routing and source setup](COLLECTION-QUEUES.md) for columns, source-folder checks and the companion reader patch. Its website need not be open. No company workbooks or credentials belong in GitHub.

Restart the normal Trolley service after installation. A background reader refreshes every 20 seconds, allowing up to 45 seconds for the existing Scheduling query. `/api/finishing` is GET-only; the TV proxies the same response. Local paths/errors remain private.

Incomplete, failed, updating or stale sources clear collection actions/colours. The adapter checks Scheduling health/timestamps **and compares imported 02/03/05 metadata with Trolley's configured originals**. An old duplicate OneDrive folder cannot silently supply current recommendations. Feed expiry is at most 90 seconds; the browser also clears expired actions. Waiting messages during Excel save/import are expected.

Change priority strategies, urgency, holds and planner decisions in the existing Scheduling application. These panels only display its decisions for recorded carts.
