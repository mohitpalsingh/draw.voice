# M6 owner checks

These are the remaining owner-controlled checks, not a release signoff. Use the
same final build ID as the automated acceptance report. Do not record a meeting
or enable the microphone until you intend to run the speech trial.

## Physical speech

1. Launch the documented app: `.venv/bin/python -m drawvoice.app`. Confirm the
   About build ID, a blank dotted canvas and MIC OFF. Use a disposable board.
2. Enable the mic deliberately and grant the macOS prompt if you choose. Say
   “draw a box labelled ram”, then separately “draw a stacked box with label DB”.
   Wait for each result. Record the recognized text, exact labels, three-card
   stack, first attempt and any correction separately. Stop listening when done.
3. Run one complete public script for each of YouTube, Uber, inference engine,
   inference provider, Netflix and Stripe from `tests/m6_support/public/`.
   Read one statement at a time, wait for its visible result, and approve only
   the exact proposed link and any explicitly shown automatic re-layout. Check
   that manually placed boxes stay fixed. Record failures and extra turns.
4. Check a correction and stale approval, one Undo of the entire approved
   change, save, SVG export and reopen. Note speech-recognition errors separately
   from interpretation, layout or rendering errors. Do not overwrite a real board.

## Distribution

Use the [offline installation guide](M6-PROVENANCE.md) and the exact licensed,
hash-pinned wheel and model bundle. Originals: [wheelhouse-availability.md](evidence/m6/wheelhouse-availability.md) · [wheelhouse-fetch.md](evidence/m6/wheelhouse-fetch.md). A complete redistributable wheel bundle and
its notices are still a prerequisite. Run two independent clean installations,
including one on another supported physical Mac. On each, check muted startup
without weights, explicit provisioning, offline E2B READY, CPU box and Undo,
save/export/reopen, refusal and rollback. Preserve existing boards and caches.
Record OS, architecture, build and artifact hashes, outcomes and limitations.
A second temporary HOME on this Mac is a rehearsal, not the second machine.

Do not publish or push based on these checks alone. Full native public and fresh
independent acceptance, plus the agreed release review, must also pass.
