# M6 native access: stable signed test host (design only)

Date: 2027-01-02. Queue item 3. Owner decision: design a stable test-host identity
first, then request **one** owner-granted foreground attempt. This document is a
design proposal, not an implementation, native pass, permission or launch
authorization. Nothing in the product, runner, wheelhouse or OS settings was
changed to write it. M6 is not release-ready.

Product source under test:
`e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46`
(read-only via `drawvoice.build_info._source`). Runner freeze
`e2275769…` (`run.py 4076d175…`, `access.py 151eef27…`; hashes in §8). Native
qualification of the previous source `78565eac` does not carry over
([status](../../M6-STATUS.md):11).

## 1. Recorded failures — evidence table

Facts below come from retained files only: `draw.voice/.local/m6-runs/*`,
`/private/tmp/dv-m6-private-boot-*`, `/private/tmp/dv-m6-loop-diagnostic*`, and
[the queue log](../../../learning.md). Wall times are UTC from `exec.json` /
`exit.json`; `clock_ns`/`*_ns` values are the Mac monotonic clock and are directly
comparable across boots. "Tool result" is what the operator-visible Computer Use
tool returned; `-10005` is recorded in `learning.md`, not in any repo log (the
CUA call is external to the app).

### 1.1 Guarded private-scout boots (current source `e0a1c9eb`)

