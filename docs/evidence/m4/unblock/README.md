# M4 unblock developer receipt (28 December 2026)

| Gate | Result |
|---|---|
| U0 | Complete. Source/test archive, hashes (including sealed inputs without opening them), and full baseline retained. |
| U1 | Registry incorporated in whole-turn candidate. 8/8 new public software checks; 356/360 full tests, same four compact-route errors. Native fixture harness created but no window verdict. |
| U2 | Literal-source alignment diagnostic rejected. 8/8 positive claims accepted and only 4/12 adverse claims blocked. Eight incorrect claims would pass; no production integration. |
| U3 | Native synthetic fixture launch aborted (800×450 retry exit 134). Model admission denied host memory counters. Real public smoke harness prepared; no model or frame pass. |
| U4 | Held. No sealed inputs opened, no independent promotion. |

## Artifacts and commands

- `u0-source.tar.gz`, `u0-manifest.json` and `u0-tests.log` preserve the original source and baseline (352 cases, four known errors). Historical test expectations are recoverable from the archive. The two intended contract changes in tests are the new persistence version and label-addressed rename/duplicate rejection.
- `u1-manifest.json`, `u1-final-tests.log`: updated source hashes and 360-case rerun. The four legacy cases are not silently skipped. The current default still needs independent real-model evidence on those exact commands.
- `u2-public-contrast.json`, `u2-source-alignment-result.json`: twenty public hand-authored plan/claim probes. Run from repository root with `.venv/bin/python -B scripts/m4_eval/source_evidence.py --fixture docs/evidence/m4/unblock/u2-public-contrast.json --out /tmp/dv-u2-new.json`. Source-alignment is merely a falsified preliminary check of Candidate A, not the full role/span verifier. It did not prevent swallowed operations, omitted clauses, wrong shape/count or reversed direction. No board was published.
- `u1-native-*.log`: fake-model hidden native launch attempts. Font cache permissions were initially denied; a retry with writable temporary caches still aborted before a verdict.
- `u3-preflight.json`, `u3-native-public-preflight.json`: model guard denied permission to read host counters. No weights loaded or worker started. Do not relax admission checks.
- `tests/native_m4_label_registry.py` tests typed and synthetic-final native ACK, identity and Stop without using the model. `scripts/m4_eval/native_public.py` prepares a separate public typed/injected-final real-model smoke. After a material U2 candidate passes and access is restored, run the native smoke with `--size 800x450 --out /tmp/dv-m4-public-800.json` and again at 1280×720. It uses actual local inference and synthetic final transcripts, not physical speech. The runner itself is unverified past its preflight in this session.

## Next unchecked task

Have an independent reviewer freeze a fresh contrast for a complete material-role verifier (action type, label boundaries, counts, direction, unhandled edits and retraction). Compare a genuinely independent semantic witness against the model-authored plan, without giving the witness authority to rewrite the plan. Do not treat source substrings or agreement between two prompts of the same model as proof. If an appropriate local verifier is unavailable or misses this gate, retain M4 hold and request a product decision about explicit assisted editing versus further specialization. Separately rerun the U1 native fixture on a normal desktop with writable temporary cache, then run the real public smoke only after U2 passes. The release set remains sealed.
