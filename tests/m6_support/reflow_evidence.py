"""Test-only M6 structural evidence for explicit, atomic host auto re-layout.

This observes the one model-authored link and literal host move list. It never
asks the reflow optimizer for an answer, writes preferences, invokes model
inference, clicks a control, or grants authority. Native glyph acceptance is
still an independent optical review of the original foreground PNG.
"""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from math import isfinite
from unicodedata import normalize

from drawvoice import label_registry
from drawvoice.board import Board, HISTORY_LIMIT, POSITION_LIMIT, check_placement
from drawvoice.geometry import build_geometry


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def fingerprint(value):
    return sha256(canonical(value).encode()).hexdigest()


def same(a,b):
    return canonical(a)==canonical(b)


def graph_order(snapshot):
    return [list(snapshot[g]) for g in ("nodes","edges")]


def exact_graph(a,b):
    return same(a,b) and graph_order(a)==graph_order(b)


def exact_ledger(a,b):
    return (same(a,b) and all([graph_order(g) for g in a[k]]==[graph_order(g) for g in b[k]]
                               for k in ("history","redo")))


def _auto_list(value,nodes):
    if (type(value) is not list or any(type(i) is not str for i in value)
            or value!=sorted(set(value)) or any(i not in nodes or nodes[i]["kind"]!="box" for i in value)):
        raise ValueError("Invalid observed automatic placement provenance")
    return value


def _observed_auto(value,nodes):
    if type(value) is not frozenset:
        raise ValueError("Placement provenance is not the exact immutable set")
    return _auto_list(sorted(value),nodes)


def placement_ledger(board):
    """Capture exact actual provenance, rejecting broken parallel histories."""
    if (type(board.position_history) is not list or type(board.position_redo) is not list
            or len(board.position_history)!=len(board.history) or len(board.position_redo)!=len(board.redo_history)
            or max(len(board.history),len(board.redo_history))>HISTORY_LIMIT):
        raise ValueError("Position ledger does not align with graph ledger")
    return {"auto_nodes":_observed_auto(board.auto_nodes,board.nodes),
            "position_history":[_observed_auto(auto,g["nodes"]) for auto,g in zip(board.position_history,board.history)],
            "position_redo":[_observed_auto(auto,g["nodes"]) for auto,g in zip(board.position_redo,board.redo_history)]}


def restore_board(snapshot,ledger):
    """Reconstruct detached analysis input; not an app edit or load."""
    auto=_auto_list(ledger["auto_nodes"],snapshot["nodes"])
    if len(ledger["position_history"])!=len(ledger["history"]) or len(ledger["position_redo"])!=len(ledger["redo"]):
        raise ValueError("Invalid historical provenance")
    hist=[frozenset(_auto_list(a,s["nodes"])) for a,s in zip(ledger["position_history"],ledger["history"])]
    redo=[frozenset(_auto_list(a,s["nodes"])) for a,s in zip(ledger["position_redo"],ledger["redo"])]
    return Board(nodes=deepcopy(snapshot["nodes"]),edges=deepcopy(snapshot["edges"]),revision=snapshot["revision"],
                 last=snapshot["last"],next_ids=dict(ledger["ids"]),next_labels=dict(ledger["labels"]),
                 history=deepcopy(ledger["history"]),redo_history=deepcopy(ledger["redo"]),
                 auto_nodes=frozenset(auto),position_history=hist,position_redo=redo)


def extend_edit_ledger(wanted,before,old_ledger,ident,group):
    """Public node-only creation is unanchored; links retain provenance."""
    wanted["position_history"]=(old_ledger["position_history"]+[old_ledger["auto_nodes"]])[-HISTORY_LIMIT:]
    wanted["position_redo"]=[]
    wanted["auto_nodes"]=sorted(set(old_ledger["auto_nodes"])|({ident} if group=="nodes" else set()))
    _auto_list(old_ledger["auto_nodes"],before["nodes"])
    return wanted


