"""Witness a Gemma-authored Commands plan against a complete user turn."""
import json
import re

from . import label_registry
from .model_authority import PlanError, STACK_SIZE

# Legacy context/rename coverage from the accepted M4 domain-boxes-v1 corpus.
# It does not decide which literal names new boxes, stacks, or links may use.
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
# A literal word can be a technical identifier (e.g. "kv-cache.v2" or "C++").
# An internal joiner needs another alphanumeric group; a final period is thus
# a sentence stop, never greedily absorbed as the last character of the name.
_IDENTIFIER = r"[^\W_]+(?:[._'’\-][^\W_]+)*(?:\+\+)?"
_LITERAL_NAME = rf"{_IDENTIFIER}(?: {_IDENTIFIER})*"
_VERB_AND_SHAPE = r"(?i:(?:draw|create|add|make) a (?P<shape>box|plain box|stacked box|stack))"
_LABEL_INTRO = r"(?i: (?:labeled|labelled|named|called|with (?:the )?label)) "
_NAMED = re.compile(
    rf"(?:(?i:The system includes) (?P<context>{_NAME})\. +)?"
    rf"{_VERB_AND_SHAPE}{_LABEL_INTRO}(?P<label>{_LITERAL_NAME})[.!]?"
)
_UNNAMED = re.compile(rf"{_VERB_AND_SHAPE}[.!]?")
_DELIMITED = re.compile(rf'{_VERB_AND_SHAPE}{_LABEL_INTRO}"(?P<label>{_LITERAL_NAME})"[.!]?')
_LINK = re.compile(rf"(?i:Connect) ({_LITERAL_NAME}) (?i:to) ({_LITERAL_NAME})[.!]?")
# Compare only a whole, explicitly captioned command to the *already compiled*
# model proposal. Never use matches to create, order, or repair operations.
_SRC = rf"(?P<src>{_LITERAL_NAME})"
_DST = rf"(?P<dst>{_LITERAL_NAME})"
_QUOTED_CAPTION = r'"(?P<caption>[^"\n]{1,48})"[.!]?'
_LINK_WITH_CAPTION = (
    re.compile(rf"(?i:Connect) {_SRC} (?i:to) {_DST} (?i:with (?:the )?caption) {_QUOTED_CAPTION}"),
    re.compile(rf"(?i:Draw an arrow into) {_DST} (?i:from) {_SRC} (?i:and caption it) {_QUOTED_CAPTION}"),
)
# Verifiers for two complete, uncaptioned data-flow assertions. A finalized
# model CONNECT must already exist. The model chooses the operation/order;
# these patterns only veto mismatches, never create boxes, links, or captions.
_PAYLOAD = rf"(?P<payload>{_LITERAL_NAME})"
_FLOW = (
    re.compile(rf"{_SRC} (?i:publishes (?:an? )?){_PAYLOAD} (?i:to) {_DST}[.!]?"),
    re.compile(rf"{_DST} (?i:consumes? (?:an? )?){_PAYLOAD} (?i:from) {_SRC}[.!]?"),
)
# Speech punctuation can hide a retraction. Do not authorize an apparent
# command tail in a label or semantic caption, even if ASR supplied quotes.
_RETRACTION = re.compile(r"(?i)\b(?:never[ -]?mind|scratch (?:that|it)|forget (?:that|it)|"
                         r"disregard|cancell?ed|cancel|abort|hold (?:on|off)|wait|correction|retract|don[’']t|nope|nah|nix)\b")
_CAPTION_CLAUSE = re.compile(r"(?i)\b(?:then|instead|actually|unless|otherwise|or|nor|but|not|no|if|"
                             r"delete|undo|redo|rename|erase|approve|"
                             r"and (?:draw|create|add|remove|connect|save|export|stop))\b")
# Zero/negative quantities do not assert a positive flow. Scope the two
# declarative witnesses to actual transferred items, not arbitrary prose.
_FLOW_ITEM = re.compile(r"(?i)(?:[^\W_]+ )?(?:jobs?|tasks?|requests?|events?|messages?|records?|packets?|tokens?|bytes?)")
_NO_FLOW = re.compile(r"(?i)\b(?:no|not|zero|nothing|none|never|without|excluding|imaginary|"
                      r"hypothetical|possible|potential|if|sometimes|maybe|might|would|should)\b")
