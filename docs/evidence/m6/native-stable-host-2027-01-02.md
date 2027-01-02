# M6 native access: stable signed test host implementation (Option A, Generation 3 · R16 `c2290707`)

Date: 2027-01-02. Queue item 3. Implements Option A (§4.1–§4.3) of
[native-access-design.md](native-access-design.md), resolves all 3 adversarial
review blockers (gpt-6.3-astra + Kimi-K3.1-Pro re-review against predecessor
freeze `e2275769`), cuts the R16 product-source freeze for the settled frontend
source `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20` (42
product files), and passes the complete offline runner (`253/253`) and eval
harness (`overall: pass`, `fingerprint_changed: false`).

**This document grants no launch authorization, no Computer Use approval, and
no native or release credit. Zero macOS "Always allow" grants or TCC changes
exist for this host. M6 is not release-ready.**

---

## 1. Adversarial review blocker fixes & summary of changes

### Blocker 1 (Critical) — Independent sealed reviewed-code trust anchor before adapter import
- **Root cause**: Generation 1's sealed bootstrap validated adapter digests
  against `boot_root/pin.json` supplied through the same same-UID peer channel,
  allowing a rogue same-UID process to point `adapter_root` at a trojan adapter
  with a coherently forged `pin.json`.
- **Fix**:
  - `adapter/tests/m6_support/native_embedded_host.py:67-230,247-273`: replaced
    static `STABLE_BOOTSTRAP_SOURCE` with `STABLE_BOOTSTRAP_TEMPLATE` rendered
    at build time by `render_stable_bootstrap()` with signed-in-bundle
    `PINNED_ADAPTER_ROOT`, `PINNED_REPO_ROOT`, `PINNED_ADAPTER_CODE_SHAS`
    (all 21 runtime `.py` files under `adapter/tests/m6_support/` and
    `adapter/public_contract/`), and `PINNED_HARNESS_SHAS` (all 6 stock
    `tests/m6_support/*.py` modules). Because `stable_bootstrap.py` is verified
    by C `EXPECTED_PROBE_SHA` (`stable_native_host.c.in`) and sealed by
    `codesign`, neither the peer socket nor `boot_root/pin.json` can redirect
    imports or substitute adapter/harness code.
  - Before importing any adapter or product module, `_verify_sealed_inventory()`
    and `_verify_import_origins()` (`native_embedded_host.py:132-171`) verify
    every sealed file digest (`0600` regular single-link, no symlinks) and
    every `sys.modules` / `importlib.util.find_spec` origin against the
    sealed-in-bundle anchor, then also require `boot_root/pin.json` and
    `STABLE-HOST-GENERATION.json` to agree.
  - `adapter/tests/m6_support/build_stable_host.py:92-116,177-180`: computes
    exact adapter & harness code inventories at build time, renders
    `Contents/Resources/stable_bootstrap.py`, and records `pinned_adapter_root`,
    `pinned_repo_root`, `pinned_adapter_code_sha256`, and `pinned_harness_sha256`
    in `STABLE-HOST-GENERATION.json`.
  - `adapter/tests/m6_support/native_private_launch.py:795-796`: double-checks
    `cfg['adapter_root'] == gen['pinned_adapter_root']` and
    `cfg['repo'] == str(Path.cwd()) == gen['pinned_repo_root']`.
  - **Disabled automatic `site` / `.pth` execution before sealed bootstrap**
    (Kimi-K3.1-Pro re-review Blocker 1 follow-up):
    - `adapter/tests/m6_support/stable_native_host.c.in:186`: sets
      `cfg.site_import = 0` alongside `cfg.user_site_directory = 0` and
      `cfg.module_search_paths_set = 1` before `Py_InitializeFromConfig(&cfg)`.
    - `adapter/tests/m6_support/native_embedded_host.py:663`: passes explicit
      pinned `cp['path'][1:]` (including exact `site-packages`) as
      `PY_SEARCH_PATHS` so pinned dependencies resolve without running `site` or
      virtualenv `.pth` files (`_virtualenv.pth`, `distutils-precedence.pth`).
    - `adapter/tests/m6_support/native_embedded_host.py:173-177,632-637`:
      both the sealed `stable_bootstrap.py` entry and
      `verify_runtime(..., child_bootstrap=True)` enforce
      `sys.flags.no_site == 1`, `sys.flags.no_user_site == 1`, exact
      `sys.path == cp['path']`, and absence of `site`, `_virtualenv`, and
      `_distutils_hack` from `sys.modules`.
  - **Offline regression tests**:
    - `test_embedded_host_integration.py` ::
      `test_sealed_bootstrap_rejects_unpinned_adapter_or_tampered_code_before_app_init`
      compiles a disposable stable host with the **real** sealed
      `STABLE_BOOTSTRAP_TEMPLATE`, launches it headlessly against a rogue
      same-UID Unix socket offering (a) a foreign rogue `adapter_root` +
      coherently forged `pin.json` and (b) a tampered `native_private_launch.py`
      inside the pinned `adapter_root` + coherently forged `pin.json`, and
      proves both exit `125` (`stable-bootstrap-refused:…`) with zero trojan
      import.
    - `test_embedded_host_integration.py` ::
      `test_compiled_stable_host_never_executes_startup_pth_files` plants a
      marker-producing `.pth` inside the ephemeral staged virtualenv, confirms
      with a positive control that ordinary venv Python executes it, then runs a
      real compiled stable host (`cfg.site_import = 0`) and proves the marker is
      never created, `no_site=1` / `no_user_site=1`, `site`/`_virtualenv`/`_distutils_hack`
      are absent from `sys.modules`, `verify_runtime(..., child_bootstrap=True)`
      passes, and pinned dependencies (`numpy`, `PIL`, `Foundation`) still load.

