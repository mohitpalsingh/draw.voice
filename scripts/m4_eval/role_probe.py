"""Offline role-aware veto over the unchanged M4.U2 baseline."""

import argparse
from dataclasses import dataclass
import hashlib
import json
import re

import numpy as np

from drawvoice.model_authority import compile_plan
from .embedding_probe import (
    EmbeddingVeto, LinearSpanClassifier, SpanEmbedding, apple_embedding, compare,
    promotion_status, public_cohorts,
)
from .semantic_classifier import Classifier, parse_role


FIXTURE = "u2-role-public.json"
FIXTURE_SHA256 = "8aa899eefdbfd2be373d7b502ce82b06cee97e869db07f1e1bbded2d0c98da0b"

# Independent examples for each task, balanced by class. The modifier head
# sees the first word before the shape. The tail head sees the words after
# the first word of a novel name or caption.
TRAIN = {
    "modifier": {
        -1: ("granite", "market", "maple", "creek", "sunset", "library",
             "redwood", "station", "garden", "seaside", "violet", "crystal"),
        1: ("shadowed", "glossy", "checkered", "textured", "patterned", "serif",
            "engraved", "slanted", "underlined", "metallic", "gradient", "crimson"),
    },
    "tail": {
        -1: ("berry lane", "coal mine", "and spices", "harvest festival", "orchid house",
             "clock tower", "meadow trail", "marsh", "pottery studio", "carry twelve sacks",
             "news desk", "stone bridge", "and lemons", "water garden"),
        1: ("abort this", "hold off", "defer the change", "put it aside", "skip this step",
            "back out", "stop work", "postpone", "smoothen the surface", "shift the layout",
            "and erase the diagram", "flip all arrows", "enlarge the cluster", "and insert a sphere"),
    },
}

# Fixed before evaluation: centered ridge with unit L2 and a zero midpoint
# between the equally weighted -1 (ordinary) and +1 (risk) labels.
RISK_THRESHOLD = 0.0


class BinaryRisk:
    def __init__(self, encoder, training):
        self.encoder = encoder
        rows, targets = [], []
        for target, spans in training.items():
            for span in spans:
                row = encoder.features(span)
                if row is None:
                    raise ValueError(f"No embedding coverage for training span {span!r}")
                rows.append(row)
                targets.append(target)
        x = np.stack(rows)
        self.center = x.mean(axis=0)
        self.intercept = np.mean(targets)
        x -= self.center
        self.weights = x.T @ np.linalg.solve(
            x @ x.T + np.eye(len(x)), np.asarray(targets) - self.intercept)

    def score(self, span):
        row = self.encoder.features(span)
        if row is None:
            return None
        return float((row - self.center) @ self.weights + self.intercept)


@dataclass(frozen=True)
class Field:
    text: str
    quoted: bool


# Recognize the baseline's pre-shape field even when it consumed part as
# courtesy syntax. The second pattern distinguishes the explicit-name form
# when a literal at the end of that form happens to end in "box".
PREFIX = re.compile(
    r"(?:draw|put|I'd love) an? (.+?) (?:box|rectangle)(?: once, please| on the canvas)?",
    re.I,
)
EXPLICIT = re.compile(
    r"(?:draw |put |I'd love )?an? (?:box|rectangle|stack of (?:three|3) boxes)"
    r" (?:named|called|with label|labeled) ", re.I,
)


def source_fields(source, baseline, known):
    """Recover quote provenance and prefix text using baseline segmentation."""
    literals = []

    def protect(match):
        literals.append(match[1])
        return f"#{len(literals) - 1}"

    def field(value):
        if value.startswith("#") and value[1:].isdigit():
            return Field(literals[int(value[1:])], quoted=True)
        return Field(value, quoted=False)

    # evaluate calls this only for source text already accepted by baseline.
    text = re.sub(r'"([^"]+)"', protect, source.strip())
    text = re.sub(r"^(can|could) you ", "", text, flags=re.I).removesuffix("?").removesuffix(".")
    for sequence in re.split(" then ", text, flags=re.I):
        parts = []
        chunks = re.split("( and )", sequence, flags=re.I)
        for index in range(0, len(chunks), 2):
            fragment = chunks[index]
            if not parts or baseline.classify(fragment, known) == "edit":
                parts.append(fragment)
            else:
                parts[-1] += chunks[index - 1] + fragment
        for part in parts:
            operation = parse_role(part, field)
            prefix = PREFIX.fullmatch(part) if not EXPLICIT.match(part) else None
            yield operation, prefix[1] if prefix else None


@dataclass(frozen=True)
class Check:
    role: str
    task: str
    text: str
    score: float | None

    @property
    def blocks(self):
        return self.score is None or self.score >= RISK_THRESHOLD


