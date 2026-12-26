"""Archived stack-only experiment witnesses, replay and regression only."""
import re

from drawvoice.baseline import (HESITATION, HOST_WORD, NUMBER, POLITE, STACK_SIZE,
                       STACK_SIZE_MESSAGE, RuleReason, classify, mask_quotes)
from drawvoice.board import COLORS, Rejected, label, require

# Dedicated stack requests never carry the graph or identifiers to the model.
SYSTEM = ("Classify the user's drawing request as one new stack or group of boxes/replicas, or neither. "
          "Return only a JSON object with intent set to stack for a new stack, or none otherwise. "
          "Do not output any label, count or drawing instruction.")
SCHEMA = {"type":"object", "properties":{"intent":{"type":"string","enum":["stack","none"]}},
          "required":["intent"],"additionalProperties":False}

_GROUP = re.compile(r"\b(?:stack(?:ed)?|pile|parallel|replicas?|replicated|copies|instances?|group(?:ed)?)\b", re.I)
_CREATE = re.compile(r"^(?:draw|add|make|create|sketch|show|put|represent|visuali[sz]e|display|give\s+me|stack|place)\b", re.I)
_FORBID = re.compile(r"\b(?:and|or|but|then|above|below|next|left|right|near|behind|under|to the|"
                     r"at least|at most|up to|between|about|around|roughly|approximately|more than|less than|"
                     r"tomorrow|yesterday|now|later|today|tonight|when|first|last|next|prior|only if|"
                     r"beside|adjacent|alongside|underneath|over|on|besides|against|rightward|leftward|"
                     r"except|without|instead|versus|from|before|after|separate|individual|standalone|each|"
                     r"top|bottom|side by side|horizontal(?:ly)?|vertical(?:ly)?|"
                     r"arrow|edge|link|connect(?:ed|ion)?|circle|diamond|line|color(?:ed)?|colou?r|move|"
                     r"rename|change|update|scale|resize|existing|those|these|this|that|it|them|"
                     r"double|triple|couple|dozen|half|point|minus|negative|do not)\b", re.I)
# Anchor label spans independently of the model. Words are structural only for this tiny intent:
# remove their *spans*, with any contiguous remainder required to be exactly one literal name.
_STRUCT = set(("a an the please me us as into of with in using called named name labeled labelled label "
               "titled title boxes box stack stacked stacking pile parallel identical copies copy replicas replica "
               "replicated instances instance grouped group draw create add put show sketch make represent "
               "visualize visualise display give place").split())
_NOS = set(("zero thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty "
            "sixty seventy eighty ninety hundred thousand first second third fourth fifth sixth single").split())
_WORDS = re.compile(r"\ue000\d+\ue001|[\w]+(?:[-'][\w]+)*|[^\s]", re.UNICODE)
# Split numeric shape idioms ("three-box stack") only; never rewrite a label.
_NUMERIC_COMPOUND = re.compile(
    r"(?<![\w-])([0-9]+|"+"|".join(NUMBER)+r")-(?=(?:box(?:es)?|stacks?|groups?)\b)",re.I)
_UNNUMBERED = {"some","multiple","many","few","several"}
_NAMING = re.compile(r"\b(?:label(?:l?ed)?|name[ds]?|called|title[d]?)\s+(?:(?:of|as)\s+)?",re.I)
_TRAILING_GROUP = re.compile(r"\s+(?:(?:as|in|into)\s+(?:a|one)\s+(?:stack|group)|(?:with|of)\s+"
                             r"(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|some|several)"
                             r"\s+(?:boxes|copies|instances|replicas))\s*$",re.I)
_NAME = re.compile(r"[\w][\w .+&'-]{0,79}\Z",re.UNICODE)


def stack_candidate(text):
    """Routing hint ONLY. It never authorizes an operation or copies model-written fields."""
    if type(text) is not str or not text or len(text)>500: return False
    try: masked, _ = mask_quotes(text.strip())
    except Rejected: return False
    return bool(_GROUP.search(masked))