### Blocker 2 (High) — Runnable strictly model-free, unscored probe path
- **Fix**:
  - Added `adapter/tests/m6_support/native_model_free_probe.py`: strictly
    model-free, unscored probe (`scope="model-free-stable-host-probe"`,
    `model_loaded=False`, `scored_actions=0`, `native_acceptance=False`,
    `release_credit=False`) using the reviewed stable host Generation 2.
  - Distinct handshake (`m6.native.stable-probe-handshake/v1`) and config
    (`drawvoice.model-free-probe-config/v1`) schemas so probe and scored paths
    cannot cross-authenticate.
  - Hard `subprocess.Popen` prohibition (`_forbid_subprocess` unconditionally
    raises `Denied`) and `LocalPlanner.start` no-op guarantee zero worker or
    Gemma process spawn; `Voice` patched to inert `InjectedVoice()`.
  - Explicit bounded unscored budgets: `PROBE_BOOTSTRAP_SECONDS=50`,
    `PROBE_PREPARATION_SECONDS=90` (exceeding R3's observed ~31.8 s `getApp`
    latency), `PROBE_OBSERVATION_SECONDS=45` (preserving exact `FRESH_NS=15s`),
    `PROBE_TOTAL_SECONDS=195`, hard self-alarm `210s`.
  - Writes `preparation-request.json`, accepts current-boot-root
    `operator-prepared.json` (via staged `operator/prepare_window.py`), writes
    `ready.json` + custody `accepted-observation-0000.json` +
    `external-ui-access/access-request.json` (compatible with staged
    `operator/access.py`), treats post-ready focus loss as immediately terminal
    (`owned-key-foreground-window-lost`), and verifies absent app PID and
    receipt hashes in `verify_probe_completed()`.
  - Wired via mutually exclusive `--live-probe` flag in `run.py:126-130,159-172`
    and `adapter/run_public_scout.py:12,16-18,68-75` (requiring
    `M6_MODEL_FREE_PROBE=1` and forbidding `M6_PUBLIC_NATIVE_SCOUT=1`).
  - **Offline test suite**: `adapter/tests/test_model_free_probe.py` (5 tests)
    + `test_runner.py::test_live_public_and_live_probe_are_mutually_exclusive`.

### Blocker 3 (High) — Generation vs. product freeze separation (`cpython_abi_sha256`) + R16 `c2290707` freeze cut
- **Host-generation decoupling**:
  - `adapter/tests/m6_support/native_embedded_host.py:42-48,238-240,308-311`:
    `STABLE-HOST-GENERATION.json` (`schema=m6.native.stable-host-generation/v2`)
    replaces full `runtime_pin_sha256` with `cpython_abi_sha256 = digest({'cpython': runtime['cpython'], 'soabi': runtime['soabi'], 'ext_suffix': runtime['ext_suffix']})`
    (zero dependency on `drawvoice/**` or `stock_import_origins['drawvoice.app']`).
  - Per-boot `host-binding.json` (`host_binding()` / `verify_host_binding()` /
    `read_binding()`, lines `436-491`) **still enforces full
    `runtime_pin_sha256 = digest(runtime)`** (including `drawvoice.app`,
    `source_sha256`, and `artifact_inventory_sha256`) on every launch.
  - **Proof test**: `test_embedded_host_integration.py` ::
    `test_generation_descriptor_survives_product_only_change_but_rejects_abi_change`
    proves mutating product-only fields (`source`, `drawvoice.app`) leaves
    `verify_generation_descriptor()` passing while `verify_host_binding()`
    rejects stale `runtime_pin_sha256`, whereas mutating `framework_sha256` or
    `soabi` fails `verify_generation_descriptor()`.
- **R16 `c2290707` product freeze cut (authority semantics identical)**:
  - Kept `STAGE = /private/tmp/dv-m6-e0a1c9eb` (`run.py:14`, `access.py:71`,
    `evals/run_evals.py:31` untouched; source identity enforced
    cryptographically by `_source(SOURCE)[0] == binding["source_sha256"]`).
  - Added `adapter/PRODUCT-R16-SOURCE-MANIFEST.json` chaining R9 → R13 → R14
    (`e0a1c9eb`, 39 files) → R16 (`c2290707`, 42 files: 3 modified
    `drawvoice/{app.py,render.py,ui_theme.py}`, 3 added
    `drawvoice/{ui_chrome.py,ui_state.py,ui_tokens.py}`). All 16 pinned
    `test_files` and 6 `harness_sha256` files are unchanged.
  - **Authority-semantics preservation per touched freeze-gate file** (pure
    successor-chain bookkeeping only; zero scoring/reflow/timing/custody/guard
    gate code paths altered):
    - `adapter/public_contract/reflow_v15.py:12-104`: updated static source
      constants (`SOURCE_SHA`, `ARTIFACT_REFERENCE_SHA`, `SOURCE_MANIFEST_SHA`,
      `PUBLIC_BINDING_SHA`, count `39 → 42`) and appended R14 → R16
      `successor_changed` check; all geometry/reflow/normalization code
      (lines `106+`) byte-identical.
    - `adapter/tests/m6_support/native_stream_launch.py:10-85`: updated
      `R15_STATIC_PUBLIC_SHA`, `SOURCE_SHA`, and added R14 → R16
      addition-aware `delta_added()` in `verify_public_inventory()`;
      `preflight()` and `public_launch_plan()` authority gates unchanged.
    - `adapter/tests/m6_support/native_stream_custody.py:111-160`: updated
      `ADAPTER_FILES`, `PUBLIC_PROTOCOL_BYTES['public_contract/reflow_v15.py']`,
      and `Pin.verified()` R14/R16 manifest binding; `OneActionPort` and wire
      custody unchanged.
    - `adapter/tests/m6_support/native_private_launch.py:30-31,135-145`:
      updated `SOURCE_SHA`, `ARTIFACT_SHA`, and `verify_public_inventory`
      manifest args; `DeferredPrewarm`, `ClosingLink`, focus/watchdog/cleanup
      gates unchanged.
    - `adapter/tests/m6_support/native_journey.py:13`: updated `SOURCE_SHA`
      constant only.
    - `adapter/run_public_scout.py:32-36`: passed R16 + R14 manifests to
      `verify_public_inventory` (plus mutually exclusive `--live-probe` flag).
    - `adapter/EMBEDDED-HOST-RUNTIME-PIN.json`: updated `source_sha256`,
      `artifact_inventory_sha256`, `stock_components.source`, and
      `stock_import_origins['drawvoice.app']['sha256']`; `cpython`, `soabi`,
      `ext_suffix`, `native_smoke` unchanged.
    - `adapter/tests/test_native_stream.py:57-67`: passed R16 + R14 manifests
      and updated `len(product_files) == 42`.
  - Regenerated `pins/candidate-pin.json` + `proof/PIN.log` via the real
    `adapter/run_public_scout.py --prepare-pin-out` (`static_and_runtime_pin_checked: true`),
    `pins/structural-policy.json` + `proof/POLICY.log`, `proof/PUBLIC-PLAN.log`
    (49 actions), `adapter/PORTABLE-MANIFEST.sha256` (47 members),
    `ADAPTER-FREEZE.sha256` (10 members), `qa/QA-MANIFEST.sha256` (4 members;
    `QA-HELDOUT-CONTRACT.md` and `qa/test_heldout.py` byte-identical), and
    `run.py` `FREEZE`/`QA`.

