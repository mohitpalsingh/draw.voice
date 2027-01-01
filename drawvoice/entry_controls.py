"""Veto-only witness for closed model-proposed controls. No raw-text dispatch."""
from dataclasses import replace
import re
from . import label_registry
from .board import decode, Rejected
from .model_authority import MAX_REPLY_BYTES
# Initialized before consultation so the source text can veto ONLY an existing model decision.
WITNESS = {
 'UNDO': {'undo','undo that'}, 'REDO':{'redo','redo that'},
 'STOP': {'cancel','stop','stop listening','mic off','microphone off'},
 'EXPORT': {'export','export svg'},
 'NORMALIZE': {'normalize labels'},
}
def read_control(raw):
    if type(raw) is not str or len(raw.encode())>MAX_REPLY_BYTES: return None
    try: doc=decode(raw)
    except (Rejected,TypeError,ValueError,UnicodeError):return None
    if type(doc) is not dict or set(doc)!={'v','ops'} or doc['v']!='plan' or type(doc['ops']) is not list or len(doc['ops'])!=1: return None
    statement=doc['ops'][0]
    if type(statement) is not str: return None
    for name in WITNESS:
        if statement=='CONTROL '+name:return name
    return None
def control_payload(name, transcript,source,board):
    if name not in WITNESS or type(transcript) is not str: return None
    if " ".join(transcript.casefold().strip().rstrip(".!?").split()) not in WITNESS[name]: return None
    if name=='NORMALIZE':
        if source!='typed':return None
        try: cand,delta=board.stage_label_normalization()
        except Rejected:return None
        if not cand or not delta:return None
        # No canvas-order guess: legacy duplicate/blank nodes and coincident
        # arrows are not safely recognizable in the current text-only panel.
        # The all-or-nothing proposal may only name unlabelled standalone arrows
        # whose visible endpoints uniquely identify the one changed edge.
        rows = _normalization_rows(board, delta)
        if rows is None:
            return None
    else:rows=({'STOP':'Stop listening?','EXPORT':'Open the SVG export dialog?',
                'UNDO':'Undo the last edit?','REDO':'Redo the last undone edit?'}[name],)
    return "control:"+name,rows
def _normalization_rows(board, delta):
    if not 1 <= len(delta) <= 2:
        return None
    names = {}
    for obj in (*board.nodes.values(), *board.edges.values()):
        key = label_registry.key(obj["label"])
        names[key] = names.get(key, 0) + 1
    rows = ["Name these arrows:"]
    for ident, old, new in delta:
        edge = board.edges.get(ident)
        if old.strip() or edge is None or edge["heads"] != "end":
            return None
        source, target = edge["from"], edge["to"]
        if source == target or sum(
            {other["from"], other["to"]} == {source, target}
            for other in board.edges.values()
        ) != 1:
            return None
        endpoints = [board.nodes.get(key) for key in (source, target)]
        if any(node is None or node["kind"] != "box" or node["instances"] != 1 for node in endpoints):
            return None
        points = [(node["x"], node["y"]) for node in endpoints]
        if any(sum((node["x"], node["y"]) == point for node in board.nodes.values()) != 1
               for point in points):
            return None
        labels = [node["label"] for node in endpoints]
        if any(not re.fullmatch(r"[A-Za-z0-9]+(?: [A-Za-z0-9]+)*", value)
               or names[label_registry.key(value)] != 1 for value in labels):
            return None
        row = f"{labels[0]} → {labels[1]}: unnamed → {new}"
        if len(row) > 55:
            return None
        rows.append(row)
    return tuple(rows)


def approved_control(c,p):
    name=p.document.removeprefix("control:")
    current=control_payload(name,p.inference.request.transcript,p.inference.turn.source,c.board)
    if not current or current[1] != p.rows:return False
    if name=='STOP':
        c.cancel("Listening stopped.");return True
    if name=='EXPORT':
        c.phase="listening" if c.session is not None else "ready"
        return c.queue_approved_export(p)  # file picker still required
    if name=='UNDO':cand=c.board.stage_undo()
    elif name=='REDO':cand=c.board.stage_redo()
    elif name=='NORMALIZE':cand,_=c.board.stage_label_normalization()
    else:return False
    if cand is None:
        c._notice("Nothing to apply.");return False
    if not c.stage_host(cand,{"UNDO":"Undone.","REDO":"Redone.","NORMALIZE":"Labels normalized."}[name]):return False
    c._model_stage=replace(p.inference,turn_deadline=p.expires,review_bound=True)
    return True
