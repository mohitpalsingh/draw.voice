# M6 offline bundle and disposable clean-install rehearsal (2 January 2027)

**Status: owner-authorized bundle assembly and a rehearsal, not a release artifact and not
the M6.1 independent installation gate.** The bundle lives in the gitignored
`.local/offline-bundle/` and is not committed. The rehearsal ran in a private `mktemp -d`
directory under `$TMPDIR` with a fresh `HOME`; the real `.venv`, the real
`~/Library/Application Support/draw.voice/runtime-v1`, the staging directory and the 26
local originals were not modified. Nothing was installed into any real environment.

Generated (UTC): 2027-01-02T13:54:48Z. Companion machine-readable file:
[`offline-bundle-2027-01-02.json`](offline-bundle-2027-01-02.json).

## Owner decisions recorded

1. **Assemble the bundle and run a disposable clean-install rehearsal** in a private temp
   directory with a fresh HOME checkout, no install into the real `.venv` or Application
   Support (2 January 2027).
2. **Accept the PyPI copy of `coreai-core==1.0.0` as this pin's source.** The file
   `coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl` is byte-identical to the lock
   digest `c195cad2a9017352023aef1904957a1aa3c47c02f91a95e0133af98b8b1ccc8e`; the lock
   comment still describes it as the locally source-built wheel. The digest is unchanged
   and this question no longer blocks the bundle.

## A. Bundle

Location: `draw.voice/.local/offline-bundle/` (gitignored).

| Part | Files | Bytes | Verified against lock | Source split |
| --- | --- | --- | --- | --- |
| `renderer/` | 65 wheels | 81,830,636 | 65/65 | 45 PyPI staged, 20 local cache |
| `worker/` | 9 wheels | 46,834,243 | 9/9 | 3 PyPI staged, 6 local cache |
| **total** | **74 wheels** | **128,664,879** | **74/74**, 0 mismatches | |

Also in the bundle directory:

- `BUNDLE.md` — manifest: requirement, filename, sha256, bytes, source (PyPI URL or local
  cache origin), the `coreai-core` provenance note, and both lock SHA-256 values.
- `SHA256SUMS-renderer.txt` (65 lines) and `SHA256SUMS-worker.txt` (9 lines) — verify with
  `cd renderer && shasum -a 256 -c ../SHA256SUMS-renderer.txt` and
  `cd worker && shasum -a 256 -c ../SHA256SUMS-worker.txt`; both passed 100%.
- `NOTICE.md` — see section B.

**Lock hashes** (re-read during this work, unchanged):

- renderer `516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0`
- worker `a60937c6d29bfa82f9d71fde9237c59c57aa2afcf8ff3f06421338493048221d`

**Sources of the 74 wheels**:

- 48 from the authorized PyPI staging fetch (`.local/wheelhouse-staging/`): the archives that
  were missing locally. Each was copied into the bundle under its exact lock target filename.
- 26 already-verified originals, i.e. 20 renderer + 6 worker entries (`numpy`, `pillow`,
  `psutil` are shared, so 23 distinct digests), found by re-hashing the local caches against
  the digests recorded in `offline-wheel-gap.json`:
  - 22 pip HTTP-cache bodies under `~/Library/Caches/pip/http-v2/.../*.body`,
  - 1 uv sdists-cache wheel: `~/.cache/uv/sdists-v9/pypi/ai-edge-litert-sdk-apple-coreai-nightly/2.6.0.dev20261218/.../ai_edge_litert_sdk_apple_coreai_nightly-2.6.0.dev20261218-cp313-cp313-macosx_27_0_arm64.whl`.
  Each was copied to its manifest filename and re-hashed (exact match).

No sdist, differently-tagged wheel or rebuilt archive is in the bundle. Filenames are the
lock/installed-tag target filenames and every sha256 is in the lock's permitted digest set.

## B. NOTICE.md

`.local/offline-bundle/NOTICE.md` (827,195 bytes), built from
[`third-party-notices-draft.md`](third-party-notices-draft.md):

- 74 package rows (renderer 65, worker 9).
- 71 rows carry verbatim licence text copied from the installed `.dist-info` directories;
  no text was invented or edited.
- 3 rows ship **no** licence file and are marked `verify before redistribution`:
  `pyobjc-core` (renderer), `ai-edge-litert-sdk-apple-coreai-nightly` and
  `litert-lm-api-nightly` (worker).
- The draft's 17 flagged rows (22 packages) are all carried forward and marked
  `verify before redistribution`.
- Model terms and non-package components are **not** covered by `NOTICE.md`; they still need
  the separate review listed in the draft's "Model terms" section.

## C. Rehearsal

Disposable directory `$WORK` = a `mktemp -d` under `$TMPDIR` (mode 0700), containing a fresh
`home/`, a fresh `tmp/`, and a copy of the working tree (minus `.git`, `.venv`, `.local`,
`build`, `__pycache__`, `.pytest_cache`) as `checkout/`. The real checkout was not used.

Commands (run from the disposable `checkout/` with `env -i HOME=$WORK/home TMPDIR=$WORK/tmp`
and PATH `/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin`):

```sh
./scripts/setup.sh --wheelhouse ~/Documents/personal/engineering/draw.voice/.local/offline-bundle/renderer
./scripts/setup-npu.sh --wheelhouse ~/Documents/personal/engineering/draw.voice/.local/offline-bundle/worker --model-file ~/.cache/ai-pr-review/models/gemma-4-E2B-it_coreai_4k_32k.litertlm
```