---

## 2. Generation 3 canonical host & old → new SHA-256 hash table

### Canonical Generation 3 host (`STABLE-HOST-GENERATION.json`)
- Path: `~/Library/Application Support/draw.voice/drawvoice-m6-test-host/DrawVoice M6 Test Host.app` (`0700`, outside `~/Documents`)
- `schema`: `m6.native.stable-host-generation/v2`
- `bundle_id`: `org.drawvoice.test.m6host`
- `host_cdhash`: `10ab92815529f4abc48ae2cd92cf55bdb1110a31`
- `designated_requirement`: `designated => cdhash H"10ab92815529f4abc48ae2cd92cf55bdb1110a31"`
- `host_executable_sha256`: `278ebfc09d6dfcf59cecf17f9c2f4cc691a953842ba0cb7fcb0f6b9798693047`
- `info_plist_sha256`: `ce0c9abe4ffa1cedae90135c5e8e844179a841544034dbbd80e50fe66ddd2ce5`
- `code_resources_sha256`: `aa37a27a64e19774b30cfcf8f0430cacd38d7ca4649763c072bf0185fc81b954`
- `bootstrap_sha256`: `da5f38fe5e99c7ecd2542c2e10d83eccd62ac33bfd76231a424d771a69a8d0dd`
- `host_bundle_sha256`: `edd62a0dddf95fd2341435a3efaaa567f2d466d0f185461c60b666a43c9a1426`
- `template_sha256`: `4ae22e53e5e3d8e2c3be1dbfcff2b262a5b36f5985e1eac8d1728cbc53d8771c`
- `cpython_abi_sha256`: `41e403dbddad07956d450f2a27b8255c2a0d0cf8709353e9abbaa0a37d13035f`
- `pinned_adapter_code_sha256`: `495b8b64ed91aa09017c0bd377a760ac1861cf5dd54f35db83923e5c18fe701a`
- `pinned_harness_sha256`: `afc5863ded315ed51efcdab517f9508ea08d6c429d42ff97dc096f53be2a4a35`
- `generation_sha256`: `52ce6d4e1b6f22159cb8942d98e6b25645caaca18b22cc55162ec0a6b572acd1`

### Signing limitation (explicit owner disclosure)
The installed canonical host is **ad-hoc signed (`Signature=adhoc`, `TeamIdentifier=not set`)** with a leaf-CDHash designated requirement. This is acceptable for a locally frozen diagnostic experiment, **not** evidence of durable OS consent or distribution readiness; a single successful probe boot cannot establish cross-boot macOS permission persistence. No Developer ID / real signing certificate change was made here.

### Old (predecessor `e2275769` on `e0a1c9eb`) → New (`de63ac55` on `c2290707`) SHA-256 table

