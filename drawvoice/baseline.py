"""Bounded offline drawing language. It produces data; it never runs user code."""
import re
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


def fail(message):
    raise Rejected(message)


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
    def __init__(self, context, literals, answers=()):
        self.selected = context.get("selected")
        self.answers = iter(answers)
        self.revision = context["revision"]
        self.last = context["last"]
        self.nodes = {n["id"]: dict(n) for n in context["nodes"]}
        self.edges = {e["id"]: dict(e) for e in context["edges"]}
        self.next_ids = dict(context.get("next_ids", {}))
        self.literals = literals
        self.ops = []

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
            fail("No such ID. Name an existing object.")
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
                        fail("Selection is not the requested kind. Select or name the intended object.")
                    return self.selected
                if "select" in name or name in ("this edge","that edge","this arrow","that arrow",
                                                 "that box","that node","this node","that object"):
                    fail("Click the object first or name its ID.")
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
                fail("No such arrow. Name an existing connection.")
        if not quoted:
            if name in ("this box","last box","current box","the last box","the current box",
                        "previous box","the previous box","prior box","the prior box"):
                boxes = [i for i,n in self.nodes.items() if n["kind"] == "box"]
                prior = "previous" in name or "prior" in name
                if len(boxes) >= (2 if prior else 1):
                    return boxes[-2 if prior else -1]
                fail("There is no previous box." if prior else "Draw a box first.")
            if name in ("it","that","this"):
                if len(self.nodes)==1:
                    return next(iter(self.nodes))
                if objects:
                    return self.ask_which("object", list(objects))
                fail("Which object? Name the source or target.")
            if name in ("last","last object","this object","current object") and self.last:
                return self.last
        fail(f'No object named "{target[:33]}". Name an existing object.')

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
            self.nodes[i] = dict(op); self.last=i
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
        if stack:
            count, tail = stack.groups()
            count = NUMBER.get(count.casefold(), int(count) if re.fullmatch(r"[0-9]{1,2}",count) else 0)
            if not 1<=count<=12:
                fail("A stack needs one to twelve instances.")
            kind="box"
        else:
            m=grammar(r"(box|circle|(?:free )?text)(?:\s+(.+))",re.I).fullmatch(text)
            if not m:
                fail("Specify a box, circle, text or stack of one to twelve boxes.")
            kind=norm(m[1]).removeprefix("free "); tail=m[2]; count=1
        heading=grammar(rf"^{PREFIX}\s+",re.I).match(tail)
        if heading:
            tail=tail[heading.end():]
        elif grammar(PREFIX,re.I).fullmatch(tail):
            fail("What should the label say?")
        position=grammar(rf"(.+?)\s+({REL})\s+(.+)",re.I).fullmatch(tail)
        anchor={}
        if position:
            tail, rel, target = position.groups()
            anchor={"direction":PLACEMENT[norm(rel)],"anchor":self.resolve(target)}
        title=self.literal(tail)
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
        connector_syntax=rf"(?:{MOD}\s+)*{ARROW}"
        # Arrows to new shapes use the source most recently created in this staged graph.
        arrow_new=grammar(rf"{ARTICLE}({connector_syntax}) to ((?:a |an |another )?(?:box|circle|(?:free )?text|stack)\b.+)",re.I).fullmatch(body)
        if arrow_new and (draw or continuation):
            source=self.last
            if not source:
                fail("Draw the source object first.")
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
        if draw and grammar(rf"{ARTICLE}(?:box|circle|(?:free )?text|stack|[\w-]+\s+(?:stacked )?boxes)\b",re.I).match(body):
            self.add_op(dict(op="add",id=self.uid("n"),**self.node_spec(body)))
            return
        from_to=grammar(rf"{ARTICLE}({connector_syntax}) from (.+)",re.I).fullmatch(body) if draw else None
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
                fail("Name both endpoints, for example: connect RAM to CPU.")
            self.link(self.resolve(ends[1]),self.resolve(ends[2]),style,title)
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
        fail("Try: draw a box labeled RAM, or connect RAM to CPU.")


def interpret(command, context, answers=()):
    """Parse one atomic command; optional choice evidence stays private to the host."""
    try:
        if (not isinstance(command,str) or not 0<len(command)<=500
            or not all(c.isprintable() or c in "\t\n\r" for c in command)):
            fail("Give one drawing command of at most 500 characters.")
        # Keep line boundaries significant: a pasted second line cannot become a label.
        masked,literals=mask_quotes(command.strip())
        masked=re.sub(r"[\r\n]+",";",masked)
        text=masked.strip().rstrip(".!?").strip()
        if norm(text) in ("clear","clear board","clear canvas","clear the board","clear the canvas"):
            return {"revision":context["revision"],"ops":[{"op":"clear"}]}, ()
        # 'and' between endpoints of an edge reference is not a clause boundary.
        pieces=re.split(r";|,?\s*\b(?:and\s+then|then)\b",text,flags=re.I)
        p=Parser(context,literals,answers)
        for i,piece in enumerate(pieces):
            p.clause(piece.strip(),i>0)
        return {"revision":p.revision,"ops":p.ops}, ()
    except NeedsChoice as exc:
        return {"status":"clarify","message":str(exc)[:80]}, exc.ids
    except Rejected as exc:
        return {"status":"clarify","message":str(exc)[:80]}, ()


def propose(command, context):
    """Return only the stable wire contract used by Board, native and SVG runners."""
    return interpret(command, context)[0]
