# M6 deleted-test triage and retirement record

2 January 2027 (UTC). `git status --porcelain=v1` against `HEAD`
`b5adc45268f5c89eab3c9db80cb3bb567c24664d` showed 44 deleted paths under
`tests/`. This record triages every one of them against the current working
tree (source fingerprint
`e0a1c9ebc553882d62c4fd3a40ff00f29c97d184582c358099d5aac5321cbf46`).

## Method

- Each deleted file was extracted with `git show HEAD:<path>` into a temporary
  directory and run with `.venv/bin/python -B -X pycache_prefix=/dev/null`
  against the current working tree, one file at a time, with `tests/` on
  `PYTHONPATH` so sibling helpers resolve.
- No production source was edited to make a test pass. Nothing was committed,
  staged or pushed.
- **Restored (1 file, 3 tests):** `tests/test_m3_continuous_wire.py` passed
  3/3 on the current source and is back in the working tree via
  `git checkout HEAD -- tests/test_m3_continuous_wire.py`.
- **Not restored (43 files):** listed below. A failing file is retired only
  because the module or API it imports was deliberately removed from the
  product (the rules-based `drawvoice/baseline.py` interpreter, Experiment D
  `drawvoice/experiment_d.py`, `drawvoice/design_vocabulary.py`, the archived
  `scripts/m3_eval`, `scripts/m4_eval` and M2 scoring scripts, or the retired
  `Controller(whole_turn=...)` / `LocalPlanner(...)` / `app.model_paths` /
  `app.ExactLabelEditor` APIs). The M6 suite covers the shipped contract.
- Default suite after the restore:
  `.venv/bin/python -B -m unittest discover -s tests` → **Ran 403 tests, OK
  (skipped=6)** — 397 passed, 6 opt-in skips. Before the restore it ran 400
  (394 passed, 6 skips).

## Retired test files