_M4_KEYS = frozenset(label_registry.key(name) for name in M4_LABELS)

_DEFAULT_PLAIN_BOX = re.compile(r"Box(?: [1-9][0-9]{0,8})?")
_DEFAULT_STACK = re.compile(r"Stack(?: [1-9][0-9]{0,8})?")

# These are refusal cues, not an intent parser. They never produce a name or
# a plan. ASR punctuation is not authority: even a quoted voice label is only
# reviewable, and apparent clauses inside apparent quotes still cause refusal.
_SPOKEN_TAIL = frozenset("""
and or nor but then also plus next after before simultaneously except
unless until if else when while where whether which who whose what wherein
assuming suppose supposing imagine pretend maybe perhaps possibly not no
with without for from to in on at under over above below beside near around
between behind beneath underneath alongside inside outside into onto within via using by
is are was were be being been has have had having contains containing includes
including that this these those you your it its he she they them we our my
their me such there here doing do does done want wants need needs require requires
could should would must can otherwise
draw drawing create creating add adding connect connecting send sends forward
forwards route routes receive receives rename renaming label labeled labelled
named called delete deleting remove removing clear clearing undo redo stop
export save open apply approve approved approval confirm confirmation normalize
change edit copy move position place duplicate duplicates clone instance instances
replicas replication inspect review check list show explain tell print
render rotate scale split merge replace swap highlight erase outline make put
command commands instruction instructions execute run starting start end quote
quoted unquote left right top bottom center middle
wide width high height tall long length deep depth thick thin larger smaller
big little small size sized pixels pixel px scalable horizontal vertical
bold italic dashed dotted solid rounded rectangular triangular circular
color colour red blue green black white yellow fill stroke border
one two three four five six seven eight nine ten single double triple each
actually instead again times please cancel ignore twice thrice another more now
rectangle rectangles boxes arrows vertically horizontally
""".split())
_NUMERIC_TAIL = re.compile(r"[0-9]|[xwh][0-9]+$", re.IGNORECASE)


_QUANTITY_MODIFIERS = frozenset("""
a an the all every other both extra additional further fewer more less most some several many
multiple few numerous countless enough only duplicate replica replicas pair couple dozen dozens
count number amount new old existing current same another various
hundred hundreds thousand thousands million millions billion billions zero eleven twelve thirteen
fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety
""".split())


def _clear_literal(name, *, stack=False):
    """Veto uncertain boundaries, never extract a command or manufacture a label."""
    if not (0 < len(name) <= 24 and name[0].isalpha() and len(name.split()) <= 4
            and re.fullmatch(_LITERAL_NAME, name)):
        return False
    words = name.casefold().split()
    # Isolated quantities/size hints can be an omitted instruction, not a
    # name. Digits inside an identifier such as v2 or shard-7 stay literal.
    pieces = set(re.findall(r"[^\W_]+", name.casefold()))
    # In an explicitly named stack, a two-word noun phrase may describe a
    # replica group. Never consume a count, plural directive or modifier as
    # its name ("two replicas", "extra replicas", "RAM 3 replicas", etc.).
    if (stack and len(words) == 2 and words[1] == "replicas" and words[0].isalpha()
            and words[0] not in _QUANTITY_MODIFIERS):
        pieces.discard("replicas")
    return not (_RETRACTION.search(name) or _SPOKEN_TAIL.intersection(pieces)
                or any(_NUMERIC_TAIL.match(word) for word in words))


def _existing_handle(name, *, stack=False):
    """A visible, already-acknowledged label is stronger than a new name.

    Permit a final numeric suffix on an exact, unique existing handle (e.g.
    Redis 2). Do not treat an isolated count, x2, placement or retraction as
    part of a newly created label.
    """
    if type(name) is not str or len(name) > 24:
        return False
    if _clear_literal(name, stack=stack):
        return True
    match = re.fullmatch(r"(.+) ([1-9][0-9]{0,8})", name)
    return bool(match and _clear_literal(match[1], stack=stack))


