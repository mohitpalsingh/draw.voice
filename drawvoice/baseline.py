"""Explicit offline baseline for measuring model improvements. Never a silent fallback."""
import re
from .board import Rejected

def propose(command, context):
    text=command.strip().rstrip(".!?")
    nodes=context["nodes"]; edges=context["edges"]; last=context["last"]
    by_label={n["id"]:n["id"] for n in nodes}
    def resolve(s):
        s=s.strip().strip('"\'')
        if s.lower() in ("this","this box","last","last box","it","current box") and last:return last
        if s.lower() in ("previous box","previous","prior box") and len(nodes)>1:return nodes[-2]["id"]
        matches=[n["id"] for n in nodes if n["label"].casefold()==s.casefold() or n["id"]==s]
        if len(matches)!=1:raise Rejected("Name one existing object explicitly.")
        return matches[0]
    def uid(prefix):
        used={n["id"] for n in nodes+edges}
        return next(prefix+str(i) for i in range(1,100) if prefix+str(i) not in used)
    def pack(*ops):return {"revision":context["revision"],"ops":list(ops)}
    if text.lower() in ("clear","clear canvas","clear the canvas"):return pack({"op":"clear"})
    m=re.fullmatch(r"(?:create|draw|add) (?:a |an )?(box|circle|text)(?:\s+(?:with (?:the )?(?:title|label)(?: as)?|titled|labelled|labeled|named|called))?\s+(.+?)(?:\s+(above|below|to the left of|to the right of)\s+(.+))?",text,re.I)
    if m:
        kind,title,direction,anchor=m.groups()
        op={"op":"add","id":uid("n"),"kind":kind.lower(),"label":title.strip('"\'')}
        if direction:op.update(anchor=resolve(anchor),direction={"above":"up","below":"down","to the left of":"left","to the right of":"right"}[direction.lower()])
        return pack(op)
    m=re.fullmatch(r"(?:connect|draw (?:a )?(?:(?:double[- ]headed|single[- ]headed) )?arrow from)\s+(.+?)\s+to\s+(.+?)(?:\s+with (?:a )?(double[- ]headed|single[- ]headed) arrow)?(?:\s+(?:labeled|labelled|called)\s+(.+))?",text,re.I)
    if m:
        source,target,heads,title=m.groups()
        return pack({"op":"connect","id":uid("e"),"from":resolve(source),"to":resolve(target),"heads":"both" if "double" in text.lower() else "end","label":(title or "").strip('"\'')})
    m=re.fullmatch(r"(?:rename|label)\s+(.+?)\s+(?:to|as)\s+(.+)",text,re.I)
    if m:return pack({"op":"label","id":resolve(m[1]),"value":m[2].strip('"\'')})
    m=re.fullmatch(r"(?:delete|remove)\s+(.+)",text,re.I)
    if m:return pack({"op":"delete","id":resolve(m[1])})
    return {"status":"clarify","message":"Try: create a box titled RAM; connect RAM to CPU; rename CPU to Processor."}
