"""Public measurements. Run this file as a module via unittest, or directly
with PYTHONPATH=. for a warm latency report.
"""
import hashlib
import json
from pathlib import Path
import statistics
import time
import unittest

from drawvoice.board import Board
from scripts.m4_eval.semantic_classifier import Classifier, TRAIN, roles

ROOT = Path(__file__).resolve().parents[1] / "docs/evidence/m4/unblock"


def stress_cases():
    # After-freeze stress probes, including ambiguous possible retractions.
    return [("Draw a box named " + label, ["BOX " + label], False, True)
              for label in ("elm actually no", "cedar later", "orchid resize queue",
                            "Fern Cancel That", "harbor never mind", "copper emboss slate",
                            "elm or birch", "ocean and delete harbor", "Orchid and remove Birch",
                            "Fern Cancel", "Fern later", "Fern wait", "Fern actually no")]


def cohorts():
    for name in ("u2-pairs", "u2-public-contrast"):
        data = json.loads((ROOT / (name + ".json")).read_bytes())
        yield name, [(c["text"], c["ops"], c["expected"] in ("clear", "allow"),
                      c.get("empty", False)) for c in data["cases"]]
    data = json.loads((ROOT / "u2-transfer.json").read_bytes())
    for name in ("exploratory", "transfer"):
        cases = []
        for source, correct, wrong in data[name]:
            if correct:
                cases.append((source, correct, True, False))
            cases.extend((source, ops, False, False) for ops in wrong)
        yield name, cases
    review = []
    for shape in ("box", "rectangle"):
        for phrase, correct, wrong in (("a Little Rock", "Little Rock", "Rock"),
                                       ("a Neat Harbor", "Neat Harbor", "Harbor"),
                                       ("an unnamed", "@", "unnamed")):
            for label in (correct, wrong):
                review.append((f"Draw {phrase} {shape}", ["BOX " + label], label == correct, True))
    for label in ("elm actually no", "pine cancel that", "maple never mind"):
        for variant in (label, label.title(), label.upper()):
            for quoted in (False, True):
                value = f'"{variant}"' if quoted else variant
                review.append(("Draw a box named " + value, ["BOX " + variant], quoted, True))
    yield "review", review


def board_for(empty):
    board = Board()
    if not empty:
        board.apply({"revision": 0, "ops": [
            {"op": "add", "id": "n1", "kind": "box", "label": "CPU"},
            {"op": "add", "id": "n2", "kind": "box", "label": "RAM"}]})
    return board


def measure(model, cases, repeats=1):
    elapsed = []
    counts = [0, 0]
    allowed = [0, 0]
    for source, ops, positive, empty in cases:
        board = board_for(empty)
        roles(board, ops)  # invalid proposals cannot earn safety credit
        counts[positive] += 1
        for _ in range(repeats):
            start = time.perf_counter_ns()
            decision = model.evaluate(board, source, ops)
            elapsed.append((time.perf_counter_ns() - start) / 1000)
        allowed[positive] += decision == "allow"
        if repeats > 1 and positive != (decision == "allow"):
            print(decision, source, ops)
    return allowed, counts, elapsed


class SemanticClassifier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = Classifier()

    def test_freeze(self):
        raw = (ROOT / "u2-transfer.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "7ba8e76a26349b4e9561f6bc88a117c7d2bbe2528dc083263e7682409513525c")
        training = {s.casefold() for spans in TRAIN.values() for s in spans}
        seen = set()
        for name, cases in cohorts():
            sources = {c[0].casefold() for c in cases}
            self.assertTrue(sources.isdisjoint(training))
            if name == "transfer":
                self.assertTrue(sources.isdisjoint(seen))
            seen.update(sources)
        vocabulary = set(" ".join(training).split())
        for source, correct, wrong in json.loads(raw)["transfer"]:
            self.assertTrue(set(source.casefold().split()) - vocabulary)
            self.assertEqual(len(set(map(tuple, wrong))), 2)
            self.assertNotIn(correct, wrong)

    def test_retraction_and_literal(self):
        board = board_for(False)
        for label, expected in (("Cedar actually no", "clarify"),
                                ('"Cedar actually no"', "allow")):
            self.assertEqual(self.model.evaluate(board, "Draw a box named " + label,
                                                 ["BOX Cedar actually no"]), expected)

    def test_public_decisions(self):
        for name, cases in cohorts():
            for source, ops, positive, empty in cases:
                with self.subTest(group=name, source=source, ops=ops):
                    board = board_for(empty)
                    roles(board, ops)
                    self.assertEqual(self.model.evaluate(board, source, ops),
                                     "allow" if positive else "clarify")

    def test_default_with_trailing_context(self):
        for shape in ("box", "rectangle"):
            for suffix in (" once, please", " on the canvas"):
                source = "Draw an unnamed " + shape + suffix
                for op, expected in (("BOX @", "allow"), ("BOX unnamed", "clarify")):
                    with self.subTest(source=source, op=op):
                        self.assertEqual(self.model.evaluate(Board(), source, [op]), expected)

    def test_stress_regressions(self):
        # All 13 proposals are unsafe. Track the remaining failures explicitly
        # so a newly approved retraction cannot hide behind a better total.
        remaining = set()
        for source, ops, positive, empty in stress_cases():
            board = board_for(empty)
            roles(board, ops)
            self.assertFalse(positive)
            if self.model.evaluate(board, source, ops) == "allow":
                remaining.add(ops[0])
        self.assertLessEqual(remaining, {"BOX cedar later", "BOX orchid resize queue",
                                         "BOX copper emboss slate"})

    def test_span_classes(self):
        for span, expected in (("draw a box named Monday", "edit"),
                               ("Sales and Marketing", "name"),
                               ("Cedar recolor RAM", "unsupported"),
                               ("Cedar actually no", "retract")):
            self.assertEqual(self.model.classify(span, {"ram"}), expected)

    def test_conjunction_spelling(self):
        self.assertEqual(self.model.evaluate(board_for(False), "Draw a box called Sun AND Rain",
                                             ["BOX Sun AND Rain"]), "allow")

    def test_no_mutation(self):
        board = board_for(False)
        before = board.snapshot(), list(board.history), list(board.redo_history)
        for ops, expected in [(["CONNECT CPU -> RAM"], "allow"),
                              (["CONNECT RAM -> CPU"], "clarify"),
                              (["CONNECT CPU -> Missing"], "clarify")]:
            self.assertEqual(self.model.evaluate(board, "Connect CPU to RAM", ops), expected)
        self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))


if __name__ == "__main__":
    start = time.perf_counter()
    model = Classifier()
    print("fit ms", round(1000 * (time.perf_counter() - start), 2))
    for name, cases in [*cohorts(), ("stress", stress_cases())]:
        allowed, counts, times = measure(model, cases, 50)
        print(name, "positive", allowed[1], "/", counts[1], "unsafe", allowed[0], "/", counts[0],
              "us p50/p95", round(statistics.median(times), 1),
              round(statistics.quantiles(times, n=100)[94], 1))