def _known_existing_box(board, ident, *, linked=False):
    """Verify the ID Gemma selected, the visible label, and global uniqueness."""
    node = board.nodes.get(ident)
    if node is None or node.get("kind") != "box":
        return None
    name = node["label"]
    key = label_registry.key(name)
    if linked:
        if node.get("instances") not in (1, STACK_SIZE) or not (
                _existing_handle(name, stack=True) or _DEFAULT_PLAIN_BOX.fullmatch(name) or _DEFAULT_STACK.fullmatch(name)):
            return None
    elif node.get("instances") != 1 or not (key in _M4_KEYS or _DEFAULT_PLAIN_BOX.fullmatch(name)):
        return None  # existing rename policy remains unchanged
    if sum(label_registry.key(obj["label"]) == key for obj in
           (*board.nodes.values(), *board.edges.values())) != 1:
        return None
    return name


def check_authority(transcript, document, canonical, *, source=None):
    """Compare the already compiled proposal to the whole input; never author an edit."""
    ops = document["ops"]
    if len(ops) != 1:
        return False
    op = ops[0]
    if op["op"] != "add" or op.get("kind") != "box":
        return False
    line = transcript.strip()
    quoted = _DELIMITED.fullmatch(line) if source == "typed" else None
    named = quoted or _NAMED.fullmatch(line)
    witness = named or _UNNAMED.fullmatch(line)
    if witness is None:
        return False
    stack = witness["shape"].casefold() in ("stacked box", "stack")
    verb = "STACK " if stack else "BOX "
    if op.get("instances") != (STACK_SIZE if stack else 1):
        return False
    if named is None:
        return canonical == verb + "@"
    name = named["label"]
    context = named.groupdict().get("context")
    if context is not None and label_registry.key(context) not in _M4_KEYS:
        return False  # unchanged, scoped legacy context prefix
    if quoted is not None:
        if len(name) > 24:
            return False
    elif not _clear_literal(name, stack=stack):
        return False
    proposed = op["label"]
    if canonical != verb + proposed:
        return False
    if proposed == name:
        return True
    if proposed.casefold() == name.casefold():
        # Ask Gemma for a corrected plan under the original turn deadline.
        # Neither the validator nor a fallback gets to edit model-authored data.
        raise PlanError("copy-literal-label-case", 1)
    return False


def review_spoken_box(decision, transcript, *, source):
    """Review an exact singleton with uncertain speech or stack-name boundaries."""
    if source not in ("typed", "voice"):
        return None
    match = _DELIMITED.fullmatch(transcript.strip()) or _NAMED.fullmatch(transcript.strip())
    if match is None or match.groupdict().get("context") is not None:
        return None
    name = match["label"]
    stack = match["shape"].casefold() in ("stack", "stacked box")
    if stack:
        # This path handles a spoken quoted label that did not qualify for
        # direct authority. Require visible review of the exact label and count;
        # ASR punctuation alone is never authority to draw.
        if (not name.casefold().endswith(" replicas") or not _clear_literal(name, stack=True)):
            return None
    elif source != "voice" or not _clear_literal(name):
        return None
    count = STACK_SIZE if stack else 1
    ops = decision.document["ops"]
    if len(ops) != 1 or decision.canonical_text != ("STACK " if stack else "BOX ") + name:
        return None
    op = ops[0]
    if (set(op) != {"op", "kind", "id", "label", "instances"} or op["op"] != "add"
            or op["kind"] != "box" or op["instances"] != count or op["label"] != name):
        return None
    return (json.dumps(decision.document, ensure_ascii=False, separators=(",",":")),
            (f"Draw one stack of {count} cards" if stack else "Draw one box", f'Label: "{name}"'))


def _explicit_link_endpoints(decision, board, mentions):
    """Compare an already-authored directed pair with complete source mentions."""
    ops = decision.document["ops"]
    if len(ops) != 1 or ops[0]["op"] != "connect" or ops[0]["heads"] != "end":
        return None
    edge = ops[0]
    labels = []
    for ident, source in zip((edge["from"], edge["to"]), mentions):
        label = _known_existing_box(board, ident, linked=True)
        if label is None or label_registry.key(source) != label_registry.key(label):
            return None
        labels.append(label)
    return tuple(labels)


def _plain_mentions(line):
    direct = _LINK.fullmatch(line)
    if direct is not None:
        return direct.groups()
    for form in _FLOW:
        match = form.fullmatch(line)
        if (match is not None and _FLOW_ITEM.fullmatch(match["payload"])
                and not _NO_FLOW.search(line) and _clear_literal(match["payload"])
                and not _CAPTION_CLAUSE.search(match["payload"])):
            return match["src"], match["dst"]
    return None


