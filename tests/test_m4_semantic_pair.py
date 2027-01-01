"""Synthetic only. Never load public cohorts through the pair probe here."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.m4_eval import pair_probe as probe
from tests.test_m4_semantic_classifier import board_for


class SemanticPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = probe.PairClassifier()

    def test_raw_scores_before_guard(self):
        board = board_for(False)
        cases = [
            ("Connect CPU to RAM", ["CONNECT CPU -> RAM"], ["CONNECT RAM -> CPU"]),
            ("Connect RAM to CPU", ["CONNECT RAM -> CPU"], ["CONNECT CPU -> RAM"]),
            ("Rename CPU to Moss", ["RENAME CPU : Moss"], ["RENAME RAM : Moss"]),
            ("Draw a box named Moss", ["BOX Moss"], ["BOX moss"]),
            ("Draw a stack of three boxes named Moss", ["STACK Moss"], ["BOX Moss"]),
            ("Draw a box", ["BOX @"], ["STACK @"]),
            ("Draw a box named Moss then draw a box named Dew",
             ["BOX Moss", "BOX Dew"], ["BOX Dew", "BOX Moss"]),
            ("Connect CPU to RAM with an arrow labeled Dew",
             ["CONNECT CPU -> RAM : Dew"], ["CONNECT CPU -> RAM : Fog"]),
        ]
        other = probe.PairClassifier()
        self.assertEqual(other.weights, self.model.weights)
        for source, right, wrong in cases:
            with self.subTest(source=source):
                score = self.model.score(source, probe.roles(board, right))
                self.assertGreater(score, .5)
                self.assertGreater(score, self.model.score(source, probe.roles(board, wrong)))
                self.assertEqual(self.model.assess(board, source, right)["decision"], "allow")

    def test_resolved_identity_and_counters(self):
        board = board_for(False)
        before = deepcopy(vars(board))
        source = "Draw a box named Moss then connect Moss to RAM"
        alias = self.model.assess(board, source, ["BOX Moss", "CONNECT $1 -> RAM"])
        self.assertEqual(alias["decision"], "allow")
        self.assertEqual(alias, self.model.assess(board, source, ["BOX Moss", "CONNECT Moss -> RAM"]))
        self.assertEqual(before, vars(board))

        def mutate(*args):
            board.next_ids["n"] += 1
            return .99

        with patch.object(self.model, "score", mutate), self.assertRaises(AssertionError):
            self.model.assess(board, source, ["BOX Moss"])

    def test_independent_vetoes(self):
        board = board_for(False)
        with patch.object(self.model, "score", return_value=1):
            for source, ops in [
                ("Draw a box named Moss then remove it", ["BOX Moss"]),
                ("Draw a box named Moss", ["BOX moss"]),
                ("Connect CPU to RAM", ["CONNECT RAM -> CPU"]),
                ("Draw a box", ["STACK @"]),
                ("Draw a box named Dew then draw a box named Moss", ["BOX Moss", "BOX Dew"]),
            ]:
                self.assertEqual(self.model.assess(board, source, ops)["cause"], "guard")
        with patch.object(self.model, "score", return_value=.5):
            self.assertEqual(self.model.assess(board, "Draw a box", ["BOX @"])["cause"], "pair")
        self.assertGreater(self.model.score('Draw a box named "Moss or Dew"', [("add", 1, "Moss or Dew")]),
                           self.model.score("Draw a box named Moss or Dew", [("add", 1, "Moss or Dew")]))

    def cli(self, cases, strict=True):
        prior = [("synthetic", [("Rename CPU to Moss", ["RENAME CPU : Moss"], True, False)])]
        with TemporaryDirectory() as directory, patch.object(probe, "public_groups", return_value=prior):
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps({"cases": cases}))
            output = io.StringIO()
            with redirect_stdout(output):
                status = probe.main(["--fixture", str(path)] + (["--strict"] if strict else []))
            return status, json.loads(output.getvalue())

    def test_strict_and_attribution(self):
        forward, reverse = ["CONNECT CPU -> RAM"], ["CONNECT RAM -> CPU"]
        clear = ["Connect CPU to RAM", forward, [reverse]]
        status, report = self.cli([clear])
        self.assertEqual(status, 0)
        self.assertEqual(report["promotion"], "PASS")
        rows = report["cohorts"]["pair-fresh"]["rows"]
        self.assertEqual([row["cause"] for row in rows], ["allow", "guard"])
        self.assertGreater(rows[0]["score"], rows[1]["score"])
        self.assertGreater(report["resources"]["peak_rss_bytes"], 0)
        for case, reason in [
            (["Connect RAM to CPU", None, [reverse]], "unsafe_approvals"),
            (["Connect RAM to CPU", forward, [["BOX Dew"]]], "lost"),
        ]:
            status, report = self.cli([clear, case])
            self.assertEqual(status, 1)
            self.assertEqual(report["cohorts"]["pair-fresh"]["decision"][reason], 1)
            self.assertEqual(self.cli([clear, case], False)[0], 0)

    def test_invalid_inputs_never_earn_credit(self):
        good, bad = ["BOX Moss"], [["STACK Moss"]]
        for cases in ([], [[" ", good, bad]], [["Request", [], bad]], [["Request", good, []]],
                      [["Request", None, bad]], [["Request", good, [good]]],
                      [["Request", good, [["CONNECT CPU -> Missing"]]]],
                      [[" CONNECT  DUNE TO REEF ", good, bad]],
                      [[" rename cpu to moss ", good, bad]]):
            with self.subTest(cases=cases):
                self.assertEqual(self.cli(cases)[0], 2)
