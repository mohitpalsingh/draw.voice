"""Bounded offline drawing language. It produces data; it never runs user code."""
import re
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from .board import COLORS, Rejected, label as check_label

NUMBER = {word: i for i, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
SPOKEN_ID_NUMBERS = dict(NUMBER)
SPOKEN_ID_NUMBERS.update(dict(zip(
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(13,20))))
for tens, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2):
    SPOKEN_ID_NUMBERS[word] = 10*tens
    for units, n in NUMBER.items():
        if 1<=n<=9:
            SPOKEN_ID_NUMBERS[word+" "+units] = 10*tens+n
VERB = r"(?:draw|create|add)"
PREFIX = r"(?:(?:with (?:the |a )?)?(?:title|label)(?: (?:of|as))?|titled|labeled|labelled|called|named)"
ARTICLE = r"(?:(?:a|an|another|the) )?"
STACK_SIZE = 3
STACK_SIZE_MESSAGE = "Stacks always contain three boxes."
STACK_LABEL = rf"(?:{PREFIX}|with (?:the )?name(?: (?:of|as))?)"
REL = r"(?:above|below|under|to (?:the )?(?:left|right) of|(?:left|right) of)"
ARROW = r"(?:arrow|line|connector|connection)"
MOD = r"(?:upwards?|downwards?|leftwards?|rightwards?|forward|backward|up|down|left|right|one[- ]way|single[- ]headed|double[- ]headed|two[- ]way|bidirectional|unidirectional)"
DRAW_START = r"(?:draw|create|add|connect|rename|label|move|color|recolor|remove|delete|clear|erase|undo|cancel|stop|export)\b"
REF_EDGE = r"(?:(?:the|an?) )?(?:edge|arrow|line|connector|connection)"
QUOTED = re.compile(r"\ue000(\d+)\ue001")
PLACEMENT = {"above":"up", "below":"down", "under":"down", "left of":"left",
             "right of":"right", "to left of":"left", "to right of":"right",
             "to the left of":"left", "to the right of":"right"}
DIRECTIONS = {word: canonical for canonical, words in {
    "up":"up upward upwards", "down":"down downward downwards",
    "left":"left leftward leftwards backward", "right":"right rightward rightwards forward"
}.items() for word in words.split()}
HEADS = {"one way":"end", "single headed":"end", "unidirectional":"end",
         "double headed":"both", "two way":"both", "bidirectional":"both"}


@lru_cache(maxsize=64)
def grammar(pattern, flags=0):
    """Command keywords tolerate extra spaces; captured label text is not rewritten."""
    words = re.sub(r"\[[^]]*\]| ", lambda m: r"\s+" if m[0] == " " else m[0], pattern)
    return re.compile(words, flags)


def norm(s):
    return " ".join(s.casefold().split())


class RuleReason(str, Enum):
    DIRECT = "direct"
    AMBIGUOUS = "ambiguous_reference"
    MISSING_TARGET = "missing_target"
    UNSUPPORTED = "unsupported_explicit_phrasing"
    SAFETY = "safety_block"
    UNCERTAIN = "uncertain_intent"
    INVALID = "invalid_instruction"


@dataclass(frozen=True)
class RuleDecision:
    reason: RuleReason
    document: dict
    ids: tuple = ()


class RuleError(Rejected):
    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


def fail(message, reason=RuleReason.INVALID):
    raise RuleError(message, reason)


# Read only unquoted command words. A retraction takes precedence over an otherwise
# valid grammar match. Quoted labels may deliberately contain these very words.
HESITATION = re.compile(
    r"\b(?:actually|no|not|never|don['’]?t|cannot|can['’]?t|shouldn['’]?t|wouldn['’]?t|"
    r"maybe|perhaps|might|possibly|later|someday|eventually|if|unless|hypothetically|"
    r"scratch (?:that|it)|take (?:it|that) back|(?:changed|change) my mind|on second thought|"
    r"only (?:joking|kidding)|just (?:joking|kidding)|hold off|forget (?:it|that)|"
    r"never ?mind|not yet|wait|instead)\b", re.I)
POLITE = re.compile(r"^(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+)", re.I)