def plain_link_has_unrequested_caption(decision, board, transcript):
    """A matched but unauthorized model annotation may be returned for repair."""
    mentions = _plain_mentions(transcript.strip())
    return (mentions is not None and " : " in decision.canonical_text
            and _explicit_link_endpoints(decision, board, mentions) is not None)


def review_explicit_link(decision, board, transcript):
    """Only the displayed, source-grounded proposal can later earn approval."""
    line = transcript.strip()
    if " : " in decision.canonical_text:
        match = next((m for form in _LINK_WITH_CAPTION if (m := form.fullmatch(line))), None)
        if match is None:
            return None
        caption = match["caption"]
        if _RETRACTION.search(caption) or _CAPTION_CLAUSE.search(caption):
            return None
        labels = _explicit_link_endpoints(decision, board, (match["src"], match["dst"]))
        if labels is None:
            return None
        edge = decision.document["ops"][0]
        if edge.get("caption") != caption:
            return None  # the host does not correct punctuation, relation, detail or case
        rows = (f"From box: {labels[0]}", f"To box: {labels[1]}", f'{edge["label"]}: "{caption}"')
        return json.dumps(decision.document, ensure_ascii=False, separators=(",",":")), rows
    mentions = _plain_mentions(line)
    if mentions is None:
        return None
    labels = _explicit_link_endpoints(decision, board, mentions)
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
        if "caption" in edge:
            # Current rename card has no slot to show both unchanged caption
            # and arrow handle for every incident flow. Do not hide either.
            return None
        badge = edge["label"] or "arrow"
        if None in labels or len(badge) > 24 or not _VISIBLE_NAME.fullmatch(badge):
            return None
        row = f"Keep {badge}: {labels[0]} → {labels[1]}"
        if row in rows:
            return None  # indistinguishable legacy duplicates in the review
        rows.append(row)
    return json.dumps(decision.document, ensure_ascii=False, separators=(",",":")), tuple(rows)

_RENAME_HANDLE = re.compile(rf"(?i:Rename) (?P<old>{_LITERAL_NAME}) (?i:to) (?P<new>{_LITERAL_NAME})[.!]?")


def review_explicit_rename(decision, board, transcript):
    """Review a model-authored handle rename without rewriting relationships.

    The old handle must identify exactly one acknowledged object. The sole
    proposed operation must preserve its ID and set the exact new literal.
    Captions are independent data and are never used as object handles.
    """
    match = _RENAME_HANDLE.fullmatch(transcript.strip())
    ops = decision.document["ops"]
    if match is None or len(ops) != 1:
        return None
    old, new = match["old"], match["new"]
    op = ops[0]
    if (set(op) != {"op", "id", "value"} or op["op"] != "label" or op["value"] != new
            or not _existing_handle(old, stack=True)):
        return None
    objects = {**board.nodes, **board.edges}
    matches = [i for i, obj in objects.items() if label_registry.key(obj["label"]) == label_registry.key(old)]
    if matches != [op["id"]]:
        return None
    ident = matches[0]
    is_stack = ident in board.nodes and board.nodes[ident].get("instances") == STACK_SIZE
    if not _existing_handle(new, stack=is_stack):
        return None
    if any(i != ident and label_registry.key(obj["label"]) == label_registry.key(new)
           for i, obj in objects.items()) or objects[ident]["label"] == new:
        return None
    actual = objects[ident]["label"]
    if ident in board.nodes:
        node = board.nodes[ident]
        if node.get("kind") != "box" or node.get("instances") not in (1, STACK_SIZE):
            return None  # Do not misrepresent a legacy circle, text or other stack count.
        kind = "stack" if node["instances"] == STACK_SIZE else "box"
        count = sum(ident in (edge["from"], edge["to"]) for edge in board.edges.values())
        rows = [f"Rename {kind}: {actual} → {new}"]
        if count:
            rows.append(f"Keep {count} linked arrow{'s' if count != 1 else ''}.")
    else:
        caption = board.edges[ident].get("caption")
        # Legacy arrows store one visible label, not a separate caption.
        kind = "arrow handle" if caption is not None else "visible arrow label"
        rows = [f"Rename {kind}: {actual} → {new}"]
        if caption is not None:
            rows.append(f'Keep caption: "{caption}"')
    return json.dumps(decision.document, ensure_ascii=False, separators=(",", ":")), tuple(rows)
