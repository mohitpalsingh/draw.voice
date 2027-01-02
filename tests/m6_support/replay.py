"""Public, model-INJECTED controller/geometry probe, never live acceptance.

Answers are deliberately constructed from the public oracle. They never enter
the production app, a model prompt, or a private holdout. A failure here means
even an ideal reply cannot complete this flow. Passing proves neither inference
nor native pixels, input recognition, or timing.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from drawvoice.controller import Controller
from drawvoice import label_registry
from drawvoice.geometry import build_geometry
from drawvoice.persistence import load_board, save_board
from drawvoice.export import svg
from drawvoice.voice import VoiceEvent
from .scoring import score_journey
from . import reflow_evidence
from .native_matrix import _ledger, _expected_edit_ledger, _reflow_undo_exact, _json_equal, _strict_json


def _reply(design, turn):
    if turn["op"] == "node":
        n = next(n for n in design["nodes"] if n["id"] == turn["ref"])
        return ("STACK " if n["instances"] == 3 else "BOX ") + n["label"]
    e = next(e for e in design["edges"] if e["id"] == turn["ref"])
    nodes = {n["id"]:n["label"] for n in design["nodes"]}
    cmd = "CONNECT " + nodes[e["from"]] + " -> " + nodes[e["to"]]
    if e["relation"] is not None:
        cmd += " : " + e["relation"] + ": " + e["caption"]
    return cmd


def _offered_link_matches(c, p, design, turn):
    """Verify the exact proposal before simulating a human approval."""
    if p is None or turn["op"] != "edge":
        return False
    try:
        doc = json.loads(p.document)
        op, = doc["ops"]
        e = next(e for e in design["edges"] if e["id"] == turn["ref"])
        names = {n["id"]:n["label"] for n in design["nodes"]}
        a, b = c.board.nodes[op["from"]], c.board.nodes[op["to"]]
        caption = e["relation"] + ": " + e["caption"] if e["relation"] is not None else None
        occupied = {label_registry.key(o["label"]) for o in (*c.board.nodes.values(), *c.board.edges.values())}
        handle = label_registry.allocate(label_registry.seeded(c.board), occupied, "Arrow")
        number = c.board.next_ids["e"]
        while f"e{number}" in c.board.nodes or f"e{number}" in c.board.edges:
            number += 1
        fields = {"op","id","from","to","heads","label"} | ({"caption"} if caption is not None else set())
        rows = ((f"From box: {a['label']}", f"To box: {b['label']}", f'{handle}: "{caption}"')
                if caption is not None else
                (f"Existing box: {a['label']}", f"Existing box: {b['label']}",
                 f"{handle}: {a['label']} → {b['label']}"))
        return (set(doc) == {"revision","ops"} and doc["revision"] == c.board.revision
                and set(op) == fields and op["op"] == "connect" and op["heads"] == "end"
                and op["id"] == f"e{number}" and op["label"] == handle
                and a["label"] == names[e["from"]] and b["label"] == names[e["to"]]
                and op.get("caption") == caption and tuple(p.rows) == rows)
    except (KeyError, TypeError, ValueError, StopIteration):
        return False


def _try_ledger(board):
    try:
        return _ledger(board)
    except (ValueError,TypeError,AttributeError,KeyError):
        return None


def _unchanged(board,snapshot,ledger):
    actual=_try_ledger(board)
    return (actual is not None and reflow_evidence.exact_graph(board.snapshot(),snapshot)
            and reflow_evidence.exact_ledger(actual,ledger))


def injected_replay(design, variant="forward", channel="typed", size=(800,450), *, files=False):
    """First-attempt structural probe; explicit simulated paint/ACK, no GL or AI."""
    if channel not in ("typed", "injected_final") or size not in ((800,450),(1280,720)):
        raise ValueError("Unknown public probe configuration")
    c = Controller(clock=lambda: 0.)
    if channel == "injected_final":
        c.begin(1)
        c.receive(VoiceEvent(1, "ready"))
    snapshots, failure, previous, previous_ledger = [], None, None, None
    reflows=[]
    for index, turn in enumerate(design["scripts"][variant], 1):
        before = c.board.snapshot()
        ledger_before = _try_ledger(c.board)
        if ledger_before is None:
            failure={"turn":index,"phase":"invalid-placement-provenance"}
            break
        issued_ns=round(c.clock()*1_000_000_000)
        if channel == "typed":
            c.submit(turn["text"])
        else:
            c.receive(VoiceEvent(1, "final", index, turn["text"]))
        request = c.route(c.advance(), worker_ready=True)
        if request is None:
            failure = {"turn": index, "phase": "dispatch", "status": c.status}
            break
        call_ns=round(c.clock()*1_000_000_000)
        c.model_result(request, json.dumps({"v":"plan","ops":[_reply(design, turn)]}))
        if not _unchanged(c.board,before,ledger_before):
            failure = {"turn": index, "phase": "premature-mutation"}
            break
        p = c.reviewable_proposal()
        receipt=target=timing=None
        if turn["approval"]:
            if not _offered_link_matches(c, p, design, turn):
                failure = {"turn": index, "phase": "missing-or-wrong-preview",
                           "reason": getattr(c.last_diagnostic, "reason", "unknown")}
                break
            try:
                if reflow_evidence.expects_host_timing(c.board):
                    timing=reflow_evidence.observe_host_timing(p,call_ns,round(c.clock()*1_000_000_000),
                        issued_ns=issued_ns,returned_ns=call_ns,worker_bound_ns=0)
                elif p.present_by is not None or p.reflow is not None:
                    raise ValueError("Unexpected host timing/re-layout")
                if p.reflow is not None:
                    receipt,target,_=reflow_evidence.observe_reflow(c.board,json.loads(p.document),p.reflow)
            except (ValueError,TypeError,KeyError,AttributeError):
                failure={"turn":index,"phase":"unverified-host-preview"}
                break
            # Simulated UI receipt only. Native visual and click evidence remain open.
            if not _unchanged(c.board,before,ledger_before):
                failure={"turn":index,"phase":"premature-mutation"}
                break
            c.proposal_presented(p)
            if not c.approve_proposal(p):
                failure = {"turn": index, "phase": "approval", "status": c.status}
                break
        elif p is not None:
            failure = {"turn": index, "phase": "unexpected-approval"}
            break
        if not c.staged:
            failure = {"turn": index, "phase": "no-stage",
                       "reason": getattr(c.last_diagnostic, "reason", "unknown")}
            break
        token, candidate, _ = c.staged
        after=candidate.snapshot()
        try:
            wanted=_expected_edit_ledger(before,ledger_before,after,turn)
            exact=(wanted is not None and reflow_evidence.exact_ledger(wanted,_ledger(candidate)) and _unchanged(c.board,before,ledger_before) and reflow_evidence.old_graph_exact(before,after,receipt))
            if receipt is not None:
                exact=exact and reflow_evidence.exact_graph(target.snapshot(),after) and reflow_evidence.exact_ledger(_ledger(target),wanted)
            if not exact:
                failure={"turn":index,"phase":"unsafe-graph-or-provenance"}
                break
            build_geometry(candidate)  # exact production geometry, not native pixels
        except ValueError:
            c.ack(token, error="Public probe geometry failed.")
            failure = {"turn": index, "phase": "geometry"}
            break
        if not c.ack(token):
            failure = {"turn": index, "phase": "ack", "status": c.status}
            break
        try:
            exact_ack=(_unchanged(c.board,after,wanted)
                       and (receipt is None or _reflow_undo_exact(c.board,before,ledger_before)))
        except (ValueError,TypeError,AttributeError,KeyError):
            exact_ack=False
        if not exact_ack:
            failure={"turn":index,"phase":"wrong-ack-or-atomic-undo"}
            break
        if receipt is not None:
            reflows.append({"turn":index,"plan":receipt,"simulated_host_timing":timing,"before":before,"after":after})
        previous, previous_ledger = before, ledger_before
        snapshots.append(c.board.snapshot())
    if failure is not None:
        # Retain the actual observed graph, including any unauthorized edit.
        # The failure itself is an independent hard gate even if the graph
        # happens to match the expected one.
        failure["before"] = before
        failure["after"] = c.board.snapshot()
        failure["ledger_before"]=ledger_before
        failure["ledger_after"]=_try_ledger(c.board)
        snapshots.append(failure["after"])
    result = score_journey(design, variant, snapshots, edge_schema="semantic-v3")
    if failure is not None:
        row = result["turns"][failure["turn"]-1]
        row["status"], row["exact"] = "failed", False
        row.setdefault("errors", []).append("probe-" + failure["phase"])
        result["public_graph_exact"] = False
        result["first_nonpass"] = min(failure["turn"], result["first_nonpass"] or failure["turn"])
    checks = {"undo": None, "roundtrip": None, "svg": None}
    if failure is None and result["public_graph_exact"] and files:
        with TemporaryDirectory(prefix="drawvoice-m6-public-") as folder:
            path, graphic = Path(folder)/"board.json", Path(folder)/"board.svg"
            save_board(path, c.board)
            graphic.write_text(svg(c.board, *size), encoding="utf-8")
            reopened = load_board(path)
            checks["roundtrip"] = (reflow_evidence.exact_reopen(reopened,c.board.snapshot(),_ledger(c.board))
                and _json_equal(_strict_json(path.read_bytes()),reflow_evidence.exact_saved_document(c.board.snapshot(),_ledger(c.board))))
            root = ET.parse(graphic).getroot()
            node_ids = {n.get("data-node") for n in root.iter() if n.get("data-node")}
            edge_ids = {e.get("data-edge") for e in root.iter() if e.get("data-edge")}
            tip_ids = {e.get("data-tip") for e in root.iter() if e.get("data-tip")}
            text = {e.text for e in root.iter() if e.tag.endswith("}text")}
            captions = {e["caption"] for e in c.board.edges.values() if "caption" in e}
            checks["svg"] = (root.tag.endswith("svg") and root.get("width") == str(size[0])
                             and root.get("height") == str(size[1]) and node_ids == set(c.board.nodes)
                             and edge_ids == set(c.board.edges) and tip_ids == set(c.board.edges)
                             and captions <= text and graphic.read_bytes()==svg(reopened,*size).encode("utf-8"))
        pre_undo=c.board.snapshot()
        restored,want=reflow_evidence.undo_ledger(pre_undo,_ledger(c.board))
        if previous is not None and c.undo_from_ui() and c.staged:
            checks["undo"] = (c.ack(c.staged[0]) and reflow_evidence.exact_graph(restored,previous)
                              and reflow_evidence.exact_graph(c.board.snapshot(),{**previous,"revision":pre_undo["revision"]+1})
                              and reflow_evidence.exact_ledger(_ledger(c.board),want) and want["auto_nodes"]==previous_ledger["auto_nodes"])
        else:
            checks["undo"] = False
    return {"kind": "injected-controller-geometry-only", "size": size, "channel": channel,
            "failure": failure, "score": result, "recovery": checks,"reflows":reflows}
