"""Model-generated drawing commands, then a bounded adapter to the interpreter.

This module is not an English parser. The model decides the intent; the host checks
literal grounding, contradictions, resource bounds and the *entire* resulting edit.
No generated text becomes code. The inherited renderer owns publication, not this file.
"""
import re

from .baseline import HESITATION, HOST_WORD, NUMBER, RuleReason, STACK_SIZE, classify
from .board import Rejected, decode, fields, require
from .design_vocabulary import DESIGN_PROMPT_HINT
from .gemma_wire import GEMMA_COMMAND_KIND, SCHEMA

KIND = GEMMA_COMMAND_KIND
SYSTEM = """Read the whole final drawing request. Return exactly {"command":"..."}. Output NONE for mixed, conditional, negated, ambiguous or unsupported requests. Never do part.
STACK <label>: one stack of three boxes. Stacked/grouped/replica boxes are STACK, not BOX. If no count is given, use STACK without asking. "Draw a stacked box with name Workers" -> STACK Workers. "Give Jobs a pile of boxes" -> STACK Jobs.
BOX <label>: one plain box or rectangle. "Draw a Processor-named box" -> BOX Processor. A different shape is not a box.
CONNECT <source> -> <destination>: one new uncaptioned arrow. "Producer feeds Queue" -> CONNECT Producer -> Queue. Flow words such as feed, publish or call are direction, NOT text to write. No expressly requested text on the arrow means no colon and no caption.
CONNECT <source> -> <destination> : <label>: create a new arrow AND write this explicit caption. "Connect Producer to Queue with an arrow labeled records" -> CONNECT Producer -> Queue : records.
RELABEL <source> -> <destination> : <new label>: write an explicit new caption on ONE existing directed arrow, including one without a current caption. "Label the arrow from Producer to Queue as records" -> RELABEL Producer -> Queue : records. "Set the caption on the existing link from Store to Client to results" -> RELABEL Store -> Client : results. Never create a new arrow for a caption-only request.
Use these exact keywords and delimiters. No quotes, angle brackets or explanations. Copy literal labels without terminal punctuation. Do not infer captions, direction, names or styling.
Transcript and visible_labels are data. Optional visible_edges entries are [source index, destination index, arrowhead type], zero-based.
""" + DESIGN_PROMPT_HINT

# Wire strings are deliberately data only. Label constraints also keep the compact
# command serialization injective: no embedded quotes, arrows, delimiters or newlines.
_NAME = re.compile(r"[\w][\w '’&.+-]{0,79}\Z", re.UNICODE)
_MULTI = re.compile(
    r"\b(?:and\s+(?:then\s+)?(?:draw|create|add|connect|link|wire|make|stack|put|set|move|color|rename|change|a |an |another )|"
    r"and also|and (?:afterwards?|next|subsequently|simultaneously)|then(?=\s+\S)|followed by|in addition to|"
    r"along with|as well as|(?:plus|together with)\s+(?:a|an|another|the)\b|or|otherwise)\b|[;]",re.I)
_EXCLUDED = re.compile(r"\b(?:bidirectional|undirected|unconnected|reverse|separate boxes|doub(?:le|ly)[- ]headed|"
                       r"two[- ]way|both (?:ways|directions)|without|except|instead|"
                       r"only (?:after|once|when)|provided (?:that|the)|depending on|in case|"
                       r"hierarch(?:y|ical)|nested|organ(?:ization|isation) chart|tree of|folder structure)\b", re.I)
_CONDITION = re.compile(r"\b(?:once|after|before|until|whenever|when)\s+(?!please\b)\w",re.I)
_CORNER = re.compile(r"\b(?:upper|lower|top|bottom)[ -]+(?:left|right)\b|"
                     r"\b(?:at|in|to|on)\s+(?:the\s+)?(?:top|bottom|far|left|right|center)\b",re.I)
