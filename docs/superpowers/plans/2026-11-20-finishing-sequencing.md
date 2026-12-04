# Finishing line Sequencing update

Approved direction: rename the displayed app and add a top-right Priority parameters control opening the existing live Scheduling editor inside the dashboard. Keep one authoritative parameter store and its existing validation/version/conflict behavior. The TV remains read-only. Reuse the current vanilla JS/Python/PHP integration; do not invent weights, routes or production scan data.

1. Add regression coverage for new-name service identification and opening/closing the real editor from desktop/mobile header. Update visible brand/title/loader and both languages. Add a lazy-loaded iframe dialog pointing to the existing loopback Planning page, with a separate-tab fallback and fresh-priority read on close. Hide it on TV. Accept old/new names in rollout health checks.
2. Measure saved outbox timings privately and explain polling/native Excel/cloud-sync limits. Consider a narrow event wake-up only if it preserves existing reader/writer/lock checks and can be verified in the user's time budget. Do not claim future single-load speed from a prior backlog batch.
3. Run affected unit/backend/browser checks and production build; inspect real editor read-only without submitting different business settings. Deploy reviewed code/static assets with private settings/state preserved, use normal startup where needed, publish source/docs, and update handoff.