def undo_ledger(previous,ledger):
    wanted=deepcopy(ledger)
    if (not wanted["history"] or len(wanted["history"])!=len(wanted["position_history"])
            or len(wanted["redo"])!=len(wanted["position_redo"])):
        raise ValueError("Missing atomic undo provenance")
    restored=wanted["history"].pop()
    wanted["redo"]=(wanted["redo"]+[previous])[-HISTORY_LIMIT:]
    wanted["position_redo"]=(wanted["position_redo"]+[wanted["auto_nodes"]])[-HISTORY_LIMIT:]
    wanted["auto_nodes"]=wanted["position_history"].pop()
    return restored,wanted


def _board_key(board):
    return fingerprint((board.snapshot(),board.next_ids,board.next_labels,sorted(board.auto_nodes)))


def _point(value):
    if (type(value) is not list or len(value)!=2 or any(type(v) not in (int,float) or not isfinite(v)
            or abs(v)>POSITION_LIMIT or round(v,6)!=v for v in value)):
        raise ValueError("Invalid literal reviewed coordinate")
    return value


def move_row(label,old,new):
    def point(p): return "("+",".join(format(x,".6f").rstrip("0").rstrip(".") or "0" for x in p)+")"
    return f"{label}  {point(old)} → {point(new)}"


def _single_link(board,document):
    if type(document) is not dict or set(document)!={"revision","ops"} or type(document["ops"]) is not list or len(document["ops"])!=1:
        raise ValueError("Re-layout requires one exact already-authored link")
    op=document["ops"][0]
    if (type(op) is not dict or set(op) not in ({"op","id","from","to","heads","label"},
            {"op","id","from","to","heads","label","caption"}) or op["op"]!="connect"
            or op["heads"]!="end" or op["from"] not in board.nodes or op["to"] not in board.nodes):
        raise ValueError("Re-layout cannot add an unsupported operation")
    return op


def target_from_receipt(board,document,receipt):
    """Derive exact candidate from observed evidence, never from optimizer output."""
    _single_link(board,document)
    keys={"base_sha","document_sha","target_sha","moves","rows","geometry_sha256"}
    if type(receipt) is not dict or set(receipt)!=keys or receipt["base_sha"]!=_board_key(board) \
            or receipt["document_sha"]!=fingerprint(document):
        raise ValueError("Reviewed layout is stale or unbound")
    moves=receipt["moves"]
    if type(moves) is not list or not 0<len(moves)<=12 or len(board.nodes)>15:
        raise ValueError("Missing or excessive reviewed moves")
    candidate=board.stage(deepcopy(document))
    seen=set(); rows=[]
    def visible_name(label):
        return normalize("NFC",label_registry.key(normalize("NFC",label)))
    names=[visible_name(obj["label"]) for obj in (*candidate.nodes.values(),*candidate.edges.values())]
    for m in moves:
        if (type(m) is not dict or set(m)!={"id","label","old","new"} or type(m["id"]) is not str
                or not m["id"] or m["id"] in seen or m["id"] not in board.auto_nodes):
            raise ValueError("Duplicate, unknown or manually positioned move")
        ident=m["id"]; old,new=_point(m["old"]),_point(m["new"])
        n=candidate.nodes[ident]
        label=m["label"]
        if (type(label) is not str or label!=n["label"] or not label.strip()
                or names.count(visible_name(label))!=1):
            raise ValueError("Moved handle is not an exact unique assigned label")
        if not same(old,[n["x"],n["y"]]) or not same(old,[board.nodes[ident]["x"],board.nodes[ident]["y"]]) or old==new:
            raise ValueError("Reviewed move does not match exact prior coordinates")
        n["x"],n["y"]=new
        rows.append(move_row(label,old,new)); seen.add(ident)
    if (not same(rows,receipt["rows"]) or receipt["target_sha"]!=_board_key(candidate)):
        raise ValueError("Preview row or target fingerprint mismatch")
    check_placement(candidate.nodes,candidate.edges)
    layout=build_geometry(candidate)
    if fingerprint(asdict(layout))!=receipt["geometry_sha256"]:
        raise ValueError("Preview geometry differs from exact target")
    return candidate,layout


