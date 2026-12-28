"""Offline U2 witness. Run as python -m scripts.m4_eval.semantic_veto.

Parse source without plan, claims or expected verdict. Compare ordered roles
only after host validation. The witness has no staging or repair capability.
"""
import hashlib
import json
from pathlib import Path
import re

from drawvoice.board import Board
from drawvoice.model_authority import compile_plan


class Unresolved(ValueError):
    pass


def field(value):
    if re.fullmatch(r'"[^"]+"', value):
        return value[1:-1]
    if not re.fullmatch(r"[\w'-]+(?: [\w'-]+)*", value):
        raise Unresolved
    # Competing parse: a name followed by a predicate and its object.
    # Quantified objects need no known predicate. Bare objects do.
    if re.search(r" \w+ (?:all|an?|the|it|one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b"
                 r"| (?:erase|rotate|delete|move|draw|rename|connect|resize|swap) ", value, re.I):
        raise Unresolved
    return value


def clause(source):
    # Delimiters inside quoted fields are opaque.
    atom = r'(?:"[^"]+"|[\w\x27-]+)'
    phrase = rf'{atom}(?: {atom})*'
    pair = re.fullmatch(
        rf'(connect|rename) ({phrase}) to ({phrase}?)(?: with an arrow labeled ({phrase}))?',
        source, re.I)
    if pair:
        verb, left, right, caption = pair.groups()
        if any(re.search(r'\bto\b', part, re.I) for part in (left, right) if '"' not in part):
            raise Unresolved
        if verb.lower() == 'rename':
            if caption:
                raise Unresolved
            return ('rename', field(left), field(right))
        return ('connect', field(left), field(right), field(caption) if caption else None)

    create = re.fullmatch(
        r'(?:draw |put |I\x27d love )?an? (unnamed )?(box|stack of (?:three|3) boxes)'
        r'(?: (?:named|called|with label|labeled) (.+))?', source, re.I)
    if create:
        unnamed, shape, name = create.groups()
        if unnamed and name:
            raise Unresolved
        return ('add', 1 if shape.lower() == 'box' else 3, field(name) if name else None)
    prefix = re.fullmatch(
        r"(?:draw|put|I'd love) an? (?:(?:little|neat) )?(.+?) (?:box|rectangle)"
        r"(?: once, please| on the canvas)?", source, re.I)
    if prefix:
        return ('add', 1, field(prefix[1]))
    raise Unresolved


def witness(text):
    source = re.sub(r'^(?:could|can) you ', '', text.strip(), flags=re.I).removesuffix('?').removesuffix('.')
    parts = ['']
    for i, fragment in enumerate(source.split('"')):
        if i % 2:
            parts[-1] += '"' + fragment + '"'
        else:
            chunks = re.split(r' (?:and|then|or) ', fragment, flags=re.I)
            if re.search(r'\bor\b', fragment, re.I):
                return None
            parts[-1] += chunks[0]
            parts.extend(chunks[1:])
    if source.count('"') % 2 or len(parts) > 8:
        return None
    try:
        return [clause(part) for part in parts]
    except Unresolved:
        return None


def roles(board, statements):
    plan = compile_plan(json.dumps({"v": "plan", "ops": statements}), board)
    names = {k: v["label"] for k, v in (board.nodes | board.edges).items()}
    result = []
    for raw, op in zip(statements, plan.document["ops"], strict=True):
        kind = op["op"]
        ident = op["id"]
        if kind == "add":
            result.append(("add", op["instances"], None if raw.endswith(" @") else op["label"]))
        elif kind == "connect":
            result.append(("connect", names[op["from"]], names[op["to"]],
                           op["label"] if " : " in raw else None))
        elif kind == "label":
            result.append(("rename", names[ident], op["value"]))
        else:
            raise ValueError(kind)
        names[ident] = op.get("label", op.get("value"))
    return result


def evaluate(case):
    board = Board()
    if not case.get("empty"):
        board.apply({"revision": 0, "ops": [
            {"op": "add", "id": "n1", "kind": "box", "label": "CPU"},
            {"op": "add", "id": "n2", "kind": "box", "label": "RAM"}]})
    before = board.snapshot(), list(board.history), list(board.redo_history)
    proposed = roles(board, case["ops"])
    decision = "allow" if witness(case["text"]) == proposed else "clarify"
    if before != (board.snapshot(), board.history, board.redo_history):
        raise AssertionError("veto modified board")
    return decision


if __name__ == "__main__":
    root = Path("docs/evidence/m4/unblock")
    print("candidate", hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    for path in (root / "u2-pairs.json", root / "u2-public-contrast.json"):
        data = path.read_bytes()
        print(path.name, hashlib.sha256(data).hexdigest())
        groups = {}
        for case in json.loads(data)["cases"]:
            expected = case["expected"]
            observed = evaluate(case)
            groups.setdefault((expected, observed), []).append(case["id"])
        for key, ids in groups.items():
            print(*key, len(ids), *ids)

    # Exploratory counterexamples after the freeze. Keep separate from both scores.
    for label, expected in (("Cedar later", "clarify"), ("Cedar actually no", "clarify"),
                            ("Cedar recolor RAM", "clarify"), ("Sales and Marketing", "allow")):
        observed = evaluate({"text": "Draw a box named " + label, "ops": ["BOX " + label]})
        print("exploratory", label, "expected", expected, "observed", observed)