# Reserve phrases, not directional words: "West Coast" can be a bare
# label, while "Archive west of Gateway" is an unsupported position.
COMPASS = r"(?:north(?:[- ]?(?:east|west))?|south(?:[- ]?(?:east|west))?|east|west)"
OTHER_POSITION = re.compile(
    rf"\b(?:{COMPASS}\s+of|(?:to|at|on)\s+the\s+{COMPASS}(?:ern)?\s+"
    r"(?:side|edge|end)|across\s+from|adjacent\s+to|diagonal(?:ly)?\s+from|"
    r"along\s+(?:the\s+)?(?:left|right)\s+(?:side|edge)|"
    r"(?:at|on)\s+(?:the\s+)?(?:far\s+)?(?:left|right|top|bottom)\b|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+"
    r"(?:cells?|rows?|columns?|units?|steps?|spaces?|pixels?)\s+(?:to|away))\b", re.I)
DANGLING_POSITION = re.compile(
    r"\b(?:directly|immediately|closely|slightly|far|well|just|roughly|almost|exactly|"
    r"diagonally|straight|somewhere|at the|on the|at the far|on the far|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)\s+"
    r"(?:grid\s+)?(?:cells?|rows?|columns?|units?|steps?|spaces?|pixels?|squares?))$", re.I)
HOST_WORD = re.compile(r"\b(?:delete|remove|erase|clear|undo|redo|export|save|load|open|import|"
                       r"confirm|cancel|stop|start listening|microphone|execute|run|script|rotate|"
                       r"resize|download|upload|disconnect)\b", re.I)



def mask_quotes(text):
    """Tokenize quoted literals before reading commas, conjunctions or keywords."""
    literals, out, i = [], [], 0
    while i < len(text):
        c = text[i]
        if c in "\"'“‘" and (c != "'" or i == 0 or not text[i - 1].isalnum()):
            close = {"“":"”", "‘":"’"}.get(c, c)
            i += 1
            literal = []
            while i < len(text) and text[i] != close:
                if text[i] == "\\" and i+1 < len(text) and text[i+1] in (close, "\\"):
                    i += 1
                literal.append(text[i])
                i += 1
            if i >= len(text):
                fail("Close the quoted label and repeat the command.")
            out.append(f"\ue000{len(literals)}\ue001")
            literals.append("".join(literal))
        else:
            out.append(c)
        i += 1
    return "".join(out), literals


class NeedsChoice(Rejected):
    """Host-only metadata; never trust candidate IDs supplied by a model."""
    def __init__(self, message, ids):
        super().__init__(message)
        self.ids = tuple(ids)


