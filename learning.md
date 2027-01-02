# M6 app work queue

**Item 3 remains blocked for genuine external/native-dialog Computer Use evidence. A permission-free application-level regression lane PASSED live on 3 Jan 2027, 00:38 IST (16/16 steps, 8 verified frames, source c2290707…; see docs/evidence/m6/permission-free-e2e-2027-01-03.md). It uses scripted in-process AppKit dialogs and therefore does not satisfy the strict 49-action native-dialog qualifier or held-out acceptance. No TCC grant; no further launch without a new explicit grant.**

Work on one item at a time, in order. Claim the first unfinished item here before editing. Do not start the next item until the current gate passes or is explicitly marked blocked with evidence. Preserve the user's existing changes. Do not stage, commit, push, release, install packages, or change the wheel bundle as part of this queue.

A gate is done only for the exact source/build tested. Record the command, source/build identity, result and any skipped checks. A changed production source invalidates earlier native qualification for that build. Never turn a simulated, interrupted or failed run into a native pass.

## 1. [DONE · e0a1c9eb] Make app shutdown drain its owned worker

Verified on e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46. In-memory replay of LocalPlanner.close from git show b5adc45:drawvoice/planner.py against DelayedChild returned before child exit. Current `.venv/bin/python -B -m unittest discover -s tests -p "test_m6_*py" -k PlannerClose -k Watchdog -v` passed 12/12, no skips. Independent read-only review passed. App ignores the close return value. Timeout stays visible in memory_receipt. No native credit.

Problem: the app can return from close while its daemon reaper has not yet terminated the owned worker. A deterministic fake-child test reproduced this race. The normal Stop/cancel path must stay responsive.

Done gate:
- Reproduce the old race with a fake child; make close wait for owned retirement with a bounded deadline, including a worker already retiring.
- Test clean exit, timeout/unconfirmed cleanup, and repeated close. Never signal an unrelated PID or start another worker.
- Keep cancel and watchdog callbacks nonblocking. Run the focused shutdown/watchdog tests; record the exact result. Independently review the patch before marking done.

## 2. [DONE · e0a1c9eb] Recheck app behavior on the resulting source

[Software log and reproduction](docs/evidence/m6/software-e0a1c9eb.md) · 394 passed, six opt-in skips, 48/48 separate structural replays passed.

Run the default software suite and the public 48-cell structural replay without a window or model. Verify literal `ram`, the three-card `DB` stack, directed links, approval, re-layout of automatic nodes only, and one-step Undo. Check Save/Open/SVG on disposable files and that invalid Open leaves the board unchanged.

Done gate: zero failures, all 48 structural cells pass, every skip is listed, and the current source fingerprint and log are recorded. These are software checks, not native or microphone acceptance.

## 3. [BLOCKED · NATIVE WIDGETS UNPROVEN; PERMISSION-FREE APP-LEVEL LANE PASSED 3 JAN] Qualify real app Save/Open

### Permission-free app-level lane · 3 January 2027

The new opt-in harness substitutes only `sys.modules["AppKit"]` during scripted
panel/alert actions; the real app, persistence, export, canvas callbacks and
owned-frame pipeline remain in the path. It therefore separates two claims:
application-level file/modal behavior needs no Computer Use grant, while actual
operation of native NSOpenPanel/NSSavePanel/NSAlert widgets remains unproven and
blocked. This is a recalibration of coverage, not a weakening of the 49/49 gate.

The owner-authorized single live run on 3 January 2027, 00:38 IST passed the
receipt: 16/16 steps, 16 scripted AppKit modal requests, eight front-buffer
frames whose SHA-256 all match the JSON, OS window bound to the app PID 49503 /
NSWindow 33479 at startup and finish, model-free (0 worker spawns), no audio
device opened, `Ran 5 tests in 4.958 s — OK`, exit 0. Offline fixes deferred
fixture CoreText until after NSWindow creation, guard all metrics entry points
before Scene initialization, and keep deferred modal substitution active until
consumption or the next owned frame. Four focused headless checks pass; the full
default suite passed 413 of 421 with eight opt-in skips. Frozen source remains
`c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20`.
[Evidence/status](docs/evidence/m6/permission-free-e2e-2027-01-03.md).
This pass is application-level only. The real NSOpenPanel/NSSavePanel/NSAlert
widgets were scripted in-process, not operated externally, so the strict 49/49
native-dialog gate stands blocked. No further launch without a new explicit grant.

