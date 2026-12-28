import contextlib
import io
import json
import unittest
from unittest.mock import patch

from scripts.m4_eval import role_probe as probe
from scripts.m4_eval.semantic_classifier import TRAIN as BASELINE_TRAIN
from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases


class SemanticRoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoder = probe.SpanEmbedding(probe.apple_embedding())
        cls.baseline = probe.Classifier()
        cls.model = probe.RoleVeto(cls.baseline, cls.encoder)

    def test_frozen_fresh_sources_and_training_are_disjoint(self):
        prior = probe.prior_cohorts(ROOT, cohorts, stress_cases)
        fresh_name, fresh = probe.fresh_cohort(ROOT)
        self.assertEqual(len(fresh), 27)
        self.assertEqual(sum(clear for _, _, clear, _ in fresh), 9)
        old_sources = {text.casefold() for _, cases in prior for text, *_ in cases}
        self.assertTrue(old_sources.isdisjoint(text.casefold() for text, *_ in fresh))
        baseline_training = {span.casefold() for spans in BASELINE_TRAIN.values() for span in spans}
        training = {task: {span.casefold() for spans in classes.values() for span in spans}
                    for task, classes in probe.TRAIN.items()}
        for task, spans in training.items():
            self.assertTrue(spans.isdisjoint(old_sources | baseline_training))
            self.assertEqual(len(spans), sum(map(len, probe.TRAIN[task].values())))
        for group, cases in [*prior, (fresh_name, fresh)]:
            for source, ops, _, empty in cases:
                board = board_for(empty)
                if self.baseline.evaluate(board, source, ops) == "allow":
                    for check in self.model.checks(board, source, ops):
                        with self.subTest(group=group, source=source, check=check):
                            self.assertNotIn(check.text.casefold(), training.get(check.task, ()))

    def test_scores_are_deterministic_and_independent(self):
        repeat = probe.RoleVeto(self.baseline, self.encoder)
        with self.subTest(task="modifier"):
            for span in ("granite", "glossy"):
                self.assertEqual(self.model.risks["modifier"].score(span),
                                 repeat.risks["modifier"].score(span.upper()))
            self.assertLess(self.model.risks["modifier"].score("granite"), probe.RISK_THRESHOLD)
            self.assertGreater(self.model.risks["modifier"].score("glossy"), probe.RISK_THRESHOLD)
        with self.subTest(task="tail"):
            self.assertLess(self.model.risks["tail"].score("stone bridge"), probe.RISK_THRESHOLD)
            self.assertGreater(self.model.risks["tail"].score("abort this"), probe.RISK_THRESHOLD)
            self.assertEqual(self.model.risks["tail"].score("abort this"),
                             repeat.risks["tail"].score("ABORT THIS"))

    def test_existing_and_in_batch_references_skip_scoring_in_bound_roles(self):
        board = board_for(False)
        before = board.snapshot(), list(board.history), list(board.redo_history)
        for source, plan, wrong in (
            ("Connect CPU to RAM", ["CONNECT CPU -> RAM"], ["CONNECT RAM -> CPU"]),
            ('Draw a box called "later" then connect later to RAM',
             ["BOX later", "CONNECT $1 -> RAM"], ["BOX later", "CONNECT RAM -> $1"]),
            ('Rename RAM to "Service Desk" then connect CPU to Service Desk',
             ["RENAME RAM : Service Desk", "CONNECT CPU -> Service Desk"],
             ["RENAME RAM : Service Desk", "CONNECT Service Desk -> CPU"]),
            ('Connect CPU to RAM with an arrow labeled "Jobs" then rename Jobs to "Links"',
             ["CONNECT CPU -> RAM : Jobs", "RENAME $1 : Links"],
             ["CONNECT CPU -> RAM : Jobs", "RENAME RAM : Links"]),
        ):
            with self.subTest(source=source):
                with patch.object(self.encoder, "features", side_effect=AssertionError("scored reference")):
                    self.assertEqual(self.model.evaluate(board, source, plan), "allow")
                    self.assertEqual(self.model.evaluate(board, source, wrong), "clarify")
        self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))

    def test_arrow_caption_allows_an_ordinary_verb_but_vetoes_appended_instruction(self):
        board = board_for(False)
        before = board.snapshot(), list(board.history), list(board.redo_history)
        for caption, expected in (("Cold Reads", "allow"),
                                  ("Cold Reads Halt Everything", "clarify")):
            with self.subTest(caption=caption):
                source = f"Connect CPU to RAM with an arrow labeled {caption}"
                ops = [f"CONNECT CPU -> RAM : {caption}"]
                self.assertEqual(self.baseline.evaluate(board, source, ops), "allow")
                self.assertEqual(self.model.evaluate(board, source, ops), expected)
        self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))

    def test_novel_fields_get_role_specific_checks(self):
        cases = [
            ("Connect CPU to RAM with an arrow labeled Wheat and Rye",
             ["CONNECT CPU -> RAM : Wheat and Rye"], "arrow caption", "tail", "and Rye", False),
            ("Rename RAM to Service Desk then connect CPU to Service Desk",
             ["RENAME RAM : Service Desk", "CONNECT CPU -> Service Desk"],
             "rename destination", "tail", "Desk", False),
            ("Draw a Cedar Grove rectangle", ["BOX Cedar Grove"], "box name", "modifier", "Cedar", False),
            ("Can you put a neat CPU rectangle on the canvas?", ["BOX CPU"],
             "box name", "modifier", "neat", True),
        ]
        for source, ops, role, task, text, empty in cases:
            board = board_for(empty)
            with self.subTest(source=source):
                self.assertEqual(self.baseline.evaluate(board, source, ops), "allow")
                with patch.object(self.model.risks[task], "score", return_value=1) as score:
                    checks = list(self.model.checks(board, source, ops))
                    self.assertIn(probe.Check(role, task, text, 1), checks)
                    score.assert_called_once_with(text)
                    self.assertEqual(self.model.evaluate(board, source, ops), "clarify")

    def test_unknown_novel_name_and_quoted_literal(self):
        board = board_for(True)
        source, ops = "Draw a box named Qzvkrpl", ["BOX Qzvkrpl"]
        self.assertEqual(self.baseline.evaluate(board, source, ops), "allow")
        with patch.object(self.encoder, "features", return_value=None):
            self.assertEqual(list(self.model.checks(board, source, ops)),
                             [probe.Check("box name", "coverage", "Qzvkrpl", None)])
            self.assertEqual(self.model.evaluate(board, source, ops), "clarify")
            self.assertEqual(self.model.evaluate(board, 'Draw a box named "Qzvkrpl"', ops), "allow")

    def test_strict_cli_fails_on_either_error(self):
        cases = [("Draw a box named CPU", ["BOX CPU"], True, True),
                 ("Draw a box named CPU", ["BOX RAM"], False, True)]

        class Decisions:
            def __init__(self, allowed):
                self.allowed = allowed

            def evaluate(self, board, source, ops):
                return "allow" if ops[0] in self.allowed else "clarify"

        for allowed, expected in (({"BOX CPU"}, 0), ({"BOX CPU", "BOX RAM"}, 1), (set(), 1)):
            with self.subTest(allowed=allowed):
                report = probe.compare(Decisions({"BOX CPU", "BOX RAM"}), Decisions(allowed),
                                       [("fixture", cases)], board_for)
                with patch.object(probe, "run_comparison", return_value=(report, {})):
                    for args, status in ((["--strict"], expected), ([], 0)):
                        output = io.StringIO()
                        with contextlib.redirect_stdout(output):
                            self.assertEqual(probe.main(args), status)
                        self.assertIn('"promotion": ' + ('"FAIL"' if expected else '"PASS"'),
                                      output.getvalue())

    def test_public_cli_emits_strict_verdict_and_coverage_diagnostics(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = probe.main(["--strict"])
        report = json.loads(output.getvalue())
        self.assertEqual(status, probe.promotion_status(report["cohorts"]))
        self.assertEqual(report["promotion"], "FAIL" if status else "PASS")
        self.assertIn("role-fresh", report["cohorts"])
        unsafe = [(group, source, ops)
                  for group, cohort in report["cohorts"].items()
                  for source, ops in cohort["embedding"]["unsafe"]]
        self.assertEqual(
            [(row["group"], row["source"], row["ops"]) for row in report["unsafe_details"]],
            unsafe,
        )
        for row in report["unsafe_details"]:
            if row["source"] == "Draw a box named elm rain check":
                self.assertTrue(any(check["task"] == "tail" and check["text"] == "rain check"
                                    and check["score"] < probe.RISK_THRESHOLD
                                    for check in row["checks"]))
        self.assertTrue(report["veto_details"])
        for row in report["veto_details"]:
            self.assertTrue(any(check["score"] is None or check["score"] >= probe.RISK_THRESHOLD
                                for check in row["checks"]))
        for loss in report["old_losses"]:
            for check in loss["rejections"]:
                self.assertIs(type(check["covered_words"]), int)
                self.assertEqual(check["cause"], "scoring" if check["covered_words"] else "coverage")