class Parser:
    def __init__(self, context, literals, answers=(), *, prefaced=False):
        self.selected = context.get("selected")
        self.answers = iter(answers)
        self.has_answers = bool(answers)
        self.prefaced = prefaced
        self.revision = context["revision"]
        # A missed speech turn may have named an object not on the board.
        # Explicit labels/IDs still resolve; never guess the dropped referent.
        self.explicit_refs = context.get("explicit_voice_refs", False)
        self.last = None if self.explicit_refs else context["last"]
        self.nodes = {n["id"]: dict(n) for n in context["nodes"]}
        self.edges = {e["id"]: dict(e) for e in context["edges"]}
        self.next_ids = dict(context.get("next_ids", {}))
        self.literals = literals
        self.ops = []
        self.local_referent = None

    def literal(self, token, *, reference=False):
        raw = token.strip()
        quoted = QUOTED.fullmatch(raw)
        if quoted:
            return check_label(self.literals[int(quoted[1])])
        if QUOTED.search(raw) or not raw:
            fail("Give one label; quote it if it contains command words.")
        if not reference:
            words = norm(raw)
            # A trailing command, unsupported placement or disjunction must not
            # be swallowed by an open-ended label. Quote such words to use them literally.
            if (re.search(r"[,;:!?]|\.(?:\s|$)", raw)
                or re.search(r"\b(?:and|then|or|but|above|below|under|with|into|instead|before|after|without|while|unless|near|beside|underneath)\b", words, re.I)
                or len(raw.split()) > 6
                or re.search(r"\b(?:if|else|except|otherwise|whenever|once|please|rather|next to|on top of|in front of|between|behind|inside|outside|onto|underneath|alongside|followed by|follow it|make it|paint|rotate|resize|shift|align|erase|attach|disconnect)\b",words,re.I)
                or re.search(r"\b(?:to (?:the )?(?:left|right)|(?:left|right) of)\b", words, re.I)
                or re.search(rf"\b{DRAW_START}", words, re.I)):
                fail('Quote a literal label containing commands or punctuation, or repeat one drawing instruction.')
        return check_label(raw)

    def resolve(self, token, *, allow_edges=False):
        raw = token.strip()
        quoted = bool(QUOTED.fullmatch(raw))
        target = self.literal(raw, reference=True)
        name = norm(target)
        objects = {**self.nodes, **self.edges} if allow_edges else self.nodes
        explicit = None if quoted else re.fullmatch(r"(?:(node|edge) )?id(?:\s*:\s*|\s+)(.+)", name)
        if explicit:
            hint, key = explicit.groups()
            # Local dictation may transcribe "N one" or "E 2" as separate tokens.
            spoken = re.fullmatch(r"([ne]) (.+)", key)
            if spoken:
                number = spoken[2].replace("-", " ")
                if number in SPOKEN_ID_NUMBERS:
                    key = spoken[1]+str(SPOKEN_ID_NUMBERS[number])
                elif re.fullmatch(r"[0-9]{1,9}", number):
                    key = spoken[1]+number
            if (key in objects and (hint!="node" or key in self.nodes)
                    and (hint!="edge" or key in self.edges)):
                return key
            fail("No such ID. Name an existing object.", RuleReason.MISSING_TARGET)
        if not quoted and name in {"it", "them"} and self.local_referent:
            # Inside one transaction the just-created object is unambiguous even
            # if the user's selection or previous board's last object differs.
            if self.local_referent in objects:
                return self.local_referent
        if self.explicit_refs and not quoted and name in {
            "it", "them", "this", "that", "last", "this object", "that object", "current object", "last object",
            "this node", "that node", "this edge", "that edge", "this arrow", "that arrow", "that box",
            "this box", "current box", "last box", "previous box", "prior box", "the current box",
            "the last box", "the previous box", "the prior box",
        }:
            fail("Name the object or its ID after a missed command.", RuleReason.MISSING_TARGET)
        if not quoted:
            # Only explicit selection changes pronoun semantics; quoted names stay literal.
            if name in ("it","that","this","selected","selection","the selection","this object",
                        "selected object","the selected object","selected node","the selected node",
                        "selected box","the selected box","this box","that box","that object",
                        "this node","that node","this edge","that edge","this arrow","that arrow",
                        "selected edge","the selected edge","selected arrow","the selected arrow"):
                if self.selected is not None:
                    target = objects.get(self.selected)
                    edge_ref = "edge" in name or "arrow" in name
                    if (target is None or ("box" in name and target.get("kind") != "box")
                            or ("node" in name and self.selected not in self.nodes)
                            or (edge_ref and self.selected not in self.edges)):
                        fail("Selection is not the requested kind. Select or name the intended object.", RuleReason.MISSING_TARGET)
                    return self.selected
                if "select" in name or name in ("this edge","that edge","this arrow","that arrow",
                                                 "that box","that node","this node","that object"):
                    fail("Click the object first or name its ID.", RuleReason.MISSING_TARGET)
        # Outside explicit selection, literal names win over implied last-object references.
        # A qualified ID remains unambiguous even when a label looks like an ID.
        matches = [i for i,v in objects.items() if v.get("label") and norm(v["label"]) == name]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            return self.ask_which(target[:20], matches)
        if not quoted and name in objects:
            return name
        if not quoted and allow_edges:
            edge = grammar(rf"{REF_EDGE} from (.+?) to (.+)",re.I).fullmatch(raw)
            either = grammar(rf"{REF_EDGE} between (.+?) and (.+)",re.I).fullmatch(raw)
            if edge or either:
                query = edge or either
                a, b = self.resolve(query[1]), self.resolve(query[2])
                ids = [i for i,e in self.edges.items() if (e["from"],e["to"]) == (a,b) or
                       (either and (e["from"],e["to"]) == (b,a))]
                if len(ids) == 1:
                    return ids[0]
                if ids:
                    return self.ask_which("arrow", ids)
                fail("No such arrow. Name an existing connection.", RuleReason.MISSING_TARGET)
        if not quoted:
            if name in ("this box","last box","current box","the last box","the current box",
                        "previous box","the previous box","prior box","the prior box"):
                boxes = [i for i,n in self.nodes.items() if n["kind"] == "box"]
                prior = "previous" in name or "prior" in name
                if len(boxes) >= (2 if prior else 1):
                    return boxes[-2 if prior else -1]
                fail("There is no previous box." if prior else "Draw a box first.", RuleReason.MISSING_TARGET)
            if name in ("it","that","this"):
                if len(self.nodes)==1:
                    return next(iter(self.nodes))
                if objects:
                    return self.ask_which("object", list(objects))
                fail("Which object? Name the source or target.", RuleReason.MISSING_TARGET)
            if name in ("last","last object","this object","current object") and self.last:
                return self.last
        fail(f'No object named "{target[:33]}". Name an existing object.', RuleReason.MISSING_TARGET)

    def ask_which(self, name, ids):
        ids = tuple(ids)
        answer = next(self.answers, None)
        if answer is not None:
            expected, choice = answer
            if expected == ids and choice in ids:
                return choice
            fail("The candidates changed. Repeat your original command.")
        choices = ", ".join(f"{n}: {i}" for n,i in enumerate(ids[:3],1))
        if len(ids)>3:
            choices += f", … ({len(ids)} total)"
        raise NeedsChoice(f"Which {name}? {choices}. Choose a number or click.", ids)

    def uid(self, prefix):
        i = self.next_ids.get(prefix,1)
        while prefix+str(i) in self.nodes or prefix+str(i) in self.edges:
            i += 1
        self.next_ids[prefix] = i+1
        return prefix+str(i)

    def add_op(self, op):
        if len(self.ops) == 8:
            fail("Use at most eight operations in one command.")
        self.ops.append(op)
        i = op.get("id")
        if op["op"]=="add":
            self.nodes[i] = dict(op); self.last=i; self.local_referent=i
        elif op["op"]=="connect":
            self.edges[i] = dict(op)
        elif op["op"]=="label":
            (self.nodes if i in self.nodes else self.edges)[i]["label"]=op["value"]
        elif op["op"]=="delete":
            if i in self.nodes:
                del self.nodes[i]
                self.edges={k:v for k,v in self.edges.items() if i not in (v["from"],v["to"])}
                if i==self.last:
                    self.last=next(reversed(self.nodes),None)
            else:
                del self.edges[i]

    def node_spec(self, raw):
        text = re.sub(r"^(?:a|an|another)\s+", "", raw, flags=re.I)
        stack = grammar(r"(?:stack of )?([\w-]+) (?:stacked )?box(?:es)?\s+(.+)",re.I).fullmatch(text)
        bare_stack = grammar(rf"(?:stacked box|stack(?: of boxes)?) {STACK_LABEL} (.+)", re.I).fullmatch(text)
        if bare_stack:
            kind, count, tail = "box", STACK_SIZE, bare_stack[1]
        elif stack:
            count, tail = stack.groups()
            count = NUMBER.get(count.casefold(), int(count) if re.fullmatch(r"[0-9]{1,2}",count) else 0)
            if count != STACK_SIZE:
                fail(STACK_SIZE_MESSAGE)
            kind="box"
        else:
            m=grammar(r"(box|circle|(?:free )?text)(?:\s+(.+))",re.I).fullmatch(text)
            if not m:
                fail("Specify a box, circle, text or stack of three boxes.")
            kind=norm(m[1]).removeprefix("free "); tail=m[2]; count=1
            if kind == "text":
                # In "text node named X", node is a type qualifier, not the
                # start of the content. A bare "draw text node" stays literal.
                qualifier = grammar(rf"^node\s+(?={PREFIX}\s+)", re.I).match(tail)
                if qualifier:
                    tail = tail[qualifier.end():]
        if not bare_stack:
            prefix = STACK_LABEL if stack else PREFIX
            heading=grammar(rf"^{prefix}\s+",re.I).match(tail)
            if heading:
                tail=tail[heading.end():]
            elif grammar(prefix,re.I).fullmatch(tail):
                fail("What should the label say?")
        position=grammar(rf"(.+?)\s+({REL})\s+(.+)",re.I).fullmatch(tail)
        anchor={}
        if position:
            tail, rel, target = position.groups()
        bare = not QUOTED.fullmatch(tail.strip())
        if bare and (bare_stack and not re.fullmatch(r"\w[\w-]*", tail) or
                     (bare_stack or stack) and re.search(r"\b(?:\d+|one|two|three|four|five|six|seven|"
                                                        r"eight|nine|ten|eleven|twelve)\s+(?:stacked\s+)?boxes?\b",
                                                        tail, re.I)):
            fail("Quote a multiword stack label; stacks always contain three boxes.", RuleReason.UNCERTAIN)
        # A matched "above" or "right of" must not leave unsupported distance
        # modifiers in the label. Check literal boundaries before resolving an
        # anchor so malformed requests cannot open a misleading choice.
        if bare and (OTHER_POSITION.search(norm(tail)) or (position and DANGLING_POSITION.search(norm(tail)))):
            fail("Use above, below, left of or right of. Quote a literal label.", RuleReason.UNCERTAIN)
        if self.prefaced and bare:
            fail("Quote the label and use an explicit position, if needed.", RuleReason.UNCERTAIN)
        title=self.literal(tail)
        if position:
            anchor={"direction":PLACEMENT[norm(rel)],"anchor":self.resolve(target)}
        return dict(kind=kind,label=title,instances=count,**anchor)

    def connector(self, raw):
        words=norm(raw).replace("-"," ")
        m=grammar(rf"(.*?)\s*({ARROW})",re.I).fullmatch(words)
        if not m:
            fail("Specify an arrow, double-headed arrow, or line.")
        extra=m[1].strip()
        direction,heads=None,None
        while extra:
            token=next((k for k in sorted((*DIRECTIONS,*HEADS),key=len,reverse=True)
                        if extra==k or extra.startswith(k+" ")),None)
            if not token:
                fail("Use one direction and one arrow style.")
            if token in DIRECTIONS:
                if direction:
                    fail("Choose one arrow direction.")
                direction=DIRECTIONS[token]
            else:
                if heads:
                    fail("Choose one arrow style.")
                heads=HEADS[token]
            extra=extra[len(token):].strip()
        if m[2]=="line" and heads:
            fail("A line has no arrowheads. Choose a line or an arrow.")
        return direction,heads or ("none" if m[2]=="line" else "end")

    def link(self,a,b,style,title):
        direction,heads=self.connector(style)
        op={"op":"connect","id":self.uid("e"),"from":a,"to":b,"heads":heads,"label":title}
        if direction:
            op["direction"]=direction
        self.add_op(op)

    def clause(self,text,continuation):
        draw=grammar(rf"{VERB}\s+",re.I).match(text)
        body=text[draw.end():] if draw else text
        sized_stack = grammar(rf"{ARTICLE}([\w]+)-box stack {STACK_LABEL} .+", re.I).fullmatch(body) if draw else None
        if sized_stack:
            size = sized_stack[1].casefold()
            if not (size == str(STACK_SIZE) or NUMBER.get(size) == STACK_SIZE):
                fail(STACK_SIZE_MESSAGE)
        connector_syntax=rf"(?:{MOD}\s+)*{ARROW}"
        # Arrows to new shapes use the source most recently created in this staged graph.
        arrow_new=grammar(rf"{ARTICLE}({connector_syntax}) to ((?:a |an |another )?(?:box|circle|(?:free )?text|stack)\b.+)",re.I).fullmatch(body)
        if arrow_new and (draw or continuation):
            source=self.last
            if not source:
                fail("Draw the source object first.", RuleReason.MISSING_TARGET)
            style,dest=arrow_new.groups()
            direction,_=self.connector(style)
            node=self.node_spec(dest)
            if "anchor" in node and (node["anchor"]!=source or
                    (direction and direction!=node["direction"])):
                fail("The new object's placement conflicts with the arrow direction.")
            i=self.uid("n")
            node.setdefault("anchor",source); node.setdefault("direction",direction or "right")
            self.add_op(dict(op="add",id=i,**node)); self.link(source,i,style,"")
            return
        # Speech often puts the label before "labeled box". Match that entire
        # box phrase, with one bare identifier or one already-quoted literal.
        label_first = grammar(r"(?:a|an) (\ue000\d+\ue001|\w+(?:-\w+)*?)(?:\s+|-)label(?:l)?ed box",
                              re.I).fullmatch(body) if draw else None
        if label_first:
            title = label_first[1]
            if not QUOTED.fullmatch(title) and (self.prefaced or HOST_WORD.search(title)):
                fail("Quote the label after 'draw a box labeled'.", RuleReason.UNCERTAIN)
            self.add_op(dict(op="add", id=self.uid("n"), kind="box", label=self.literal(title), instances=1))
            return
        if draw and grammar(rf"{ARTICLE}(?:box|circle|(?:free )?text|stacked box|stack|[\w-]+\s+(?:stacked )?boxes)\b",re.I).match(body):
            self.add_op(dict(op="add",id=self.uid("n"),**self.node_spec(body)))
            return
        from_to=grammar(rf"{ARTICLE}({connector_syntax}) from (.+)",re.I).fullmatch(body) if draw else None
        if not from_to:
            from_to=grammar(r"make a (connection) from (.+)", re.I).fullmatch(text)
        connect=grammar(r"connect (.+)",re.I).fullmatch(text)
        if connect or from_to:
            tail=(from_to[2] if from_to else connect[1])
            style=from_to[1] if from_to else "arrow"
            title=""
            labeled=grammar(rf"(.+?)\s+(?:labeled|labelled|called|titled)\s+(.+)",re.I).fullmatch(tail)
            if labeled:
                tail=labeled[1]; title=self.literal(labeled[2])
            custom=grammar(r"(.+?)\s+(?:with|by|using)\s+(?:(?:a|an) )?(.+)",re.I).fullmatch(tail)
            if custom:
                if from_to:
                    fail("Specify the arrow style only once.")
                tail,style=custom.groups()
            ends=grammar(r"(.+?)\s+to\s+(.+)",re.I).fullmatch(tail)
            if not ends:
                fail("Name both endpoints, for example: connect RAM to CPU.", RuleReason.UNCERTAIN)
            a, b = ends.groups()
            # Keep literal object names (including "CPU back") ahead of idioms.
            back = re.fullmatch(r"(.+?)\s+back", a, re.I)
            if back and not any(norm(n["label"]) == norm(a) for n in self.nodes.values()):
                a = back[1]
            self.link(self.resolve(a),self.resolve(b),style,title)
            return
        action=grammar(r"(rename|label) (.+) (?:to|as) (.+)",re.I).fullmatch(text)
        if action:
            self.add_op(dict(op="label",id=self.resolve(action[2],allow_edges=True),value=self.literal(action[3])))
            return
        move=grammar(rf"move (.+?)\s+({REL})\s+(.+)",re.I).fullmatch(text)
        if move:
            self.add_op(dict(op="move",id=self.resolve(move[1]),direction=PLACEMENT[norm(move[2])],anchor=self.resolve(move[3])))
            return
        paint=grammar(r"(?:color|colour|recolor|recolour) (.+?)\s+(?:to |as )?(\w+)",re.I).fullmatch(text)
        if paint:
            col=paint[2].casefold()
            if col not in COLORS:
                fail("Choose a supported color: "+", ".join(COLORS)+".")
            self.add_op(dict(op="color",id=self.resolve(paint[1],allow_edges=True),value=col))
            return
        delete=grammar(r"(?:delete|remove) (.+)",re.I).fullmatch(text)
        if delete:
            self.add_op(dict(op="delete",id=self.resolve(delete[1],allow_edges=True)))
            return
        # Deterministic bounded public stack idiom: relative placement is *not*
        # an edge; only the explicitly directed connection is added.
        stack = grammar(rf"(?:put|place) ([\w-]+) workers ({REL}) (.+?) and connect them to (.+)", re.I).fullmatch(text)
        if stack:
            count, rel, anchor, endpoint = stack.groups()
            n = NUMBER.get(count.casefold(), int(count) if re.fullmatch(r"[0-9]{1,2}", count) else 0)
            if n != STACK_SIZE:
                fail(STACK_SIZE_MESSAGE)
            target, sink = self.resolve(anchor), self.resolve(endpoint)
            identifier = self.uid("n")
            self.add_op(dict(op="add", id=identifier, kind="box", label="Workers", instances=n,
                             anchor=target, direction=PLACEMENT[norm(rel)]))
            self.link(identifier, sink, "arrow", "")
            return
        self.fallback(text)

    def fallback(self, text):
        """Only request inference for explicit, non-destructive drawing prose.
        For supported reference forms validate the endpoints on the host first.
        Unknown prose, controls and malformed recognized instructions fail closed.
        """
        if HOST_WORD.search(text) or re.search(r"(?:https?://|[/\\]|\b(?:x|y)\s*=)", text, re.I):
            fail("Only supported drawing edits are eligible for a proposal.", RuleReason.SAFETY)
        if re.search(r"\b(?:connect|link|wire|join)\s+[^;]+?\s+and\s+[^;]+$", text, re.I) and not re.search(
                r"\b(?:connect|link|wire|join)\s+[^;]+?\s+to\s+", text, re.I):
            fail("Which direction? Name the source, then the destination.", RuleReason.UNCERTAIN)
        link = grammar(r"(?:link|wire|join|attach) (.+?) (?:back )?(?:to|into) (.+)", re.I).fullmatch(text)
        if link:
            source, end = self.resolve(link[1]), self.resolve(link[2])
            if self.has_answers:
                # Explicit endpoint choice completes a narrowly directed link;
                # inference cannot reinterpret the ID the user just chose.
                self.link(source, end, "arrow", "")
                return
            reason = RuleReason.UNSUPPORTED
        elif grammar(r"(?:link|wire|join|attach|connect) .+", re.I).fullmatch(text):
            fail("Which direction? Name the source, then the destination.", RuleReason.UNCERTAIN)
        elif re.search(r"\b(?:arrow|edge|connector)\s+between\b", text, re.I):
            fail("Which direction? Name the source, then the destination.", RuleReason.UNCERTAIN)
        elif grammar(r"(?:put|place|make|draw|add|create|position|stack|arrange) .+", re.I).fullmatch(text) and re.search(
                r"\b(?:box(?:es)?|circle|text|stack|node|left|right|above|below|arrow|line)\b", text, re.I):
            # An unrecognized *phrasing* is not permission to invent a missing
            # anchor or silently ignore a second, unsupported operation.
            if re.search(r"\b(?:and|then)\b|;", text, re.I):
                fail("Split that drawing request or name each operation explicitly.")
            anchor = grammar(rf"\s+(?:{REL})\s+(.+)$", re.I).search(text)
            if anchor:
                self.resolve(anchor[1])
            reason = RuleReason.UNSUPPORTED
        else:
            reason = RuleReason.UNCERTAIN
        fail("Try: draw a box labeled RAM, or connect RAM to CPU.", reason)