| File (removed from `tests/`) | Reason | Superseded by (in `tests/test_m6_*`) |
| --- | --- | --- |
| `tests/test_baseline.py` | Imports `drawvoice.baseline` — the rules-based interpreter no longer ships | `test_m6_literal_stack.py::test_variants_use_the_model_operation_and_literal_without_vocabulary`; `test_m6_semantic_edges.py` |
| `tests/test_m1_contract.py` | Imports `drawvoice.baseline` | `test_m6_semantic_edges.py::test_both_script_orders_speech_and_typed_two_flows_reverse_undo_and_v3`; `test_m6_design_scoring.py` |
| `tests/test_m1_transcript_delivery.py` | Imports `drawvoice.baseline` | `test_m6_supersession.py::test_new_typed_or_voice_draft_fences_inference_and_unacked_frame` |
| `tests/test_m1_transcripts.py` | Imports `drawvoice.baseline` | `test_m6_literal_stack.py`; `test_m6_supersession.py` |
| `tests/test_m1_voice.py` | Imports `drawvoice.baseline` | `test_m6_diagnostics.py::test_dispatch_and_speech_failure_are_distinct_without_content`; `test_m6_native_smoke.py::test_fake_voice_never_opens_a_device` |
| `tests/test_m2_board.py` | Imports `drawvoice.baseline` | `test_m6_identity_workflow.py`; `test_m6_auto_layout.py` |
| `tests/test_m2_corrections.py` | Imports `drawvoice.baseline` | `test_m6_supersession.py` |
| `tests/test_m2_safeguards.py` | Imports `drawvoice.baseline` | `test_m6_supersession.py::test_placement_and_retraction_are_not_silently_absorbed_as_labels`; `test_m6_worker_lease.py` |
| `tests/test_m3_cont_controller.py` | Imports `drawvoice.baseline` | `test_m6_supersession.py`; `test_m6_worker_lease.py::test_revoked_after_stage_or_at_ack_never_publishes` |
| `tests/test_m3_label_first.py` | Imports `drawvoice.baseline` (rules label-first phrasing retired with it) | `test_m6_literal_stack.py::test_variants_use_the_model_operation_and_literal_without_vocabulary` |
| `tests/historical/test_m3_stack_contract.py` | Imports `drawvoice.baseline` | `test_m6_design_scoring.py::test_stack_is_one_node_with_three_cards_not_three_boxes`; `test_m6_literal_stack.py` |
| `tests/historical/test_m3_planner_contract.py` | Imports deleted `scripts.m3_eval.historical_contract` (archived M3 evaluation harness) | `test_m6_literal_stack.py::test_sequence_link_binds_exact_objects_and_requires_approval`; `test_m6_semantic_edges.py` |
| `tests/test_d_independent_channels.py` | Retired `Controller(whole_turn=...)` API (Experiment D lane) | `test_m6_semantic_edges.py::test_both_script_orders_speech_and_typed_two_flows_reverse_undo_and_v3` |
| `tests/test_d_independent_flow.py` | Retired `Controller(whole_turn=...)` API | `test_m6_semantic_edges.py::test_both_script_orders_speech_and_typed_two_flows_reverse_undo_and_v3` |
| `tests/test_experiment_d_router.py` | Retired `Controller(whole_turn=...)` API (Experiment D router) | `test_m6_semantic_edges.py::test_publish_and_receiver_first_consume_are_model_authored_review_only` |
| `tests/test_experiment_d_contract.py` | Imports removed `drawvoice.experiment_d` | `test_m6_design_scoring.py::test_all_public_synthetic_first_attempts` |
| `tests/test_design_vocabulary.py` | Imports removed `drawvoice.design_vocabulary` | `test_m6_literal_stack.py::test_variants_use_the_model_operation_and_literal_without_vocabulary` |
| `tests/test_m4_clarification_controller.py` | Retired `Controller(whole_turn=...)` API | `test_m6_semantic_edges.py::test_no_synthesis_no_review_on_reversed_omitted_modified_or_extra` |
| `tests/test_m4_stateless_caption_restatement.py` | Retired `Controller(whole_turn=...)` API | `test_m6_semantic_edges.py::test_v1_v2_label_like_caption_preserved_and_never_parsed_on_open` |
| `tests/test_m4_edit_authority.py` | Imports removed `drawvoice.experiment_d` | `test_m6_reflow_candidate.py::test_final_worker_fenced_ack_rechecks_exact_target_inside_publish`; `test_m6_worker_lease.py` |
| `tests/test_m4_fixed_api_gateway.py` | Imports removed `drawvoice.experiment_d` | `test_m6_design_scoring.py::test_all_public_synthetic_first_attempts` |
| `tests/test_m4_fixed_hardware_box.py` | Imports removed `drawvoice.experiment_d` | `test_m6_literal_stack.py`; `test_m6_design_scoring.py` |
| `tests/test_m4_known_slot_values.py` | Imports removed `drawvoice.experiment_d` | `test_m6_literal_stack.py::test_variants_use_the_model_operation_and_literal_without_vocabulary` |
| `tests/test_m4_quantity_boundary.py` | Imports removed `drawvoice.experiment_d` | `test_m6_literal_stack.py::test_unsupported_requests_get_no_stage_or_actionable_preview` |
| `tests/test_m4_exact_label_field.py` | Imports removed `drawvoice.app.ExactLabelEditor` | `test_m6_literal_stack.py`; `test_m6_identity_workflow.py::test_rename_cannot_create_a_handle_the_object_cannot_use` |
| `tests/test_m3_app_options.py` | Imports removed `drawvoice.app.model_paths` | `test_m6_build_info.py::test_shared_only_is_never_a_runtime`; `test_m6_diagnostics.py::test_startup_states_are_explicit_before_any_input` |
| `tests/test_m3_planner_transport.py` | Retired 4-argument `LocalPlanner(...)` constructor | `test_m6_routes.py`; `test_m6_auto_layout.py` |
| `tests/test_m3_runtime.py` | Imports deleted `scripts.m3_runtime` | `test_m6_runtime_watchdog.py`; `test_m6_planner_close.py::test_close_waits_until_exact_child_has_reaped` |
| `tests/test_m3_independent_evaluation.py` | Loads deleted `scripts/m3_eval/score.py` and `metrics.py` | `test_m6_design_scoring.py`; `test_m6_injected_replay.py` |
| `tests/test_m2_qa_score.py` | Loads deleted `scripts/score-m2-physical.py` | `test_m6_design_scoring.py::test_all_public_synthetic_first_attempts` |
| `tests/test_entry_cli_drafts.py` | Runs deleted `tests/offline_cli_draft.py`; the rules-based CLI does not ship | No M6 test — the CLI is retired (`docs/COMMANDS.md`: "The native app is the only interface") |
| `tests/test_m4_semantic_classifier.py` | Experiment-only; loads deleted `scripts.m4_eval.semantic_classifier` — retired with module | None — retired with module (`test_m6_semantic_edges.py` covers the shipped contract) |
| `tests/test_m4_semantic_context_fixture.py` | Experiment-only; loads deleted `scripts/m4_eval/context_probe.py` — retired with module | None — retired with module |
| `tests/test_m4_semantic_embeddings.py` | Experiment-only; loads deleted `scripts/m4_eval/embedding_probe.py` — retired with module | None — retired with module |
| `tests/test_m4_semantic_pair.py` | Experiment-only; loads deleted `scripts.m4_eval` probes — retired with module | None — retired with module |
| `tests/test_m4_semantic_roles.py` | Experiment-only; loads deleted `scripts/m4_eval/role_probe.py` — retired with module | None — retired with module |
| `tests/test_m4_semantic_sentence.py` | Experiment-only; loads deleted `scripts/m4_eval/context_probe.py` — retired with module | None — retired with module |
| `tests/test_m4_semantic_veto.py` | Experiment-only; loads deleted `scripts.m4_eval.semantic_veto` — retired with module | None — retired with module |
| `tests/native_d_model_first.py` | Experiment D native driver script, not a unittest module (0 tests collected); depends on retired Experiment D | `test_m6_native_smoke.py`; `test_m6_native_matrix.py` (opt-in state-machine controls) |
| `tests/native_d_semantic_depth.py` | Experiment D native driver script (0 tests collected); depends on retired Experiment D | `test_m6_native_smoke.py` |
| `tests/native_draw_fixtures.py` | M4 Experiment-D fixture helper script (0 tests collected) | `test_m6_native_matrix.py`; fixtures now in `tests/fixtures/m6_legacy/` |
| `tests/native_m4_label_registry.py` | M4-era native registry driver script (0 tests collected) | `tests/test_m4_label_registry.py` (kept) and `test_m6_identity_workflow.py` |
| `tests/offline_cli_draft.py` | Rules-based CLI draft helper (0 tests collected); the CLI does not ship | No M6 test — CLI retired (`docs/COMMANDS.md`) |

## Restored

| File | Result on current source |
| --- | --- |
| `tests/test_m3_continuous_wire.py` | 3/3 passed (`test_fail_closed_for_session_errors_unknown_turn_errors_and_invalid_turn_id`, `test_ptt_does_not_consume_another_turn_after_an_error`, `test_recoverable_turns_do_not_reauthorize_or_close_before_next_final`) — restored with `git checkout HEAD -- tests/test_m3_continuous_wire.py` |
