# Queue existing incoming loads

Normal operation automatically handles completed Moulding rows saved **after** the agreed live start. Rows already saved before that boundary remain history. Starting again does not put old rows into the queue.

When a supervisor explicitly identifies an existing range as work still waiting for parking, the host-only `incoming_backlog.py` command can add eligible rows to the normal incoming queue. It does not edit Excel, free positions, reset the start or claim physical placement. The running background service subsequently chooses a recorded available position and writes its exact row's column M using the usual native writer. With no available capacity, these loads wait in the incoming queue.

On the main Windows server, from the project directory:

```powershell
.\.venv\Scripts\python.exe .\incoming_backlog.py preview FIRST_ROW LAST_ROW
```

Replace `FIRST_ROW` and `LAST_ROW` with the approved inclusive range (maximum 500 rows). Review `eligible` and `skipped`. Do not assume every historical row is unfinished work.

Save a private JSON request outside Git with these fields, using the exact start ID and SHA from that preview:

```json
{
  "firstRow": 2,
  "lastRow": 3,
  "expectedStartId": "COPY_FROM_PREVIEW",
  "expectedSourceSha": "COPY_FROM_PREVIEW",
  "requestId": "NEW_UUID",
  "reportedBy": "Person requesting the import",
  "reason": "Why these existing rows are still awaiting parking"
}
```

Generate a request UUID with `[guid]::NewGuid().ToString()`, then run:

```powershell
.\.venv\Scripts\python.exe .\incoming_backlog.py apply C:\Private\backlog-request.json
```

If the source changes before apply, preview again and review a new request. If the outcome is uncertain, retry the **same request file**; its durable receipt prevents duplicate import. Do not edit its contents while reusing its UUID.

Both source readers must be healthy, current and in the same live start. The command checks both actual files while holding the existing generation and SQL locks. It skips incomplete, changed, duplicate or already live/claimed rows, active work orders, nonblank/formula M cells, and work orders already complete in PAINT IAM. It never creates a fresh scan or backdates a scan time. The appended event explicitly identifies an import of existing work; the old events, live-start baseline and before-state remain in SQL Server. The service account and supplied actor/reason are recorded in `dbo.IncomingBacklogImports`.

This is an administrative preparation command, not a worker step. Workers keep using their existing Excel file. No TV or website button is needed for routine automatic assignment.
