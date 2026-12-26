"""Apply typed commands to an offline board; publish an SVG only for valid edits."""
import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.board import Board, Rejected
from drawvoice.baseline import propose
from drawvoice.export import svg
from drawvoice.planner import LocalPlanner


def write_atomic(path, content):
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=".drawvoice-", delete=False) as out:
            temporary = Path(out.name)
            out.write(content)
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", action="store_true", help="Use deterministic rules (the default).")
    p.add_argument("--model"); p.add_argument("--npu-python")
    p.add_argument("--cache", default=str(Path.home()/"Library/Caches/draw.voice"))
    p.add_argument("--output", type=Path, help="Destination SVG for the acknowledged board.")
    p.add_argument("--trace-synthetic", action="store_true", help="Dry-run fixed public examples. Never reads stdin or uses a model.")
    args = p.parse_args(argv)
    if args.trace_synthetic:
        if args.model or args.npu_python or args.output:
            p.error("--trace-synthetic uses fixed rule-only examples and writes no files.")
    elif not args.output:
        p.error("--output is required unless using --trace-synthetic.")
    if not args.baseline and bool(args.model) != bool(args.npu_python):
        p.error("Explicit model mode requires both --model and --npu-python.")
    model = LocalPlanner(args.npu_python, args.model, args.cache) if args.model and not args.baseline else None
    board = Board()
    # Trace only these fixed examples. Never echo or persist a speaker's transcript.
    lines = ("Draw a box labeled RAM.", "Draw an upward arrow to a box labeled CPU.",
             "Draw a box labeled RAM.", "Connect RAM to CPU.", "Undo that.") if args.trace_synthetic else sys.stdin
    errors = False
    try:
        for line in lines:
            cmd = line.strip()
            if not cmd:
                continue
            ctl = cmd.casefold().rstrip(".!?").strip()
            trace = {"revision_before":board.revision,"intent":[],"resolved_ids":[]}
            try:
                if ctl in ("undo","undo that"):
                    trace["intent"] = ["undo"]
                    candidate = board.stage_undo()
                    if candidate is None:
                        raise Rejected("Nothing to undo.")
                else:
                    doc = (model.propose if model else propose)(cmd,board.context())
                    if doc.get("status")=="clarify":
                        trace["intent"] = ["clarify"]
                        raise Rejected(board.apply(doc))
                    candidate = board.stage(doc)
                    trace["intent"] = [op["op"] for op in doc["ops"]]
                    trace["resolved_ids"] = [dict((k, op[k]) for k in ("id","anchor","from","to") if k in op)
                                             for op in doc["ops"]]
                    if any(op["op"]=="clear" for op in doc["ops"]) and (
                            len(doc["ops"])!=1 or ctl not in ("clear","clear board","clear canvas","clear the board","clear the canvas")):
                        raise Rejected("Use a separate explicit clear command.")
                image = svg(candidate)
                if not args.trace_synthetic:
                    write_atomic(args.output, image)
                board.ack(candidate)
                trace["outcome"] = "accepted"
                if not args.trace_synthetic:
                    print("Undone." if ctl in ("undo","undo that") else "Drawn.",flush=True)
            except Rejected as exc:
                trace.update(outcome="rejected",reason=str(exc))
                if not args.trace_synthetic:
                    print(str(exc), file=sys.stderr)
            except Exception as exc:
                errors = True
                trace.update(outcome="error",reason=str(exc))
                if not args.trace_synthetic:
                    print(f"Command not published: {exc}",file=sys.stderr)
            if args.trace_synthetic:
                print(json.dumps({"synthetic_command":cmd, **trace, "revision_after":board.revision},ensure_ascii=False))
    finally:
        if model:
            model.close()
    return int(errors)


if __name__=="__main__":
    raise SystemExit(main())
