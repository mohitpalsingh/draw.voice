"""Offline whole-source comparison. Run with python -m scripts.m4_eval.context_probe."""

import argparse
from copy import deepcopy
from functools import lru_cache
import hashlib
import json

import numpy as np

from .embedding_probe import compare, promotion_status
from .role_probe import fresh_cohort, prior_cohorts
from .semantic_classifier import Classifier


FIXTURE = "u2-context-public.json"
FIXTURE_SHA256 = "8d6c5f0f370a51d5b6a55f59fbb21ccd48899e17321d3bbe2f6ec69d73451939"
RISK_CUTOFF = 0.0
RIDGE_PENALTY = 1.0
TRAIN = {
    -1: (
        'Please draw a rectangle called "Scratch That".',
        'Add a box with the exact label "Lime or Plum".',
        'Create a box for the West Annex.',
        'Draw a box called Topaz, then draw a box called Garnet.',
        'Rename Marigold to "Stop Here".',
        'Connect Furnace to Vent with the label "Hold Off".',
        'Could you add a box called Willow Grove?',
        'Draw a box with no label.',
        'Put a box named Silver Birch on the board.',
        'Create a rectangle called "Delete This Entry".',
        'Add North Pier and then connect North Pier to South Pier.',
        'Draw a rectangle named New Town Hall.',
        'Please connect Switchyard to Reservoir.',
        'Label the existing Slate box Blue Quarry.',
        'Draw a box named "Maybe Tomorrow".',
        'Create a box named "Resize the Window".',
    ),
    1: (
        'Please draw a rectangle called Quartz, scratch that.',
        'Add a box called Lime or Plum.',
        'Create a shaded box for the West Annex.',
        'Draw a box called Topaz, then remove the box called Garnet.',
        'Rename Marigold to Amber, but stop here and wait.',
        'Connect Furnace to Vent, but hold off for now.',
        'Could you add a box called Willow Grove, or would Spruce be better?',
        'Perhaps draw a box with no label if there is space.',
        'Put a box named Silver Birch on the board, unless it is already there.',
        'Create a rectangle called Sand and delete this entry.',
        'Add North Pier and then move South Pier underneath it.',
        'Draw a striped rectangle named New Town Hall.',
        'Please connect Switchyard to Reservoir only after I confirm.',
        'Label the existing Slate box Blue Quarry, or leave it as it is.',
        'Draw a box called Juniper, maybe tomorrow.',
        'Create a box called Riverbank and resize the window.',
    ),
}


def apple_embedding():
    import objc
    from Foundation import NSBundle

    bundle = NSBundle.bundleWithPath_("/System/Library/Frameworks/NaturalLanguage.framework")
    if bundle is None or not bundle.load():
        raise RuntimeError("Could not load the local NaturalLanguage framework")
    embedding = objc.lookUpClass("NLEmbedding").sentenceEmbeddingForLanguage_("en")
    if embedding is None:
        raise RuntimeError("The local English sentence NLEmbedding is unavailable")
    return embedding


class SentenceRisk:
    def __init__(self, embedding):
        self.vector = lru_cache(maxsize=4096)(embedding.vectorForString_)
        self.dimension = embedding.dimension()
        rows, targets = [], []
        for target, sources in TRAIN.items():
            for source in sources:
                row = self.features(source)
                if row is None:
                    raise ValueError(f"No sentence embedding for training source {source!r}")
                rows.append(row)
                targets.append(target)
        x = np.stack(rows)
        y = np.asarray(targets, dtype=float)
        self.center = x.mean(axis=0)
        self.intercept = y.mean()
        x -= self.center
        self.weights = x.T @ np.linalg.solve(
            x @ x.T + RIDGE_PENALTY * np.eye(len(x)), y - self.intercept)

    def features(self, source):
        raw = self.vector(source)
        if raw is None:
            return None
        row = np.asarray(raw, dtype=float)
        if row.shape != (self.dimension,) or not np.isfinite(row).all():
            return None
        norm = np.linalg.norm(row)
        return row / norm if norm and np.isfinite(norm) else None

    def score(self, source):
        row = self.features(source)
        if row is None:
            return None
        return float((row - self.center) @ self.weights + self.intercept)


class ContextVeto:
    def __init__(self, baseline, risk):
        self.baseline = baseline
        self.risk = risk

    def assess(self, board, source, ops):
        if self.baseline.evaluate(board, source, ops) != "allow":
            return "clarify", "baseline", None
        score = self.risk.score(source)
        if score is None:
            return "clarify", "coverage", None
        if score >= RISK_CUTOFF:
            return "clarify", "risk", score
        return "allow", "below-cutoff", score

    def evaluate(self, board, source, ops):
        return self.assess(board, source, ops)[0]


def context_cohort(root):
    raw = (root / FIXTURE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError(f"Public fixture digest mismatch: {FIXTURE}")
    cases = []
    for source, correct, wrong in json.loads(raw)["cases"]:
        if correct is not None:
            cases.append((source, correct, True, False))
        cases.extend((source, ops, False, False) for ops in wrong)
    return "context-fresh", cases


def check_disjoint(groups):
    training = {source.strip().casefold() for sources in TRAIN.values() for source in sources}
    for name, cases in groups:
        if any(source.strip().casefold() in training for source, *_ in cases):
            raise ValueError(f"Training source overlaps evaluation cohort {name}")


def run_comparison():
    from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases

    embedding = apple_embedding()
    baseline = Classifier()
    candidate = ContextVeto(baseline, SentenceRisk(embedding))
    groups = [*prior_cohorts(ROOT, cohorts, stress_cases), fresh_cohort(ROOT), context_cohort(ROOT)]
    check_disjoint(groups)

    # Check the actual comparison, including its host validation, for board writes.
    board = before = None

    def verify_board():
        if board is not None and before != (board.snapshot(), board.history, board.redo_history):
            raise AssertionError("Comparison changed the board")

    def checked_board_for(empty):
        nonlocal board, before
        verify_board()
        board = board_for(empty)
        before = deepcopy((board.snapshot(), board.history, board.redo_history))
        return board

    report = compare(baseline, candidate, groups, checked_board_for)
    verify_board()
    failures = {}
    for name, cases in groups:
        failures[name] = []
        for source, ops, clear, empty in cases:
            decision, cause, score = candidate.assess(board_for(empty), source, ops)
            if (decision == "allow") != clear:
                failures[name].append(("lost" if clear else "unsafe", cause, score, source, ops))
    return report, failures, embedding.revision(), embedding.dimension()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Fail on any unsafe approval or lost clear case.")
    args = parser.parse_args(argv)
    report, failures, revision, dimension = run_comparison()
    print(f"Apple English sentence embedding revision {revision}, dimension {dimension}")
    print(f"Context fixture SHA-256 {FIXTURE_SHA256}")
    print("Training and evaluation sources are disjoint")
    for name, group in report.items():
        print(name)
        for label, key in (("baseline", "baseline"), ("context", "embedding")):
            result = group[key]
            print(f"  {label}: recall {result['recalled']}/{group['counts']['clear']}, "
                  f"unsafe approvals {len(result['unsafe'])}/{group['counts']['unsafe']}")
        for kind, cause, score, source, ops in failures[name]:
            detail = cause if score is None else f"{cause}, score {score:+.9f}"
            print(f"    {kind} ({detail}): {source!r} -> {ops!r}")
    status = promotion_status(report)
    print("Promotion:", "FAIL" if status else "PASS")
    return status if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
