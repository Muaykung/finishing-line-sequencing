# Trolley Studio parking frontend

One application entry: `index.html`. The active modules are `parking.js`, `parking-model.js`, `parking-i18n.js`, `parking-th.js`, `reviews-ui.js` and `releases-ui.js`, with `parking.css`, the Bendix logo and bundled Sarabun fonts.

The page displays one shared parking area: A1–A25 and B1–B25. It supports physical starting-inventory checks, saved Excel browsing, incoming work review, whole-row reservation, parked confirmation, guarded original column M update status, Paint whole-load departure confirmation and audit/review history. Thai is the default; English is optional. Source records and names remain unchanged by translation.

The main launcher starts the loopback API (4182) and website (4180). SQL and worker confirmations supply state. No camera, 3D scene, simulation page or Three.js dependency remains. Unknown positions are never offered as free. Company workbook writes occur only through the optional guarded backend writer after confirmation.

```powershell
npm ci
npm run dev
npm test
npm run build
npm run test:browser
```

Use `start-main.cmd` in the project root to start both application services. Browser tests use Windows Edge at the configured path and mock business requests; they do not conduct a real factory trial. The build generates only the current parking page. See [advisor quick start](../docs/ADVISOR-QUICKSTART.md), [parking workflow](../docs/PARKING-WORKFLOW.md) and [release workflow](../docs/RELEASE-WORKFLOW.md).