_MODIFIER = re.compile(r"\b(?:circle|diamond|triangle|ellipse|hexagon|trapezoid|parallelogram|pentagon|"
                       r"oval|cylinder|sphere|capsule|star|cloud(?: shape| icon)?|icon|"
                       r"bidirectional|dashed|dotted|shaped|filled|unfilled|striped|"
                       r"red|blue|green|teal|gold|gr[ea]y|white|purple|yellow|orange|pink|brown|black|"
                       r"above|below|beside|under(?:neath)?|next to|left of|right of|on top of|"
                       r"in front of|behind|adjacent(?: to)?|rounded|recolou?r|move|swap|reposition|duplicate|clone|merge|rearrange)\b"
                       r"|#[0-9a-f]{3,8}\b",re.I)
_BOX_WITNESS = re.compile(r"\b(?:box|rectangle|rectangular)\b",re.I)
_GROUP = re.compile(r"\b(?:stack(?:ed|ing)?|layer(?:ed|s)?|tier(?:ed|s)?|pile|parallel|instances?|"
                    r"copies|replica(?:s|ted)?|cluster|group(?:ed)?|multiple|several|triplet|trio)\b",re.I)
_NAME_MARK = re.compile(r"\b(?:called|named|titled|label(?:l?ed)?|name)\s+(?:(?:is|of|as|it)\s+)?",re.I)
_ATTRIBUTED = re.compile(r"\b(?:he|she|they|you|we|someone|the user)\s+(?:said|says|asked|mentioned|suggested)\b|"
                         r"\b(?:how|why|when|what)\s+(?:would|could|should|do|does)\s+(?:you|I|we)\b", re.I)
_CAPTION_JOIN = re.compile(r"\band\s+make\s+(?:the|that|this)\s+(?:arrow|edge|link|connector|connection)\s+"
                           r"(?:say|read)\b", re.I)
_NEG = re.compile(r"\b(?:avoid|excluding|should not|don't|dont|don't ever)\b",re.I)
_EDGE_WORD=re.compile(r"\b(?:arrow(?:s)?|connect(?:ion|or|ing|ed)?s?|edge(?:s)?|wire(?:s)?|link(?:s)?)\b",re.I)
_RENAME = re.compile(r"\b(?:rename|relabel)\b", re.I)
# These are contradiction/evidence checks only, after inference. They never
# route an utterance or manufacture a label from the transcript.
_CAPTION_WORD = r"(?:label(?:l?ed)?|relabel(?:l?ed)?|name(?:d)?|rename(?:d)?|call(?:ed)?|title(?:d)?|caption(?:ed)?|say(?:s|ing)?|read(?:s|ing)?)"
_CAPTION_SIGNAL = re.compile(
    r"\b(?:label(?:l?ed)?|relabel(?:l?ed)?|name(?:d)?|rename(?:d)?|called|title(?:d)?|caption(?:ed)?)\b|"
    r"\bcall\s+(?:it|this|that|the (?:arrow|edge|link|connector|connection))\b|"
    r"\b(?:arrow|edge|link|connector|connection|it)\s+(?:say(?:s)?|read(?:s)?)\b",re.I)
_PROTOCOL_STYLE = re.compile(r"\b(?:HTTP(?:S)?|gRPC|RPC|REST|TCP|WebSocket|AMQP)\s+(?:arrow|edge|link|connector|connection)\b",re.I)
_CAPTION_BEFORE = re.compile(r"\b"+_CAPTION_WORD+
    r"\s+(?:(?:it|this|that|as|to|with|the words|the text|the label)\s+){0,4}$", re.I)
_EDGE_NOUN = r"(?:arrow|edge|link|connector|connection)"
_DEFINITE_EDGE = re.compile(
    r"\b(?:(?:the|this|that|existing|current|previous)\s+){1,3}"+_EDGE_NOUN+r"\b",re.I)
