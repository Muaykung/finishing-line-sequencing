# TV display implementation plan

**Goal:** This PC runs the existing SQL/Excel application; an older mini PC opens the current dashboard on its TV without installing the backend.

**Architecture:** Keep API 4182 and worker UI 4180 loopback-only. Add a read-only gateway on configurable port 4185 serving the production build and a narrow same-origin GET API proxy. Default to loopback; explicit private IPv4 configuration and a mini-PC allowlist are required for LAN deployment. Mini PC uses Edge and Windows PowerShell, waits for gateway readiness, then opens a dedicated full-screen profile. No remote-login credentials, remote power-on, SQL installation on the mini PC, or automatic firewall/security-policy changes.

**Execution:** Inline, following the user's request to proceed without remote-access setup.

## Tasks

- [x] Write failing gateway tests: deny mutation/unauthorized clients, traversal/query forwarding, upstream outage, assets and read-only bootstrap.
- [x] Implement `tv_server.py`, isolated from SQL/workbook stores, with validated config, read-only routes, response bounds and timeout. No API security loosening.
- [x] Add `tv-client.js` for same-origin API routing, visible TV status and hiding write controls. Gateway enforces read-only independently of UI.
- [x] Write parser/validation tests for mini-PC launcher; implement `Open-Trolley-TV.ps1/.cmd` and host launcher with no firewall or remote-login automation.
- [x] Exercise a real rendered dashboard against synthetic loopback endpoints: no backend writes; stale data clears; recovery works.
- [x] Document host/mini-PC installation, IP configuration, scoped IT firewall request, startup, sleep/display settings and on-device test worksheet. Include required sources in packaging.
- [x] Run targeted and full existing checks (217 tests and production build), resolve independent review findings, sync application files and package the handover for publication.
- [ ] Verify LAN connection, startup and full-screen TV performance after mini-PC details/device access are available. Follow the device acceptance checklist; synthetic tests do not complete it.

## Review focus

- An old local server or occupied port must not be killed or reused as a different service.
- URL handling must not turn the gateway into an arbitrary proxy or leak private source files.
- Only the configured mini PC and the host may read LAN data; remote commands must never reach the worker API.
- A dropped connection must show unconfirmed state, not stale free/occupied claims.
- Restart scripts must not start duplicate browsers or bypass company policy; source access problems remain visible.

## 17 November: application-PC TV startup

**Goal:** The existing signed-in-user startup task launches the application and TV gateway together. The requester confirmed the mini-PC dashboard opens after its own restart/sign-in.

**Spec:** [TV startup and sign-in requirements](../../TV-DISPLAY.md). Execution remains inline, continuing the accepted host/mini-PC arrangement.

**Architecture:** Add optional `-TvHost` support to `install-automation.ps1`. Preserve an existing TV choice on subsequent installations. Recognize only the exact owned main/TV/backup actions, and preflight both task names before modifying either. On this PC, change only the existing Start action so backup XML, principal, triggers and settings remain intact. No automatic login, reboot, firewall change or Excel write is part of this task.

- [x] In `tests/test_tv_launcher.py`, exercise the actual installer against isolated scheduler doubles: owned main-to-TV upgrade, preserved TV reinstall/removal, and refusal of foreign task actions before registration.
- [x] Reproduce missing TV selection, implement `-TvHost`/owned-action preflight and update TV setup instructions.
- [x] Run targeted tests, full checks (221 tests and build) and independent review. Sync approved public changes to the app.
- [x] Back up the real Start task XML, replace only its action and launch that task once. Task result was zero, TV health passed, backup XML and principal/triggers/settings were unchanged, and all three service listeners were reused.
- [x] Publish current source and matching advisor package to the requester's repository.
- [ ] Real application-PC reboot/sign-in and extended runtime acceptance. The scheduled action was exercised without reboot because this chat runs on that PC.
