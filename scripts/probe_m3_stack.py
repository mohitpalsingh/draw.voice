"""One guarded native M3 stack pilot check. Local E2B + hidden ManimGL; simulated speech only."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.m3_runtime import GuardedProbe, default_paths
from drawvoice.app import options, run_app
from drawvoice.voice import VoiceEvent

SOURCE = ("drawvoice/app.py", "drawvoice/baseline.py", "drawvoice/controller.py",
          "drawvoice/planner_contract.py", "drawvoice/planner.py", "drawvoice/npu_worker.py",
          "drawvoice/runtime_guard.py", "drawvoice/stack_intent.py", "scripts/m3_runtime.py")
CASES = (
    ("counted_natural", "Draw three parallel DB boxes as a stack", "DB", 3, None),
    ("ask_count", "Draw a stacked box with name DB", "DB", 4, "Four."),
    ("counted_fresh", "Draw two Gateway replicas as a stack", "Gateway", 2, None),
)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE}


class ProbeWorker:
    # Controller sees a real planner wrapped only for admission, monitoring and timing.
    def __init__(self):
        self.paths = default_paths()
        self.probe = GuardedProbe(*self.paths)
        self.calls = []
        self.started = False

    @property
    def state(self):
        if self.probe.planner is not None:
            return self.probe.planner.state
        return "failed" if self.started else "starting"

    @property
    def ready(self):
        return self.state == "ready"

    def start(self):
        self.probe.start()
        self.started = True

    def infer(self, req, *, timeout):
        if timeout not in (1., 2.):
            raise RuntimeError("Unexpected experiment deadline; refusing to weaken safety.")
        result = self.probe.infer(req, timeout=timeout)
        self.calls.append({"transcript": req.transcript, "request_kind": req.kind,
                           "confirmed_count": getattr(req,"confirmed_count",None),
                           "deadline_s": timeout, **result})
        if result["kind"] != "ok":
            raise RuntimeError(result["kind"])
        return result["text"]

    def cancel(self):
        if self.probe.planner is not None:
            self.probe.planner.cancel()

    def close(self):
        self.probe.close()


class SyntheticVoice:
    def __init__(self):
        self.starts = 0
        self.session = None
        self.events = []
        self.turn = 0

    def start(self):
        assert self.session is None
        self.starts += 1
        self.session = self.starts
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session

    def send(self, text):
        assert self.session is not None
        self.turn += 1
        self.events.append(VoiceEvent(self.session, "final", self.turn, text))

    def stop(self):
        self.session = None
        self.events.clear()

    def poll(self):
        batch, self.events = self.events, []
        return batch


def snapshot(board):
    return {"content":board.snapshot(), "history":deepcopy(board.history),
            "redo":deepcopy(board.redo_history), "next_ids":dict(board.next_ids)}


def exact(board, before, label, count):
    initial = before["content"]
    new = set(board.nodes)-set(initial["nodes"])
    if len(new)!=1 or board.revision != initial["revision"]+1 or len(board.history)!=len(before["history"])+1:
        return False
    required=board.nodes[next(iter(new))]
    return (all(board.nodes.get(k)==v for k,v in initial["nodes"].items())
            and board.edges==initial["edges"]
            and (required["kind"],required["label"],required["instances"])==("box",label,count))


def run_once(size, cases):
    worker, voice = ProbeWorker(), SyntheticVoice()
    original_hashes=hashes()
    results=[]
    controls={}
    profile={"check":"native-stack-pilot-v1","size":size,"physical_microphone":False,
             "latency_scope":"Injected final transcript to native proposal frame; not ASR or acoustic latency.",
             "worker_calls":worker.calls,"rows":results,"controls":controls,"source_before":original_hashes,
             "case_sha256":hashlib.sha256(json.dumps(cases,ensure_ascii=False).encode()).hexdigest()}
    started=time.monotonic()

    def scenario(c):
        from pyglet.window import mouse
        ctl=c.controller

        def click(name):
            x0,x1,y0,y1=c.buttons[name]
            point=((x0+x1)/2,(y0+y1)/2,0.)
            c.on_mouse_press(point,mouse.LEFT,0)
            c.on_mouse_release(point,mouse.LEFT,0)

        def frame_hash():
            frame=c.get_image().convert("RGB")
            return hashlib.sha256(frame.tobytes()).hexdigest()

        def until(pred,limit):
            end=time.monotonic()+limit
            while not pred() and time.monotonic()<end:
                yield
            return bool(pred())

        def settled():
            return ctl.last_final==voice.turn and not (ctl.pending or ctl.active or c.inflight)

        click("mic")
        assert (yield from until(lambda:c.capture_ready,5)),ctl.status
        assert (yield from until(lambda:worker.ready or c.worker_notice is not None,45)),ctl.status
        assert worker.ready, c.worker_notice
        profile["prewarm_complete"]=True
        for id,text,label,count,reply in cases:
            row={"id":id,"text":text,"expected_label":label,"expected_count":count}
            results.append(row)
            before=snapshot(ctl.board)
            n=len(worker.calls)
            t=time.perf_counter()
            voice.send(text)
            if reply is not None:
                visible = yield from until(
                    lambda:ctl.last_final==voice.turn and getattr(ctl,"stack_question_text",None) is not None,5)
                yield  # must cross the drawn acknowledgement, not just a known draft
                row["question"] = getattr(ctl,"stack_question_text",None)
                row["question_visible_and_exact"] = bool(visible and row["question"] and "how many" in row["question"].lower())
                row["question_preserved_board"] = snapshot(ctl.board)==before
                row["question_model_calls"] = len(worker.calls)-n
                row["question_frame_hash"]=frame_hash() if visible else None
                row["synthetic_final_to_count_question_ms"]=round((time.perf_counter()-t)*1000,3)
                if not row["question_visible_and_exact"]:
                    row.update(pass_exact=False,reason=ctl.status)
                    continue
                t=time.perf_counter()
                voice.send(reply)
                row["reply"]=reply

            observed=yield from until(lambda:ctl.last_final==voice.turn and (("apply" in c.buttons and ctl.proposal is not None) or settled()),5)
            row["proposal_available"] = bool(observed and "apply" in c.buttons and ctl.proposal is not None)
            row["status"] = ctl.status
            row["synthetic_final_to_result_ms"]=round((time.perf_counter()-t)*1000,3)
            row["model_calls"]=len(worker.calls)-n
            row["board_unchanged_before_apply"]=snapshot(ctl.board)==before
            if row["proposal_available"]:
                row["proposal_before_apply_frame_hash"]=frame_hash()
                row["proposal_summary"]=ctl.proposal_summary
                click("apply")
                accepted=yield from until(lambda:ctl.board.revision==before["content"]["revision"]+1,5)
                row["accepted_frame_hash"]=frame_hash() if accepted else None
                if accepted:
                    after=snapshot(ctl.board)
                    row["actual_added"]=[(value["kind"],value["label"],value["instances"]) for key,value in
                        after["content"]["nodes"].items() if key not in before["content"]["nodes"]]
                    row["exact_edit"]=exact(ctl.board,before,label,count)
            row["pass_exact"]=bool(row["proposal_available"] and row["board_unchanged_before_apply"] and
                                   row["model_calls"]==1 and row.get("exact_edit") and
                                   (reply is None or (row["question_visible_and_exact"] and row["question_preserved_board"])))
        before=snapshot(ctl.board)
        n=len(worker.calls)
        voice.send('Draw a stack of three boxes labeled Cache')
        accepted=yield from until(lambda:ctl.board.revision==before["content"]["revision"]+1,5)
        controls["canonical_rules_no_model"]=bool(accepted and exact(ctl.board,before,"Cache",3) and len(worker.calls)==n)
        controls["one_start_without_resume"]=voice.starts==1 and ctl.session==voice.session==1 and c.capture_ready

    seq=None
    def after_frame(c):
        nonlocal seq
        assert time.monotonic()-started<90,"stack pilot exceeded 90 s"
        if seq is None:
            seq=scenario(c)
        try: next(seq)
        except StopIteration: c.quit_interaction=True

    py, model, cache=worker.paths
    opts=options(["--stack-preview","--model",str(model),"--npu-python",str(py),"--cache",str(cache),"--size",size])
    try:
        run_app(opts,voice=voice,planner=worker,after_frame=after_frame,hidden=True)
    except Exception as exc:
        profile["native_error"]=str(exc)[:320]
    finally:
        worker.close()

    profile["resources"]=worker.probe.final_stats
    profile["preflight"]=worker.probe.report
    profile["source_stable"]=original_hashes==hashes()
    profile["original_1s_worker_compatible"]=[c["kind"]=="ok" and c["wall_ms"]<1000 for c in worker.calls]
    profile["passed"]=bool(len(results)==len(cases) and all(row.get("pass_exact") for row in results) and
                           all(controls.values()) and len(controls)==2 and profile["source_stable"] and
                           not profile["resources"].get("reason") and "native_error" not in profile)
    profile["seconds_total"]=round(time.monotonic()-started,3)
    return profile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--size",choices=("800x450","1280x720"),default="800x450")
    p.add_argument("--fresh-case-file",type=Path,help="Independently selected synthetic fresh counterexamples, 3 JSON rows.")
    a=p.parse_args()
    if a.output.exists(): p.error("use a new result filename")
    cases=CASES
    if a.fresh_case_file:
        raw=a.fresh_case_file.read_bytes()
        if len(raw)>4096:
            p.error("oversized fresh-case fixture")
        rows=json.loads(raw)
        if type(rows) is not list or len(rows)!=3 or any(
                type(row) is not list or len(row)!=3 or
                any(type(s) is not str or not 0<len(s)<=120 or not s.isprintable() for s in row[:2]) or
                type(row[2]) is not int or not 1<=row[2]<=12
                for row in rows):
            p.error("fresh-case fixture requires three rows [synthetic text, expected label, count]")
        if len({r[0] for r in rows})!=3 or len({r[1].casefold() for r in rows})!=3:
            p.error("fresh-case texts and labels must be distinct")
        cases=CASES[:2]+tuple((f"counted_fresh_{i}",*row,None) for i,row in enumerate(rows,1))
    record=run_once(a.size, cases)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(record,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(dict(passed=record["passed"],native_error=record.get("native_error"),
                         rows=[dict(id=r["id"],passed=r.get("pass_exact"),status=r.get("status")) for r in record["rows"]],
                         elapsed=record["seconds_total"])))
    return 0 if record["passed"] else 1


if __name__=="__main__":
    sys.exit(main())
