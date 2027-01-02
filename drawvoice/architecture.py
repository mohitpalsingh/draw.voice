"""Public Describe slice. Check model-authored effects; never stage or generate them."""
from dataclasses import dataclass
import json
import re

from . import label_registry


# Deliberately finite pilot vocabulary for bare spoken endpoint names. Do not
# hydrate this from free prose, arbitrary existing names, or model suggestions.
PILOT_NAMES = (
    "API Gateway", "Inventory Service", "OpenGL", "Gateway", "Cache", "Queue",
    "Redis", "Database", "Load Balancer", "Reverse Proxy", "DNS Resolver",
    "Web Server", "Event Bus", "Message Queue", "Worker Pool", "Object Storage",
    "CPU", "RAM",
)
_PILOT_KEYS = frozenset(label_registry.key(name) for name in PILOT_NAMES)


SYSTEM = """Output compact JSON for the full description. Labels are data. A directed statement IS a drawing request. Use exact names from visible_labels, never recreate them.
One link, both names visible: only CONNECT, no caption.
Oak sends requests to Pine. => {"v":"plan","ops":["CONNECT Oak -> Pine"]}
Pine receives requests from Oak. => {"v":"plan","ops":["CONNECT Oak -> Pine"]}
Routes and forwards also use CONNECT. Speculation, quotes, negation or ambiguity: {"v":"clarify","ops":[]}. Unrelated: {"v":"none","ops":[]}.
Only for missing glossary names emit BOX first ($1,$2). Two links: path order; if two new boxes, reference existing by @N (visible_labels position, 1-based).""" + "\nPilot endpoint glossary: " + ", ".join(PILOT_NAMES) + "."

# Complete positive fixtures, not a general conversational or command parser.
_NAME = r"[A-Za-z][A-Za-z0-9]*(?: [A-Za-z0-9]+)*"
_FLAGS = re.IGNORECASE | re.ASCII
_INTRO = re.compile(rf"The system includes ({_NAME}) and ({_NAME})", _FLAGS)
_FORWARD = re.compile(rf"({_NAME}) (?:sends|forwards|routes) requests to ({_NAME})", _FLAGS)
_RECEIVE = re.compile(rf"({_NAME}) receives requests from ({_NAME})", _FLAGS)
_RESERVED = frozenset("""
a an the and or but sends forwards routes receives requests from to includes
not no maybe instead perhaps possibly might could would should actually if
either whether suppose supposing assume assuming imagine pretend hypothetical
i me my mine you your yours he him his she her hers it its we us our ours
they them their theirs this that these those here there anyone anybody
someone somebody everyone everybody anything something nothing everything
one another other same former latter previous next first second last
""".split())
_COMMAND_PREFIXES = frozenset("draw add create connect rename label make".split())


@dataclass(frozen=True)
class Proposal:
    """Identity (not text comparison) binds a click to this exact immutable review."""
    inference: object
    expires: float
    document: str
    rows: tuple[str, ...]
    reflow: object | None = None  # immutable host-only approved-placement plan
    present_by: float | None = None  # first actual paint, inside the original turn budget
    reflow_base_state_sha: str | None = None  # exact full state when the plan was made


def _literal_name(name):
    parts = name.lower().split()
    return (0 < len(name) <= 24 and _NAME_RE.fullmatch(name) is not None
            and parts[0] not in _COMMAND_PREFIXES and not (_RESERVED & set(parts)))


_NAME_RE = re.compile(_NAME)


def _direction(sentence):
    forward = _FORWARD.fullmatch(sentence)
    if forward:
        return forward.groups()
    received = _RECEIVE.fullmatch(sentence)
    if received:
        target, source = received.groups()
        return source, target
    return None


def _pilot_name(name):
    return label_registry.key(name) in _PILOT_KEYS


def _existing_endpoint(name):
    # A sequential link can reuse any supported technical box already
    # acknowledged on this board. This never authorizes a new label.
    from .commands_authority import _M4_KEYS
    return _pilot_name(name) or label_registry.key(name) in _M4_KEYS