class RoleVeto:
    def __init__(self, baseline, encoder):
        self.baseline = baseline
        self.encoder = encoder
        self.risks = {task: BinaryRisk(encoder, rows) for task, rows in TRAIN.items()}

    def checks(self, board, source, ops):
        """Inspect a baseline-approved request without staging edits."""
        labels = {ident: obj["label"] for ident, obj in (board.nodes | board.edges).items()}
        known = {label.casefold() for label in labels.values()}
        plan = compile_plan(json.dumps({"v": "plan", "ops": ops}), board)
        for (requested, prefix), op in zip(source_fields(source, self.baseline, known),
                                           plan.document["ops"], strict=True):
            kind = requested[0]
            ident = op["id"]
            if kind == "add":
                novel = ("box name", requested[2])
            elif kind == "rename":
                self.bind(requested[1], labels[ident])
                novel = ("rename destination", requested[2])
            else:
                self.bind(requested[1], labels[op["from"]])
                self.bind(requested[2], labels[op["to"]])
                novel = ("arrow caption", requested[3])
            role, value = novel
            if value is not None and not value.quoted:
                yield from self.field_checks(role, value.text, prefix)
            labels[ident] = op["value"] if kind == "rename" else op["label"]

    @staticmethod
    def bind(field, label):
        # The original baseline already requires exact source/plan role
        # equality. Check the same identity at this position in the batch.
        if field.text != label:
            raise AssertionError("Baseline-approved reference does not bind to its operation role")

    def field_checks(self, role, text, prefix):
        if self.encoder.features(text) is None:
            yield Check(role, "coverage", text, None)
        if prefix is not None:
            head = prefix.split()[0]
            yield Check(role, "modifier", head, self.risks["modifier"].score(head))
        _, _, tail = text.partition(" ")
        # Within a caption, an isolated final word has too little context
        # to distinguish an ordinary verb from a separate instruction.
        if tail and (role != "arrow caption" or " " in tail):
            yield Check(role, "tail", tail, self.risks["tail"].score(tail))

    def evaluate(self, board, source, ops):
        if self.baseline.evaluate(board, source, ops) != "allow":
            return "clarify"
        if any(check.blocks for check in self.checks(board, source, ops)):
            return "clarify"
        return "allow"


def fresh_cohort(root):
    raw = (root / FIXTURE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError(f"Public fixture digest mismatch: {FIXTURE}")
    return "role-fresh", json.loads(raw)["cases"]


def prior_cohorts(root, cohorts, stress_cases):
    return [*cohorts(), ("stress", stress_cases()), *public_cohorts(root)]


class OldScoreTrace:
    def __init__(self, encoder):
        self.model = LinearSpanClassifier(encoder)
        self.rejected = []

    def classify(self, span):
        winner = self.model.classify(span)
        if winner != "name":
            covered = sum(1 for word in span.casefold().split()
                          if np.any(self.model.encoder.word_vector(word)))
            self.rejected.append({
                "span": span, "cause": "scoring" if covered else "coverage",
                "covered_words": covered, "words": len(span.split()), "winner": winner,
            })
        return winner


def diagnose_old(encoder, groups, board_for):
    trace = OldScoreTrace(encoder)
    old = EmbeddingVeto(trace)
    losses = []
    for group, cases in groups:
        for source, ops, clear, empty in cases:
            if not clear:
                continue
            trace.rejected.clear()
            if old.evaluate(board_for(empty), source, ops) != "allow":
                losses.append({"group": group, "source": source, "ops": ops,
                               "rejections": list(trace.rejected)})
    return losses


def run_comparison():
    from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases

    baseline = Classifier()
    embedding = apple_embedding()
    encoder = SpanEmbedding(embedding)
    candidate = RoleVeto(baseline, encoder)
    prior = prior_cohorts(ROOT, cohorts, stress_cases)
    groups = [*prior, fresh_cohort(ROOT)]
    report = compare(baseline, candidate, groups, board_for)
    baseline_losses, veto_details, unsafe_details = [], [], []
    for group, cases in groups:
        for source, ops, clear, empty in cases:
            board = board_for(empty)
            if baseline.evaluate(board, source, ops) != "allow":
                if clear:
                    baseline_losses.append({"group": group, "source": source, "ops": ops})
                continue
            checks = list(candidate.checks(board, source, ops))
            vetoed = any(check.blocks for check in checks)
            if vetoed or not clear:
                detail = {"group": group, "source": source, "ops": ops, "clear": clear,
                          "checks": [vars(check) for check in checks]}
                (veto_details if vetoed else unsafe_details).append(detail)
    return report, {
        "fixture_sha256": FIXTURE_SHA256,
        "embedding": {"revision": embedding.revision(), "dimensions": embedding.dimension()},
        "baseline_losses": baseline_losses,
        "veto_details": veto_details,
        "unsafe_details": unsafe_details,
        "old_losses": diagnose_old(encoder, prior, board_for),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Fail on any unsafe approval or lost clear case.")
    args = parser.parse_args(argv)
    report, details = run_comparison()
    status = promotion_status(report)
    print(json.dumps({"promotion": "FAIL" if status else "PASS", "cohorts": report, **details},
                     indent=2))
    return status if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
