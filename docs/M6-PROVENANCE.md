# M6 build identity and installation

**Development evidence, not release acceptance.** The M5 baseline is commit
`b5adc45268f5c89eab3c9db80cb3bb567c24664d`. No exact local tag points at it.
The current checkout includes local changes. The original failing session has no
build receipt: its executable, model readiness, input channel and exact transcript
are unknown. Do not attribute that session to either build.

## Identify a session

Use the single launcher, `.venv/bin/python -m drawvoice.app`. The build ID is a
short commit and artifact-inventory digest, not a session ID. The full receipt distinguishes
checkout, app and interpreter paths, interpreter binary, worker source and
interpreter, expected model hash, actual model path/size when provisioned,
UTC launch time, mode, channel and model state. An empty tag list means “none”;
`unknown` means “not established”. A second mode/channel receipt reuses the same
launch identity. It includes neither transcript nor board content; absolute paths
are personal and should be redacted before external sharing.

The source fingerprint is SHA-256 of canonical sorted compact JSON of
relative-path/content-SHA pairs for package Python sources, the three root
bridge modules, and Swift/plist sources. Missing required bytes, symlinks, or
an already-imported bridge from another checkout make it unknown. This is a
launch-time source snapshot, not an attestation that disk stayed immutable
after launch. Freeze the checkout for acceptance. For historical comparison,
the 34 source files in those categories actually present in M5's Git tree
have inventory digest `7d7b5295795c67da8a347fac65434359d2266ff8d1a867536223c520efb6d5f9`.
M5 did not contain the current `runtime_paths.py`. This comparison used Git
object reads, not checkout/reset. The build ID also fingerprints the installed native speech helper and its
Info.plist, the app interpreter and, when available, the worker interpreter.
Missing artifacts are explicitly unknown; a matching source hash does not
prove the helper was built from that source. About can copy the ID or a
content-free diagnostic receipt. Receipts distinguish input, dispatch, model
and presentation outcomes; no command, audio or board content is included.
The worker launches in isolated Python mode with a restricted environment.
Session capture does not read weights, start a worker or contact a service. The stock worker checks model bytes before READY;
a configured fingerprint or a file size alone does not verify weights or NPU execution.

## Tested-host inventory (not the minimum proven configuration)

| Component | Reference host or pin |
| --- | --- |
| Platform | macOS 27.3 (26C62), arm64; target macOS 27+ |
| Renderer | CPython 3.13.16; uv 0.12.24; ManimGL 1.7.2; renderer lock SHA-256 `516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0` |
| Native helper toolchain | CLT 27.3.0.0.1796019205, Apple Swift 6.4.4, arm64-apple-macosx27.3.0 |
| Worker | CPython 3.13, LiteRT LM API nightly 0.21.0.dev20261217, Apple CoreAI SDK nightly 2.6.0.dev20261218. [Nine wheel pins](../requirements-worker-macos-arm64.lock), lock SHA-256 `a60937c6d29bfa82f9d71fde9237c59c57aa2afcf8ff3f06421338493048221d` |
| Model | [LiteRT Community E2B revision](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/tree/c6a1202a829ddd234650c1adaebfa7215c935c8b); `gemma-4-E2B-it_coreai_4k_32k.litertlm`; 3,199,664,784 bytes observed; expected SHA-256 `219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772` |
| Licenses | App: repository LICENSE. Local package metadata: LiteRT API/SDK Apache-2.0; coreai-core and psutil BSD-3-Clause; ml_dtypes Apache-2.0 with bundled license notices; numpy multi-license; Pillow MIT-CMU; typing_extensions PSF-2.0; yuvio ships a LICENSE. These are not the model terms. Review the exact upstream model terms and all third-party notices before redistribution; approval not established. Draft inventory: `evidence/m6/third-party-notices-draft.md` (74 rows, 71/74 with licence text; 3 flagged). |

Eight worker pins came from the reference host's uv SHA-256 wheel receipts. The
CoreAI SDK pin came from hashing the actual **locally built** CPython 3.13 arm64
wheel. This is not a public binary-availability claim. Expanded wheel cache
directories are not installable wheel archives. A redistributable, complete
wheel bundle with its notices remains an independent prerequisite. Originals now
cover 65/65 renderer and 9/9 worker pins (`evidence/m6/wheelhouse-fetch.md`); a
bundle and NOTICE file do not exist yet.