def description_witness(text, *, eligible=_literal_name):
    """Return the source's literal endpoint mentions for *comparison only*.

    Describe uses the positive pilot endpoint predicate. The default predicate
    is retained only to avoid changing the predecessor's Commands veto. No
    output is sent to the model or eligible to stage a board.
    Reject the complete utterance unless every clause is either the optional
    declaration of both endpoints or the one explicitly directed request edge.
    """
    line = text.strip().removesuffix(".")
    lines = re.split(r"\. +", line)
    if not 1 <= len(lines) <= 3:
        return None
    names = [[], []]
    intro = _INTRO.fullmatch(lines[0])
    if intro:
        lines = lines[1:]
    if not 1 <= len(lines) <= 2:
        return None
    for line in lines:
        pair = _direction(line)
        if pair is None or not all(map(eligible, pair)):
            return None
        for index, mention in enumerate(pair):
            if names[index] and label_registry.key(mention) != label_registry.key(names[index][0]):
                return None
            names[index].append(mention)
    if label_registry.key(names[0][0]) == label_registry.key(names[1][0]):
        return None
    if intro:
        keys = tuple(label_registry.key(column[0]) for column in names)
        intro_names = intro.groups()
        if not all(map(eligible, intro_names)) or set(map(label_registry.key, intro_names)) != set(keys):
            return None
        for name in intro_names:
            names[keys.index(label_registry.key(name))].append(name)
    return tuple(tuple(column) for column in names)


def _exact_acknowledged_single_link(decision, board, transcript):
    """Veto-only extension for an already-ACKed, literal one-link request.

    Existing namespace uniqueness, complete source relation, both directed
    model operands, and exact visible spellings must agree on the same board.
    No glossary expansion, new node, prefix resolution, or new operation.
    """
    ops = decision.document["ops"]
    if (len(ops) != 1 or ops[0]["op"] != "connect"
            or ops[0]["heads"] != "end"):
        return None
    names = _direction(transcript.strip().removesuffix("."))
    if (names is None or not all(map(_literal_name, names))
            or decision.canonical_text != f"CONNECT {names[0]} -> {names[1]}"):
        return None
    registry = (*board.nodes.values(), *board.edges.values())
    for ident, name in zip((ops[0]["from"], ops[0]["to"]), names):
        node = board.nodes.get(ident)
        key = label_registry.key(name)
        if (node is None or node.get("kind") != "box" or node.get("instances") != 1
                or node["label"] != name
                or sum(label_registry.key(o["label"]) == key for o in registry) != 1):
            return None
    return names


def review_payload(decision, board, transcript):
    """Veto-only witness matched against operations authored by Gemma."""
    ops = decision.document["ops"]
    if sum(op["op"] == "connect" for op in ops) == 2:
        return _review_chain(decision, board, transcript)
    if (not 1 <= len(ops) <= 2 or ops[-1]["op"] != "connect" or
            any(op["op"] != "add" or op["kind"] != "box" or op["instances"] != 1
                for op in ops[:-1])):
        return None
    statements = decision.canonical_text.split("\n")
    if any(s == "BOX @" for s in statements) or " : " in statements[-1]:
        return None
    edge = ops[-1]
    endpoints = edge["from"], edge["to"]
    if edge["heads"] != "end" or any(op["id"] not in endpoints for op in ops[:-1]):
        return None
    eligible = _existing_endpoint
    names = description_witness(transcript, eligible=eligible)
    if names is None:
        # Only a genuine single CONNECT from Gemma may reuse verbatim ACKed
        # existing labels outside the finite pilot. The narrow old glossary
        # path for new nodes, repeated facts and chains remains unchanged.
        exact = _exact_acknowledged_single_link(decision, board, transcript)
        if exact is None:
            return None
        rows = tuple(f"Existing box: {name}" for name in exact)
        return (json.dumps(decision.document, ensure_ascii=False, separators=(",",":")),
                rows + (f"{edge['label']}: {exact[0]} → {exact[1]}",))
    created = {op["id"]: op["label"] for op in ops[:-1]}
    labels = []
    for ident, mentions in zip(endpoints, names):
        if ident in created:
            name = created[ident]
            if not _pilot_name(name) or any(mention != name for mention in mentions):
                return None
        else:
            node = board.nodes.get(ident)
            if node is None or node.get("kind") != "box" or node.get("instances") != 1:
                return None
            name = node["label"]
            if not eligible(name) or any(label_registry.key(mention) != label_registry.key(name)
                                            for mention in mentions):
                return None
        labels.append(name)
    # Display the compiled transaction; never let host-rendered text stand in
    # for a separate, model-free edit. Auto-names only, no custom captions.
    rows = tuple(f"{'New' if k in created else 'Existing'} box: {name}" for k,name in zip(endpoints,labels))
    return (json.dumps(decision.document, ensure_ascii=False, separators=(",",":")),
            rows + (f"{edge['label']}: {labels[0]} → {labels[1]}",))