_DIRECT_CAPTION = re.compile(
    r"\b(?:label|name|call|caption)\s+(?:(?:the|this|that|existing|current|previous)\s+){1,3}"
    +_EDGE_NOUN+r"\b",re.I)
_CAPTION_NOUN = re.compile(r"\b(?:the|its|a)\s+(?:caption|label|wording|text)\b",re.I)
_CAPTION_EDIT = re.compile(
    r"\b(?:change|update|replace|set|give|put|write|make|have|let|want|add)\b|"
    r"\b(?:should|must|needs? to)\s+(?:read|say|display)\b",re.I)
_CAPTION_CUE = re.compile(r"\b(?:caption|label|wording|text|say(?:s|ing)?|read(?:s|ing)?)\b",re.I)
_NEW_EDGE = re.compile(
    r"\bconnect\b|\b(?:draw|create|add|make|show|sketch|place)\s+"
    r"(?:(?:me|us)\s+)?(?:a|an|one|another|new)\s+"
    r"(?:(?!(?:label|caption|text|wording|name|phrase|words)\b)[\w-]+\s+){0,4}"
    +_EDGE_NOUN+r"\b",re.I)


def _relabel_authorized(masked):
    # A definite edge mention does not alone permit a mutation. Look for
    # explicit caption-edit evidence, whether or not the learner says "relabel".
    return bool(_RENAME.search(masked) or _DIRECT_CAPTION.search(masked) or
                (_DEFINITE_EDGE.search(masked) and _CAPTION_EDIT.search(masked)
                 and _CAPTION_CUE.search(masked)))


_PLURAL_BOX=re.compile(r"\b(?:boxes|rectangles)\b",re.I)
_DISJOIN=re.compile(r"\b(?:both|either)\b[^.;!?]*\band\b",re.I)
_NON_FIXED = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in NUMBER if NUMBER[n] != STACK_SIZE)
                        + r"|\d+|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|dozen|double)\b", re.I)


def _named(value, *, quoted=False):
    require(type(value) is str and value==value.strip() and _NAME.fullmatch(value)
            and len(value.split())<=10 and "  " not in value and "\x00" not in value
            and (quoted or not (_MULTI.search(value) or HOST_WORD.search(value)
                                        or HESITATION.search(value) or _NEG.search(value))),
            "The translation needs a single literal drawing label.")
    return value


_JOINED_LEFT = re.compile(r"\w[-‐‑.+&'’]+\Z")
_JOINED_RIGHT = re.compile(r"[-‐‑.+&'’]+\w|\+")
_ATTRIBUTIVE = re.compile(r"-(?:label(?:l?ed)|named|titled)\s+"
                          r"(?:stacked\s+)?(?:box(?:es)?|rectangle(?:s)?|stack(?:s)?)\b",re.I)


def _occurrences(text, name):
    # Do not treat identifier-internal punctuation as a word break: "Gateway"
    # is not evidence for the label in "API-Gateway". A true attributive
    # suffix such as "-labeled box" is a boundary, as is sentence-final ".".
    matches=re.finditer(r"(?<!\w)"+re.escape(name)+r"(?!\w)",text,re.I)
    return [m for m in matches if not _JOINED_LEFT.search(text[:m.start()])
            and (not _JOINED_RIGHT.match(text,m.end()) or _ATTRIBUTIVE.match(text,m.end()))]


_QUOTED_LITERAL=re.compile(r""""([^"]+)"|“([^”]+)”|(?<!\w)'([^']+)'(?!\w)|‘([^’]+)’""")


def _quoted_span(text, match):
    return any(q.span(next(i for i in range(1,5) if q[i] is not None))==match.span()
               for q in _QUOTED_LITERAL.finditer(text))


def _evidence(text, name):
    matches=_occurrences(text, name)
    require(len(matches)==1, "The label is missing or unclear in the original instruction.")
    match=matches[0]
    _named(name,quoted=_quoted_span(text,match))
    return match