| File | Predecessor (`e2275769` / `e0a1c9eb`) | Current (`de63ac55` / `c2290707`) |
|---|---|---|
| Product source (`_source()`) | `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46` (39 files) | `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20` (42 files) |
| `codex-workflow/drawvoice-m6/ADAPTER-FREEZE.sha256` | `e22757694b6e910273eac1b28f26b58410ee9555ce6aa5a0a1bdb686c5fbac10` | `de63ac5505b94b177571c0d238fa9065a210101a0ea84c593327c3d7a53452ff` |
| `codex-workflow/drawvoice-m6/run.py` | `4076d175c3d536a45d3624b75770047b0492fb25edb8982bac33935254b6b50a` | `43c2ee5496c1b279b99dd7a060feb3259c3be67d923cb5b822a0756bda07b54b` |
| `codex-workflow/drawvoice-m6/access.py` | `151eef2700e6d5bb558a41478bacde87c9a622ff1cbc09d83163455d0ec0083d` | `858ab4b1d65f5f6a34ce8a6dd3622c6f985fe9c85f86c02f80672adc7e613e22` |
| `codex-workflow/drawvoice-m6/prepare_window.py` | `c534b0ca440659701fe0aa86a0da74b728cc350485bf5a3717d5ea1cca9f4048` | `591cf21c6f662dc72b36e3cc2f23d225d0c0b69f1af0503930b196e303eb29e0` |
| `codex-workflow/drawvoice-m6/qa/QA-MANIFEST.sha256` | `8c6ace6bd401748179545ece0e1dbf2469dcc3ba444427a2ff4d172f0e0b5b20` | `a60fa69dc7374029bd5730a805b0bd55047aa3adbc6e13767aa6d8f17a45666a` |
| `codex-workflow/drawvoice-m6/adapter/PORTABLE-MANIFEST.sha256` | `722b8f881e30fc746aecbbf657ccc5f28547629424f12ee5c14aec83c3edbef4` | `9444792d9050f39bd06657e01aac294e7badd0ec42d89ffd08ab49373aa3ddae` |
| `codex-workflow/drawvoice-m6/pins/candidate-pin.json` | `61a9860ea16ba0374084af9e5c2de9eba8921f4a3754da74c89c5b9c86e6282c` | `370c42809a6d6ad4b17025e2dd11cd279b21f7a65649254d32f560268f9085e1` |
| `codex-workflow/drawvoice-m6/pins/structural-policy.json` | `c707ecb11ed4fb5c650f3731e4f8f02aee6c71e49862e61c45abd17d717a1eff` | `091956b6a9d4330b66de187d0ac614b273952ed6afd752544618e032b77451f6` |
| `codex-workflow/drawvoice-m6/proof/PIN.log` | `c5795ed0ba8dd3797034f11e069d6399e0a914936230cfa808efbeef9c61dcaa` | `8749d43917132f02a045fafa37d6907a5f9795e7997fb9449de7c6600f3c492c` |
| `codex-workflow/drawvoice-m6/proof/POLICY.log` | `ff27aefa60d1a66de2db969f677c98e491d9fb570cbe0509ebc12ea98d66584f` | `6ae676f4cfc05da10ac84ce9394d33ccdc590e48229dbfdd56e12b80e3081a21` |
| `codex-workflow/drawvoice-m6/proof/PUBLIC-PLAN.log` | `4b36f477bf7ba861554e9c7dea98c80579ac61e582609410d798bed608533636` | `f61dd192a8209afe6ca78c62d2c109046bdebb25ba48c293ea7302cb1f3a6270` |
| `adapter/PUBLIC-BINDING-R15.json` | `e4d2c9bec3d792af00f3b9ea928be419839e5d4e294c050997267a87e1c0b154` | `4476140d70dca712ffceb06477fbcd9d4269859853c56d5cfff7c341bc863ecd` |
| `adapter/PRODUCT-R16-SOURCE-MANIFEST.json` | *(new)* | `50c6d02a6dbd3a1564aa7d0377ec2008173db365a45c34d91b57ad56ccba1ee0` |
| `adapter/EMBEDDED-HOST-RUNTIME-PIN.json` | `3e797efab35d1397f4c0b145e872ae375260fcc160d4f8d207ffd1d9024fd6a8` | `4f3b8da7eef360d8c84df1eae6109af9e88b7fda81a713e261b6ea7c8ff16c3e` |
| `adapter/STABLE-HOST-GENERATION.json` | *(new)* | `2a568bc1240a3863a4384195ef62a055fc9858ea8970d61c585a5907fd9d5f04` |
| `adapter/public_contract/reflow_v15.py` | `50f96ffd3598bbb51470260f4f3de766d25f615bc22ff683852861525106c88e` | `912be433163982116e4b6f9924b9eac6c9892789fdf9f58960b6291ec0c4b9d3` |
| `adapter/run_public_scout.py` | `eca1e44b0b2dd63604437a00063f568ce8ceef26e15aa2c84486e9608d22ca38` | `9af4723fc5640fb9af862016d771e2070837b2be48ba9ca3be3fc144725b374a` |
| `adapter/tests/m6_support/native_private_launch.py` | `0a9d694f661ceba4a1cf2743e47e133cb895c282ccc68412bb206c83e78dc519` | `98e438caaf5ae53b8f8e5ff39274831348037a80e4b225c0fb909edc0bf2d724` |
| `adapter/tests/m6_support/native_embedded_host.py` | `1f5d100764d697d55bef7d286e059a3d5b04c27d3289d267c29ff46205c1cc86` | `6d539fca2d5c0e42ee8e932423e586180b3fc1686d4e2255710a854d957bd5e9` |
| `adapter/tests/m6_support/native_access_checkpoint.py` | `3d4b70846d6b0927f5fcec7018e4eb45a313087fe90b18c31c4d075f6aaebcf8` | `68d9d04214330e5955308fc1aabf906069895671f37959ba0d05e991f5c6a1ce` |
| `adapter/tests/m6_support/native_stream_custody.py` | `bbd44435abffc059127d9981f783857c8fd4242b709b9c36032115395d92ecc9` | `90de1e8ba220eff3bc430c9478280dba002fcea885042d76dcfb730f3d3e79fe` |
| `adapter/tests/m6_support/native_stream_launch.py` | `4921392f8d62022a3553f3c0ebef1c3fe68c20e4dd0318cff5532ed94655b1e7` | `416d76db4518fff1fbb19b7be6628343b14ed7cb0d0e7e26c1b703c376b5e0ff` |
| `adapter/tests/m6_support/native_journey.py` | `de9858fb1b5591173530c1c6589f08ab9307aa34eef60182c5677cd2c9f96a09` | `ae88b745c87716541b46cf1de169bab9dd4c22ce5a5b769b801e0219f9e1a60e` |
| `adapter/tests/m6_support/native_model_free_probe.py` | *(new)* | `71cb153717fa2151654ba2aebd6638dd8b3351fb722909ac1c5bde44ba3ae625` |
| `adapter/tests/m6_support/embedded_native_host.c.in` | `8c1ae947b28e330e7b15a26cce9bcd6a2b56614af746f2ef6c8b2cb3a018e37e` | `8c1ae947b28e330e7b15a26cce9bcd6a2b56614af746f2ef6c8b2cb3a018e37e` *(unchanged)* |
| `adapter/tests/m6_support/stable_native_host.c.in` | *(new)* | `4ae22e53e5e3d8e2c3be1dbfcff2b262a5b36f5985e1eac8d1728cbc53d8771c` |
| `adapter/tests/m6_support/build_stable_host.py` | *(new)* | `76ec97c074c1dd5a24aa711de4557665e424b6ec4ae0bff7a64f4bf13e41f4f6` |
| `qa/QA-HELDOUT-CONTRACT.md` | `bff9414dca397defea4a8476e74869ba66d2be5ff2c1b49603dba753aa04a86f` | `bff9414dca397defea4a8476e74869ba66d2be5ff2c1b49603dba753aa04a86f` *(unchanged)* |
| `qa/test_heldout.py` | `93ca48ff1e377f13537ed92cfa9d9b7bc0d316aee97d99bd4f594d7558958d51` | `93ca48ff1e377f13537ed92cfa9d9b7bc0d316aee97d99bd4f594d7558958d51` *(unchanged)* |
| Public journey SHA (`49` actions) | `4bee89771a4374984121211832793bbcdeb639e9616369b0df64dbffe17462e3` | `ee187e347a98827ca99a6906edc6b2bed5bb2d1de6eaab4dc0cb0be2c587df87` |

---

## 3. Exact test inventory & coverage boundaries

Total runner checks: **253/253 passed** (+20 over the 233 historical checks):
- Coordinator/access (`test_runner.py`, `test_access_freshness.py`): **18/18**
- Adapter (`adapter/tests/`): **215/215** (up from 196)
- QA (`qa/test_heldout.py`): **20/20**