### R3 result · 2 January 2027

The one approved R3 model-free diagnostic exited with operator-preparation-timeout. The actual getApp call returned -10005 after ~31.8s; the immutable preparation window was 30s. No verified tool result or preparation marker was issued, and no model, microphone or scored action ran. Host PID absent; original terminal SHA-256 9e23ff62b64cc3c8eeb4f89822715166dcde230bbb42e6421716aed39cf5879a. The owner reports clicking Always allow as the window closed. The precise relation to the click is unverified. ChatGPT's Always allow is per app; the disposable hosts have distinct bundle IDs, so an earlier saved choice cannot be assumed to cover a new host. No permission settings were changed. No repeat launch authorized.

Next: owner chose a stable test-host design first. [Design](docs/evidence/m6/native-access-design.md) SHA-256 bf47484e7dbd3f311cb8fb34594c4ce31a4cc5555efe554c5bef6e7fd5cf5f6f passed two independent source-only reviews. A stable signed host is feasible in principle, not proven to retain Computer Use approval. Both reviews require fresh boot-scoped original tool events and exact custody/window binding; the existing bundle-global event scan and hardcoded custody path cannot be reused unchanged. A detached test-only candidate is in progress; no host or native attempt is authorized yet. Preserve all original failures and strict gates.

### R2 result · 2 January 2027

The one approved model-free R2 check reached the actual signed AppKit/Manim window with positive key, foreground, visibility and occlusion. Computer Use returned -10005, then the same window lost key/foreground. No genuine CUA observation or access ACK was obtained. The cause of the focus loss is not proven. The probe exited; PID 88687 is absent. No model loaded, no actions scored, no M6 acceptance credit. Terminal SHA-256 101d2b1cca314549a2f749e0fe95ef781bad789baecf3c09eb187399ef97e3a6. Original R1/R2 receipts retained. No second attempt authorized.

Next: review the supported Computer Use approval/foreground ordering offline. No replay of an old grant, no synthetic screenshot or identity, no change to strict public/held-out gates.

### Revised model-free diagnostic R2 · 2 January 2027

R2 separates 50s bootstrap from 15s native foreground acquisition and up to 45s CUA observation, capped at 115s total and a 135s self-only hard alarm. One genuine own-window activation on the first verified AppKit callback; no focus spoofing or reacquisition after ready loss. Both exact-byte reviews and 17/17 inert tests passed. The signed disposable build and read-only prelaunch verifier passed; no live launch yet. Bundle under /private/tmp/dv-m6-loop-diagnostic-r2.cAdLT4/appkit-native, config SHA cec6b302b434c6f9466ffd881c2e235389a7974fcea3a327357a53fb75a703ca. Require fresh owner foreground grant, actual Computer Use evidence and verified process exit. This remains unscored and cannot clear M6.

### Model-free AppKit diagnostic · 2 January 2027

One owner-approved diagnostic exited without model loading or scoring. It reached NSApplication.run on the actual Manim window, but the first timer sample was not key/frontmost or unoccluded. The readiness budget began before heavy Manim imports, so the 15s acquisition budget had elapsed before the first tick. No ready/heartbeat or genuine Computer Use observation was obtained; the CUA session reset and the subsequent bind found the app already exited. This is inconclusive for accessibility, not a native pass. Terminal SHA-256 7c411ffe572c58de0a613c79a647b89396cbcfb6e9cc638edff1f29d6e5108d2; PID absent. No second launch authorized.

