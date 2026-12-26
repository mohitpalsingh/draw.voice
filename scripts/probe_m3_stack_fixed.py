"""Run the known V4 fixed-three preview gates in a hidden native window, no mic."""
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
from scripts.probe_m3_stack import ProbeWorker,SyntheticVoice,exact,snapshot
from drawvoice.app import options,run_app
from drawvoice.board import Board
from drawvoice.persistence import save_board


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(path):
    raw=path.read_bytes()
    if len(raw)>500 or b"\n" in raw.strip():
        raise RuntimeError("Expected one small synthetic case.")
    text,label,count=raw.decode().strip().split("|")
    if count!="3" or not 0<len(text)<=120 or not 0<len(label)<=80:
        raise RuntimeError("Expected exact fixed-three expectation.")
    return text,label,hashlib.sha256(raw).hexdigest()


def run(text,label,fixture_sha,size):
    manifest_path=ROOT/"FROZEN-SOURCES.json"
    manifest_digest=sha(manifest_path)
    manifest=json.loads(manifest_path.read_bytes())
    def source_ok():
        return sha(manifest_path)==manifest_digest and all(sha(ROOT/name)==value for name,value in manifest.items())
    assert source_ok(),"frozen sources do not match manifest"
    probe,voice=ProbeWorker(),SyntheticVoice()
    profile={"schema":"drawvoice-m3-stack-fixed-three-native-v4","size":size,
             "manifest_sha256":manifest_digest,"independent_synthetic_fixture_sha256":fixture_sha,
             "physical_microphone":False,"worker_calls":probe.calls,"checks":{},
             "latency_scope":"Synthetic final transcript to native board publication, not acoustic.",
             "frame_observations":{"manual_preview":False,"count_question":False,"mic_clicks_by_test":0}}
    checks=profile["checks"]
    t0=time.monotonic()
    peer={}

    def scenario(c):
        from pyglet.window import mouse
        ctl=c.controller

        def until(pred,seconds=5):
            deadline=time.monotonic()+seconds
            while not pred() and time.monotonic()<deadline:
                yield
            return bool(pred())

        def settled():
            return ctl.last_final==voice.turn and not (ctl.pending or ctl.active or c.inflight)

        def observe_frame():
            return hashlib.sha256(c.get_image().convert("RGB").tobytes()).hexdigest()

        def command(text):
            before=snapshot(ctl.board)
            n=len(probe.calls)
            start=time.perf_counter()
            voice.send(text)
            ok=yield from until(lambda:ctl.last_final==voice.turn and (settled() or ctl.board.revision!=before["content"]["revision"]))
            return before,{"settled":ok,"command":text,"model_calls":len(probe.calls)-n,
                           "published_revision":ctl.board.revision,"status":ctl.status,
                           "injected_final_to_result_ms":round((time.perf_counter()-start)*1000,3)}

        x0,x1,y0,y1=c.buttons["mic"]
        loc=((x0+x1)/2,(y0+y1)/2,0.)
        c.on_mouse_press(loc,mouse.LEFT,0)
        c.on_mouse_release(loc,mouse.LEFT,0)
        profile["frame_observations"]["mic_clicks_by_test"]+=1
        assert (yield from until(lambda:c.capture_ready)),ctl.status
        assert (yield from until(lambda:probe.ready or c.worker_notice is not None,40)),ctl.status
        assert probe.ready,c.worker_notice

        for key,instruction,expected,model_calls in (
                ("independent_model_stack",text,label,1),
                ("exact_user_stack","Draw a stacked box with name DB","DB",0),
                ("canonical_stack","Draw a stack of three boxes labeled Queue","Queue",0)):
            before_frame=observe_frame()
            before,row=yield from command(instruction)
            row["frame_before"]=before_frame
            row["frame_after"]=observe_frame()
            row["exact_one_stack_of_three"]=exact(ctl.board,before,expected,3)
            row["pass"]=bool(row["exact_one_stack_of_three"] and row["model_calls"]==model_calls
                             and row["frame_before"]!=row["frame_after"])
            checks[key]=row
        before,row=yield from command("Draw a stack of five boxes labeled Unsupported")
        row["pass"]=bool(row["settled"] and row["model_calls"]==0 and snapshot(ctl.board)==before)
        checks["explicit_non_three_refused"]=row

        for name in ("RAM","CPU"):
            before,row=yield from command(f"Draw a box labeled {name}")
            row["pass"]=bool(row["model_calls"]==0 and exact(ctl.board,before,name,1))
            checks[f"direct_setup_{name}"]=row
        before,row=yield from command("Make a connection from CPU to RAM")
        immutable=before["content"]
        new=set(ctl.board.edges)-set(immutable["edges"])
        e=ctl.board.edges[next(iter(new))] if len(new)==1 else None
        row["edge"]=e
        row["pass"]=bool(row["model_calls"]==0 and e and e["heads"]=="end" and
                         ctl.board.nodes[e["from"]]["label"]=="CPU" and ctl.board.nodes[e["to"]]["label"]=="RAM" and
                         ctl.board.nodes==immutable["nodes"] and ctl.board.revision==immutable["revision"]+1 and
                         len(ctl.board.history)==len(before["history"])+1)
        checks["exact_directed_connection"]=row
        before,row=yield from command("Make a connection between CPU and RAM")
        row["pass"]=bool(row["settled"] and row["model_calls"]==0 and snapshot(ctl.board)==before)
        checks["direction_not_guessed"]=row
        checks["one_start"]={"pass":voice.starts==1 and voice.session==ctl.session==1 and c.capture_ready}

        legacy=Board()
        legacy.apply({"revision":0,"ops":[{"op":"add","kind":"box","id":"n1","label":"Legacy","instances":5}]})
        before_calls=len(probe.calls)
        save_board(peer["fixture"],legacy)
        c.file_chosen("open",peer["fixture"])
        opened=yield from until(lambda:len(ctl.board.nodes)==1 and ctl.board.nodes.get("n1",{}).get("label")=="Legacy")
        checks["legacy_count_preserved"]={"pass":bool(opened and ctl.board.nodes["n1"]["instances"]==5 and len(probe.calls)==before_calls)}

    script=None
    def frame(c):
        nonlocal script
        if time.monotonic()-t0>85:
            raise RuntimeError("Hidden V4 experiment timed out.")
        signals=profile["frame_observations"]
        signals["manual_preview"]|=c.controller.proposal is not None or "apply" in c.buttons
        signals["count_question"]|=bool(getattr(c.controller,"stack_question_text",None)) or "how many" in c.controller.status.lower()
        if script is None:script=scenario(c)
        try:next(script)
        except StopIteration:c.quit_interaction=True

    py,weights,cache=probe.paths
    args=options(["--stack-preview","--model",str(weights),"--npu-python",str(py),"--cache",str(cache),"--size",size])
    try:
        with tempfile.TemporaryDirectory(prefix="drawvoice-v4-test-") as d:
            peer["fixture"]=Path(d)/"legacy.drawvoice.json"
            run_app(args,voice=voice,planner=probe,after_frame=frame,hidden=True)
    except Exception as exc:
        profile["error"]=str(exc)[:250]
    finally:
        probe.close()
    profile["preflight"]=probe.probe.report
    profile["resources"]=probe.probe.final_stats
    profile["source_stable"]=source_ok()
    profile["visible_worker_responses_within_1s"]=[r["wall_ms"]<1000 and r["kind"]=="ok" for r in probe.calls]
    profile["worker_responses_within_2s"]=[r["wall_ms"]<2000 and r["kind"]=="ok" for r in probe.calls]
    profile["seconds"]=round(time.monotonic()-t0,3)
    profile["passed"]=bool(len(checks)==10 and all(x["pass"] for x in checks.values()) and len(probe.calls)==1
                           and all(profile["worker_responses_within_2s"]) and profile["source_stable"]
                           and not profile["frame_observations"]["count_question"]
                           and not profile["frame_observations"]["manual_preview"]
                           and "error" not in profile and not profile["resources"].get("reason"))
    return profile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fresh",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--size",choices=("800x450","1280x720"),default="800x450")
    a=p.parse_args()
    if a.output.exists():p.error("a new filename is required")
    report=run(*fixture(a.fresh),a.size)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps({"passed":report["passed"],"error":report.get("error"),
                      "checks":{k:v["pass"] for k,v in report["checks"].items()},
                      "wall_s":report["seconds"]}))
    return 0 if report["passed"] else 1


if __name__=="__main__":
    sys.exit(main())