Exact scope of what each new/updated test exercises (no overclaims):
- **§4.3.1** (`test_native_private_launch.py::test_two_boots_share_one_host_never_one_authority`): two prepared boot roots sharing the canonical host verify cross-boot rejection of wire/exit/ACK.
- **§4.3.2** (`test_embedded_host_integration.py::test_host_tamper_refusal_every_bundle_surface` + `test_same_byte_executable_inode_replacement_rejected_live`): disposable compiled host tests mutation of all 4 sealed files, extra file, symlink inside `.app`, symlink at `.app`, mismatched CDHash, widened mode, wrong UID, and real same-byte executable inode replacement (`os.replace`).
- **§4.3.3** (exact scope):
  1. **C launcher direct-launch path** (`test_direct_launch_compiled_stable_host_fails_closed_before_python`): runs a real compiled disposable host binary directly on no args, `--run-once`, bad prefix, missing `peer.sock`, `cancel.json`, `0755` root, symlink root, and pre-existing `launch.pid` — all exit `125` in C before Python initializes.
  2. **Sealed bootstrap rogue-peer / tampered-adapter path** (`test_sealed_bootstrap_rejects_unpinned_adapter_or_tampered_code_before_app_init`): runs a real compiled disposable host carrying the **real** `STABLE_BOOTSTRAP_TEMPLATE` against a real local Unix socket server sending a foreign `adapter_root` + forged `pin.json` and a tampered `native_private_launch.py` inside the pinned `adapter_root` + forged `pin.json` — both exit `125` in `stable_bootstrap.py` before importing adapter or app code.
  3. **Python validator unit checks** (`test_child_bootstrap_and_handshake_fail_closed_without_live_supervisor`): directly exercises `child_bootstrap` (no socket/handshake) and `validate_boot_handshake` across wrong peer UID/PID/self-PID, cancel, widened modes, and tampered config SHA.
  4. **Real offline AF_UNIX socket wire interop** (`test_real_unix_socket_handshake_interop_deadline_and_cancel`): exercises `_accept_owned_peer` over a real Unix socket pair for happy-path frame exchange, bad child `boot` rejection, and absolute parent deadline timeout.
  5. **Startup `.pth` / `site` non-execution regression** (`test_compiled_stable_host_never_executes_startup_pth_files`): plants a marker-producing `.pth` in the ephemeral staged venv, verifies normal venv Python runs it (positive control), then runs a real compiled stable host (`cfg.site_import = 0`) and proves the marker is never created, `no_site=1` / `no_user_site=1`, `site`/`_virtualenv`/`_distutils_hack` are absent from `sys.modules`, and explicit pinned `site-packages` imports still succeed.
  6. **Positive inert CPython fingerprint projection** (`test_actual_distinct_inert_headless_host_fingerprint_equivalence`): uses a dedicated inert metadata-only `bootstrap_source` (not `app.run_app`) to prove embedded CPython produces the exact projected `host_launch_pin` without launching AppKit/Manim/Gemma.
- **§4.3.4** (`test_operator_prepared_marker_only_accepted_in_current_boot_root`): ignores markers in shared host dir or another boot root; rejects symlink/0644; accepts only 0600 current-boot marker.
- **§4.3.5** (`test_old_grant_on_same_stable_bundle_id_never_authorizes_new_boot`): verifies prior ACK/provenance/event refs on identical `org.drawvoice.test.m6host` grant zero credit to boot N.
- **§4.3.6** (`test_generation_pinning_rebuild_refuses_old_manifest`): verifies rebuild produces a distinct CDHash/generation and refuses the old manifest, and non-rebuild refuses overwrite.
- **§4.3.7** (`test_fresh_per_boot_identity_mode_retired` + `test_fresh_per_boot_bundle_id_rejected_by_access_checkpoint`): verifies option (a) fresh-mode retirement.
- **Blocker 2** (`test_model_free_probe.py`, 5 tests + `test_runner.py` mutual-exclusion test): verifies opt-in gating, `M6_PUBLIC_NATIVE_SCOUT` exclusion, unconditional `Popen` prohibition, cross-schema handshake refusal, 90s prep timeout, post-ready focus-loss invalidation, verified CUA ACK clean exit with zero credit, and live-PID refusal.
- **Blocker 3** (`test_generation_descriptor_survives_product_only_change_but_rejects_abi_change`): proves product-only digest changes leave generation descriptor valid while per-boot `host_binding` still enforces full `runtime_pin_sha256`, whereas CPython/ABI changes invalidate generation descriptor.

---

## 4. Validation commands and observed results

All commands run from `~/Documents/personal/engineering` (except default suite from `draw.voice`) on `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20`:

| Command | Result | Exact numbers |
|---|---|---|
| `python3 -B codex-workflow/drawvoice-m6/run.py --checks` | **OK** | **253/253** (18 coordinator/access in 0.252 s, 215 adapter in 11.203 s, 20 QA in 0.978 s); 49 planned actions (`ee187e34…`); stage absent (`stage_absent=true`), lock empty (`lock_size=0`) |
| `python3 -B codex-workflow/drawvoice-m6/evals/run_evals.py` | **overall: pass** | `default`: pass **409/416** (7 opt-in skips, 19.1 s); `replay`: pass **48/48** (37.5 s); `checks`: pass **253** (27.7 s); `evolving`: pass **3/3** (E001–E003, 0.15 s); `fingerprint_changed: false` (`c2290707…` unchanged). |
| `drawvoice.build_info._source(Path('draw.voice').resolve())[0]` | **EXACT** | `c229070749c04d7619697b6ea11b16dd6952a00fd551714f6f6541a05c37ec20` (42 files, 0 missing) |

---

## 5. What was NOT run & macOS consent confirmation