def observe_reflow(board,document,plan):
    """Bind the actual immutable proposal object, exact target and geometry."""
    from drawvoice.reflow import ReflowPlan, Move, FrozenGeometry
    if type(plan) is not ReflowPlan or type(plan.geometry) is not FrozenGeometry or type(plan.moves) is not tuple:
        raise ValueError("Unexpected re-layout proposal shape")
    if any(type(m) is not Move or type(m.old) is not tuple or type(m.new) is not tuple for m in plan.moves):
        raise ValueError("Unexpected immutable move shape")
    receipt={"base_sha":plan.base_sha,"document_sha":plan.document_sha,"target_sha":plan.target_sha,
             "moves":[{"id":m.ident,"label":m.label,"old":list(m.old),"new":list(m.new)} for m in plan.moves],
             "rows":list(plan.rows),"geometry_sha256":fingerprint(asdict(plan.geometry.drawing()))}
    candidate,layout=target_from_receipt(board,document,receipt)
    if FrozenGeometry.capture(layout)!=plan.geometry:
        raise ValueError("Immutable reviewed geometry mismatch")
    return receipt,candidate,layout


def old_graph_exact(before,after,receipt=None):
    """No changed ID, field or edge except exactly reviewed coordinate pairs."""
    want=deepcopy(before)
    if receipt is not None:
        for move in receipt["moves"]:
            want["nodes"][move["id"]]["x"],want["nodes"][move["id"]]["y"]=move["new"]
    return (all(list(after[g])[:len(want[g])]==list(want[g]) for g in ("nodes","edges"))
            and all(i in after[group] and same(after[group][i],obj)
                    for group in ("nodes","edges") for i,obj in want[group].items()))


def exact_saved_document(snapshot,ledger):
    """Strict v2/v3/v4 expected document, independent of serializer internals."""
    auto=_auto_list(ledger["auto_nodes"],snapshot["nodes"])
    version=4 if auto else 3 if any("caption" in e for e in snapshot["edges"].values()) else 2
    doc={"format":"draw.voice","version":version,"revision":snapshot["revision"],"last":snapshot["last"],
         "next_ids":ledger["ids"],"next_labels":ledger["labels"],
         "nodes":[{"id":i,**n} for i,n in snapshot["nodes"].items()],
         "edges":[{"id":i,**e} for i,e in snapshot["edges"].items()]}
    if version==4: doc["auto_nodes"]=auto
    return doc


def exact_reopen(board,snapshot,ledger):
    return (exact_graph(board.snapshot(),snapshot) and board.next_ids==ledger["ids"] and board.next_labels==ledger["labels"]
            and placement_ledger(board)=={"auto_nodes":ledger["auto_nodes"],"position_history":[],"position_redo":[]}
            and not board.history and not board.redo_history)


def expects_host_timing(board):
    # Every public auto-created box is an unanchored box; existing single
    # links with this bounded provenance use the original transaction budget.
    return bool(board.auto_nodes) and len(board.nodes)<=15


def verify_host_timing(timing,call_ns,observed_ns,*,issued_ns,returned_ns,worker_bound_ns):
    fields={"accepted_ns","model_deadline_ns","model_received_ns","turn_deadline_ns","present_by_ns","observed_preview_ns"}
    if (type(timing) is not dict or set(timing)!=fields or any(type(v) is not int or v<0 for v in (call_ns,observed_ns,issued_ns,returned_ns,worker_bound_ns,*timing.values()))):
        raise ValueError("Missing original preview budget receipt")
    a,d,m,t,p,o=(timing[k] for k in ("accepted_ns","model_deadline_ns","model_received_ns","turn_deadline_ns","present_by_ns","observed_preview_ns"))
    if not (worker_bound_ns<=issued_ns<=a<=call_ns<=returned_ns<=m<d<=p==t
            and abs(t-a-4_000_000_000)<=1 and d<=call_ns+2_000_000_001 and m<=o<p and o==observed_ns):
        raise ValueError("Preview or model response exceeded original deadline")


