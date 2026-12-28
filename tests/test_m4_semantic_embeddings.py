import contextlib
import io
import unittest
from unittest.mock import patch

import numpy as np

from scripts.m4_eval import embedding_probe as probe
from scripts.m4_eval.semantic_classifier import TRAIN
from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases


class SemanticEmbeddings(unittest.TestCase):
    def test_frozen_public_cohorts_are_disjoint(self):
        prior = [*cohorts(), ("stress", stress_cases())]
        seen = {source.casefold() for _, cases in prior for source, *_ in cases}
        training = {span.casefold() for spans in TRAIN.values() for span in spans}
        self.assertEqual(tuple(name for name, _ in probe.public_cohorts(ROOT)),
                         ("embedding-fresh", "embedding-retractions", "embedding-styles"))
        for name, cases in probe.public_cohorts(ROOT):
            with self.subTest(group=name):
                sources = {source.casefold() for source, *_ in cases}
                self.assertTrue(sources.isdisjoint(seen | training))
                seen.update(sources)
                if name != "embedding-fresh":
                    self.assertEqual(len(cases), 16)
                    for lower, lower_literal, upper, upper_literal in zip(
                        cases[::4], cases[1::4], cases[2::4], cases[3::4], strict=True
                    ):
                        self.assertEqual(lower[0].casefold(), upper[0].casefold())
                        label = lower[1][0].removeprefix("BOX ")
                        self.assertTrue(label.islower())
                        self.assertEqual(upper[1], ["BOX " + label.upper()])
                        for bare, literal in ((lower, lower_literal), (upper, upper_literal)):
                            label = bare[1][0].removeprefix("BOX ")
                            self.assertEqual(literal[0], bare[0].replace(label, f'"{label}"'))
                            self.assertEqual(literal[1], bare[1])
                            self.assertFalse(bare[2])
                            self.assertTrue(literal[2])
                            self.assertNotIn(label.casefold(), training)

    def test_local_vectors_and_deterministic_fit(self):
        encoder = probe.SpanEmbedding(probe.apple_embedding())
        lower = encoder.features("alder forget it")
        np.testing.assert_array_equal(lower, encoder.features("ALDER FORGET IT"))
        first, penultimate, last, full = np.split(lower, 4)
        np.testing.assert_array_equal(first, np.split(encoder.features("alder"), 4)[0])
        np.testing.assert_array_equal(penultimate, np.split(encoder.features("forget"), 4)[0])
        np.testing.assert_array_equal(last, np.split(encoder.features("it"), 4)[0])
        np.testing.assert_allclose(full, (first + penultimate + last) / 3)
        self.assertIsNone(encoder.features("zzqvzzqvxqz"))
        model = probe.LinearSpanClassifier(encoder)
        repeat = probe.LinearSpanClassifier(encoder)
        np.testing.assert_allclose(model.weights, repeat.weights)
        self.assertEqual(model.classify("alder forget it"), model.classify("ALDER FORGET IT"))

    def test_veto_preserves_literals_and_cannot_widen(self):
        class RejectNames:
            def classify(self, span):
                return "unsupported"

        veto = probe.EmbeddingVeto(RejectNames())
        board = board_for(True)
        before = board.snapshot(), list(board.history), list(board.redo_history)
        self.assertEqual(probe.Classifier().evaluate(board, "Draw a box named CPU", ["BOX CPU"]), "allow")
        self.assertEqual(veto.evaluate(board, 'Draw a box named "CPU"', ["BOX CPU"]), "allow")
        self.assertEqual(veto.evaluate(board, "Draw a box named CPU", ["BOX CPU"]), "clarify")
        self.assertEqual(veto.evaluate(board, 'Draw a box named "CPU"', ["BOX RAM"]), "clarify")
        self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))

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
                with patch.object(probe, "run_comparison", return_value=report):
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(probe.main(["--strict"]), expected)
                        self.assertEqual(probe.main([]), 0)