### Guarded prewarm attempt · 2 January 2027

Owner authorized one run. public-qcuxbksz failed at startup after Computer Use -10005. The deferred prewarm kept the real worker unstarted (worker_pid=null, watchdog not started); 0 scored actions, no file dialogs or acceptance. Exit 125, original startup deadline; stage removed. Supervisor and host PIDs 82719/82728 absent; exact failed claim reconciled with claim-reconciliation.json. Original receipts preserved. The worker/watchdog cleanup flags are false because neither started, not a passed cleanup gate.

Next: investigate a bounded model-free diagnostic of the actual stock Pyglet/Manim window and supported accessibility path. Repeating the same public run is not justified. No more native attempts without a new explicit foreground grant; never synthesize an access receipt.

### Reviewed test-only prewarm · 2 January 2027

The owner confirmed tapping Allow on the previous Computer Use card; the timeout was not a missed tap. A new test-only candidate defers the original Gemma worker start until the same signed stock window has been prepared, with native window/context/view identity, cancellation and startup-deadline checks at the worker boundary. The fresh post-frame Computer Use ACK remains mandatory. This is a hypothesis, not a live fix.

Applied and read back the reviewed workflow freeze e22757694b6e910273eac1b28f26b58410ee9555ce6aa5a0a1bdb686c5fbac10; run.py 4076d175c3d536a45d3624b75770047b0492fb25edb8982bac33935254b6b50a. Two independent reviews passed; 233/233 offline checks passed (17 coordinator/access, 196 adapter, 20 QA). See ../codex-workflow/drawvoice-m6/proof/offline-e2275769.md. The plan remains 49 actions; no native acceptance. Stage absent and launch claim empty. No GUI, model or microphone ran. Next: ask for one owner-granted foreground window, including fresh Computer Use approval and genuine Save/Export/Open, or remain blocked.

### Second guarded retry · 2 January 2027

The owner authorized one new attempt. Computer Use again returned -10005, even with a 120-second tool timeout. The real worker and initial ready frame started, but the test never received a verified access ACK and later lost focus. public-z5fb9jhp stopped at ordinal 0, status 125: no scored action, Save/Open/Export or acceptance. Both independent reviews matched the terminal and exit hashes; worker/watchdog cleanup passed and the stage was removed. PIDs 75740, 75749 and 75808 were verified absent before reconciling the exact claim. Original evidence and claim-reconciliation.json are retained.

Do not silently retry. Investigate a supported, same-boot access preflight before asking for another foreground window; a prior or expired approval cannot authorize a new boot.

### Previous guarded attempts · 2 January 2027

The first invocation (public-ze2etn3s) stopped before LaunchServices open because the shell sandbox denied mandatory host memory counters. No app or worker launched. The exact stale claim was reconciled after verifying the log, config and absent supervisor; failure retained.

After the owner explicitly authorized one outside-sandbox retry, public-zu_77zoh launched the signed host and worker. Computer Use getApp for the exact bundle returned -10005; startup then lost valid focus/key/occlusion. No access ACK, scored action, Save, Export or Open occurred. Terminal report ordinal 0, status 125, native_acceptance=false, release_credit=false. Worker and watchdog cleanup verified; supervisor, host and worker PIDs 73349, 73363, 73421 absent. Exact claim reconciled with claim-reconciliation.json in the failed result directory. The staged runtime was removed. No further launch is authorized by that one-run grant.

Next: obtain a new owner foreground grant and have the owner approve the fresh exact-app Computer Use card promptly, then restore the test window’s focus. Use the supported tool with an appropriate bounded wait; never ACK without genuine current-window evidence or retry silently.

### Offline checkpoint · 2 January 2027

