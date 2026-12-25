"""Run typed commands against the explicit local baseline or NPU; export SVG."""
import argparse,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drawvoice.board import Board
from drawvoice.baseline import propose
from drawvoice.planner import LocalPlanner
from drawvoice.export import svg
p=argparse.ArgumentParser()
p.add_argument("--baseline",action="store_true")
p.add_argument("--model");p.add_argument("--npu-python")
p.add_argument("--cache",default=str(Path.home()/"Library/Caches/draw.voice"))
p.add_argument("--output",type=Path,required=True)
a=p.parse_args()
if not a.baseline and not (a.model and a.npu_python):p.error("Choose --baseline or specify --model and --npu-python.")
board=Board();model=None if a.baseline else LocalPlanner(a.npu_python,a.model,a.cache)
try:
    for line in sys.stdin:
        cmd=line.strip()
        if not cmd:continue
        try:
            if cmd.lower()=="undo":board.undo();msg="Undo."
            else:msg=board.apply(propose(cmd,board.context()) if a.baseline else model.propose(cmd,board.context()))
            print(msg,flush=True)
            a.output.write_text(svg(board))
        except Exception as exc:print(str(exc),file=sys.stderr)
finally:
    if model:model.close()