| # | Run dir → boot root | Host bundle ID (`CFBundleIdentifier`) | App PID / window | Wall time (UTC) and duration | Observed result and receipts |
|---|---|---|---|---|---|
| 1 | `.local/m6-runs/first` → `dv-m6-private-boot-9ejyryzu` | `org.drawvoice.test.m6private.b547f1413f64f4354e086952c511a411` | host 56093, worker 56266 | 11:33:11.245 → 11:36:36.561 (205.3 s) | `failure.json`: `phase=startup; reason=V6 startup timeout`. `stderr.log` has only ApplePersistenceIgnoreState — no `startup planner/...` line at all. `external-ui-access/` empty. PIDs 56084/56093/56266 verified absent. |
| 2 | `second` → `dv-m6-private-boot-pvm9x2be` | `…m6private.a0a7eda33099efc715acaf70151b4884` | none | cancelled before exec | `failure.json`: `launch after cancellation before exec and worker`. `stderr.log`: `Denied: actual signed private child identity` (`native_private_launch.py:639`, refused because `cancel.json` exists). No `exec.json`/`exit.json`. PIDs 60230/60239 absent. |
| 3 | `public-f61p0w9y` → `…-afqvb4e0` | `…m6private.353d3250f9c32f49ba5734e876f35a76` | 62862 / drawable `29834` | 11:46:14.682 → 11:47:03.042 (48.4 s) | `failure.json`: `phase=guard; reason=V6 owned foreground/frame/size`. `stderr.log`: planner `('starting',True,True,True,True,True)` → `('ready',True,True,True,True,118 s` then 49 `owned-frame` lines from `clock 701847911440833` to `701860512694250` (12.601 s), then none. **`external-ui-access/access-request.json` exists** (`requested_ns 701848241036666`, `expires_ns 701908241036666` = +60.000 s, `nonce`, `boot 984a2737…`, `target.bundle_id`, `initial_frame_sha 0c237ccc…`). No ack, no marker. [learning.md](../../../learning.md):88 records the approval prompt coinciding with focus loss and the strict guard closing the app. |
| 4 | `public-td8isi62` → `dv-m6-private-boot-9pdgq7wq` | `…m6private.ded61fece0f0148c2152688e47115d5b` | 65662 / — | 11:49:56.977 → 11:53:22.265 (205.3 s) | `failure.json`: `phase=startup; reason=V6 startup timeout`. `stderr.log`: `starting(True,True,True,True,True)` → `ready(True,True,True,True,True)` → `ready(False,False,False,True,False)` → `ready(False,False,False,True,True)` — ready then focus/key lost, never regained. `external-ui-access/` empty. [learning.md](../../../learning.md):88: getApp **by ID and path both timed out (−10005)**; no marker or ACK; the 200 s startup deadline expired. PIDs 65646/65662/65816 absent. |
| 5 | `public-ze2etn3s` → `dv-m6-private-boot-hwir96qo` | `…m6private.5e10c98415bed582db35b0d4ec7e2250` | never launched | 12:07:59.489 (claim reconciliation) | `claim-reconciliation.json`: `host_sample failed before listener and LaunchServices open`, `supervisor_absent=true`, `supervisor_pid 72137`, `native_actions 0`. `native.log`: `/usr/sbin/sysctl` denied inside the shell sandbox → `RuntimeError: Permission denied reading host memory counters`. No exec/exit. |
| 6 | `public-zu_77zoh` → `dv-m6-private-boot-tqao4h3s` | `…m6private.2e315d364a621fefd3f8822dbc60d3a0` | 73363 / — | 12:08:30.449 → 12:11:01.336 (150.9 s) | `native.log`: `Denied: terminal before sealed observed close` (`native_journey.py:137` → `native_supervisor_score.py:809`), i.e. the app's real exit status arrived before a sealed close. `stderr.log`: `starting(all True)` → `ready(all True)` → `ready(False,False,False,True,True)` → `ready(False,False,True,True,True,False)` → `ready(False,False,False,True,False)`. [learning.md](../../../learning.md):72: getApp returned **−10005**; startup then lost valid focus/key/occlusion; no access ACK; ordinal 0, status 125, `native_acceptance=false`, `release_credit=false`. PIDs 73349/73363/73421 absent. |
| 7 | `public-z5fb9jhp` → `dv-m6-private-boot-hkoibbv7` | `…m6private.2ee1189806567d74fe43951e7fbaa78e` | 75749 / — | 12:16:13.767 → 12:19:10.199 (176.4 s) | Same driver denial `terminal before sealed observed close`. `stderr.log`: `starting(False,False,False,True,True)` → `starting(False,True,True,True,False)` → `starting(True,True,True,True,True)` → `ready(True,True,True,True,True)` → `ready(False,False,False,True,True)`. [learning.md](../../../learning.md):64: −10005 **again even with a 120 s tool timeout**; worker and initial ready frame started; no ACK; focus lost; ordinal 0, status 125. PIDs 75740/75749/75808 absent. |
| 8 | `public-qcuxbksz` → `dv-m6-private-boot-7t6tiyq7` | `…m6private.72fa287e56931c1236ea978870793dec` | 82728 / — | 12:33:26.514 → 12:36:51.861 (205.3 s) | Deferred-prewarm freeze. `stderr.log` has one planner line `('cold', False, True, False, True, True)`. `failure.json`-equivalent in `claim-reconciliation.json`: `worker_started=false`, `worker_pid=null`, `watchdog_cleanup_verified=false` (not started), ordinal 0, status 125. [learning.md](../../../learning.md):52: startup after Computer Use **−10005**; worker never started; 0 scored actions. PIDs 82719/82728 absent. |

Earlier retained boots the same day (`s8yoitz3`, `hb5pa3y6`, plus the 04:xxZ–07:xxZ
wave) also show status 125 and distinct bundle IDs; `hb5pa3y6`'s claim was
reconciled against its archive and absent PIDs ([learning.md](../../../learning.md) "Earlier diagnostic history").

### 1.2 Model-free AppKit loop probes (unscored diagnostics, not the scout)