The test-only capture freshness and single-read staging fixes passed independent reviews. Runner freeze 2a09bd1cfcf4b6e64770fcc7b8eed6df63e2d836804cc99c8b1f721c5937badc; run.py f7ff93362628709a0a7221f3388fcc67e968c847987dbc3010a115e240b81742; access.py 151eef2700e6d5bb558a41478bacde87c9a622ff1cbc09d83163455d0ec0083d. `python3 -B codex-workflow/drawvoice-m6/run.py --checks`: 219/219 (17 coordinator/freshness, 182 adapter, 20 QA), 49 planned actions; native_acceptance=false. Temporary stage removed, hashes unchanged. No native window, model, microphone or private case run. Next: ask owner for a foreground window for one guarded public qualifier; preserve all failure receipts.

### Earlier diagnostic history · 2 January 2027

**Blocker** — Computer Use timed out reading the real draw.voice window. No scored action ran on the current build. The latest startup fix passed offline checks and still needs its first live test.

**What happened**

- The signed app used to read Documents and prompt on every new bundle. Friday now lives in `engineering/codex-workflow/drawvoice-m6/`. Its coordinator creates a private, disposable runtime under `/private/tmp/dv-m6-e0a1c9eb`. Keep the runner in engineering and the signed runtime outside Documents. No privacy settings were changed.
- Freeze `4f002135` reached a ready worker and a real initial frame. Approving Computer Use took focus. The strict foreground guard correctly closed the app before action 1. See `.local/m6-runs/public-f61p0w9y/failure.json`.
- Freeze `0439a0a7` moved permission preparation before the first frame. The app stayed open through approval. Computer Use listed the unique running bundle, but getApp by ID and path both timed out (-10005). No preparation marker or ACK was issued. The 200s startup deadline expired. See `.local/m6-runs/public-td8isi62/failure.json` and `/private/tmp/dv-m6-private-boot-9pdgq7wq/stderr.log`. Worker and watchdog cleanup passed. Supervisor, host and worker PIDs 65646, 65662 and 65816 were absent. Matching claim reconciled. Stage removed and lock empty at pause.
- The successful model-free AppKit probe used the normal event loop. Pyglet dispatch_events polls NSEventTrackingRunLoopMode. Hypothesis: macOS accessibility requests need default-mode service. The latest adapter now calls CFRunLoopRunInMode in default mode for at most one source per tick with a 1 ms wait before access only. No scored deadlines or foreground checks changed. Do not credit this as a live fix yet.
- Current source `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46`. Adapter freeze `0ea959d26223f827db89e7d6b8cfa3873cca6ce7b44f10aa87a6dc3bc9b135ff`. QA manifest `2e0e5f4f30333dffbf19118c00bfd41a78d0f0a15891e596fd205cb18b4272a6`. Latest detached checks passed 182 adapter and 20 QA tests. Two cleanup tests passed separately. See the runner's proof directory. Earlier independent reviews cover previous freezes only.

**Next steps, in order**

1. Read `../codex-workflow/drawvoice-m6/README.md`, `adapter/FULL-EXTERNAL-UI-HANDOFF.md` and `access.py` in the runner. From engineering run `python3 -B codex-workflow/drawvoice-m6/run.py --checks`. Confirm 49 planned actions. Obtain two independent Friday reviews of the new freeze, especially service_startup_events, the operator marker, and unchanged guard checks. Preserve all dirty work. No installation or wheel changes.
2. Coordinate a fresh owner foreground window. Run `python3 -B codex-workflow/drawvoice-m6/run.py --live-public` once from engineering. Keep the microphone off. Note the printed result directory. Read the live boot root from `/private/tmp/drawvoice-m6-matrix-503.lock` and verify exec.json, startup flags and the exact running bundle. Never reuse old IDs.
3. During startup, use supported Computer Use getApp with the exact current bundle ID. Let the owner approve. Confirm the actual draw.voice window and return focus via its title bar if needed. Only after visible confirmation run `prepare_window.py BOOT_DIR BUNDLE_ID` using the staged Python. This is preparation only. If getApp still times out, withhold the marker, preserve the failure and verify cleanup. Next isolate default-mode servicing in a model-free pyglet window versus the working AppKit probe before another scored launch. Check key window, focused status and occlusion separately. Never spoof focus or relax the guard.
4. After a real access-request.json appears, verify live owned-frame samples surrounding the capture. Use exactly one getAXStateAndScreenshot call containing the literal current bundle ID per boot. Emit the actual matching running app entry from listApps as compact JSON and the focused AX state together in one text block, plus the untouched JPEG. Check the visible window manually. Within the 15s freshness limit run the runner’s `access.py SESSION_JSONL BOOT_DIR BUNDLE_ID` with staged Python against the active session log. It requires one matching event pair. If any evidence is missing, do not ACK. Repeat separately on fresh reopen.
5. Retain genuine Save, SVG and Open dialog JPEGs at actions 44, 45 and 47. Use only supported visible controls after the matching ready markers. Keep all native frame PNGs. Require 49/49, exact file and graph checks, both clean exits and two independent reviews before item 4. Preserve every failed attempt separately. No private cases or physical speech have run.

