"""Detached positive automatic Commands and limited review-only Commands trial."""
import json
import re

from . import label_registry

# Exact labels from the SHA-256 verified accepted M4 domain-boxes-v1 corpus.
M4_LABELS = (
    'CPU',
    'RAM',
    'API Gateway',
    'Load Balancer',
    'Reverse Proxy',
    'Web Server',
    'Cache',
    'Database',
    'Event Bus',
    'Message Queue',
    'Worker Pool',
    'Scheduler',
    'Job Queue',
    'Event Archive',
    'Identity Service',
    'Read Replica',
    'Primary Database',
    'Object Storage',
    'File System',
    'Rate Limiter',
    'Circuit Breaker',
    'Service Registry',
    'DNS Resolver',
    'Edge Router',
    'Network Switch',
    'Firewall',
    'Container',
    'Pod',
    'Virtual Machine',
    'Thread Pool',
    'Request Handler',
    'Transaction Log',
    'Data Pipeline',
    'Stream Processor',
    'Search Index',
    'Metrics Collector',
    'Trace Collector',
    'Parser',
    'Compiler',
    'Hash Map',
    'Binary Tree',
    'Graph',
    'Stack',
    'Heap',
    'Memory Allocator',
    'Vector',
    'Matrix',
    'Scalar',
    'Derivative',
    'Integral',
    'Gradient',
    'Tensor',
    'Probability',
    'Mean',
    'Variance',
    'Eigenvalue',
    'Force',
    'Mass',
    'Velocity',
    'Acceleration',
    'Momentum',
    'Energy',
    'Gravity',
    'Electric Field',
    'Magnetic Field',
    'Frequency',
    'Wavelength',
)

_NAME = r"[A-Za-z][A-Za-z0-9]*(?: [A-Za-z0-9]+)*"
_NAME_FORM = re.compile(_NAME)
_NAMED = re.compile(
    rf"(?:(?i:The system includes) (?P<context>{_NAME})\. +)?"
    rf"(?i:Draw|Create|Add)(?i: a box (?:labeled|labelled|named|called)) (?P<label>{_NAME})\.?"
)
_UNNAMED = re.compile(r"(?i:(?:Draw|Create|Add) a box)\.?")
_LINK = re.compile(rf"(?i:Connect) ({_NAME}) (?i:to) ({_NAME})\.?")
_M4_KEYS = frozenset(label_registry.key(name) for name in M4_LABELS)

_DEFAULT_PLAIN_BOX = re.compile(r"Box(?: [1-9][0-9]{0,8})?")

# New automatic names require a closed literal in a trusted typed turn.
# Nothing inside the delimiters may function as an instruction.
_DELIMITED = re.compile(
    rf'(?i:Draw|Create|Add)(?i: a box (?:labeled|labelled|named|called)) "(?P<label>{_NAME})"\.?'
)
# These are refusal cues, not an intent parser. They never produce a name or
# a plan. ASR punctuation is not authority: even a quoted voice label is only
# reviewable, and apparent clauses inside apparent quotes still cause refusal.
_SPOKEN_TAIL = frozenset("""
and or nor but then also plus next after before simultaneously except
unless until if else when while where whether which who whose what wherein
assuming suppose supposing imagine pretend maybe perhaps possibly not no
with without for from to in on at under over above below beside near around
between behind inside outside into onto within via using by
is are was were be being been has have had having contains containing includes
including that this these those you your it its he she they them we our my
their me such there here doing do does done want wants need needs require requires
could should would must can otherwise
draw drawing create creating add adding connect connecting send sends forward
forwards route routes receive receives rename renaming label labeled labelled
named called delete deleting remove removing clear clearing undo redo stop
export save open apply approve approved approval confirm confirmation normalize
change edit copy move position place duplicate duplicates clone instance instances
replica replicas replication inspect review check list show explain tell print
render rotate scale split merge replace swap highlight erase outline make put
command commands instruction instructions execute run starting start end quote
quoted unquote left right top bottom center middle
wide width high height tall long length deep depth thick thin larger smaller
big little small size sized pixels pixel px scalable horizontal vertical
bold italic dashed dotted solid rounded rectangular triangular circular
color colour red blue green black white yellow fill stroke border
one two three four five six seven eight nine ten single double triple each
""".split())
_NUMERIC_TAIL = re.compile(r"[0-9]|[wh][0-9]+$", re.IGNORECASE)


def _known_existing_box(board, ident):
    """Resolve no name: check the model-selected box and uniqueness only."""
    node = board.nodes.get(ident)
    if node is None or node.get("kind") != "box" or node.get("instances") != 1:
        return None
    name = node["label"]
    key = label_registry.key(name)
    if key not in _M4_KEYS and not _DEFAULT_PLAIN_BOX.fullmatch(name):
        return None
    if sum(label_registry.key(obj["label"]) == key for obj in
           (*board.nodes.values(), *board.edges.values())) != 1:
        return None
    return name



def check_authority(transcript, document, canonical, *, source=None):
    """Positive whole-turn comparator; never returns or changes an operation."""
    ops = document["ops"]
    if len(ops) != 1:
        return False
    op = ops[0]
    if op["op"] != "add" or op.get("kind") != "box" or op.get("instances") != 1:
        return False
    line = transcript.strip()
    named = _NAMED.fullmatch(line)
    if named is not None:
        name, context = named["label"], named["context"]
        if (label_registry.key(name) not in _M4_KEYS
                or (context is not None and label_registry.key(context) not in _M4_KEYS)):
            return False
    else:
        if canonical == "BOX @" and _UNNAMED.fullmatch(line) is not None:
            return True
        if source != "typed":
            return False
        quoted = _DELIMITED.fullmatch(line)
        if quoted is None:
            return False
        name = quoted["label"]
        if not 0 < len(name) <= 24:
            return False
    return op["label"] == name and canonical == "BOX " + name


