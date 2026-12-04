# Overnight observation and service recovery

The application PC runs Trolley, SQL Server, OneDrive and the native Excel writer. The mini PC displays the read-only TV page. Keep the application PC powered, plugged in and signed in to the authorized Windows account; locking the screen is compatible with that session. Signing out ends interactive Office/OneDrive availability. No passwords are stored by these scripts.

## Install or update the existing automation

From the configured application folder, in the normal authorized Windows account:

```powershell
.\install-automation.ps1 -TvHost
```

Omit `-TvHost` on a main-only installation. Reinstalling preserves an existing TV startup choice. The installer checks every occupied task name/action before changing any task and refuses unrelated actions. It maintains:

| Task | What it does |
|---|---|
| `TrolleyTrackingPilot-Start` | Normal launcher at sign-in, after 15 seconds |
| `TrolleyTrackingPilot-Backup` | Verified SQL backup at sign-in and the configured daily time |
| `TrolleyTrackingPilot-Runtime` | Health observation every minute and at sign-in |

These run as the signed-in user with limited privileges, not SYSTEM. They do not create a new Windows service, reset a database, seed demo data or change Excel access rights. Use the current source folder, not an older release ZIP. The stronger PC's AC sleep/hibernate settings must allow the chosen observation period; these scripts do not change power settings.

## What the runtime check records

Private files are written under `output/operations/runtime-monitor/`:

- `latest.json`: latest web/API/SQL/optional TV health, source ages, parking counts, writer counts and operational warnings.
- `YYYY-MM-DD.jsonl`: timestamped samples by Bangkok date.
- `state.json`: durable consecutive-failure count, recovery cooldown and the overnight observation window.
- `report.json` and `report.md`: the current overnight observation report.

The report window is **18:00 to 06:00 Bangkok time**. Before 06:00 it cannot declare the observation complete. At the end it requires at least 95% minute coverage and no sampling gap above three minutes; it separately reports observed outages, recoveries, unreadable rows and operational warnings. Completion describes the observation period, not factory acceptance. Starting after the window began can produce a partial/gapped result; missing hours are not invented.

The first sample fixes the window in `state.json`; restarting the monitor preserves it. The report lists coverage separately for web/API/SQL and enabled TV checks. Unchecked TV samples cannot count as TV coverage, and later manual checks inherit the enabled TV scope. Existing log files are retained. For another night, keep the prior report/state privately and have the maintainer start a new observation window; do not edit timestamps to obtain a passing result.

Logs exclude work-order/material/customer records, source paths, credentials and raw server error text. Do not upload the private output folder or real factory screenshots to GitHub.

## Recovery rules

Two consecutive failed **service** checks can invoke the same normal main/TV launcher used at sign-in. A five-minute cooldown prevents repeated launch attempts. The launcher reuses healthy services and refuses to replace an occupied port. The monitor never terminates processes, closes Excel, restarts SQL Server, overwrites a workbook or releases parking.

Excel being locked or syncing, stale source records, unknown OE/IAM routes and held review rows are recorded as operational warnings. They do not trigger service restarts. Unavailable writer status is recorded as unknown, never silently converted to disabled/healthy. A pending writer with no completed/resolved work for ten minutes is flagged; incoming arrivals do not reset that timer. Per-row conflicts must still be inspected through the application.

If SQL, a workbook or a network dependency remains unavailable, the monitor records the failed recovery rather than forcing access. It does not solve company permissions, identify physical carts or approve machine compatibility.

## Read the result without Codex

Double-click `check-runtime.cmd`, or run:

```powershell
.\check-runtime.ps1 -Report
.\check-operations.ps1
```

A single read-only sample is `check-runtime.ps1`; adding `-Recover -TvHost` enables the guarded normal-launcher recovery. Installing the scheduled task is what keeps sampling after the terminal/chat is closed. Confirm `TrolleyTrackingPilot-Runtime` is enabled and its next run is scheduled. Review both the report's service results and its operational warnings; a quiet service log does not supply missing routing decisions.

## Controlled restart acceptance

Before any deliberate interruption, verify no native Excel save is in progress, retain a verified backup and record current source boundaries, assignment IDs/versions and writer receipts privately. Stop only verified owned Trolley services using their pinned process identities. Leave worker Excel, SQL Server and unrelated apps running. Let the registered runtime task detect the interruption and invoke the normal launcher; record the task, new service identities, recovered TV/API health and preserved SQL assignments/history. Do not restore old snapshots over legitimate work that arrived during the check.

This verifies service recovery without rebooting the PC. A full PC/mini-PC reboot and sign-in test is separate and needs someone able to observe those machines. The mini PC must retain its approved current TV URL and fullscreen startup shortcut.

## Worker and routing acceptance remain separate

The workbook's approved material/WO route must identify OE or IAM. Blank, Common or conflicting entries remain unassigned; past scans and model names are not compatibility approval.

On the floor, verify one actual load and its original column M at the worker's installed Excel, physically park it, collect it for its approved line, then make the genuine later whole-load PAINT IAM scan. Confirm exactly that assignment releases and M remains history. Record names/times/results privately. Automated tests or copied files cannot replace this observation.
