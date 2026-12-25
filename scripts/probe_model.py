"""Small public development probe, not a blind accuracy benchmark."""
import argparse,json,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drawvoice.board import Board
from drawvoice.planner import LocalPlanner
p=argparse.ArgumentParser()
p.add_argument("--python",required=True);p.add_argument("--model",required=True);p.add_argument("--cache",required=True)
a=p.parse_args()
b=Board(); model=LocalPlanner(a.python,a.model,a.cache)
try:
    for question in ("Create a box titled RAM","Create a box titled CPU above RAM and connect RAM to CPU with a double-headed arrow labeled Memory bus","Rename the CPU box to Processor"):
        t=time.monotonic()
        try:
            draft=model.propose(question,b.context())
            latency=time.monotonic()-t
            status=b.apply(draft)
            print(json.dumps({"question":question,"draft":draft,"elapsed_s":round(latency,3),"status":status,"board":b.snapshot()}),flush=True)
        except Exception as exc:
            print(json.dumps({"error":str(exc),"elapsed_s":round(time.monotonic()-t,3)}),flush=True)
            break
finally: model.close()