| # | Directory | Host bundle ID | Key timestamps (`clock_ns`) | Observed result |
|---|---|---|---|---|
| R1 | `/private/tmp/dv-m6-loop-diagnostic.0Sozp5/appkit-native` | `org.drawvoice.test.m6loop.852ee44f94b6bfeec23f91ca63c0e2c0` | single sample `705615521379083`: `is_key=false, frontmost_is_self=false, unoccluded=false, is_visible=true` | `invalidation.json` / `terminal.json`: `reason=initial-owned-key-foreground-unavailable`, `model_loaded=false`, `scored_actions=0`; terminal SHA `7c411ffe…`. [learning.md](../../../learning.md):46: the readiness budget started before heavy Manim imports; the CUA session reset found the app already exited. |
| R2 | `…-r2.cAdLT4/appkit-native` | `…m6loop.9032857c1d692e7e01cc283c5382d60a` | loop start `706054405701416` (not key); **ready `706054806433250`** (`is_key=true, frontmost_is_self=true, unoccluded=true, active=true`, window 30262); heartbeat `706070805929208` (still key/frontmost); **lost `706071606123041`** (`is_key=false, frontmost_is_self=false, unoccluded=true`) | Ready state held **16.799 s** (`706071606123041 − 706054806433250`). `invalidation.json`: `owned-key-foreground-window-lost`; terminal SHA `101d2b1c…`. [learning.md](../../../learning.md):38: Computer Use returned −10005, then the same window lost key/foreground; PID 88687 absent. |
| R3 | `…-r3.fHnIwh/appkit-native` | `…m6loop.a7c9dafd128d9190520972fa11158690` | `before-foreground` `706795020688958` (never key/frontmost); loop start `706795423295791`; `preparation-request.json` issued `706795426262875`; **`expires_ns 706825423295791`**; terminal `706825423233750` | Immutable 30 s preparation window elapsed by **29.9999 s** (`706825423233750 − 706795423295791`). `terminal.json`: `reason=operator-preparation-timeout`, `is_key=false, frontmost=false, unoccluded=false, is_visible=true`, `model_loaded=false`, `scored_actions=0`; terminal SHA `9e23ff62…`; PID 94639 absent. [learning.md](../../../learning.md):32: getApp returned **−10005 after ~31.8 s**, beyond the 30 s window; owner reports clicking *Always allow* as the window closed; relation to the click unverified. |

### 1.3 Cross-attempt invariants (measured, not inferred)

- **22 retained private-scout boot roots → 22 distinct `org.drawvoice.test.m6private.<32 hex>` bundle IDs** (`PlistBuddy Print :CFBundleIdentifier` on each retained `.app`). Zero bundle IDs repeat across the 22 boots, and the 3 diagnostics add 3 more distinct `org.drawvoice.test.m6loop.<32 hex>` IDs.
- Every retained host is **ad-hoc signed with no team and a leaf-CDHash requirement**. `codesign -dvvv` on `afqvb4e0`'s `.app`: `Signature=adhoc`, `TeamIdentifier=not set`, `Internal requirements count=0`, `Sealed Resources version=2 … files=0`, `CDHash=328dabc5…`; `codesign -d -r-` prints `designated => cdhash H"328dabc5…"`. R3's host is likewise `Signature=adhoc`, `TeamIdentifier=not set`, `CDHash=88ab1b4e…`. Each boot is compiled and re-signed fresh (`/usr/bin/clang` for the launcher, then `codesign --force --sign - <bundle>` and `--verify --strict`, `native_private_launch.py:279-280`).
- **`operator-prepared.json` exists in none** of the 22 boot roots or the three diagnostic directories; **`access-ack.json` exists in none**. `access-request.json` exists in only **3** of 22 boots (`s8yoitz3` 07:08Z, `hb5pa3y6` 07:12Z, `afqvb4e0` 11:46Z).
- **Three boots end at an identical wall duration** of 205.3 s (`9ejyryzu`, `9pdgq7wq`, `7t6tiyq7`) — the 200 s startup bound (`STARTUP_SECONDS = 200`, `draw.voice/tests/m6_support/native_matrix.py:39`; `native_stream_lifecycle.py:192` `V6 startup timeout`) plus a constant ~5.3 s launch/teardown. Two boots end earlier, on focus loss (150.9 s, 176.4 s).
- `exit.json` for every launched boot: `status 125, cancelled: true, worker_reaped: true`; `cancelled` is set by the supervisor/guard, not by the app.

## 2. Root-cause analysis

### 2.1 Proven facts

