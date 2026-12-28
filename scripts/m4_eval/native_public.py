"""Public M4 label/whole-turn smoke through real Gemma and ManimGL.

Run only after the semantic public gate passes. --preflight-only never starts
the worker/window. This is a development diagnostic, never held-out acceptance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tests"))
from scripts.m3_runtime import default_paths, preflight, Watch
from drawvoice.planner import LocalPlanner
from native_draw_fixtures import SyntheticMic

CASES=(
    ("typed","Draw a box named Gateway",["Gateway"],[]),
    ("voice","Draw a box",["Gateway","Box"],[]),
    ("typed","Draw a stack of three boxes named Workers",["Gateway","Box","Workers"],[]),
    ("voice","Connect Gateway to Box",["Gateway","Box","Workers"],[("Gateway","Box","Arrow")]),
    ("typed","Rename Arrow to Jobs",["Gateway","Box","Workers"],[("Gateway","Box","Jobs")]),
    ("voice","Rename Box to Processor",["Gateway","Processor","Workers"],[("Gateway","Processor","Jobs")]),
    ("typed","Draw a box named Cedar and delete Gateway",["Gateway","Processor","Workers"],[("Gateway","Processor","Jobs")]),
)

def graph(board):
    return ([n["label"] for n in board.nodes.values()],
            [(board.nodes[e["from"]]["label"],board.nodes[e["to"]]["label"],e["label"]) for e in board.edges.values()])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size",choices=("800x450","1280x720"),default="800x450")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--preflight-only",action="store_true")
    a=p.parse_args()
    if a.out.exists():p.error("Choose a new result filename.")
    report={"kind":"public real model, hidden native window, synthetic finalized transcript",
            "size":a.size,"physical_mic":False,"results":[],"status":"blocked"}
    planner=None
    try:
        paths=default_paths()
        report["preflight"]=preflight(*paths)
        report["status"]="preflight_only" if a.preflight_only else "started"
        if a.preflight_only:return
        from drawvoice.app import options,run_app
        voice=SyntheticMic()
        planner=LocalPlanner(*paths,benchmark=True)
        model_calls=[]
        infer=planner.infer
        def counted_infer(req,*,timeout):
            model_calls.append(req.request_id)
            return infer(req,timeout=timeout)
        planner.infer=counted_infer
        def terminate():
            # Signal only the worker owned by this test, as GuardedProbe does.
            proc=planner.proc
            if proc is not None and proc.poll() is None:
                try:proc.terminate()
                except ProcessLookupError:pass
        with Watch(report["preflight"]["admission"],lambda:planner.pid,terminate) as watch:
            steps=None
            def scenario(c):
                from pyglet.window import key,mouse
                ctl=c.controller
                def until(predicate, seconds=12):
                    deadline=time.monotonic()+seconds
                    while not predicate():
                        if watch.reason:raise RuntimeError(watch.reason)
                        if time.monotonic()>deadline:raise TimeoutError("Public native smoke deadline.")
                        yield
                def typed(text):
                    c.paste_text(text)
                    c.window._window.dispatch_event("on_key_press",key.ENTER,0)
                    c.window._window.dispatch_pending_events()
                yield from until(lambda:planner.ready,180)
                l,r,b,t=c.buttons["mic"];c.on_mouse_press(((l+r)/2,(b+t)/2,0),mouse.LEFT,0)
                voice.emit("ready",0)
                yield from until(lambda:c.mic_badge=="MIC ON")
                turn=0
                for source,text,nodes,edges in CASES:
                    before=ctl.board.snapshot(); prior_history=len(ctl.board.history)
                    t0=time.monotonic(); prior_calls=len(model_calls)
                    if source=="typed":typed(text)
                    else:
                        turn+=1;voice.emit("final",turn,text)
                    # Wait for dispatch and the final (possibly rejected) response.
                    yield from until(lambda:len(model_calls)>prior_calls)
                    yield from until(lambda:not c.inflight and not ctl.pending and not ctl.active and not ctl.staged and ctl.model_request is None)
                    actual=graph(ctl.board)
                    expected_change=(nodes,edges)!=([n["label"] for n in before["nodes"].values()],
                       [(before["nodes"][e["from"]]["label"],before["nodes"][e["to"]]["label"],e["label"]) for e in before["edges"].values()])
                    exact=actual==(nodes,edges) and len(ctl.board.history)==prior_history+int(expected_change)
                    report["results"].append({"source":source,"text":text,"expected":[nodes,edges],"actual":actual,
                      "exact":exact,"model_calls":len(model_calls)-prior_calls,"ack_revision":ctl.board.revision,"status":ctl.status,
                      "input_to_observed_ms":round((time.monotonic()-t0)*1000,3),
                      "sdk_last_metrics":dict(planner.last_metrics),
                      "frame_sha256":hashlib.sha256(c.get_image().convert("RGB").tobytes()).hexdigest()})
                    if not exact:raise AssertionError("Stop before continuing after incorrect public result.")
                typed("undo")
                yield from until(lambda:graph(ctl.board)[0]==["Gateway","Box","Workers"])
                report["undo_passed"]=True
            def drive(c):
                nonlocal steps
                if steps is None:steps=scenario(c)
                try:next(steps)
                except StopIteration:c.quit_interaction=True
            run_app(options(["--size",a.size]),voice=voice,planner=planner,after_frame=drive,hidden=True)
            report["runtime"]=watch.stats()
        report["status"]="passed" if len(report["results"])==len(CASES) and report.get("undo_passed") else "incomplete"
    except Exception as exc:
        report["status"]="blocked" if not report["results"] else "failed"
        report["error"]=str(exc)[:400]
    finally:
        if planner is not None:planner.close()
        with a.out.open("x") as f:json.dump(report,f,indent=2);f.write("\n")
        print(json.dumps({"status":report["status"],"rows":len(report["results"]),"error":report.get("error")}))
    return 0 if report["status"]=="passed" else 1

if __name__=="__main__":sys.exit(main())