- No GUI app launch, no `/usr/bin/open`, no AppKit window creation.
- No Computer Use call (`getApp`, `getAXStateAndScreenshot`, `listApps`, or click).
- No macOS TCC / Privacy / Accessibility setting reads or edits.
- **Confirmed: zero macOS "Always allow" grants exist for `org.drawvoice.test.m6host` / CDHash `10ab92815529f4abc48ae2cd92cf55bdb1110a31`.**
- No Gemma model load, no microphone enablement, no `pip install`, no network fetch, no `git add`/`commit`/`push`, no edits to `drawvoice/**`, `qa/QA-HELDOUT-CONTRACT.md`, or `evals/**` (other than `evals/run_evals.py`'s own ledger output).

---

## 6. How to run the one owner-granted model-free probe boot (design §4.4)

Only **after** independent re-review passes freeze `de63ac55…` + Generation 3 (`52ce6d4e…` / CDHash `10ab9281…`) AND the owner grants explicit authorization for **one** model-free foreground attempt:

1. From `~/Documents/personal/engineering` (microphone off, owner present for the entire window):
   ```sh
   python3 -B codex-workflow/drawvoice-m6/run.py --live-probe
   ```
   This stages `/private/tmp/dv-m6-e0a1c9eb/`, verifies all frozen manifests, enforces `M6_MODEL_FREE_PROBE=1` without `M6_PUBLIC_NATIVE_SCOUT=1`, launches the reviewed Generation 3 host `DrawVoice M6 Test Host.app` (`org.drawvoice.test.m6host`), and prints the result directory `draw.voice/.local/m6-runs/probe-<rand>/`.
2. Read the live boot root from `/private/tmp/drawvoice-m6-matrix-503.lock` and confirm `exec.json` + `preparation-request.json` (`prepare_by_ns` = +90 s).
3. Use supported Computer Use `getApp` on `org.drawvoice.test.m6host`. Owner responds to any approval card (`Allow` / `Always allow`) and manually returns focus to the DrawVoice window via title bar or Dock.
4. After visually confirming the actual drawing window, issue the preparation marker in the current boot root using staged Python:
   ```sh
   /private/tmp/dv-m6-e0a1c9eb/repo/.venv/bin/python -B \
     /private/tmp/dv-m6-e0a1c9eb/operator/prepare_window.py <BOOT_DIR> org.drawvoice.test.m6host
   ```
5. Once `ready.json` and `external-ui-access/access-request.json` appear, perform one genuine `getAXStateAndScreenshot` on `org.drawvoice.test.m6host`, visually verify the focused window and untouched JPEG, and within 15 s publish the ACK via staged `operator/access.py`:
   ```sh
   /private/tmp/dv-m6-e0a1c9eb/repo/.venv/bin/python -B \
     /private/tmp/dv-m6-e0a1c9eb/operator/access.py <SESSION_JSONL> <BOOT_DIR> org.drawvoice.test.m6host
   ```
6. Probe closes automatically on verified ACK, focus loss, or timeout (45 s observation / 195 s total), writes `terminal.json` (`model_loaded=false, scored_actions=0, native_acceptance=false, release_credit=false`) + `exit.json`, and verifies absent PID before releasing the launch claim. Only if this single model-free probe genuinely succeeds would a separate owner authorization be requested for the 49-action `--live-public` qualifier.

---

## 7. Addendum — 2027-01-02 22:24 IST (16:54:27Z) probe failure diagnosis & Generation 4 fix

### Failed attempt receipt (preserved untouched)
- **Run dir**: `draw.voice/.local/m6-runs/probe-r3fv492e/probe.log` (supervisor PID 9728, exited at `native_model_free_probe.py:745` with `Denied: session offer EOF`).
- **Boot root**: `/private/tmp/dv-m6-private-boot-j3og8do3/` (`config_sha256=2097b9b3…`, `launch.pid=9747`, `exit.json`: `status=125, model_loaded=false, scored_actions=0, finished_utc=2027-01-02T16:54:27.503505+00:00, terminal_sha256=null`).
- **No window / no CUA / no TCC**: `exec.json`, `preparation-request.json`, `ready.json`, `samples.jsonl`, and `external-ui-access/` were never created; `stderr.log` contains only the 4 C framework/probe verification lines followed by `model-free-probe-bootstrap-error:Denied`. Confirmed: no AppKit/Manim window opened, no Computer Use call or approval prompt fired, and no macOS TCC/privacy change occurred. PIDs 9728 and 9747 are verified absent; `/private/tmp/drawvoice-m6-matrix-503.lock` retains the exact 135-byte failed claim for explicit operator reconciliation before any next live attempt.

### Proven root cause
1. Sealed `stable_bootstrap.py` (`native_embedded_host.py:165-166`, inside `_verify_import_origins`) permanently inserted `str(adapter / 'public_contract')` at `sys.path[0]`.
2. `probe_child_bootstrap()` (`native_model_free_probe.py:481`, and identically `child_bootstrap()` at `native_private_launch.py:803`) then called `verify_runtime(runtime, Path(cfg["repo"]), host_executable=cfg["host_executable"], child_bootstrap=True)`.
3. `verify_runtime` (`native_embedded_host.py:638`) enforced `require(sys.path == cp['path'] and str(sys.flags) == expected_flags ...)`, which evaluated `False` because `sys.path[0]` was `'/private/tmp/dv-m6-e0a1c9eb/adapter/public_contract'`, raising `Denied('actual embedded first bootstrap path/flags or site/pth startup differs from reviewed venv')`.
4. `native_model_free_probe.py:588-590` caught `BaseException` and printed only `type(exc).__name__`, hiding the exact `Denied` reason and stack location.
5. **Why prior offline tests missed it**: `test_embedded_host_integration.py` substituted inert probe scripts that never ran `_verify_import_origins()`, and `test_model_free_probe.py` never ran the full `STABLE_BOOTSTRAP_TEMPLATE` → `probe_child_bootstrap` path.

### Fixes applied (Generation 4 · Freeze `e31cdea4`)
- `adapter/tests/m6_support/native_embedded_host.py:162-181`: `_verify_import_origins()` saves `orig_path = list(sys.path)`, checks `public_contract` spec origins (also rejecting any preloaded `protocol`/`reflow_v15` in `sys.modules`), and restores `sys.path[:] = orig_path` in `finally:` before invoking `probe_child_bootstrap` or `child_bootstrap`. Zero relaxation of `verify_runtime` (`sys.path == cp['path']`, `no_site=1`, `no_user_site=1`, no `site`/`_virtualenv`/`_distutils_hack` all stay intact).
- `adapter/tests/m6_support/native_model_free_probe.py:580-615` & `native_private_launch.py:820-822`: bootstrap/runtime `except` blocks now log exact `{type(exc).__name__}:{exc}` + concise traceback (`limit=8`) to `stderr`, and `probe_child_bootstrap` writes `bootstrap-failure.json` (`0600`) with `error_type`, `error_message`, and `file:line` `location` without altering `exit.json`'s closed schema.
- **New regression tests** (`adapter/tests/test_model_free_probe.py`):
  - `test_real_sealed_bootstrap_reaches_probe_app_handoff_over_unix_socket`: runs real `prepare_probe_wrapper` + real AF_UNIX socket handshake + real Gen 4 sealed `stable_bootstrap.py` in a `-S -s -B` subprocess (stubbing only `actual_native_identity` and `app.run_app`), verifying every `require` in `probe_child_bootstrap` passes in order (`validate_boot_handshake` → `read_probe_wrapper` → `require_live_host_qualification` → `host_generation`/`verify_stable_host` → child identity `require` → `read_binding` → `actual_native_identity` → `verify_runtime(child_bootstrap=True)` → `ReviewedLaunch.verify(child_wrapper=w)` → `exec.json`/`_verify_probe_exec` → `m6.native.stable-exec-ready/v1` → `ProbeSession` → `app.run_app`).
  - `test_probe_bootstrap_reports_denied_message_and_location_on_failure`: asserts `stderr` logs exact `Denied` reason + traceback and writes `bootstrap-failure.json`.

### Generation 4 & Freeze `e31cdea4` hashes (source `c2290707…` unchanged)
- **Generation 4 canonical host**: `~/Library/Application Support/draw.voice/drawvoice-m6-test-host/DrawVoice M6 Test Host.app`
  - `host_cdhash`: `d59ee24e334a14f096e1add7362d9b35d72b20f3` (`designated => cdhash H"d59ee24e334a14f096e1add7362d9b35d72b20f3"`)
  - `generation_sha256`: `f1b41b5c5419688b88b7d9d2e30023995333057bfb4e164dcfab9cf23ab4ac61`
  - `host_executable_sha256`: `c44744354c3e485aec35f149d47b65d825117697acde259f2e9ffd926d9f1403`
  - `info_plist_sha256`: `55ae9838deb0ab73f1e51e341711ad1a6e0b9cc4476e598d250eac3f6e1334dd`
  - `code_resources_sha256`: `93b0fa4d65c9c1033a154e574ed17953f88d882bfee8ada1f0c43271bc0b0e31`
  - `bootstrap_sha256`: `bab04e8e59f4c8e9acf9884b9039cce78e6fb38cf0291a31231b66f50391b10c`
  - `host_bundle_sha256`: `4cf91fa2d672a89ede0bf9104387793a829a1971616c7d4159bd3cbbea2efe19`
  - `cpython_abi_sha256`: `41e403dbddad07956d450f2a27b8255c2a0d0cf8709353e9abbaa0a37d13035f` *(unchanged)*
  - `template_sha256`: `4ae22e53e5e3d8e2c3be1dbfcff2b262a5b36f5985e1eac8d1728cbc53d8771c` *(unchanged)*
  - `pinned_adapter_code_sha256`: `3e3fc5be21a7f1ecb4a7deef632c29fec76f1e9801b49d412a6bf474eef65d0b`
  - `pinned_harness_sha256`: `afc5863ded315ed51efcdab517f9508ea08d6c429d42ff97dc096f53be2a4a35` *(unchanged)*
- **Freeze `e31cdea4`** (on `c2290707…`):
  - `ADAPTER-FREEZE.sha256`: `e31cdea42730c911b76bae6f2d9b596123eade6385d69027ee439e6bba9e0499`
  - `run.py`: `fb33c61768c95ab528589f0d8296fa984a9465efb8c9b490537b8873c288209b`
  - `adapter/PORTABLE-MANIFEST.sha256`: `58938e876dcf5b2183456a4d7e30905ccd868faac2ece60f13ec4d6d7cff6935`
  - `qa/QA-MANIFEST.sha256`: `91a1f6037ff9ad52ef50197a2733d3d8ac5b47e9ae522d7845d22f686359c9d5`
  - `adapter/STABLE-HOST-GENERATION.json`: `800831231fe1981cb7dc2f03533b2141daf66372705d1b5b79b1961e01dc8138`
  - `pins/candidate-pin.json`: `64dd7d7565a0a6da3849f954543814bb2bd6e82bbefb05d9bf50408ac6ee97bf` (`proof/PIN.log`: `94429d2b…`, `static_and_runtime_pin_checked: true`)
  - `pins/structural-policy.json`: `284996f7d6bc2de4bbd82783d53ff977395281bd1f0bac529ac90a4bc5851c78` (`proof/POLICY.log`: `26ea9862…`)
  - `proof/PUBLIC-PLAN.log`: `07bc41e03f6619b1b33ea1fc153802e85838ae79c1581990066001ce1eb31ee0` · Public journey SHA (49 actions): `0d63a5be00065a99c7c4771ac9912403c2acf85fb6a0719e5acf603ea7698144`
- **Validation**:
  - `python3 -B codex-workflow/drawvoice-m6/run.py --checks`: **255/255 OK** (18 coordinator + 217 adapter + 20 QA), 49 planned actions, stage absent (`stage_absent=true`).
  - `python3 -B codex-workflow/drawvoice-m6/evals/run_evals.py`: **overall: pass** (`c2290707…` unchanged) — `default` **409/416** (7 skips), `replay` **48/48**, `checks` **255**, `evolving` **3/3**.
  - Zero GUI launch, zero TCC/privacy edits, zero installs; no macOS "Always allow" grant exists for Generation 4 (`d59ee24e…`).

---

## 8. Addendum — 2027-01-02 22:40–22:50 IST (17:10–17:20Z): owner-granted probe attempts #2 and #3, both failed, zero credit

Both attempts ran on the unchanged Generation 4 host (`d59ee24e…`, generation `f1b41b5c…`, freeze `e31cdea4…`, source `c2290707…`). Both are preserved untouched under `/private/tmp/dv-m6-private-boot-*`; neither produced `cua_access_verified=true`, `model_loaded=true`, a scored action, or any native/release credit. The matrix lock `/private/tmp/drawvoice-m6-matrix-503.lock` was reconciled to 0 bytes after each run (PIDs verified absent). Stage `/private/tmp/dv-m6-e0a1c9eb` absent after each.

| Attempt | Boot root | `terminal.json` reason | `ready.json` | `cua_access_verified` | `samples_count` | Host exit `status` |
|---|---|---|---|---|---|---|
| #2 (22:40, grant 22:38) | `/private/tmp/dv-m6-private-boot-ksxibzgd` | `cua-observation-timeout` | present (`prepared_ns=719989853982083`, `observe_by_ns=720034853982083`) | `false` | 1636 | 125 (`exit.json` `finished_utc 17:11:23.678976Z`, pid 15060) |
| #3 (22:48, grant 22:45) | `/private/tmp/dv-m6-private-boot-zdvmmdk4` | `operator-preparation-timeout` | **absent** | `false` | 2966 | 125 (`exit.json` `finished_utc 17:20:12.644182Z`, pid 17801) |

### Attempt #2 — host and window OK, Computer Use approval auto-declined
- The Generation 4 host launched, showed the owned window and logged `probe planner/frame/focused/key/visible/unoccluded: ('cold', True, True, True, True, True)` with continuous `owned-frame` samples; `prepare_window.py` succeeded at 22:40:38 and `ready.json` was written.
- The operator was a headless `codex exec` session (`approval_policy=never`). Its single `cua.getApp('org.drawvoice.test.m6host')` returned in 0.0114 s: `Computer Use was not approved to use DrawVoice M6 Test Host`. An approval prompt that is auto-declined is not a macOS TCC denial and changed no setting.
- The probe then observed for its 45 s window and finished `cua-observation-timeout`; host exited 125; cleanup clean.

### Attempt #3 — interactive owner operator pasted, but getApp timed out before attaching
- The owner pasted the operator prompt into the interactive Codex/ChatGPT session at 22:48:33; it logged a `function_call` `js` containing `/tmp/dvprobe-work/go`, so the supervisor launched `run.py --live-probe` (pid 17648) and wrote the `go` marker at 22:48:42.
- The host booted (`app_pid 17801`) and the probe logged frame samples (`probe planner/frame/focused/key/visible/unoccluded: ('cold', False, True, False, True, True)`, later `('cold', True, True, True, True, True)`), but the operator never wrote the `attached` marker.
- The owner session's `cua.getApp('org.drawvoice.test.m6host')` call returned `Computer Use server error -10005: timeoutReached` (~9.9 s wall clock; event 17:18:57.708Z); the session stopped at 17:19:04Z and wrote `owner-response.md` with that error. The orchestrator timed out waiting for attach at 22:50:07 (+85.0 s after go).
- Because `prepare_window.py` was never reached, no `operator-prepared.json` / `ready.json` / `external-ui-access/` were written; the probe ended at its immutable 90 s preparation deadline (`operator-preparation-timeout`), host exited 125. No scored action, no model, no TCC change.
- What is **not** established: whether the Codex Computer Use approval card was visibly shown to the owner during those ~10 s, or whether the server yielded before a card could appear. Either way, CUA's own `getApp` path did not attach within the probe window even in an interactive session.

### Consequence (owner direction, 22:52 IST)
The owner directed a different testing method with **no Codex / Computer Use dependency**, matching how production systems test desktop apps, and to resume testing and signoff on that method. Attempts #1–#3 are therefore the last CUA-based attempts; their receipts stay preserved and uncredited.

---

## 9. Addendum — 2027-01-02 23:25 IST (17:55Z): elevated permissions revoked, scratch cleaned, Codex/CUA and XCUITest abandoned

Owner direction at 23:25 IST: revoke every elevated permission, remove what agents spread
outside the project, isolate agents to the engineering folder, and find a permission-free
end-to-end test method.

### Revoked
- **Automation Mode** — enabled only for the 23:05 IST XCUITest run, session-scoped; by 23:30
  `automationmodetool get-automationmode-status` reports `Automation Mode is disabled`.
  `DevToolsSecurity -status` reports `Developer mode is currently disabled`.
- **XCUITest** abandoned: it requires Automation Mode (admin authentication). No Xcode
  project, test target or harness code remains in this repo.
- **Codex / Computer Use** abandoned for this gate: attempts #2 and #3 both returned
  `-10005`/approval failure; no further attempt is planned.

### Cleaned (all outside the engineering folder)
- `~/Applications/ExternalProbeApp.app` removed (and LaunchServices unregistered; the bundle
  id no longer resolves).
- `~/Library/Application Support/draw.voice/drawvoice-m6-test-host` and `m6-qualification`
  removed; `runtime-v1` (the pre-existing installed Gemma runtime) kept.
- `~/Library/Preferences` entries for `com.spike.*` / `org.drawvoice.test.*` removed.
- `~/Library/Developer/Xcode/DerivedData` empty.
- All `/private/tmp` scratch created by agents removed: `dv-*`, `m6-*`, `drawvoice-*` (0
  entries remain).
- Harness rollback: all XCUITest edits reverted; `ADAPTER-FREEZE.sha256` 10/10 OK,
  `adapter/PORTABLE-MANIFEST.sha256` 47/47 OK; zero `xcuitest` references remain.

### Isolation
Every agent shell now begins with
`. ~/Documents/personal/engineering/.agent-scratch/agent-env.sh <thread-id>`,
which points `HOME`, `TMPDIR`, `XDG_*` caches and `PYTHONPYCACHEPREFIX` at a private
`<engineering>/.agent-scratch/<thread-id>/` root (git-ignored). No agent is permitted TCC,
Accessibility, Screen Recording, Automation Mode, root or admin.

### Consequence
The CUA-based item-3 evidence chain below is historical and uncredited for this build.
The replacement method is the in-process, permission-free end-to-end harness recorded in
[permission-free-e2e-2027-01-03.md](permission-free-e2e-2027-01-03.md); it exercises the real
app's UI, the real `file_action → file_chosen → persistence` path and real on-screen window
identity with no TCC grant. It does not and cannot confirm the OS dialog widgets themselves,
which no longer blocks any gate that is testable on this machine.