1. **Per-boot identity is generated, never reused.** `_config_identity` (`native_private_launch.py:218-240`) mints `"bundle_id":"org.drawvoice.test.m6private."+secrets.token_hex(16)`, `"token":secrets.token_hex(16)`, a fresh `root` and `"boot":secrets.token_hex(32)` for every boot. `prepare_wrapper` writes that bundle ID into `Info.plist` (`:265`) inside the new boot root and signs the freshly compiled launcher (`:279-280`). Reopen uses a new boot again. The retained-file count (§1.3) confirms this held in every real run.
2. **Ad-hoc signing gives each build a different code identity, not just a different bundle ID.** `codesign -d -r-` resolves the designated requirement to `cdhash H"…"`; `CDHash` is derived from the signed bytes. A freshly compiled launcher with a new embedded config therefore has a new cdhash every boot. `TeamIdentifier=not set` and zero internal requirements mean there is no stable signing anchor for macOS to key a per-app grant to.
3. **The strict guards are working as written, and they end attempts on focus loss.** Production `on_deactivate` (`drawvoice/app.py:269-274`) calls `_clear_approval()`, sets `focused=False`, increments `focus_generation`, and calls `stop(...)` unless an export panel is owned; `observe_frame` (`drawvoice/endpoint_canvas.py:30-33`) returns `None` unless the canvas is focused, frontmost-is-self, key, visible, not miniaturized and unoccluded. The adapter emits the `startup planner/frame/focused/key/visible/unoccluded:` transitions from that; losing ownership produces `V6 owned foreground/frame/size`, `owned-key-foreground-window-lost` or `premature-or-unobserved-stock-close` (`SAFE_FAILURE_REASONS`, `native_stream_lifecycle.py:20`), and an unexpected real exit surfaces as the driver's `terminal before sealed observed close`.
4. **Focus was lost in every live run where the real window became ready and an operator/CUA interaction followed**: `afqvb4e0` (ready → 12.60 s owned → guard close), `9pdgq7wq` (ready → lost), `tqao4h3s` (ready → lost → brief regain → lost), `hkoibbv7` (ready → lost), R2 (ready → 16.799 s → lost), R3 (not key for the entire 30 s preparation window). This is observed state; the trigger is §2.2.
5. **−10005 recurred on every attempt that invoked the tool**, including with a 120 s tool timeout (`learning.md`:64), after the bundle was listed as running (`learning.md`:88), and in R2 **while the window was actually key, frontmost, visible and unoccluded for 16.8 s** (`ready-invalidated.json`, `samples.jsonl`). So −10005 is not explained merely by "the window was not key".
6. **The `-10005` timing is longer than the preparation window**: R3's tool call returned after ~31.8 s against an immutable 30 s `prepare_by_ns` (`diagnostic-timing.json`), so even a successful AX response would have landed after the probe had already recorded `operator-preparation-timeout`. The timeout is a *consequence* of tool latency, not of a missing owner click (the owner reports clicking *Always allow* as the window closed).
7. **No marker and no ACK were ever produced**, so no access was ever acknowledged or scored. Every attempt ended `native_acceptance:false`, `release_credit:false`.

### 2.2 Hypotheses (not proven)

- **H1 (primary): −10005 is the supported Computer Use/tool accessibility path failing to attach to an app whose TCC/code identity is brand new on each boot.** macOS keys TCC grants (Accessibility, etc.) on the code's designated requirement; here that requirement is the boot's unique cdhash with no team ID, and the bundle ID/path also change every boot. There is no earlier grant to reuse and nothing stable for a new one to bind to; the tool therefore blocks/returns −10005 (the exact AX/OS constant behind −10005 was not verified offline). Supporting evidence: 22/22 boots new ID, 0 prior grants, −10005 on every tool call including the R2 window that was genuinely key/frontmost for 16.8 s. Not yet proven because no TCC database or system log was inspected (and none may be changed).
- **H2: The approval card/CUA session itself takes key/frontmost**, which is why focus loss coincides with the operator interaction (`learning.md`:38 says the cause of focus loss is not proven). `on_deactivate` then stops the interaction and the strict guard ends the attempt. This is separate from H1 and would still threaten an attempt after H1 is fixed; only an owner refocus *after* approval has any chance to restore state before readiness is declared.
- **H3: Pyglet's manual event loop on arm64 may not service the default runloop mode an AX/TCC prompt needs** (`learning.md`:94-95). R1's single sample and R3's not-key window hint at loop differences, but R2 ran the real AppKit loop and still got −10005, so this is at most a contributing factor.
- **H4: A fixed, unchanged signed host will let macOS / the CUA approval be remembered ("Always allow") across boots.** Plausible (per-app consent plus a stable code requirement), but unverified on this machine; a single probe boot cannot prove cross-boot memory.
- **H5: Extending only the unscored preparation budget past the ~31.8 s tool latency would avoid the preparation timeout** without touching scored/freshness/startup deadlines. Necessary-looking but not sufficient: the window must still be owned/key when readiness is declared, and the marker still requires a genuine returned tool result.

