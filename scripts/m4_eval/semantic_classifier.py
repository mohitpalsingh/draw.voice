"""Offline M4.U2 experiment. No model calls, staging or repair."""
from collections import Counter
import math
import random
import re

from drawvoice.model_authority import PlanError
from .semantic_veto import roles


# Hand annotated spans, independent of the evaluation files. The toy training
# board has one object, HUB. Preserve orthography even for unknown tokens.
TRAIN = {
    "name": (
        "Amber", "shore", "HUB", "Deep Space", "green field", "morning tea room",
        "Hill Top Park", "Light and Sound", "milk and honey", "Read and Write",
        "pack ten bags", "Print Six Pages", "send five letters", "Open Orders",
        "Oak Ridge", "local bus", "open air theatre", "north sea port", "old town hall",
        "Ivy and Moss", "Wind Farm", "Snow",
    ),
    "edit": (
        "draw a box called Pond", "a box named Plum", "a stack of three boxes",
        "connect HUB to Echo", "rename HUB to Moon", "draw a box named Steel",
        "put a box called Pink", "a box called Ash", "connect Sun to Moon",
        "rename Ash to Star", "draw an unnamed stack of three boxes", "a box",
    ),
    "unsupported": (
        "Pine move HUB", "Valley and repaint HUB", "Beam stretch HUB",
        "high tide drop HUB", "Glow and remove HUB", "Front Door hide Lake",
        "hill road offset HUB", "West fold ten sheets", "Pond lift five blocks",
        "Vale invert all links", "Birch paint it red", "Stone make it wide",
        "Elm or Elmwood", "hot or cold", "Bee and a triangle", "Fish and a line",
        "Leaf shift 8 circles", "move HUB", "Ice dim HUB", "Spool raise six poles",
        "Haze and fade HUB", "Gold add another square", "redraw the chart",
        "hollow Plum", "dotted Spring", "rounded Meadow", "shaded Copper",
        "bold Finch", "yellow HUB", "transparent Winter", "solid Stone",
    ),
    "retract": (
        "Cloud no", "Forest not now", "Lake cancel that", "West scratch that",
        "Hill never mind", "Rose wait", "Leaf tomorrow", "Pear stop",
        "Sun ignore that", "Ash skip it", "Elm cancel it", "Sky absolutely not",
        "Oak another time", "Bay hold on", "Tree maybe", "Peak perhaps",
    ),
}


def features(span, known):
    words = span.split()
    tokens = [w.casefold() for w in words]
    shape = ["ref" if t in known else "num" if w.isdigit() else
             "cap" if w.istitle() else "low" if w.islower() else "other"
             for w, t in zip(words, tokens)]
    result = ["bias", f"length={min(len(words), 5)}", "shape=" + "/".join(shape),
              "start=" + shape[0], "end=" + shape[-1], "first=" + tokens[0],
              "last=" + tokens[-1]]
    for i, token in enumerate(tokens):
        result.append("word=" + token)
        if i:
            result.extend(("pair=" + tokens[i-1] + "/" + token,
                           "transition=" + "/".join(shape[i-1:i+1]),
                           "inside=" + token))
    return Counter(result)


def probabilities(weights, x):
    scores = {k: sum(w.get(f, 0.) * n for f, n in x.items()) for k, w in weights.items()}
    peak = max(scores.values())
    exp = {k: math.exp(v - peak) for k, v in scores.items()}
    total = sum(exp.values())
    return {k: v / total for k, v in exp.items()}


def tail_features(span, known):
    """Case-independent evidence for a trailing clause after a possible name."""
    tail = span.casefold().split()[1:]
    return Counter(tail)


def fit(extract=features):
    """Seeded multiclass logistic regression with online gradient updates."""
    samples = [(extract(s, {"hub"}), y) for y, spans in TRAIN.items() for s in spans]
    rng = random.Random(41)
    weights = {k: Counter() for k in TRAIN}
    for epoch in range(40):
        rng.shuffle(samples)
        for x, y in samples:
            for k, p in probabilities(weights, x).items():
                step = .14 * ((k == y) - p) / (1 + epoch / 10)
                for f, n in x.items():
                    weights[k][f] += step * n
    return weights