def review_spoken_box(decision, transcript, *, source):
    """Return display rows for an exact singleton; only a later UI click may stage."""
    if source != "voice":
        return None
    line = transcript.strip()
    match = _DELIMITED.fullmatch(line) or _NAMED.fullmatch(line)
    if match is None or match.groupdict().get("context") is not None:
        return None
    name = match["label"]
    # Conservatively bound the full visible label. Do not trim, truncate,
    # normalize, or try to recover a name when any part is questionable.
    words = name.casefold().split()
    if (not 0 < len(name) <= 24 or len(words) > 4 or _SPOKEN_TAIL.intersection(words)
            or any(_NUMERIC_TAIL.match(part) for part in words)):
        return None
    ops = decision.document["ops"]
    if len(ops) != 1 or decision.canonical_text != "BOX " + name:
        return None
    op = ops[0]
    if (set(op) != {"op", "kind", "id", "label", "instances"} or op["op"] != "add"
            or op["kind"] != "box" or op["instances"] != 1 or op["label"] != name):
        return None
    return (json.dumps(decision.document, ensure_ascii=False, separators=(",",":")),
            ("Draw one box", f'Label: "{name}"'))


def _explicit_link_endpoints(decision, board, transcript):
    """Witness a model-authored directed pair, without accepting its annotation."""
    match = _LINK.fullmatch(transcript.strip())
    if match is None:
        return None
    ops = decision.document["ops"]
    if len(ops) != 1 or ops[0]["op"] != "connect" or ops[0]["heads"] != "end":
        return None
    edge = ops[0]
    labels = []
    for ident, source in zip((edge["from"], edge["to"]), match.groups()):
        label = _known_existing_box(board, ident)
        if label is None or label_registry.key(source) != label_registry.key(label):
            return None
        labels.append(label)
    return tuple(labels)


def plain_link_has_unrequested_caption(decision, board, transcript):
    """A matched but unauthorized model annotation may be returned for repair."""
    return (" : " in decision.canonical_text
            and _explicit_link_endpoints(decision, board, transcript) is not None)


def review_explicit_link(decision, board, transcript):
    """One deliberate, exact uncaptioned link; never rewrite an annotated reply."""
    if " : " in decision.canonical_text:
        return None
    labels = _explicit_link_endpoints(decision, board, transcript)
    if labels is None:
        return None
    edge = decision.document["ops"][0]
    return (json.dumps(decision.document, ensure_ascii=False, separators=(",",":")),
            (f"Existing box: {labels[0]}", f"Existing box: {labels[1]}",
             f"{edge['label']}: {labels[0]} → {labels[1]}"))


_RENAME = re.compile(rf"(?i:Rename) ({_NAME}) (?i:to) ({_NAME})\.?")
_VISIBLE_NAME = _NAME_FORM


def _unique_plain_label(board, ident, label_counts):
    """Only a short, unambiguous visible technical box may appear in the preview."""
    name = _known_existing_box(board, ident)
    if name is None or not _VISIBLE_NAME.fullmatch(name) or label_counts.get(label_registry.key(name)) != 1:
        return None
    return name


def review_explicit_node_rename(decision, board, transcript):
    """Compare one whole rename and show its existing directed graph neighborhood.

    The existing Board/model compiler owns identity references and operations;
    this verifier never changes the compiled document or stages a rename.
    """
    match = _RENAME.fullmatch(transcript.strip())
    ops = decision.document["ops"]
    if match is None or len(ops) != 1:
        return None
    old, new = match.groups()
    old_key, new_key = label_registry.key(old), label_registry.key(new)
    op = ops[0]
    if (set(op) != {"op", "id", "value"} or op["op"] != "label" or op["value"] != new
            or new_key not in _M4_KEYS or old_key == new_key):
        return None

    label_counts = {}
    for obj in (*board.nodes.values(), *board.edges.values()):
        key = label_registry.key(obj["label"])
        label_counts[key] = label_counts.get(key, 0) + 1

    ident = op["id"]
    actual = _unique_plain_label(board, ident, label_counts)
    if actual is None or label_registry.key(actual) != old_key or label_counts.get(new_key, 0):
        return None
    incident = [e for e in board.edges.values() if ident == e["from"] or ident == e["to"]]
    if len(incident) > 2:
        return None  # no hidden incident links on the existing three-line review
    rows = [f"Rename box: {actual} → {new}"]
    for edge in incident:
        if edge["heads"] != "end":
            return None
        labels = tuple(new if k == ident else _unique_plain_label(board, k, label_counts)
                       for k in (edge["from"], edge["to"]))
        # A short existing caption is shown unchanged. Not a voice handle:
        # this slice never renames, selects or normalizes an arrow.
        badge = edge["label"] or "arrow"
        if None in labels or len(badge) > 24 or not _VISIBLE_NAME.fullmatch(badge):
            return None
        row = f"Keep {badge}: {labels[0]} → {labels[1]}"
        if row in rows:
            return None  # indistinguishable legacy duplicates in the review
        rows.append(row)
    return json.dumps(decision.document, ensure_ascii=False, separators=(",",":")), tuple(rows)