## Installation, separate from use

1. Obtain CPython 3.13, CLT/Swift and uv separately. Use a new checkout.
   For an offline renderer use `./scripts/setup.sh --wheelhouse /absolute/renderer-wheels`.
   For an **explicit online dependency install only**, use `./scripts/setup.sh --online`.
   Either refuses an existing `.venv` or `build`, uses the renderer hash lock
   and does not fetch Python or model weights.
2. Obtain the exact model from the pinned revision after reviewing its terms.
   Provide an offline directory containing only the nine exact worker wheels:
   ```sh
   ./scripts/setup-npu.sh --wheelhouse /absolute/worker-wheels --model-file /absolute/model-file
   ```
   This does not use an index, fetch artifacts, compile source packages or
   resolve a different backend. It checks every wheel, verifies the copied model,
   and checks installed Python requirements before marking the installation ready.
   No current operator has qualified a real cold install of this profile here.
3. **Existing developer Mac, optional alternative input to step 2:** only if you
   own and want to copy the previously qualified local assets, explicitly run:
   ```sh
   ./scripts/setup-npu.sh \
     --import-installed "$HOME/.cache/ai-pr-review/litert-venv" \
     --model-file "$HOME/.cache/ai-pr-review/models/gemma-4-E2B-it_coreai_4k_32k.litertlm"
   ```
   This is provisioning, not an alternative launcher. The importer never executes
   the source interpreter. It requires the exact reference-site inventory (1,247
   payload files, digest `c6d9272cc394eedf91ca9f21c9b86bdf8bddf68b55b0bacc936d2d52b68a2cd0`).
   The digest is a same-machine migration pin, **not** portable trust or evidence
   of a clean install. A new file, missing file or byte mismatch in a package
   fails; symlinks and unexpected top-level packages/hooks fail. Cache bytecode
   and uv's source-side hooks are deliberately excluded, never copied or executed.
   Files are copied into a fresh venv, and destination bytes are checked independently.
   No reference to shared packages or weights is used at runtime. Allow space for
   the model copy, worker package contents and engine cache.
4. The only installed worker is under
   `~/Library/Application Support/draw.voice/runtime-v1`: `litert-venv`,
   `models`, `npu-cache`, `install-tmp`, and `READY`. The base CPython is
   external and not app-owned. Existing shared installations are left intact.
   **Until explicitly provisioned, the updated checkout has no usable worker,
   even if the old shared install exists.** It must not fall back or download.
   Start muted using the launcher above. A native READY, successful offline edit,
   working microphone and verified placement each require their own evidence.

## Rollback, reinstall and removal

The worker installer reserves an unused directory and refuses to overwrite
existing content. An interrupted install has no valid READY marker. Quit the
app; inspect the path, ownership, and contents; move **only the identified**
`runtime-v1` to a new unused backup name alongside it before retrying. Do not
remove an unknown directory, merge installs, edit READY, change permissions to
force acceptance, or destroy a user's only copy. To restore, quit the app and
move the intact known-good backup back to the original absolute location when
that destination is absent. Do not run the venv under its backup name.

Preserve boards, SVGs, custom files, external wheelhouses, Python/uv and
`~/.cache/ai-pr-review`. Do not delete a checkout or all of `build`/Application
Support: drawings and historical evidence can live there. For removal,
quarantine only explicitly identified app-owned artifacts; delete confirmed
disposable copies separately. An old **app** checkout may deliberately use
different path rules; restoring source is distinct from restoring M6 weights.

## Evidence and remaining gates

Temporary-HOME checks cover availability, symlink refusal, no shared fallback,
a modified source pin, successful synthetic provisioning, reinstall refusal
and reversible removal with user sentinels preserved. Test copies substitute
tiny inert artifacts, not production weights. No user installation, model
load, network, mic, or live clean-machine trial took place. Freeze the final
build and obtain two clean-install receipts (one other physical Mac), offline
first edit/Undo, restart/save/reopen/SVG, cold/warm timings, consented acoustic
tests, and final upstream licensing/redistribution evidence before release.