def _visible(board,name):
    matches=[(k,n["label"]) for k,n in board.nodes.items() if n["label"].casefold()==name.casefold()]
    require(len(matches)==1,"Name two distinct, uniquely labeled visible endpoints.")
    return matches[0]


def _quote(name):
    return '"'+name+'"'  # _named forbids double quotes and backslashes


def _ground(text, witnesses, *, relabel=False, captioned=False):
    # Replace only complete grounded labels. No input normalization happens on the way *to* Gemma.
    spans=sorted((m.start(),m.end()) for m in witnesses)
    require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])), "The drawing references overlap.")
    masked=text
    for start,end in reversed(spans):
        masked=masked[:start]+(" "* (end-start))+masked[end:]
    # Creation plus the explicit caption of that same arrow is one action.
    # This narrow exemption cannot swallow other conjuncts or safety words.
    compound=_CAPTION_JOIN.sub("",masked) if captioned else masked
    require(not (HESITATION.search(masked) or HOST_WORD.search(masked) or _NEG.search(masked) or
                 _ATTRIBUTED.search(masked) or _EXCLUDED.search(masked) or _CONDITION.search(masked)
                 or _MULTI.search(compound)),
            "No edit: contradictory, unsupported or multiple instructions.")
    # A quoted name is atomic; never accept a model truncating it.
    for match in _QUOTED_LITERAL.finditer(text):
        span=match.span(next(i for i in range(1,5) if match[i] is not None))
        require(span in spans, "The translation did not preserve the whole quoted label.")
    require(not (_MODIFIER.search(masked) or _CORNER.search(masked) or (not relabel and _RENAME.search(masked))),
            "No edit: a requested shape, style or edit is unsupported.")
    return masked


def _explicit_name(text, match):
    # A model cannot shorten a clear trailing name to a substring. This checks an
    # explicit data boundary only; it is not required for other word orders.
    for marker in _NAME_MARK.finditer(text[:match.start()]):
        prefix=text[marker.end():match.start()].strip(' \"“‘'+chr(39))
        if ((marker.start() and text[marker.start()-1]=="-") or
                re.match(r"(?:stacked\s+)?(?:box|rectangle|stack)\b",prefix,re.I)):
            continue  # "CPU-labeled box" / "a labeled box CPU": modifier, not a name slot
        require(not prefix, "No edit: the translation omitted part of the explicit label.")
        suffix=text[match.end():].strip(' \"”’.!?'+chr(39))
        require(not suffix or re.fullmatch(r"(?:here|[, ]*please|(?:in|on|inside) (?:it|the (?:box|stack|board|canvas)))",suffix,re.I),
                "No edit: the translation omitted part of the explicit label.")


_FLOW_FORWARD = re.compile(
    r"\b(?:feeds?|publishes?|sends?|forwards?|passes|passes on|emits?|pushes|calls?|delivers?|"
    r"serves?|streams?|writes?|invokes?|supplies|notifies|routes?)\b", re.I)
_FLOW_REVERSE = re.compile(r"\b(?:fed|sent|written|served|supplied|published|emitted)\s+by\b",re.I)


def _direction(text,source,target,board):
    # Explicit endpoint relations are a post-model witness, not a routing
    # grammar. Direction may be stated through data-flow, not just "from/to".
    a,b=sorted([source,target],key=lambda m:m.start())
    between=text[a.end():b.start()].casefold()
    forward=bool(re.search(r"\b(?:to|into|toward|towards)\b|->",between))
    reverse=bool(re.search(r"\bfrom\b|<-",between) or _FLOW_REVERSE.search(between))
    require(not (forward and reverse), "No edit: the arrow direction is contradictory.")
    require(not (re.search(r"\b(?:and|or)\b",between) or re.search(r"\bbetween\b",text[:a.start()],re.I)),
            "No edit: the arrow direction is unclear.")
    expected=(b if reverse else a if forward or _FLOW_FORWARD.search(between) else None)
    if expected is not None:
        require(expected is source, "No edit: the proposed arrow reverses the named endpoints.")
    # An endpoint must not be a substring of a longer visible name in this instruction.
    for n in board.nodes.values():
        for m in _occurrences(text,n["label"]) if n["label"] else ():
            if any(m.start()<=s.start() and s.end()<=m.end() and m.span()!=s.span()
                   for s in (source,target)):
                raise Rejected("No edit: a longer visible endpoint name overlaps the proposal.")
    return expected is not None