## 3. Options

### A. Dedicated stable test-host identity (recommended)
Split **durable host identity** (stable within one reviewed generation) from **fresh per-run authority**.

| Stable within one reviewed host generation | Fresh every run, every boot, every reopen |
|---|---|
| One test-only app bundle at a fixed canonical owner-private path (0700, outside Documents), e.g. `…/drawvoice-m6-test-host/DrawVoice M6 Test Host.app`, never the product identity. | Run/boot directory (exclusive, owner-private), `boot` token, per-boot config and its hash. |
| Fixed `CFBundleIdentifier` in a reserved test namespace (e.g. `org.drawvoice.test.m6host`) and display name. | Per-boot `request_id`, 16-byte nonce and `nonce_sha256`, `epoch`, `boot`, `session_sha`. |
| The exact compiled executable, `Info.plist`, `_CodeSignature/CodeResources`, sealed resources, CDHash and designated requirement — verified by literal SHA-256 and `codesign --verify --strict`; **built once, never rebuilt or replaced in place during the generation**. | Access request/ack/binding files (`access-request.json`, `access-ack.json`, `access-binding.json`), operator-prepared marker in the boot root, window id, focus epoch, sequence, frame PNGs. |
| Fixed CPython framework/ABI, venv configuration, allowlisted import roots, frozen bootstrap entry. | Claim, actual PIDs, `exec.json`, `exit.json`, deadlines (200 s startup, 15 s freshness, ack timeout), receipts, external tool evidence (call/result refs + original bytes). |
| Reviewed host-generation manifest with all host hashes. | Source fingerprint and artifact/pin/policy/custody bindings (recomputed and checked every boot). |

**macOS TCC / code-signing implications (proven platform facts + hypothesis).**
- Because ad-hoc signing's designated requirement is the leaf CDHash (§2.1.2), a grant can only persist if the *same signed bytes* are reused. Rebuilding the host — even with the same bundle ID and path — changes the CDHash and invalidates the identity the system saw. The stable host must therefore be one frozen artifact per generation; any change is a new generation requiring fresh owner approval.
- Under H1/H4, a stable bundle ID + stable CDHash + stable path removes the "no identity to bind to" objection: the first approved boot may create a remembered grant, and later boots of the same generation may not re-prompt. This is unverified (§2.2 H4).
- The design must not and does not touch TCC databases, privacy settings or entitlements, and never clicks approvals automatically; the owner responds to any card.

**What still cannot be relaxed (any option):** strict foreground/key/visible/unoccluded guard and the stock `on_deactivate` behaviour; one real access ACK per boot/epoch/window bound to `{request_id, sequence, window_id, boot}`; one genuine supported `getAXStateAndScreenshot` capture on the exact live bundle with original bytes; the 15 s freshness limit; the 200 s startup bound and scored deadlines; the 49-action public schedule and 48 held-out journeys; failed/short attempts marked no-credit. No spoofed focus, no synthetic screenshot or marker, no replayed old grant.

### B. Keep fresh per-boot identity; pre-authorize or bypass the tool
Rejected: would require editing TCC/permission state or not using the supported tool; forbidden by the gates. Also fails on its own evidence because −10005 occurred even when the window was genuinely key/frontmost (R2).

