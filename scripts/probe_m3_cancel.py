"""Public M3 development: cancel one owned inference; explicit new opt-in must recover."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.m3_runtime import GuardedProbe, default_paths
from drawvoice.board import Board
from drawvoice.planner_contract import Binding, make_gemma_request


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error("new output file required")
    paths=default_paths()
    b=Board();original=b.snapshot()
    req=make_gemma_request("Create a box labeled Gateway",b,Binding("public-cancel",1,1,0,0))
    result={"scope":"Worker cancellation and explicit opt-in recovery, not acoustic capture or GPU frame timings."}
    q=GuardedProbe(*paths);r=GuardedProbe(*paths)
    try:
        with q:
            received=[]
            t=threading.Thread(target=lambda:received.append(q.infer(req,timeout=8)),daemon=True)
            t.start()
            deadline=time.monotonic()+2
            while q.planner.state!="busy" and t.is_alive() and time.monotonic()<deadline:time.sleep(.001)
            time.sleep(.075)
            if q.planner.state!="busy":raise RuntimeError("Could not interrupt a live inference.")
            now=time.perf_counter()
            q.planner.cancel()
            result["cancel_call_ms"]=round((time.perf_counter()-now)*1000,3)
            t.join(timeout=5)
            if t.is_alive():raise RuntimeError("Cancelled call did not return in 5 seconds.")
            result["cancel_to_caller_return_ms"]=round((time.perf_counter()-now)*1000,3)
            result["cancelled_returned_text"]=bool(received and received[0].get("text") is not None)
            q.owned.wait(timeout=5)
            result["cancel_to_child_exited_ms"]=round((time.perf_counter()-now)*1000,3)
            result["board_unchanged"]=b.snapshot()==original
        if q.final_stats.get("reason"):raise RuntimeError(q.final_stats["reason"])
        now=time.perf_counter()
        with r:
            result["explicit_reopt_in_ready_ms"]=round((time.perf_counter()-now)*1000,3)
            response=r.infer(req,timeout=8)
            result["recovery_kind"]=response["kind"]
            result["recovery_inference_ms"]=response["wall_ms"]
        if r.final_stats.get("reason"):raise RuntimeError(r.final_stats["reason"])
        result["passed"]=not result["cancelled_returned_text"] and result["board_unchanged"] and result["recovery_kind"]=="ok"
    except Exception as exc:
        result.update(passed=False, error=str(exc)[:250])
    result.update(cancel_resources=q.final_stats,recovery_resources=r.final_stats)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result));return 0 if result["passed"] else 1


if __name__=="__main__":sys.exit(main())
