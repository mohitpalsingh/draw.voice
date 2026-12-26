"""Public native Experiment D proof. Synthesizes finalized transcripts, never microphone input."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.probe_m3_stack import ProbeWorker, SyntheticVoice, snapshot, exact
from drawvoice.app import model_paths,options,run_app
from drawvoice.persistence import save_board
from drawvoice.board import Board
from drawvoice.experiment_d import KIND as DRAWING_REQUEST_KIND

PHRASES=("Draw a box labeled CPU","Draw a labeled box CPU","Draw a CPU labeled box","Create a CPU labeled box",
         "Create box with label CPU","Create a box named CPU","Box sh- uh- create box with label CPU")

def source_hashes():
    files=[*(ROOT/"drawvoice").glob("*.py"),*(ROOT/"scripts").glob("probe_experiment_d_matrix.py"),
           ROOT/"scripts/m3_runtime.py",ROOT/"scripts/probe_m3_stack.py"]
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}

class Observed(ProbeWorker):
    corrupt=False
    def infer(self, req, *, timeout):
        raw=super().infer(req,timeout=timeout)
        self.calls[-1]["worker_wire_transcript"]=json.loads(req.wire)["transcript"]
        if self.corrupt:
            self.calls[-1]["malformed_reply_injected_after_real_inference"]=True
            return "{"
        return raw

def run(output,held):
    pinned=source_hashes()
    manifest=ROOT/"FROZEN-SOURCES.json"
    if not manifest.is_file() or json.loads(manifest.read_bytes())!=pinned:
        raise RuntimeError("Run this probe in a verified freeze_experiment_d.py snapshot.")
    model,voice=Observed(),SyntheticVoice()
    report={"schema":"experiment-d-native-semantic-matrix-v2","fixture":"synthetic English final transcripts",
            "physical_mic":False,"size":"800x450","source_sha256":pinned,"cases":[],"calls":model.calls}
    data=held.read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    public_single=digest=="4cc7a7af037ffdf6ae715fde028ac08836080d8368b596125b8d06ddda39c148"
    if not public_single and digest not in {
        "39061d4ce4bc9e7cb2f896b18125003e015d23e0155cc236ebee19575098e760",
        "cc16f5075ee24257c739758f7c43567a0b7818de7079ed3c93c7a0ace634bb69",
        "ec21331028ed3c0efb51f135887d49e7b89b64d2633623afa4e8406a9fee9bed",
    }:
        raise ValueError("Invalid frozen independent fixture")
    cases=[json.loads(x) for x in data.splitlines() if x.strip()]
    assert len(cases)>0
    report["fixture_sha256"]=hashlib.sha256(data).hexdigest()
    smoke=[]
    if report["fixture_sha256"].startswith(("39061d4c","cc16f507")):
        smoke=[
          {"id":"public-cpu","utterance":"Draw a CPU labeled box","expected":"BOX CPU"},
          {"id":"public-label","utterance":"Connect CPU to RAM labeled memory bus","board":["CPU","RAM"],"expected_graph":{"operation":"connect","source":"CPU","target":"RAM","label":"memory bus"}},
          {"id":"public-relabel","utterance":"Label the arrow from CPU to RAM as request traffic","board":["CPU","RAM"],"edges":[["CPU","RAM","memory bus"]],"expected_graph":{"operation":"relabel","source":"CPU","target":"RAM","label":"request traffic"}},
        ]
    cases=[dict(case,channel=channel) for case in [*smoke,*cases] for channel in ("typed","voice")]
    start=time.monotonic()
    def scenario(c):
        from pyglet.window import mouse,key
        ctl=c.controller
        def until(pred,s=8):
            deadline=time.monotonic()+s
            while not pred() and time.monotonic()<deadline:yield
            return bool(pred())
        def frame():
            photo=c.get_image().convert("RGB")
            w,h=photo.size
            return hashlib.sha256(photo.crop((0,h//6,w,5*h//6)).tobytes()).hexdigest()
        x0,x1,y0,y1=c.buttons["mic"]
        pos=((x0+x1)/2,(y0+y1)/2,0.)
        c.on_mouse_press(pos,mouse.LEFT,0)
        c.on_mouse_release(pos,mouse.LEFT,0)
        assert (yield from until(lambda:c.capture_ready)),ctl.status
        assert (yield from until(lambda:model.ready or c.worker_notice,40)) and model.ready,c.worker_notice
        for item in cases:
            phrase=item["utterance"]
            eg=item.get("expected_graph")
            expected=item.get("expected")
            if eg:
                expected=("CONNECT "+eg["source"]+" -> "+eg["target"] if eg["operation"]=="connect" else
                          "RELABEL "+eg["source"]+" -> "+eg["target"]+" AS "+eg["label"])
            assert isinstance(expected,str)

            label=expected.partition(" ")[2]
            count=3 if expected.startswith("STACK ") else 1 if expected.startswith("BOX ") else 0 if expected.startswith("CONNECT ") else -1
            if held or (item.get("reset") and ctl.board.nodes):
                initial=Board()
                for ix,name in enumerate(item.get("board",[])):
                    initial.apply({"revision":initial.revision,"ops":[{"op":"add","kind":"box","id":f"n{ix+1}","instances":1,"label":name}]})
                for i,edge in enumerate(item.get("edges",[])):
                    src,dst,old=(edge+[None])[:3]
                    lids={node["label"]:nid for nid,node in initial.nodes.items()}
                    op={"op":"connect","id":f"e{i+1}","from":lids[src],"to":lids[dst],"heads":"end"}
                    if old:op["label"]=old
                    initial.apply({"revision":initial.revision,"ops":[op]})
                save_board(blank,initial)
                c.file_chosen("open",blank)
                assert (yield from until(lambda:not (ctl.pending or ctl.active or c.open_pending) and ctl.board.nodes==initial.nodes)),ctl.status
            before=snapshot(ctl.board); before_frame=frame(); n=len(model.calls)
            model.corrupt=expected=="MALFORMED"
            t=time.perf_counter()
            if item["channel"]=="typed":
                c.on_text(phrase)
                assert c.draft==phrase, "Native editor did not accept synthetic typed text"
                c.consume_key(key.ENTER,0)
            else:voice.send(phrase)
            ok=yield from until(lambda:len(model.calls)>n and not (ctl.pending or ctl.active or ctl.model_request or c.inflight))
            ms=round((time.perf_counter()-t)*1000,3)
            calls=model.calls[n:]
            row={"id":item.get("id"),"channel":item["channel"],"expected":expected,"synthetic_final":phrase,"settled":ok,"model_calls":len(calls),
                 "verbatim_model_input":len(calls)==1 and calls[0]["transcript"]==calls[0].get("worker_wire_transcript")==phrase and calls[0]["request_kind"]==DRAWING_REQUEST_KIND,
                 "end_to_end_ms":ms,"native_frame_changed":frame()!=before_frame,
                 "status":ctl.status,"revision_before":before["content"]["revision"],"revision_after":ctl.board.revision}
            if count>0:valid=exact(ctl.board,before,label,count)
            elif expected.startswith(("LABEL ", "RELABEL ")):
                old=before["content"]
                edge=[(i,e) for i,e in ctl.board.edges.items() if e!=old["edges"].get(i)]
                if len(edge)==1:
                    i,new=edge[0]
                    old_edge=old["edges"].get(i,{})
                    wanted=item.get("edge_label") or expected.rpartition(" AS ")[2]
                    valid=(bool(wanted) and new.get("label")==wanted and new==dict(old_edge,label=wanted)
                           and ctl.board.nodes==old["nodes"] and ctl.board.edges.keys()==old["edges"].keys()
                           and ctl.board.revision==old["revision"]+1 and len(ctl.board.history)==len(before["history"])+1
                           and ctl.board.nodes[new["from"]]["label"]==eg["source"]
                           and ctl.board.nodes[new["to"]]["label"]==eg["target"])
                else:valid=False
                count=0
            elif count==-1:valid=snapshot(ctl.board)==before
            else:
                b=before["content"]; added=set(ctl.board.edges)-set(b["edges"])
                edge=ctl.board.edges[next(iter(added))] if len(added)==1 else {}
                valid=(edge.get("heads")=="end" and ctl.board.nodes[edge["from"]]["label"]==label.split(" -> ")[0]
                       and ctl.board.nodes[edge["to"]]["label"]==label.split(" -> ")[1] and ctl.board.nodes==b["nodes"]
                       and (not eg or edge.get("label")==eg["label"]) and ctl.board.revision==b["revision"]+1 and len(ctl.board.history)==len(before["history"])+1)
            row["rendered_graph"]=ctl.board.context()
            row["raw_model_reply"]=calls[0].get("text") if len(calls)==1 else None
            row["worker_result_kind"]=calls[0]["kind"] if len(calls)==1 else None
            row["pass"]=bool(ok and row["verbatim_model_input"] and valid and (count==-1 or row["native_frame_changed"]))
            report["cases"].append(row)
        report["capture_stayed_on"]=c.capture_ready and voice.starts==1
    steps=None
    def pump(c):
        nonlocal steps
        if time.monotonic()-start>180:raise RuntimeError("native probe watchdog expired")
        if steps is None:steps=scenario(c)
        try:next(steps)
        except StopIteration:c.quit_interaction=True
    py,weights,cache=model.paths
    try:
        with tempfile.TemporaryDirectory(prefix="drawvoice-D-") as tmp:
            blank=Path(tmp)/"blank.drawvoice.json"; save_board(blank,Board())
            if smoke or public_single:
                args=options(["--size","800x450"])
                assert [x.resolve() for x in model_paths(args)]==[x.resolve() for x in (py,weights,cache)]
            else:
                args=options(["--model",str(weights),"--npu-python",str(py),"--cache",str(cache),"--size","800x450"])
            report["app_mode"]="model_first"
            report["normal_startup_defaults"]=bool(smoke or public_single)
            run_app(args,voice=voice,planner=model,after_frame=pump,hidden=True)
    except Exception as exc:report["error"]=str(exc)[:300]
    finally:model.close()
    report["total_seconds"]=round(time.monotonic()-start,3)
    report.update(preflight=model.probe.report,resources=model.probe.final_stats,source_stable=pinned==source_hashes())
    for limit in (1000,2000):
        report[f"model_within_{limit}ms"]=sum(x["kind"]=="ok" and x["wall_ms"]<limit for x in model.calls)
        report[f"native_result_within_{limit}ms"]=sum(x["pass"] and x["end_to_end_ms"]<limit for x in report["cases"])
    report["passed"]=bool(len(report["cases"])==len(cases) and all(r["pass"] for r in report["cases"]) and
        report.get("capture_stayed_on") and not report.get("error") and report["source_stable"] and
        not report["resources"].get("reason"))
    with output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2); f.write("\n")
    print(json.dumps({"passed":report["passed"],"error":report.get("error"),"cases":report["cases"]}))
    return not report["passed"]

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--held",type=Path,required=True,help="Frozen matrix JSONL")
    a=p.parse_args()
    if a.output.exists():p.error("Choose a new evidence filename.")
    sys.exit(run(a.output,a.held))