Friday now lives in [engineering/codex-workflow/drawvoice-m6](../codex-workflow/drawvoice-m6/README.md). The runner checks e0a1c9eb and stages a private copy outside Documents for each launch. Two reviewers independently retrieved the exact focused test window result and original 900×344 JPEG (SHA-256 08beae463ba7223f022c84c83720d2ec9ef2846c26cf9b116936fc146797d120). Owner approved original JPEG for Computer Use captures only. All native frames still require PNG.

Earlier failed claim hb5pa3y6 reconciled against its archive and absent PIDs. The first current-source launch timed out before an accepted frame. The second started after cancellation at the old 35s handshake. Moving the signed runtime outside Documents yielded a genuine ready worker and verified initial frame on 4f002135. The approval prompt coincided with focus loss before action 1. Cleanup verified. No credit. Local failures retained under .local/m6-runs/.

Use the existing strict 49-action public qualifier on the frozen source. The last attempt stopped at Save after 43 actions; do not credit it. Real Save, SVG and Open selections must be witnessed through the supported native path, with exact file/graph identity and cleanup.

Done gate: 49/49 actual actions, two independent visual/evidence reviews, no unintended edits and clean worker shutdown. Record the actual dialog and frame receipts. If Computer Use cannot verify the window or original evidence cannot be independently retrieved, mark blocked; do not fabricate a receipt or weaken the gate. Ask the owner before taking foreground control.

## 4. [PENDING / INDEPENDENT QA] Run fresh held-out M6 acceptance

After item 3 passes, freeze source and runner identities. Independent QA owns fresh unseen cases, source-direction checks and scoring. Give the app only the current statement and acknowledged board, never future turns or answers.

Done gate: all 48 journeys (six designs, two orders, typed and injected-final channels, two sizes) pass on the exact frozen build, with zero unsafe edits or previews, correct directed captions, correction, Undo and file round trips. Record failures and unrun cases separately; never reuse a spent holdout for acceptance. Foreground access requires owner coordination.

## 5. [PENDING / OWNER ONLY] Physical speech check

The owner opts in to microphone access and uses the disposable board. Follow [M6 owner checks](docs/M6-OWNER-ACCEPTANCE.md): say the literal lowercase ram and stacked DB commands separately, then one full public script per design. Record recognition versus drawing failures and stop listening afterward.

Done gate: first-attempt transcripts, exact visible results and all corrections are recorded with consent. No agent enables the microphone on its own.

## Release boundary

Do not declare M6 released based on this queue alone. Distribution still has its separately deferred clean-install/second-Mac and licensing gates. The verified wheelhouse is left as-is; no install rehearsal is authorized by this queue. A separate 48-wheel staging wheelhouse now exists at `.local/wheelhouse-staging/` (ignored); nothing was installed and the verified bundle is unchanged. See [M6 status](docs/M6-STATUS.md) and [provenance](docs/M6-PROVENANCE.md).
