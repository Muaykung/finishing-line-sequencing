# Advisor quick start / คู่มือเชื่อมต่อสำหรับอาจารย์

> **Current automatic workflow (19 November 2026):** After the shared supervised live start, incoming space selection/original 02 column M writing and later exact whole-load PAINT IAM release are automatic. Workers use existing Excel; the website displays assignments and scan-derived availability. Physical inventory, original M/factory sync, worker-cycle and deployment acceptance still need real checks. See [automatic parking](AUTOMATIC-PARKING.md).

Updated 21 October 2026. Use this page first; the [integration guide](ADVISOR-INTEGRATION-GUIDE.md) explains the full architecture and operating limits.

Prefer terminal commands or handwritten configuration instead of the setup launcher? Follow the [standalone manual setup guide](MANUAL-SETUP.md); it works without Codex.

**Confirmed Station 2 scope: `PAINT IAM` only.** Use the IAM sheet in the Paint workbook. OE history is reference-only and does not request a parking release. No observer change is required for this confirmed scope.

**ขอบเขตที่ยืนยันแล้ว:** จุดสแกน 2 ใช้ชีต `PAINT IAM` เท่านั้น การคืนช่องจอดต้องมีรายการ IAM ที่ตรงกับงาน และพนักงานยืนยันว่ารถออกแล้วและช่องว่างจริง

**เป้าหมาย:** เตรียมระบบให้เลือกไฟล์ Excel และเชื่อม SQL Server ได้ โดยไม่ต้องแก้โค้ดหรือเขียนไฟล์ JSON เอง โปรแกรมติดตามงานบนรถเข็นและช่องจอด A1–A25 / B1–B25 ในพื้นที่จอดร่วมกัน ใช้จุดสแกน Moulding และ Paint ไม่มีขั้นตอนกล้อง

## 1. Prepare one Windows application PC

Ask IT for Python 3.12 with the `py` launcher, Node.js 24/npm, SQL Server Express (or the agreed SQL instance), ODBC Driver 18 for SQL Server, and licensed desktop Microsoft Excel for column M writing. Use a signed-in Windows account with access to the authoritative workbooks and dedicated pilot database. SQL authentication uses that account; there are no SQL passwords to paste into GitHub.

Download/extract this GitHub repository into a local project folder. GitHub Pages does not run the Python/Excel/SQL parts. The current deployment uses one PC; a connected monitor/TV can show its browser. Access from other worker PCs needs a separate deployment design.

## 2. Double-click `setup-advisor.cmd`

The setup creates the project `.venv` and installs pinned Python/locked npm dependencies when missing. An approved package network connection may be required. It does not install SQL Server/Excel/ODBC or change machine policy. If a prerequisite is missing, resolve it and rerun. A different installed Python version does not satisfy `py -3.12`; the existing app virtual environment and the Windows Python launcher are separate checks. Harmless pip/npm diagnostics do not count as installation failure; the script checks the process exit code.

If the app is already running, stop its verified API process before changing connections. The tool refuses to overwrite connections while port 4182 is in use and does not stop other applications. The maintainer can identify the port owner using the integration guide. Close the app during setup; do not launch a second setup concurrently.

Enter these values when prompted:

| Prompt | Advisor supplies |
|---|---|
| SQL Server | Instance name; default `.\SQLEXPRESS` |
| Dedicated pilot database | Default `TrolleyTrackingPilot`; never a factory business/system database |
| Moulding path (02) | Full saved local/synced path to `02.Scan_WO_Moulding_2026.xlsx`, sheet `Scan Mould` |
| Paint path (04) | Full saved local/synced path to `04.Scan_WO_PAINT_2026.xlsx`, sheet `PAINT IAM` |
| Whole-cart decision | Type `YES` only if one completed Moulding row represents one complete cart load and one position |
| Column M writing | Type `ENABLE` to allow the existing guarded writer after physical worker confirmation; blank keeps writing disabled |
| Start app | Type `START` to open the main website |

A SharePoint website URL is not a file path. Sync/download the authoritative files using the organization's approved process, then select their actual local paths. Setup checks saved-file sheet readability and SQL access; it does not claim a local file is the latest cloud version. It preserves optional existing Grind/Packing paths.

