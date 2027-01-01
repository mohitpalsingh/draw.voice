"""Independent transcript-to-ack evaluator. No device is opened by this tool."""
import argparse
import copy
import hashlib
import json
import sys
import time
from pathlib import Path


def deliver(c, text, seq, planner, *, source="voice", stale=False):
    from drawvoice.voice import VoiceEvent
    from drawvoice.board import Rejected
    before = snap(c.board)
    if source == "voice":
        c.receive(VoiceEvent(c.session - int(stale), "final", seq, text))
    else:
        c.submit(text)
    start = time.perf_counter()
    req = c.advance()
    if req:
        tok, original, ctx = req
        try:
            decision = planner(original, ctx)
        except Rejected as exc:
            c.resolved(tok, error=str(exc))
        else:
            c.resolved(tok, decision)
    if snap(c.board) != before:
        raise AssertionError("mutated before presentation ack")
    ack = False
    if c.staged:
        tok = c.staged[0]
        ack = c.ack(tok)
        if not ack or c.ack(tok):
            raise AssertionError("incorrect acknowledgement cardinality")
    return {"ack":ack,"status":c.status,"choice_ids":list(c.choice_ids),
            "input_to_simulated_ack_ms":round(1000*(time.perf_counter()-start),3)}


def snap(board):
    return {"nodes":[[k,copy.deepcopy(v)] for k,v in board.nodes.items()],
            "edges":[[k,copy.deepcopy(v)] for k,v in board.edges.items()],
            "last":board.last,"revision":board.revision,"undo_depth":len(board.history),
            "redo_depth":len(board.redo_history),"next_ids":dict(board.next_ids)}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write(path, data):
    Path(path).write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n")


def inject_checkout(path):
    sys.path.insert(0, str(Path(path).resolve()))


def public_repro():
    from drawvoice.baseline import propose
    from drawvoice.controller import Controller
    from drawvoice.voice import VoiceEvent
    scripts=[
        ["Draw a box labeled Redis actually no"],
        ["Draw a box labeled Kafka maybe later"],
        ["Draw a box labeled RAM","Connect RAM to CPU","the second one"],
        ["Draw a box labeled Kafka then connect it to CPU","undo"],
        ["Can you connect RAM to CPU?"],
        ["Connect CPU back to RAM"],
    ]
    rows=[]
    for i,script in enumerate(scripts):
        c=Controller(whole_turn=False); c.begin(73); c.receive(VoiceEvent(73,"ready"))
        for j,text in enumerate(("Draw a box labeled RAM","Draw a box labeled CPU"),1):
            deliver(c,text,j,propose)
        assert [n["label"] for n in c.board.nodes.values()]==["RAM","CPU"]
        assert list(c.board.nodes)==["n1","n2"] and c.board.revision==len(c.board.history)==2
        initial=snap(c.board); turns=[]
        for j,text in enumerate(script,3):
            result=deliver(c,text,j,propose); result["input"]=text; result["state"]=snap(c.board)
            turns.append(result)
        rows.append({"public_id":i+1,"initial":initial,"turns":turns})
    return rows


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("checkout");ap.add_argument("out");args=ap.parse_args()
    inject_checkout(args.checkout);write(args.out,public_repro())