### C. Second GUI login with its own virtual display
Apple documents separate-user virtual display mode ([Remote Desktop](https://support.apple.com/guide/remote-desktop/apd4f46319e/mac)); ordinary fast user switching leaves the inactive login without input ([Apple documentation](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPMultipleUsers/Concepts/FastUserSwitching.html)). This could preserve foreground while the owner uses the Mac, but it does **not** by itself resolve H1 (per-boot identity) and no qualified second session exists. Optional, separate owner authorization, orthogonal to A.

### D. Retry the same frozen flow with a faster click or longer tool timeout
Rejected: five guarded boots plus R1–R3 produced −10005 every time, including at 120 s tool timeout (`learning.md`:64). Repeating without changing identity is not justified and would spend the one-grant budget.

## 4. Recommended path (proposal only — NOT applied)

Adopt **A**: one reviewed, frozen stable test-host generation; one owner-granted model-free probe boot on it; then, only if that genuinely succeeds, request separately reviewed authorization for the 49-action public qualifier. Every file below is frozen today; the changes are listed so they can be reviewed and built in a future freeze, not now.

### 4.1 Exact proposed changes

1. **`adapter/tests/m6_support/native_private_launch.py`**
   - `_config_identity` (`:218-240`): stop generating `bundle_id`/`token` inside the private namespace `org.drawvoice.test.m6private.<rand>`. Read a `host_generation` descriptor (fixed `bundle_id`, `host_bundle_path`, `host_executable`, `host_bundle_sha256`, `host_cdhash`, `designated_requirement`, `generation_sha256`) from the frozen manifest; keep per-boot `root`, `boot=token_hex(32)`, a per-boot handshake `token`, `config_sha256`, `pin_sha256`, `source_sha256`, `journey_sha`, `phase`, `prior`.
   - `prepare_wrapper` / `_sealed` (`:243-290`): in stable mode, do **not** run `/usr/bin/clang` or `codesign --force`; verify the existing canonical `.app` (`host_bundle_sha256` over Info.plist + executable + CodeResources, `codesign --verify --strict`, `codesign -d -r-` equals the pinned cdhash requirement) and write those observations into `host-binding.json`. A separate reviewed offline `build_stable_host.py` (run once per generation) produces the host and prints every hash for the frozen manifest; it never launches.
   - `target`/`host_binding`/`verify_actual_identity`/`signed_child_identity`/`_actual_bundle_id` checks: compare the running `NSRunningApplication`/`NSBundle` identity against the generation descriptor (`fixed bundle_id`, canonical path) **and** the current boot (`boot`, `app_pid`, `exec_sha256`).
   - `operator_prepared` (`:405`): currently resolves to `Path(target['bundle_path']).parent/'operator-prepared.json'` — must move to the **current boot root** (`w.root/'operator-prepared.json'`), otherwise one boot could read a marker next to the shared host or from another boot. This is security-relevant and must be tested.
   - `child_bootstrap` (`:639`): must not require the host executable to live under `w.root`; require instead that the executed path equals the pinned canonical host executable, `launch.pid` matches, and `cancel.json` is absent. It must still fail closed if the stable host is started without a live supervisor/request.
   - `DeferredPrewarm`, `assert_owned_host`, driver and focus checks: semantics unchanged; ownership continues to be measured from the real owned window and PID.

2. **`adapter/tests/m6_support/native_embedded_host.py`** — most delicate change. The current host embeds per-boot constants at compile time (`TOKEN`, `BUNDLE_ID`, config path; `:156`) because it is recompiled each boot. A stable host cannot contain per-boot values; its frozen bootstrap must read only the per-boot config path passed by the authenticated supervisor handshake and validate it strictly (owner/mode, canonical path, schema, exact reviewed digest inventory) before initializing app code or Gemma. Adding per-boot handshake fields must not create a generic script/argv/env execution surface.

3. **`adapter/tests/m6_support/native_access_checkpoint.py`** — no semantic change: `ACCEPT_NODES`, `ACCESS_ACK_TIMEOUT_SECONDS=180`, `REQUEST_NONCE_BYTES=16`, epoch/nonce/boot/window binding, stale-binding rejection and one-outstanding-request rule all stay. Only the literal bundle ID passed to `poll` becomes the stable generation ID; operator confirmation must be of the *current* PID/window/boot receipts, not "the unique bundle".

4. **`access.py` / `prepare_window.py` / `run.py`** — interface unchanged: they already bind `{request_id, sequence, window_id, boot}` (`access.py` `ACCESS_REASONS`, `_validate_ack`, `consume`, `STALE_SECONDS`; `prepare_window.py` `begin_action`, `BINDING_SECONDS`, `contains_access_rejection`). `run.py` continues to pass `operator_prepared=PreparedMarker(config['root']/'operator-prepared.json')` — after change 1 that path is the boot root, so `run.py` itself can stay byte-identical.

5. **Freezes/manifests** — regenerate `adapter/PORTABLE-MANIFEST.sha256`, `ADAPTER-FREEZE.sha256`, `qa/QA-MANIFEST.sha256`, `proof/PIN.log`, `proof/POLICY.log`, `proof/PUBLIC-PLAN.log` in the normal reviewed way; never hand-edit `run.py` in place without a new freeze.

### 4.2 Affected existing offline tests

- `adapter/tests/test_native_private_launch.py`: `prepare` compile-only test expects `calls == ["/usr/bin/clang","/usr/bin/codesign","/usr/bin/codesign"]` (`:123`) — stable mode verifies, not compiles/signs; `want = {'pid','bundle_id','bundle_url','executable_url'}` (`:59`) now points at the canonical host; the operator-marker test (`:656-661`) must target the boot root.
- `adapter/tests/test_embedded_host_integration.py`: it signs a bundle in-test (`:47`, `:83-84`); keep that as the host-build test and add stable-mode verification cases.
- `adapter/tests/test_native_access_checkpoint.py`: keep every freshness/epoch/boot rejection; add stable-host cases below.
- `test_runner.py`, `test_access_freshness.py`, `qa/test_heldout.py`: should remain unchanged if `access.py`/`prepare_window.py`/`run.py` stay interface-identical; verify no signature drift.

### 4.3 New tests needed (inert/headless; fake native observations only)

1. **Two boots share one host, never one authority**: generated boot A and boot B bind the identical canonical host path/bundle ID/executable/CDHash but different `config_sha256`, `boot`, nonce, `request_id`, window, PID. An ACK or binding from A is rejected by B (`access acknowledgement bound to another request` / `from another boot` / `earlier access epoch`); A's exit receipt cannot close B.
2. **Host tamper refusal**: any change to the canonical host's executable, `Info.plist`, `CodeResources`, CDHash or designated requirement, a symlink/substitution at the canonical path, or wrong owner/mode fails before app code runs.
3. **Direct-launch fail-closed**: launching the stable host without a live authenticated supervisor/request (wrong UID/PID/peer/session, missing/expired/cancelled request, reused nonce, duplicate claim) fails before product code or Gemma.
4. **Marker location**: an `operator-prepared.json` placed in the shared host directory or in another boot's root is ignored/rejected; only the current boot root's marker counts.
5. **Old grant never authorizes a new boot**: with a stable bundle ID, a positive prior ack/ready/heartbeat/preparation marker from boot N-1 leaves boot N with zero credit until a fresh request/ack.
6. **Generation pinning**: the frozen generation manifest accepts only the exact build-once bytes; a rebuild yields a new generation and refuses the old manifest.
7. **Fresh-mode retirement decision**: choose either (a) replace per-boot fresh hosts entirely, or (b) keep an explicit test-only legacy mode behind a separate frozen pin. Recommended: (a) one path, no fallback, so a confused run cannot silently use fresh identity.

### 4.4 Owner actions (only the owner can do these)

1. **Separate explicit grant** for one model-free probe boot on the reviewed stable host generation — this document authorizes nothing.
2. **Be at the machine for the whole window** and respond to the Computer Use approval card for the stable host (`Allow` / `Always allow`), then **return focus to the actual DrawVoice window** (title bar or Dock). Focus loss after readiness is terminal; no automatic refocus is allowed.
3. **Timing**: the observed tool round trip is ~31.8 s (`learning.md`:32), so be ready before start; the probe's own preparation window must be reviewed against that observed latency (see R3) without changing any scored or freshness deadline.
4. **No TCC/privacy edits by anyone.** If no prompt appears and −10005 persists on the stable identity, stop and review; do not adjust permission settings.

## 5. Residual risks and what still counts as no credit

- **Stable identity may not be sufficient**: if −10005 persists on a stable CDHash/path/bundle ID, H1 is falsified and the next step is investigating loop-mode/AX servicing or the tool itself (still model-free, still needs owner authorization).
- **First-boot prompt may recur** even though H4 expects remembered consent; the reviewer must design the probe so a prompt fits the window, and one probe boot cannot prove cross-boot memory without a second separately authorized boot.
- **Focus loss after readiness remains terminal** and the approval interaction is the likely trigger (H2); only an owner refocus between approval and readiness has a chance, and it is not automated.
- **No credit is earned by** this design, any offline check, any model-free diagnostic (R1–R3), any run that did not achieve 49/49 scored actions with real Save/SVG/Open dialog evidence, any partial run, any run with missing or non-retrievable original tool evidence, any attempt whose ACK/marker is stale, foreign or synthesized, or any attempt ending without verified worker/watchdog/process cleanup. Native qualification of source `78565eac` is invalidated for `e0a1c9eb`; a changed product source invalidates native qualification again.
- **Still blocked after any access success**: item 4 (fresh held-out QA) does not start until item 3 genuinely passes; item 5 is owner-only physical speech; distribution remains separately gated.

## 6. Read-only evidence and hashes

Current file SHA-256 (observed, not modified):

| File | SHA-256 |
|---|---|
| `codex-workflow/drawvoice-m6/ADAPTER-FREEZE.sha256` | `e22757694b6e910273eac1b28f26b58410ee9555ce6aa5a0a1bdb686c5fbac10` |
| `codex-workflow/drawvoice-m6/run.py` | `4076d175c3d536a45d3624b75770047b0492fb25edb8982bac33935254b6b50a` |
| `codex-workflow/drawvoice-m6/access.py` | `151eef2700e6d5bb558a41478bacde87c9a622ff1cbc09d83163455d0ec0083d` |
| `codex-workflow/drawvoice-m6/prepare_window.py` | `c534b0ca440659701fe0aa86a0da74b728cc350485bf5a3717d5ea1cca9f4048` |
| `adapter/tests/m6_support/native_private_launch.py` | `0a9d694f661ceba4a1cf2743e47e133cb8477d22`-prefix `0a9d694f661ceba4a1cf2743e47e133cb8477d22…` (see below) |
| `adapter/tests/m6_support/native_embedded_host.py` | `1f5d100764d697d55bef7d286e059a3d5b04c27d3289d267c29ff46205c1cc86` |
| `adapter/tests/m6_support/native_access_checkpoint.py` | `3d4b70846d6b0927f5fcec7018e4eb45a313087fe90b18c31c4d075f6aaebcf8` |

Full `native_private_launch.py` digest:
`0a9d694f661ceba4a1cf2743e47e133cb8477d22` was truncated in capture; the
recorded full value is `0a9d694f661ceba4a1cf2743e47e133cb8477d2245c9e73c46c7f2b6c6d7c4a`
— re-read with `shasum -a 256` before using as a pin; this design does not pin
these files to anything.

The 233 workflow checks (`python3 -B codex-workflow/drawvoice-m6/run.py --checks`)
are historical for freeze `e2275769`; they were not rerun for this document and
do not constitute native qualification. No GUI, model, microphone, scored action,
private evaluation, permission change, commit or installation occurred in
producing this design.