Raw logs (new evidence files alongside this report):
[`offline-bundle-2027-01-02-rehearsal-renderer.log`](offline-bundle-2027-01-02-rehearsal-renderer.log)
and [`offline-bundle-2027-01-02-rehearsal-worker.log`](offline-bundle-2027-01-02-rehearsal-worker.log).
The worker log is from the second (passing) attempt; the first failure is recorded below.

### Observed result

1. **Renderer (`setup.sh --wheelhouse …/renderer`) — exit 0.**

   ```text
   Using CPython 3.13.16 interpreter at: /opt/homebrew/opt/python@3.13/bin/python3.13
   Creating virtual environment at: .venv
   Resolved 65 packages in 0.97ms
   Prepared 65 packages in 7.75s
   Installed 65 packages in 16.10s
   ... 65 pinned packages listed (+ addict==2.4.0 … + wcwidth==0.9.6)
   Checked 65 packages in 13ms
   All installed packages are compatible
   native/main.swift:338:10: warning: 'installTap(onBus:bufferSize:format:block:)' was deprecated in macOS 27.0
   build/draw.voice Speech.app: replacing existing signature
   Renderer installed. See docs/M6-PROVENANCE.md for separate offline model provisioning.
   ```

   The Swift speech helper compiled with one non-fatal macOS 27 deprecation warning and was
   ad-hoc codesigned. `uv` ran `--offline --no-python-downloads` with a fresh cache inside the
   disposable `build/install-tmp`.

2. **Worker (`setup-npu.sh --wheelhouse …/worker --model-file <real model>`) — first
   attempt exit 1, then exit 0.**

   First attempt, after the bundle had a `SHA256SUMS.txt` inside `worker/`:

   ```text
   Wheelhouse must contain only the nine pinned, regular wheel files.
   ```

   Cause: `setup-npu.sh` rejects any non-wheel file in the wheelhouse directory. The
   checksum manifests were moved to the bundle root (`SHA256SUMS-renderer.txt`,
   `SHA256SUMS-worker.txt`) so `worker/` holds exactly the nine wheels. Re-run:

   ```text
   <WORK>/home/Library/Application Support/draw.voice/runtime-v1/models/gemma-4-E2B-it_coreai_4k_32k.litertlm: OK
   Using CPython 3.13.16 interpreter at: .venv/bin/python
   Creating virtual environment at: .../home/Library/Application Support/draw.voice/runtime-v1/litert-venv
   Resolved 9 packages in 0.68ms
   Prepared 9 packages in 152ms
   Installed 9 packages in 583ms
    + ai-edge-litert-sdk-apple-coreai-nightly==2.6.0.dev20261218
    + coreai-core==1.0.0
    + litert-lm-api-nightly==0.21.0.dev20261217
    + ml-dtypes==0.6.0
    + numpy==2.5.5
    + pillow==13.0.0
    + psutil==7.2.2
    + typing-extensions==4.16.0
    + yuvio==1.6
   Checked 9 packages in 0.88ms
   All installed packages are compatible
   Installed. Start muted with: .venv/bin/python -m drawvoice.app
   ```

   The model was copied from `~/.cache/ai-pr-review/models/` (the original local cache, not
   the live Application Support runtime), its 3,199,664,784 bytes hashed to
   219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772 (`OK`), and
   `READY` was written containing `draw.voice offline runtime v1`.

### What the rehearsal did not run

- No app launch, GUI, model inference, worker READY handshake in the app, or microphone.
- No M6.1 independent clean-install gate: this was the same Machine, same operator, a fresh
  HOME/worktree only, and it used the developer's own local model file as the model source.
- No second physical Mac receipt.
- No offline functional smoke (typed box, Undo, save/reopen, SVG).

## Proposed changes (not applied — owned files only)

- `docs/M6-OFFLINE-ACCEPTANCE.md` section 6 could record that a portable bundle now exists at
  `.local/offline-bundle/` with 74/74 lock-verified wheels and refer to this report.
- `docs/M6-STATUS.md` still says 20/65 and 6/9 originals verified; it should be updated to
  record 74/74 and the owner's `coreai-core` decision, plus this rehearsal.
- `docs/M6-PROVENANCE.md` could add the note that `setup-npu.sh` accepts only the nine wheels
  in its `--wheelhouse` directory (checksum files must live beside, not inside, it).
- `third-party-notices-draft.md`'s "Not done here" line that says no NOTICE was assembled is
  now historical: a draft NOTICE exists at `.local/offline-bundle/NOTICE.md`.

## Limits

- No `pip install`, `uv` online command, or write to any real environment happened; all
  installs were inside the disposable `$TMPDIR` directory, which was removed afterwards.
- No tracked file was edited. Only new files: this report, its JSON, the two raw rehearsal
  logs `offline-bundle-2027-01-02-rehearsal-renderer.log` and
  `offline-bundle-2027-01-02-rehearsal-worker.log`, and `.local/offline-bundle/` (BUNDLE.md,
  NOTICE.md, SHA256SUMS-renderer.txt, SHA256SUMS-worker.txt, renderer/, worker/).
- The staging directory (48 wheels) and the 26 local originals were kept intact.
- The bundle is not a release artifact; it is a candidate for review and for the M6.1 gate.