_CHAIN_INTRO = re.compile(
    rf"The system includes ({_NAME}), ({_NAME})(?:,)? and ({_NAME})", _FLAGS,
)


def _chain_witness(transcript):
    """Full-source positive witness: a three-name declaration and two linked facts."""
    sentences = re.split(r"\. +", transcript.strip().removesuffix("."))
    if len(sentences) != 3:
        return None
    declaration = _CHAIN_INTRO.fullmatch(sentences[0])
    upstream = _direction(sentences[1])
    downstream = _direction(sentences[2])
    if declaration is None or upstream is None or downstream is None:
        return None
    first, middle = upstream
    repeated, last = downstream
    keys = tuple(map(label_registry.key, (first, middle, last)))
    declared = declaration.groups()
    if (label_registry.key(repeated) != keys[1] or len(set(keys)) != 3
            or set(map(label_registry.key, declared)) != set(keys)
            or not all(map(_pilot_name, (*declared, first, middle, repeated, last)))):
        return None
    named = {label_registry.key(name): name for name in declared}
    return ((first, named[keys[0]]), (middle, repeated, named[keys[1]]), (last, named[keys[2]]))


def _review_chain(decision, board, transcript):
    """Project a model-authored whole chain for read-only review; no Board.stage."""
    mentions = _chain_witness(transcript)
    ops = decision.document["ops"]
    if mentions is None or not 2 <= len(ops) <= 4:
        return None
    nodes, arrows = ops[:-2], ops[-2:]
    if (any(op["op"] != "add" or op["kind"] != "box" or op["instances"] != 1 for op in nodes)
            or any(op["op"] != "connect" or op["heads"] != "end" for op in arrows)):
        return None
    wire = decision.canonical_text.split("\n")
    if any(line == "BOX @" for line in wire) or any(" : " in line for line in wire[-2:]):
        return None
    upstream, downstream = arrows
    path = upstream["from"], upstream["to"], downstream["to"]
    if len(set(path)) != 3 or upstream["to"] != downstream["from"]:
        return None
    new = {op["id"]: op["label"] for op in nodes}
    # Exact ordered chain, no unrelated creation, no omitted or reversed link.
    if tuple(new) != tuple(ident for ident in path if ident in new):
        return None
    names = []
    for ident, said in zip(path, mentions):
        if ident in new:
            name = new[ident]
            if any(uttered != name for uttered in said):
                return None
        else:
            node = board.nodes.get(ident)
            if node is None or node.get("kind") != "box" or node.get("instances") != 1:
                return None
            name = node["label"]
            key = label_registry.key(name)
            if (not _pilot_name(name) or any(label_registry.key(uttered) != key for uttered in said)
                    or sum(label_registry.key(o["label"]) == key for o in
                           (*board.nodes.values(), *board.edges.values())) != 1):
                return None
        names.append(name)
    # Three rows in the existing fixed panel. No hidden operations or truncation;
    # character length is an admission bound, not a native legibility claim.
    summary = "; ".join(prefix + ", ".join(name for ident,name in zip(path,names)
                                           if (ident in new) == is_new)
                        for prefix,is_new in (("Keep ",False),("Add ",True))
                        if any((ident in new) == is_new for ident in path))
    rows = (summary, f"{upstream['label']}: {names[0]} → {names[1]}",
            f"{downstream['label']}: {names[1]} → {names[2]}")
    if any(len(row) > 65 for row in rows):
        return None
    return json.dumps(decision.document, ensure_ascii=False, separators=(",",":")), rows


CHAIN_HANDLE_ERROR = "chain-handle"
_HANDLE_CONNECT = re.compile(r"CONNECT (@[1-9][0-9]?|\$[12]) -> (@[1-9][0-9]?|\$[12])", re.ASCII)