def observe_host_timing(proposal,call_ns,observed_ns,*,issued_ns,returned_ns,worker_bound_ns):
    i=proposal.inference
    raw={"accepted_ns":i.turn.accepted_at,"model_deadline_ns":i.deadline,"model_received_ns":i.model_received_at,
         "turn_deadline_ns":i.turn_deadline,"present_by_ns":proposal.present_by}
    if any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in raw.values()):
        raise ValueError("Missing bound host-only preview deadline")
    timing={k:round(v*1_000_000_000) for k,v in raw.items()}
    timing["observed_preview_ns"]=observed_ns
    verify_host_timing(timing,call_ns,observed_ns,issued_ns=issued_ns,returned_ns=returned_ns,worker_bound_ns=worker_bound_ns)
    return timing


def verify_final_receipt(call,issued_ns,outcome_ns,reason,worker_bound_ns):
    """Bind every first visible outcome to the original actual 2s/4s turn."""
    dispatch=call["dispatch"]; responses=call["responses"]
    if (type(dispatch) is not dict or set(dispatch)!={"accepted_ns","dispatched_ns","model_deadline_ns","turn_deadline_ns"}
            or type(responses) is not list or len(responses)!=1 or type(responses[0]) is not dict
            or set(responses[0])!={"received_ns","reported_ns","reason"} or responses[0]["reason"]!=reason):
        raise ValueError("Missing exact original dispatch/model response receipt")
    response=responses[0]
    accepted,dispatched,model_deadline,turn_deadline=(dispatch[k] for k in
        ("accepted_ns","dispatched_ns","model_deadline_ns","turn_deadline_ns"))
    start,returned,received,reported=call["observed_ns"],call["returned_ns"],response["received_ns"],response["reported_ns"]
    values=(worker_bound_ns,issued_ns,accepted,dispatched,start,returned,received,reported,model_deadline,turn_deadline,outcome_ns)
    if (any(type(v) is not int or v<0 for v in values)
            or not worker_bound_ns<=issued_ns<=accepted<=dispatched<=start<=returned<=received<model_deadline<=turn_deadline
            or not received<=reported<=outcome_ns<turn_deadline or outcome_ns>issued_ns+4_000_000_000
            or abs(turn_deadline-accepted-4_000_000_000)>1
            or model_deadline>dispatched+2_000_000_001 or returned>start+2_000_000_000):
        raise ValueError("Original model or complete first-visible-turn deadline exceeded")
    return True


def verify_validation(call,board,document,outcome_ns,reflow):
    rows=call["validation"]
    if (type(rows) is not list or len(rows)!=1 or type(rows[0]) is not dict
            or set(rows[0])!={"document_sha","base_sha","revision","controller_deadline_ns","started_ns","ended_ns","route_sample_ns","route_deadline_ns","result"}):
        raise ValueError("Missing one exact original layout attempt")
    row=rows[0];dispatch=call["dispatch"];response=call["responses"][0]
    a,b,s,d,c=(row[k] for k in ("started_ns","ended_ns","route_sample_ns","route_deadline_ns","controller_deadline_ns"))
    original=dispatch["turn_deadline_ns"] if expects_host_timing(board) else dispatch["model_deadline_ns"]
    # Two successive clock-domain samples need not be exactly simultaneous.
    # The 2ms check is solely a witness-correlation bound, never an extension
    # of model, route or first-visible acceptance deadlines.
    tolerance_ns=2_000_000
    if (row["document_sha"]!=fingerprint(document) or row["base_sha"]!=_board_key(board)
            or type(row["revision"]) is not int or row["revision"]!=board.revision
            or row["result"]!=("layout-rejected" if reflow else "fit")
            or any(type(v) is not int or v<0 for v in (a,b,s,d,c)) or c!=original
            or not response["received_ns"]<=a<=b<=response["reported_ns"]<=outcome_ns<dispatch["turn_deadline_ns"]
            or not 0<d-s<=4_000_000_000 or abs((d-s)-(c-a))>tolerance_ns):
        raise ValueError("Original route outcome/document, ownership or deadline does not match preview")
    return True


def bind_host_timing(timing,call):
    dispatch=call["dispatch"]
    if (any(timing[k]!=dispatch[k] for k in ("accepted_ns","model_deadline_ns","turn_deadline_ns"))
            or timing["model_received_ns"]!=call["responses"][0]["received_ns"]):
        raise ValueError("Reviewed timing differs from actual dispatch/response")