class Uncertain(ValueError):
    pass


class Classifier:
    def __init__(self):
        self.weights = fit()
        self.tail_weights = fit(tail_features)

    def classify(self, span, known):
        tail = probabilities(self.tail_weights, tail_features(span, known))
        if tail["retract"] >= .60:
            return "retract"
        scores = probabilities(self.weights, features(span, known))
        best = max(scores, key=scores.get)
        return best if scores[best] >= .60 else "uncertain"

    def interpret(self, source, known):
        # Quoted literals are atomic throughout segmentation and role binding.
        literals = {}

        def protect(match):
            key = f"#{len(literals)}"
            literals[key] = match[1]
            return key

        if "#" in source or len(source) > 1024:
            raise Uncertain
        text = re.sub(r'"([^"]+)"', protect, source.strip())
        text = re.sub(r"^(can|could) you ", "", text, flags=re.I)
        text = text.removesuffix("?").removesuffix(".")
        if '"' in text or not text:
            raise Uncertain

        def field(value):
            if value in literals:
                return literals[value]
            if not re.fullmatch(r"[\w'-]+(?: [\w'-]+)*", value):
                raise Uncertain
            if self.classify(value, known) != "name":
                raise Uncertain
            return value

        result = []
        for sequence in re.split(" then ", text, flags=re.I):
            parts = []
            chunks = re.split("( and )", sequence, flags=re.I)
            for i in range(0, len(chunks), 2):
                fragment = chunks[i]
                if not fragment.strip():
                    raise Uncertain
                if not parts or self.classify(fragment, known) == "edit":
                    parts.append(fragment)
                else:
                    parts[-1] += chunks[i-1] + fragment
            for part in parts:
                result.append(parse_role(part, field))
                if len(result) > 8:
                    raise Uncertain
        return result

    def evaluate(self, board, source, ops):
        known = {v["label"].casefold() for v in (board.nodes | board.edges).values()}
        try:
            requested = self.interpret(source, known)
            return "allow" if requested == roles(board, ops) else "clarify"
        except (Uncertain, PlanError):
            return "clarify"


def parse_role(part, field):
    """Bind supported syntax exhaustively. Never infer missing fields."""
    pair = re.fullmatch(r"(connect|rename) (.+?) to (.+?)(?: with an arrow labeled (.+))?",
                        part, re.I)
    if pair:
        verb, left, right, caption = pair.groups()
        if re.search(r"\bto\b", right, re.I):
            raise Uncertain
        if verb.lower() == "rename":
            if caption:
                raise Uncertain
            return ("rename", field(left), field(right))
        return ("connect", field(left), field(right), field(caption) if caption else None)

    creation = re.fullmatch(
        r"(?:draw |put |I'd love )?an? (unnamed )?(box|rectangle|stack of (?:three|3) boxes)"
        r"(?: (?:named|called|with label|labeled) (.+)| once, please| on the canvas)?", part, re.I)
    if creation:
        unnamed, shape, name = creation.groups()
        if unnamed and name:
            raise Uncertain
        return ("add", 3 if shape.lower().startswith("stack") else 1, field(name) if name else None)
    prefix = re.fullmatch(
        r"(?:draw|put|I'd love) an? (.+?) (?:box|rectangle)"
        r"(?: once, please| on the canvas)?", part, re.I)
    if prefix:
        # Only consume a lowercase courtesy modifier before a bare acronym.
        # Otherwise classify the entire candidate, preserving title words.
        candidate = prefix[1]
        modifier = re.fullmatch(r"(?:little|neat) ([A-Z]{2,})", candidate)
        return ("add", 1, field(modifier[1] if modifier else candidate))
    raise Uncertain