def compile_describe_response(raw, board, transcript, visible_labels):
    """Opt-in Describe codec, before the normal full-effect verifier.

    Existing handles are 1-based in the already frozen visible_labels list.
    Resolve only the model's emitted operands; never repair, fill in, choose a
    name/edge from the transcript, or stage a transaction. One-link literal and
    exact four-row handle shapes are disjoint, with no chain fallback.
    """
    from .board import Rejected, decode
    from .model_authority import MAX_REPLY_BYTES, PlanError, compile_plan

    if type(raw) is not str:
        raise PlanError("invalid-reply-size")
    try:
        size = len(raw.encode("utf-8"))
    except UnicodeError:
        raise PlanError("invalid-reply-size") from None
    if size > MAX_REPLY_BYTES:
        raise PlanError("invalid-reply-size")
    try:
        packet = decode(raw)
    except (ValueError, TypeError, UnicodeError):
        raise PlanError("invalid-json") from None
    if set(packet) != {"v", "ops"} or type(packet["v"]) is not str or type(packet["ops"]) is not list:
        raise PlanError("invalid-envelope")
    if packet["v"] != "plan":
        return compile_plan(raw, board)  # existing empty clarify/none validation

    statements = packet["ops"]
    mentions = _chain_witness(transcript)
    if mentions is None and len(statements) <= 2 and sum(
            type(line) is str and line.startswith("CONNECT ") for line in statements) < 2:
        return compile_plan(raw, board)  # single-link literal lane only

    if mentions is None:
        raise PlanError("unsupported-transaction")

    candidates = tuple(board.nodes.items())
    if tuple(node["label"] for _, node in candidates) != tuple(visible_labels):
        raise Rejected("Stale Describe visible label order.")

    # The acknowledged node namespace and whole-source witness, never the
    # model's attempted wire shape, select a disjoint decoding lane.
    occupied = {}
    for _, node in candidates:
        occupied.setdefault(label_registry.key(node["label"]), []).append(node)
    for edge in board.edges.values():
        occupied.setdefault(label_registry.key(edge["label"]), []).append(None)
    existing = 0
    for column in mentions:
        matching = occupied.get(label_registry.key(column[0]), ())
        if len(matching) > 1:
            raise PlanError("ambiguous-reference")
        if matching:
            node = matching[0]
            if node is None or node.get("kind") != "box" or node.get("instances") != 1:
                raise PlanError("unsupported-transaction")
            existing += 1

    if existing == 0:
        raise PlanError("unsupported-transaction")
    if existing >= 2:
        if len(statements) != 5 - existing:
            raise PlanError("invalid-operation-count")
        return compile_plan(raw, board)  # previous literal chain grammar; @N is invalid here

    def need(ok, op=None):
        if not ok:
            raise PlanError(CHAIN_HANDLE_ERROR, op)

    need(len(statements) == 4)
    for i, line in enumerate(statements[:2], 1):
        need(type(line) is str and line.startswith("BOX ") and _literal_name(line[4:])
             and _pilot_name(line[4:]), i)

    pairs = []
    for i, line in enumerate(statements[2:], 3):
        match = _HANDLE_CONNECT.fullmatch(line) if type(line) is str else None
        need(match is not None, i)
        pairs.append(match.groups())
    first, middle = pairs[0]
    second, last = pairs[1]
    path = first, middle, last
    need(middle == second and len(set(path)) == 3
         and tuple(s for s in path if s.startswith("$")) == ("$1", "$2"))

    old = next(s for s in path if s.startswith("@"))
    slot = int(old[1:]) - 1
    need(0 <= slot < len(candidates))
    ident, node = candidates[slot]
    label = node["label"]
    key = label_registry.key(label)
    need(node.get("kind") == "box" and node.get("instances") == 1
         and _literal_name(label) and _pilot_name(label)
         and sum(label_registry.key(o["label"]) == key
                 for o in (*board.nodes.values(), *board.edges.values())) == 1)

    canonical = list(statements[:2])
    for pair in pairs:
        source, target = (label if ref == old else ref for ref in pair)
        canonical.append(f"CONNECT {source} -> {target}")
    plan = compile_plan(json.dumps({"v": "plan", "ops": canonical},
                                   ensure_ascii=False, separators=(",", ":")), board)
    create1, create2, edge1, edge2 = plan.document["ops"]
    ids = {old: ident, "$1": create1["id"], "$2": create2["id"]}
    for pair, edge in zip(pairs, (edge1, edge2)):
        need((edge["from"], edge["to"]) == tuple(ids[role] for role in pair))
    return plan
