# M6 software recheck

Source SHA-256 `e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46` from drawvoice.build_info._source(Path.cwd()) before and after. Local working tree on b5adc45268f5c89eab3c9db80cb3bb567c24664d. No model, window or microphone.

`.venv/bin/python -B -m unittest discover -s tests -v` ran 400 in 14.959s. 394 passed, zero failures. Six opt-in skips follow.

- FullPublicGeometry.test_frozen_graphs_with_exact_directed_captions
- OffscreenGL.test_populated_offscreen_frames_and_grid_cost
- OffscreenGL.test_retina_and_standard_background_and_foreground
- PublicReplay.test_all_public_injected_journeys (matrix run separately below)
- NativeSmokeTest.test_stock_app_public_smoke
- ReflowEvidence.test_actual_public_stripe_injected_reflow_first_attempt

Literal and stack coverage included lowercase ram, the three-card DB stack, directed link approval and one-step Undo. Reflow candidate tests covered manual anchors and stale approvals. A separate in-memory check ran Canvas.file_chosen from app.py with a Controller, test_m2_persistence.fixture() and a disposable file containing truncated JSON `{"nodes":`. The status reported invalid JSON, the snapshot stayed equal and nothing was staged.

## Public structural replay

Reproduce from the project root with the same injected inputs and assertions.

```sh
.venv/bin/python -B - <<'PY'
import sys
sys.path.insert(0, "tests")
from m6_support.scoring import load_corpus, public_matrix
from m6_support.replay import injected_replay
corpus = load_corpus()
cells = list(public_matrix(corpus))
assert len(cells) == len(set(cells)) == 48
turns = 0
for i, (key, variant, channel, size) in enumerate(cells, 1):
    r = injected_replay(corpus[key], variant, channel, size, files=True)
    turns += len(r["score"]["turns"])
    assert not r["failure"] and r["score"]["public_graph_exact"]
    assert all(r["recovery"].values())
    if i % 8 == 0:
        print(i, key, turns)
PY
```

Cumulative cells, design, turns and failures from the run

```
8 youtube 168 0
16 uber 320 0
24 vllm 480 0
32 ray 640 0
40 netflix 792 0
48 stripe 992 0
```

All 48 unique cells passed graph, Save/reopen, SVG and Undo checks. No cells skipped. Native file dialogs remain unqualified.
