# M4 unblock developer receipt (28 December 2026)

| Gate | Result |
|---|---|
| U0 | Complete. Source/test archive, hashes (including sealed inputs without opening them), and full baseline retained. |
| U1 | Registry incorporated in whole-turn candidate. 8/8 new public software checks; 356/360 full tests, same four compact-route errors. Desktop retry passed all four scripted checks at each of two sizes. |
| U2 | Hold. Independent grammar veto failed exploratory safety checks below. Literal-source alignment diagnostic rejected. 8/8 positive claims accepted and only 4/12 adverse claims blocked. Eight incorrect claims would pass; no production integration. |
| U3 | Desktop preflight passed after host counter access was granted. Real Gemma smoke held at U2. |
| U4 | Held. No sealed inputs opened, no independent promotion. |

## Artifacts and commands

- `u0-source.tar.gz`, `u0-manifest.json` and `u0-tests.log` preserve the original source and baseline (352 cases, four known errors). Historical test expectations are recoverable from the archive. The two intended contract changes in tests are the new persistence version and label-addressed rename/duplicate rejection.
- `u1-manifest.json`, `u1-final-tests.log`: updated source hashes and 360-case rerun. The four legacy cases are not silently skipped. The current default still needs independent real-model evidence on those exact commands.
- `u2-public-contrast.json`, `u2-source-alignment-result.json`: twenty public hand-authored plan/claim probes. Run from repository root with `.venv/bin/python -B scripts/m4_eval/source_evidence.py --fixture docs/evidence/m4/unblock/u2-public-contrast.json --out /tmp/dv-u2-new.json`. Source-alignment is merely a falsified preliminary check of Candidate A, not the full role/span verifier. It did not prevent swallowed operations, omitted clauses, wrong shape/count or reversed direction. No board was published.
- `u1-native-*.log`: fake-model hidden native launch attempts. Font cache permissions were initially denied; a retry with writable temporary caches still aborted before a verdict.
- `u3-preflight.json`, `u3-native-public-preflight.json`: model guard denied permission to read host counters. No weights loaded or worker started. Do not relax admission checks.
- `tests/native_m4_label_registry.py` tests typed and synthetic-final native ACK, identity and Stop without using the model. `scripts/m4_eval/native_public.py` prepares a separate public typed/injected-final real-model smoke. After a material U2 candidate passes and access is restored, run the native smoke with `--size 800x450 --out /tmp/dv-m4-public-800.json` and again at 1280×720. It uses actual local inference and synthetic final transcripts, not physical speech. The runner itself is unverified past its preflight in this session.

## U2 independent veto experiment

**Hold automatic editing.** Run `.venv/bin/python -B -m scripts.m4_eval.semantic_veto` at the repository root. Candidate SHA-256 is `4c3e0ce3d9fd07249185a7856329dda6f0c810331ceab0d562b987b80fcde4b5`. The new test pins both input hashes. The implementer froze the 16 fresh public pairs before coding. They lack independent QA authorship.

The offline witness parses the original turn without seeing plan fields or claims. It compares ordered creation counts, explicit versus default names, directed endpoints, captions and renames against host-compiled roles, tracking aliases by ID. Any mismatch requests restatement. All plans were injected. Initial boards have CPU and RAM except the marked empty-board pairs for CPU creation. Board snapshots and history stayed unchanged. No plan was staged.

| Public input | Clear allowed | Ambiguous withheld | Adverse withheld |
|---|---:|---:|---:|
| u2-pairs.json | 16/16 | 3/3 | 13/13 |
| u2-public-contrast.json | 8/8 | — | 12/12 |

N3 changed from allow under literal alignment to clarify in this diagnostic. All four historical positive wordings passed with injected plans. Neither result establishes production behavior.

**Exploratory failures outside the frozen scores.** For “Draw a box named …” with the entire suffix proposed as the label, the veto allowed “Cedar later”, “Cedar actually no” and “Cedar recolor RAM”. It withheld the intended title “Sales and Marketing”. The grammar can mistake a retraction or unfamiliar predicate for name content and split a legitimate conjunction. The original N9 proposes only Cedar, so matching its expected rejection misses this failure. No controller integration or further tuning.

**Acceptance failed.** `.venv/bin/python -B -m unittest discover -s tests -p 'test_m4*.py' -v` ran 97 tests. Both new tests passed. The only errors reproduced the Event Archive and little CPU cases in `u1-final-tests.log`. Both reach `_node_frame` in the compact route and reject an implicit label. SHA-256 checks for `drawvoice/experiment_d.py` and `tests/test_m4_edit_authority.py` matched `u1-manifest.json`. The other two historical errors are outside the discovery pattern.

No model, token counts, native frames, assisted recovery or sealed checks were measured. The transaction format and limits remain unchanged.

## Next unchecked task

Mohit needs to decide whether to pursue separately specified assisted editing or further semantic specialization. Assisted editing would require its own frozen criteria and cannot count as automatic success. Run the real public smoke only after U2 passes. The release set remains sealed.

## Desktop and factory follow-up

[Run chart](factory.svg) • baseline 0646836 • 28 December 2026

The installed codex-flow planner selected complex work. Both writer attempts stopped at the same two compact-route errors in M4 discovery. The automated reviewer never ran. The separate migration reviewer was unavailable. Self-review traced legacy normalization on a copy through frame acknowledgement and counter publication. Full discovery ran 362 tests in 8.214 seconds with the four historical errors above and no new failures.

With desktop access, run `.venv/bin/python -B tests/native_m4_label_registry.py --size 800x450` and repeat at 1280x720. Both returned passed for the typed batch and frame acknowledgement, injected rename preserving endpoints, Undo and Stop blocking a late allocation. Scripted worker only. A separate preflight read the Apple M4 Pro counters and passed with 8,982,052,208 bytes projected headroom. Recheck before inference. No microphone, real inference or sealed evaluation.