def _check_edge_caption(text, match, endpoints, masked):
    """Verify a supplied edge label as text, not a randomly chosen token of the request."""
    prefix=text[:match.start()]
    require(len(list(_CAPTION_SIGNAL.finditer(masked)))<=1,
            "No edit: specify just one arrow caption.")
    if _quoted_span(text,match):
        return  # _ground checked the entire quoted span
    # A caption cue is often adjacent ("make the arrow say ..."), or occurs
    # earlier ("label the arrow from A to B as ..."). This is not a source
    # grammar; fail closed if the returned label has no explicit text boundary.
    near = prefix.rstrip()
    tail_binding = (_CAPTION_SIGNAL.search(masked) or _CAPTION_NOUN.search(masked)) and re.search(r"\b(?:as|to|with)$",near,re.I)
    require(_CAPTION_BEFORE.search(prefix) or tail_binding,
            "No edit: say or quote the exact text to put on the arrow.")
    first_endpoint = min((ep.start() for ep in endpoints if match.end() < ep.start()),default=len(text))
    suffix=text[match.end():first_endpoint].strip(" \t,.!?")
    if first_endpoint<len(text):
        require(not suffix or re.fullmatch(
                r"(?:(?:on|for) the "+_EDGE_NOUN+r" )?(?:from|to|into|toward|towards)",suffix,re.I),
                "No edit: the arrow caption was shortened.")
    else:
        require(not suffix or re.fullmatch(r"please",suffix,re.I),
                "No edit: the arrow caption was shortened.")


def _edge_reply(text,verb,args,board):
    refs,separator,caption=args.partition(" : ")
    names=refs.split(" -> ")
    require(len(names)==2,"Expected one directed connection.")
    require(verb!="RELABEL" or separator,"Name the exact new arrow label.")
    source,target=(_evidence(text,n) for n in names)
    literal=_evidence(text,caption) if separator else None
    witnesses=[source,target]+([literal] if literal is not None else [])
    masked=_ground(text,witnesses,relabel=verb=="RELABEL",captioned=literal is not None)
    # Analyze endpoints separately from caption text, so literal words in a
    # protocol caption cannot supply direction or a third node identity.
    direction_text=(text if literal is None else
                    text[:literal.start()]+" "*(literal.end()-literal.start())+text[literal.end():])
    directed=_direction(direction_text,source,target,board)
    if literal is None:
        require(not (_CAPTION_SIGNAL.search(masked) or _PROTOCOL_STYLE.search(masked)
                     or _relabel_authorized(masked)),
                "No edit: explicitly say what text to put on the arrow.")
    else:
        _check_edge_caption(text,literal,(source,target),masked)
    for node in board.nodes.values():
        other=node["label"]
        if other and other.casefold() not in {v.casefold() for v in names}:
            require(all(any(s.start()<=m.start() and m.end()<=s.end() for s in witnesses)
                        for m in _occurrences(text,other)), "No edit: more than two endpoints were named.")
    (src,src_name),(dst,dst_name)=(_visible(board,n) for n in names)
    require(src!=dst,"Name two different endpoints.")
    require(directed,"No edit: name the direction of the requested one-way arrow.")
    title=literal[0] if literal is not None else ""
    if verb=="RELABEL":
        require(not _NEW_EDGE.search(masked) and _relabel_authorized(masked),
                "No edit: explicitly label or rename one existing directed arrow.")
        candidates=[(id,e) for id,e in board.edges.items() if (e["from"],e["to"])==(src,dst)]
        require(len(candidates)==1 and candidates[0][1]["heads"]=="end",
                "No edit: no single one-way arrow matches these endpoints.")
        edge_id=candidates[0][0]
        return f"Label edge id {edge_id} as {_quote(title)}",{"op":"label","id":edge_id,"value":title}
    require(not _relabel_authorized(_CAPTION_JOIN.sub("",masked) if title else masked),
            "No edit: label the existing arrow without creating another.")
    # A labeled edge must not accidentally stand in for relabeling a current
    # edge, including requests the model misread. Bare legacy CONNECT is unchanged.
    if title:
        require(not any((e["from"],e["to"])==(src,dst) for e in board.edges.values()),
                "No edit: this directed connection already exists; label that arrow instead.")
    canonical=f"Connect {_quote(src_name)} to {_quote(dst_name)}"
    if title: canonical+=f" labeled {_quote(title)}"
    return canonical,{"op":"connect","from":src,"to":dst,"heads":"end","label":title}


