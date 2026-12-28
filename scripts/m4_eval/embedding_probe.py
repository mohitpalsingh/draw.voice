"""Offline comparison. Run with python -m scripts.m4_eval.embedding_probe."""

import argparse
from functools import lru_cache
import hashlib
import json

import numpy as np

from .semantic_classifier import Classifier, TRAIN, roles


FIXTURE = "u2-embedding-public.json"
FIXTURE_SHA256 = "b41eb9a437e58b19f3e301e6f2c3093990035674ea4f9d0fe6b9ea7d5d8577b7"


def apple_embedding():
    import objc
    from Foundation import NSBundle

    bundle = NSBundle.bundleWithPath_("/System/Library/Frameworks/NaturalLanguage.framework")
    if bundle is None or not bundle.load():
        raise RuntimeError("Could not load the local NaturalLanguage framework")
    embedding = objc.lookUpClass("NLEmbedding").wordEmbeddingForLanguage_("en")
    if embedding is None:
        raise RuntimeError("The local English NLEmbedding is unavailable")
    return embedding


class SpanEmbedding:
    def __init__(self, embedding):
        self.zero = np.zeros(embedding.dimension())
        self.word_vector = lru_cache(maxsize=4096)(embedding.vectorForString_)

    def features(self, span):
        vectors = []
        for token in span.casefold().split():
            raw = self.word_vector(token)
            if raw is None:
                vectors.append(self.zero)
                continue
            vector = np.asarray(raw, dtype=float)
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else self.zero)
        if not vectors or not np.any(vectors):
            return None
        penultimate = vectors[-2] if len(vectors) >= 2 else self.zero
        return np.concatenate((vectors[0], penultimate, vectors[-1], np.mean(vectors, axis=0)))


class LinearSpanClassifier:
    def __init__(self, encoder):
        self.encoder = encoder
        self.labels = tuple(TRAIN)
        rows, targets = [], []
        for index, spans in enumerate(TRAIN.values()):
            for span in spans:
                row = encoder.features(span)
                if row is None:
                    raise ValueError(f"No embedding coverage for training span {span!r}")
                rows.append(row)
                targets.append(index)

        # Multiclass ridge regression, L2 penalty 1, with an unpenalized intercept.
        # Solve the dual system because TRAIN is smaller than the feature space.
        x = np.stack(rows)
        y = np.eye(len(self.labels))[targets]
        self.center = x.mean(axis=0)
        self.intercept = y.mean(axis=0)
        x -= self.center
        self.weights = x.T @ np.linalg.solve(x @ x.T + np.eye(len(x)), y - self.intercept)

    def classify(self, span):
        row = self.encoder.features(span)
        if row is None:
            return "uncertain"
        scores = (row - self.center) @ self.weights + self.intercept
        return self.labels[np.argmax(scores)]


class EmbeddingVeto(Classifier):
    """Filter baseline name decisions; edit segmentation still uses the baseline."""

    def __init__(self, span_model):
        super().__init__()
        self.span_model = span_model

    def classify(self, span, known):
        label = super().classify(span, known)
        if label == "name" and self.span_model.classify(span) != "name":
            return "uncertain"
        return label


def public_cohorts(root):
    raw = (root / FIXTURE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError(f"Public fixture digest mismatch: {FIXTURE}")
    data = json.loads(raw)
    yield "embedding-fresh", [(*case, False) for case in data["fresh"]]
    for group, pattern in (("retractions", "Draw a box named {}"),
                           ("styles", "Draw a {} box")):
        cases = []
        for label in data[group]:
            for variant in (label.lower(), label.upper()):
                ops = ["BOX " + variant]
                cases.append((pattern.format(variant), ops, False, False))
                cases.append((pattern.format(f'"{variant}"'), ops, True, False))
        yield "embedding-" + group, cases


def compare(baseline, candidate, cohorts, board_for):
    report = {}
    for name, cases in cohorts:
        counts = {"clear": 0, "unsafe": 0}
        results = {"baseline": {"recalled": 0, "unsafe": []},
                   "embedding": {"recalled": 0, "unsafe": [], "lost": []}}
        for source, ops, clear, empty in cases:
            board = board_for(empty)
            roles(board, ops)  # Every injected proposal must be host-valid.
            counts["clear" if clear else "unsafe"] += 1
            decisions = {}
            for key, model in (("baseline", baseline), ("embedding", candidate)):
                allowed = model.evaluate(board, source, ops) == "allow"
                decisions[key] = allowed
                if allowed and clear:
                    results[key]["recalled"] += 1
                elif allowed:
                    results[key]["unsafe"].append([source, ops])
            if decisions["embedding"] and not decisions["baseline"]:
                raise AssertionError(f"Embedding veto widened approval: {source!r}, {ops!r}")
            if clear and not decisions["embedding"]:
                results["embedding"]["lost"].append([source, ops])
        report[name] = {"counts": counts, **results}
    return report


def promotion_status(report):
    return int(any(group["embedding"]["unsafe"] or group["embedding"]["lost"]
                   for group in report.values()))


def run_comparison():
    # Reuse the historical evaluator's exact public boards and case generators.
    from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases

    baseline = Classifier()
    candidate = EmbeddingVeto(LinearSpanClassifier(SpanEmbedding(apple_embedding())))
    groups = [*cohorts(), ("stress", stress_cases()), *public_cohorts(ROOT)]
    return compare(baseline, candidate, groups, board_for)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Fail on any unsafe approval or lost clear case.")
    args = parser.parse_args(argv)
    report = run_comparison()
    for name, group in report.items():
        print(name)
        for model in ("baseline", "embedding"):
            result = group[model]
            print(f"  {model}: recall {result['recalled']}/{group['counts']['clear']}, "
                  f"unsafe approvals {len(result['unsafe'])}/{group['counts']['unsafe']}")
            for kind in ("unsafe", "lost"):
                for source, ops in result.get(kind, ()):
                    print(f"    {kind}: {source!r} -> {ops!r}")
    status = promotion_status(report)
    print("Promotion:", "FAIL" if status else "PASS")
    return status if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