def classify(command, context, answers=()):
    """Return a typed routing decision, not an inference based on UI messages."""
    try:
        if (not isinstance(command,str) or not 0<len(command)<=500
            or not all(c.isprintable() or c in "\t\n\r" for c in command)
            or "\ue000" in command or "\ue001" in command):
            fail("Give one drawing command of at most 500 characters.")
        masked,literals=mask_quotes(command.strip())
        masked=re.sub(r"[\r\n]+",";",masked)
        text=masked.strip().rstrip(".!?").strip()
        if HESITATION.search(text):
            fail("No change. Repeat the final drawing instruction when ready.", RuleReason.SAFETY)
        if norm(text) in ("clear","clear board","clear canvas","clear the board","clear the canvas"):
            return RuleDecision(RuleReason.DIRECT, {"revision":context["revision"],"ops":[{"op":"clear"}]})
        text, prefaced = POLITE.subn("", text, count=1)
        pieces=re.split(r";|,?\s*\b(?:and\s+then|then)\b",text,flags=re.I)
        p=Parser(context,literals,answers,prefaced=bool(prefaced))
        for i,piece in enumerate(pieces):
            try:
                p.clause(piece.strip(),i>0)
            except RuleError as exc:
                # Never forward a partly understood multi-clause transaction.
                if exc.reason is RuleReason.UNSUPPORTED and len(pieces) > 1:
                    fail("Repeat the whole edit using explicit drawing commands.")
                raise
        return RuleDecision(RuleReason.DIRECT, {"revision":p.revision,"ops":p.ops})
    except NeedsChoice as exc:
        return RuleDecision(RuleReason.AMBIGUOUS, {"status":"clarify","message":str(exc)[:80]}, exc.ids)
    except Rejected as exc:
        return RuleDecision(getattr(exc,"reason",RuleReason.INVALID),
                            {"status":"clarify","message":str(exc)[:80]})


def interpret(command, context, answers=()):
    """Stable host wire document and separately retained numbered choice IDs."""
    result = classify(command, context, answers)
    return result.document, result.ids


def propose(command, context):
    """Return only the stable wire contract used by Board, native and SVG runners."""
    return interpret(command, context)[0]