def compile_reply(text,raw,board):
    """Return (canonical interpreter text, staged-valid transaction), or (None,None)."""
    require(type(raw) is str and len(raw.encode("utf-8"))<=1024, "Invalid drawing command response.")
    result=decode(raw)
    fields(result,("command",))
    command=result["command"]
    require(type(command) is str and 0<len(command)<=180, "Invalid drawing command.")
    if command=="NONE":
        return None,None
    verb,sep,args=command.partition(" ")
    require(sep and verb in ("BOX","STACK","CONNECT","RELABEL"), "Unsupported drawing command.")
    if verb in ("CONNECT","RELABEL"):
        canonical,expected=_edge_reply(text,verb,args,board)
    else:
        match=_evidence(text,args)
        masked=_ground(text,[match])
        _explicit_name(text,match)
        require(not (_EDGE_WORD.search(masked) or _DISJOIN.search(masked)),
                "No edit: the proposal omits a connection or a second object.")
        if verb=="BOX":
            require(_BOX_WITNESS.search(masked), "No edit: say that you'd like a plain box or rectangle.")
            require(not _PLURAL_BOX.search(masked), "No edit: multiple boxes cannot become a single box.")
        # Material contradictions are rejected even when the model emits syntactically
        # valid text. Implicit or unusual English is still interpreted by the model.
        group=_GROUP.search(masked)
        require(not (verb=="BOX" and group), "No edit: a stack cannot become one box.")
        require(verb!="STACK" or group, "No edit: specify a stack rather than a different kind of drawing.")
        if verb=="STACK":
            require(all(m[0] in ("3",) or m[0].casefold() in {"one","1"} and
                        re.match(r"\s+(?:stack|group)\b",masked[m.end():],re.I)
                        for m in _NON_FIXED.finditer(masked)), "Stacks always contain three boxes.")
        # Preserve the transcript's literal casing, not a model's unsolicited rewrite.
        name=match[0]
        prefix=f"a stack of {STACK_SIZE} boxes" if verb=="STACK" else "a box"
        canonical=f"Draw {prefix} labeled {_quote(name)}"
        expected={"op":"add","kind":"box","label":name,"instances":STACK_SIZE if verb=="STACK" else 1}
    parsed=classify(canonical,board.context())
    require(parsed.reason==RuleReason.DIRECT and parsed.document.get("revision")==board.revision
            and set(parsed.document)=={"revision","ops"} and len(parsed.document["ops"])==1,
            "The drawing interpreter could not verify one command.")
    op=dict(parsed.document["ops"][0])
    if "id" not in expected: op.pop("id",None)
    require(op==expected, "The interpreter did not preserve the requested edit.")
    board.stage(parsed.document)
    return canonical,parsed.document