**ข้อสำคัญเรื่องจำนวน:** ระบบรุ่นนี้ใช้ 1 แถว = งานเต็มรถเข็น 1 คัน = ช่องจอด 1 ช่อง จำนวนในหน้าจองแก้ไขไม่ได้ หาก 1 แถวแบ่งหลายคัน หรือ 1 คันมีหลายรายการ ให้หยุดและตกลงขั้นตอนรองรับกับผู้ดูแลก่อน ไม่ควรยืนยันว่าใช้ได้ทั้งที่ขั้นตอนจริงไม่ตรงกัน

Settings are stored only under ignored `output/`: `deployment.json`, `excel-sources.json`, `excel-writeback.json`, and `connection-decisions.json`. The main app and backup commands use the same deployment settings. Explicit `TROLLEY_SQL_SERVER` / `TROLLEY_SQL_DATABASE` environment variables override saved SQL settings; setup rejects conflicting overrides. Setup never changes workbook cells, ACLs, source flags, baselines, existing loads or parking availability.

## 3. Double-click `check-connections.cmd`

This reads configuration, checks SQL/schema, the expected saved sheets, desktop Excel registration, the app's write handle, recorded whole-load decision, and live observer/inventory status if the API is running. It prints an English diagnostic checklist suitable for sharing privately with IT. It never creates the database, writes Excel or records movement.

`connectionsReady` means the software connection prerequisites checked successfully. `readyForFactoryUse` remains false in this tool because it cannot witness or sign off physical work. A fresh database/schema may remain pending until the normal launcher initializes it. A successful write handle is not proof that a real native Excel save succeeded. `--check` exits 0 for ready connections and 2 for pending/failed checks; exceptions/setup failures use 1. The guided installer can finish with pending operational checks and says so explicitly.

| Result | Who acts / next action |
|---|---|
| SQL connection fails | IT checks instance, ODBC, Windows rights and dedicated database |
| Expected sheet/file fails | Workbook owner confirms saved authoritative file and sheet |
| Column M access blocked | Workbook owner/IT resolves app-account edit access or file lock; no ACL/protection bypass |
| Source status is review | Supervisor + maintainer investigate changed/missing/duplicate observations; a review note does not reset a source restriction |
| Positions unchecked | Worker checks actual floor inventory on the website; do not assume 50 empty spaces |
| Whole-load decision pending | Advisor/process owner confirms practice, or requests split/grouped-load support |

## 4. Start normal operation only after checks and trial

Use `start-main.cmd` for later launches. The dashboard opens at **http://127.0.0.1:4180/?lang=th**; English is optional. After a code/config upgrade, the maintainer must restart the verified API process; opening the launcher reuses a healthy running API.

1. Worker verifies one real empty space and records its initial check.
2. Save a new approved Moulding scan row, review the whole cart and reserve the suggested/another free space.
3. Park the cart, then confirm on the website.
4. Verify the same original row's column M contains the chosen position, website shows saved and the backup exists.
5. Save the matching whole-load Paint scan. Move the load onward and physically check that the old space is empty before confirming departure.
6. Confirm SQL frees only that space; M retains its historical position.

Use the [unsigned trial worksheet](ACCEPTANCE-CHECKLIST.md#single-load-trial-worksheet-complete-on-the-floor), record the actual Git revision and obtain worker/supervisor/advisor sign-off. The preparation workstation still had blocked Moulding write access, both sources under review and 50 unconfirmed positions. Setup does not clear these on the advisor's behalf.

## 5. Backup and handover

Run `backup-database.cmd` and follow [recovery guidance](ADVISOR-INTEGRATION-GUIDE.md#9-troubleshooting-and-recovery-boundaries). `install-automation.ps1` can deliberately add current-user sign-in startup and daily backup tasks; setup does not register them automatically. Keep the account signed in for desktop Excel automation.

Share source/documentation through GitHub. Keep company workbooks, source paths, local config, production records, backups, screenshots with real data and completed trial sheets private.

Optional console commands from the project folder:

```powershell
.\setup-advisor.ps1 -InstallOnly
.\setup-advisor.ps1 -NoLaunch
.\.venv\Scripts\python.exe connection_setup.py --check
```

**พร้อมเชื่อมต่อ ไม่เท่ากับผ่านการทดลองหน้างาน:** เตรียมซอฟต์แวร์และคู่มือไว้แล้ว ส่วนสิทธิ์ไฟล์ รายการที่ต้องทบทวน และการยืนยันช่องว่างจริง ต้องทำกับเจ้าของงานและพนักงานก่อนใช้งานประจำวัน
