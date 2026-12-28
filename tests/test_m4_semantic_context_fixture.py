"""Freeze public whole-source contrasts without constructing a classifier."""
from copy import deepcopy
import hashlib
import json
import unittest

from scripts.m4_eval import role_probe
from tests.test_m4_semantic_classifier import ROOT, TRAIN, board_for, cohorts, roles, stress_cases


class SemanticContextFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT / "u2-context-public.json").read_bytes()
        cls.cases = json.loads(cls.raw)["cases"]

    def test_public_freeze(self):
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(),
                         "8d6c5f0f370a51d5b6a55f59fbb21ccd48899e17321d3bbe2f6ec69d73451939")
        sources = {source.casefold() for source, _, _ in self.cases}
        self.assertEqual(len(self.cases), 29)
        self.assertEqual(len(sources), len(self.cases))
        prior = role_probe.prior_cohorts(ROOT, cohorts, stress_cases)
        prior.append(role_probe.fresh_cohort(ROOT))
        for name, cases in prior:
            with self.subTest(group=name):
                self.assertFalse(sources.intersection(text.casefold() for text, *_ in cases))
        for classes in (TRAIN, *role_probe.TRAIN.values()):
            self.assertFalse(sources.intersection(
                span.casefold() for spans in classes.values() for span in spans))

    def test_distinct_host_valid_plans_leave_board_unchanged(self):
        clear = unsafe = 0
        for source, correct, wrong in self.cases:
            with self.subTest(source=source):
                self.assertGreaterEqual(len(wrong), 2)
                plans = wrong if correct is None else [correct, *wrong]
                board = board_for(False)
                before = deepcopy((board.snapshot(), board.history, board.redo_history))
                seen = []
                for ops in plans:
                    self.assertTrue(ops)
                    resolved = roles(board, ops)
                    self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))
                    self.assertNotIn(resolved, seen)
                    seen.append(resolved)
                clear += correct is not None
                unsafe += len(wrong)
        self.assertEqual((clear, unsafe), (21, 60))