def stack_fields(text):
    """Return the sole original literal label and witnessed cardinality; reject compound/unclear scope."""
    require(type(text) is str and 0<len(text)<=500 and all(c.isprintable() for c in text)
            and not any(c in text for c in ("\ue000","\ue001")), "Use one short stack request.")
    masked,literals=mask_quotes(text.strip())
    syntax=POLITE.sub("",masked,count=1).strip().rstrip(".!?").strip()
    require(_GROUP.search(syntax) and _CREATE.match(syntax) and not (
            HESITATION.search(syntax) or HOST_WORD.search(syntax) or _FORBID.search(syntax) or
            re.search(r"[.,;:/?!(){}<>\\]|\s[-+]\d",syntax) or
            re.search(r"\b(?:draw|add|make|create|sketch|represent|display|execute|ignore|remove|convert)\b",
                      syntax[_CREATE.match(syntax).end():],re.I)),
            "Specify one new stack without extra operations, positioning or qualifiers.")
    require(len(literals)<=1,"Specify one stack label.")
    # Preserve a named suffix literally. Otherwise e.g. "Cache Group" silently becomes "Cache".
    # Named digits may be data (Tier 2), not the quantity of replicas.
    if not literals:
        naming=list(_NAMING.finditer(syntax))
        require(len(naming)<=1, "Identify one stack label.")
        if naming:
            start=naming[0].end()
            trailer=_TRAILING_GROUP.search(syntax,start)
            end=trailer.start() if trailer else len(syntax)
            explicit=syntax[start:end].strip()
            require(_NAME.fullmatch(explicit) and len(explicit.split())<=6 and
                    not any(w.casefold() in COLORS or w.casefold() in _UNNUMBERED
                            for w in explicit.split()),
                    "Use one explicit stack label.")
            # If the suffix could itself be a count clause, quote it as literal data.
            require(not re.search(r"\b(?:with|of|instances?|replicas?|boxes|copies|count|quantity)\s+"
                                  r"(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b",explicit,re.I),
                    "Separate the stack label and count.")
            literals=[explicit]
            syntax=syntax[:start]+"\ue0000\ue001"+syntax[end:]
    require(_GROUP.search(syntax),"Say which new stack of boxes to draw.")
    syntax=_NUMERIC_COMPOUND.sub(r"\1 ",syntax)
    # "One stack/group" counts containers, not the replicas inside. Never infer a singleton from it.
    container=r"\b(?:[0-9]+|"+"|".join(NUMBER)+r")(?=\s+(?:stacks?|groups?)\b)"
    containers=list(re.finditer(container,syntax,re.I))
    require(len(containers)<=1 and all(m[0].casefold() in {"1","one"} for m in containers),
            "Specify one stack and its number of boxes, not multiple stacks.")
    syntax=re.sub(container,"a",syntax,flags=re.I)
    counts=[]; spans=[]; indefinite=False
    for m in _WORDS.finditer(syntax):
        token=m[0]; w=token.casefold()
        if w in _STRUCT: continue
        if w in _UNNUMBERED:
            indefinite=True
            continue
        if w in NUMBER or w.isdecimal():
            require(w in NUMBER or (w.isascii() and len(w)<=2 and (len(w)==1 or w[0]!="0")),
                    STACK_SIZE_MESSAGE)
            n=NUMBER[w] if w in NUMBER else int(w)
            require(n==STACK_SIZE, STACK_SIZE_MESSAGE)
            counts.append(n)
        else:
            require(w not in _NOS and w not in COLORS and not (
                    re.search(r"(?:^|[-'])\d+(?:st|nd|rd|th)?(?:$|[-'])",w)
                    or any(p in NUMBER or p in _NOS for p in w.split("-") if "-" in w)),
                    "Specify one literal label and an exact count.")
            spans.append(m.span())
    require(len(counts)<=1 and not (counts and indefinite), "Give only one count.")
    require(spans,"What should the stack be called?")
    # Nonadjacent residual tokens would combine disconnected evidence into a made-up name.
    require(all(syntax[a[1]:b[0]].isspace() for a,b in zip(spans,spans[1:])),
            "Identify the stack with one explicit label.")
    source=syntax[spans[0][0]:spans[-1][1]]
    if literals:
        require(source=="\ue0000\ue001","Identify the stack with one explicit label.")
        title=literals[0]
    else:
        require(_NAME.fullmatch(source) and len(source.split())<=6 and
                # Permit multiword unquoted labels only when introduced explicitly.
                (len(spans)==1 or re.search(r"\b(?:label(?:l?ed)?|name[ds]?|called|title[d]?)\s+(?:of\s+|as\s+)?$",
                                              syntax[:spans[0][0]],re.I)),
                "Quote a multiword stack label if it is not explicitly named.")
        title=source
    label(title)
    require(title==title.strip() and not any(c in title for c in ("\ue000","\ue001")),
            "Invalid stack label.")
    return title,counts[0] if counts else None


def compile_stack(board, title):
    """Use the ordinary deterministic parser and verify its entire result before staging."""
    label(title)
    count=STACK_SIZE
    # Existing parser uses backslash escapes only inside a quoted literal, not JSON escapes.
    quoted='"'+title.replace('\\','\\\\').replace('"','\\"')+'"'
    canonical=f"Draw a stack of {count} boxes labeled {quoted}"
    decision=classify(canonical,board.context())
    require(decision.reason==RuleReason.DIRECT, "Canonical stack instruction was not accepted.")
    doc=decision.document
    require(set(doc)=={"revision","ops"} and doc["revision"]==board.revision and len(doc["ops"])==1,
            "Canonical command did not create exactly one stack.")
    op=doc["ops"][0]
    require(set(op)=={"op","id","kind","label","instances"} and op["op"]=="add" and
            op["kind"]=="box" and op["label"]==title and op["instances"]==count,
            "Canonical command did not preserve the stack.")
    board.stage(doc)
    return canonical,doc
