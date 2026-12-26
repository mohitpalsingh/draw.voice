"""M3 public development measurement. Uses only pinned local assets; no microphone."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.m3_runtime import (GuardedProbe, classify, default_paths, percentile, preflight)
from drawvoice.board import Board, Rejected
from drawvoice.runtime_guard import host_sample


def run_turn(probe, timeout):
    from scripts.m3_eval.historical_contract import Binding, make_request, resolve_response
    b = Board()
    b.apply({"revision":0,"ops":[{"op":"add","kind":"box","id":"n1","label":"Gateway"},
            {"op":"add","kind":"box","id":"n2","label":"Redis","anchor":"n1","direction":"down"}]})
    before = b.snapshot()
    start = time.perf_counter()
    request = make_request("Could you put three Workers to the right of Gateway and connect them to Redis?",
        b, Binding("public-demo", 1, 1, b.revision, 0))
    assembly_ms = round((time.perf_counter()-start)*1000,3)
    r = probe.infer(request, timeout=timeout)
    raw = r.pop("text")
    r.update(exact_edit=False,prompt_assembly_ms=assembly_ms,validation_and_logical_layout_ms=None,
             semantic_result="not_run",response_sha256=None,physical_first_frame_ms=None)
    if raw is None:
        return r
    r["response_sha256"]=hashlib.sha256(raw.encode()).hexdigest()
    start=time.perf_counter()
    try:
        d=resolve_response(request,raw,b,request.binding)
        if d.status=="proposal":
            candidate=b.stage(d.document)
            b.ack(candidate)  # simulated consumer ack, NOT a visible or acoustic result
            new=[v for k,v in b.nodes.items() if k not in before["nodes"]]
            edges=list(b.edges.values())
            r["exact_edit"]=(len(new)==1 and len(b.nodes)==3 and
                all(b.nodes[k]==v for k,v in before["nodes"].items()) and
                new[0]["label"]=="Workers" and new[0]["instances"]==3 and new[0]["kind"]=="box" and
                new[0]["y"]==b.nodes["n1"]["y"] and new[0]["x"]>b.nodes["n1"]["x"] and
                len(edges)==1 and (edges[0]["from"],edges[0]["to"],edges[0]["heads"],edges[0]["label"])==
                (next(k for k in b.nodes if k not in before["nodes"]),"n2","end","") and
                b.revision==2 and len(b.history)==2 and b.undo() and b.snapshot()["nodes"]==before["nodes"]
                and b.edges==before["edges"])
        r["semantic_result"]=d.status
    except Rejected as exc:
        r["semantic_result"]="rejected"
        r["reason"]=str(exc)[:120]
    r["validation_and_logical_layout_ms"]=round((time.perf_counter()-start)*1000,3)
    return r


def run(paths, constrained, timeout, only_preflight=False):
    if not only_preflight:
        raise RuntimeError("Historical planner measurements require their recorded, frozen source snapshot.")
    result={"schema":"draw.voice-m3.4-public-v1","utc":datetime.now(timezone.utc).isoformat(),
        "configuration":"constrained" if constrained else "prompted",
        "diagnostic_deadline_seconds":timeout,"interactive_deadline_seconds":1,
        "cold_definition":"Independent new OS process and engine. Existing OS/file/compiler caches not purged.",
        "warm_definition":"Three fresh conversations in one resident process after a declared same-input warmup; same initial board every time.",
        "stage_timing_note":"Worker RPC uses text, no ASR, interactive queue, audio, or real frame in this probe. Null means unobserved.",
        "recognition_finalization_ms":None, "interactive_queue_delay_ms":None, "model_stack_actual_bytes":None,
        "runs":[],"placement":"unknown"}
    try:
        result["preflight"]=preflight(*paths)
    except Exception as e:
        result.update(status="preflight_blocked", failure=classify(e), detail=str(e)[:240])
        return result
    if only_preflight:
        result["status"]="preflight_only_no_load"
        return result
    baseline=result["preflight"]["admission"]["swap_used_bytes"]
    def run_one(col, p):
        record=run_turn(p,timeout)
        col.append(record)
        if p.watch.reason:
            raise RuntimeError(p.watch.reason)
        if record["kind"]!="ok":
            raise RuntimeError("inference:"+record["kind"])
    for i in range(3):
        started=time.perf_counter()
        p=GuardedProbe(*paths,constrained=constrained)
        row={"trial":i+1,"cold":[],"declared_warmup":[],"warm":[]}
        result["runs"].append(row)
        try:
            if host_sample()["swap_used_bytes"]>baseline:
                raise RuntimeError("Host swap grew between independent launches.")
            with p:
                run_one(row["cold"],p)
                if i==2:
                    run_one(row["declared_warmup"],p)
                    for _ in range(3):
                        run_one(row["warm"],p)
            if p.final_stats.get("reason"):
                raise RuntimeError(p.final_stats["reason"])
        except Exception as e:
            row["initialization_error_or_stop"]=str(e)[:240]
            row["failure_kind"]=classify(e,p.report.get("signals",[]),p.final_stats.get("reason"))
        finally:
            p.close()
            row["elapsed_ms"]=round((time.perf_counter()-started)*1000,3)
            row["resources"]=p.final_stats
            row["signals"]=p.report.get("signals",[])
            row["process_start_to_ready_ms"]=p.report.get("process_start_to_ready_ms")
        if "failure_kind" in row:
            # Don't repeatedly load an unsupported backend, or retry in unsafe host conditions.
            break
    warm=[r for row in result["runs"] for r in row["warm"]]
    cold=[r for row in result["runs"] for r in row["cold"]]
    wt=[r["wall_ms"] for r in warm if r["kind"]=="ok"]
    seen=[r for r in cold+warm if r["kind"]=="ok"]
    result["summary"]={
        "cold_ready_plus_first_response_ms":[round(row["process_start_to_ready_ms"]+r["wall_ms"],3)
            for row in result["runs"] for r in row["cold"] if r["kind"]=="ok" and row["process_start_to_ready_ms"] is not None],
        "warm_response_median_ms":statistics.median(wt) if wt else None,
        "warm_response_p95_ms":percentile(wt,.95),
        "warm_n":len(wt),"successful_response_n":len(seen),"required_n":6,
        "exact_edits":sum(r["exact_edit"] for r in seen),"nonexact_successful_responses":sum(not r["exact_edit"] for r in seen),
        "distinct_raw_response_digests":len({r["response_sha256"] for r in seen}),
        "distinct_semantic_results":sorted({(r["semantic_result"],r["exact_edit"]) for r in seen}),
        "over_1s_responses":sum(r["wall_ms"]>1000 for r in seen),
        "backend_or_resource_failures":sum("failure_kind" in row for row in result["runs"])}
    result["status"]="collected" if len(seen)==6 else "incomplete"
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preflight",action="store_true",help="Inventory and admission only: does not load model.")
    p.add_argument("--python"); p.add_argument("--model"); p.add_argument("--cache")
    p.add_argument("--constrained",action="store_true")
    p.add_argument("--timeout",type=float,default=30,help="Diagnostic only, not the interactive deadline.")
    p.add_argument("--output",type=Path,help="New JSON file; refuses to overwrite.")
    a=p.parse_args()
    if not 0<a.timeout<=45: p.error("timeout must be in (0,45] seconds")
    if a.output and a.output.exists(): p.error("output already exists")
    supplied=(a.python,a.model,a.cache)
    if any(supplied) and not all(supplied): p.error("Supply all of --python/--model/--cache or none")
    paths=tuple(map(Path,supplied)) if all(supplied) else default_paths()
    result=run(paths,a.constrained,a.timeout,a.preflight)
    body=json.dumps(result,indent=2,allow_nan=False)+"\n"
    if a.output:
        with a.output.open("x",encoding="utf-8") as f:f.write(body)
        print(json.dumps({"status":result["status"],"summary":result.get("summary")}),flush=True)
    else:
        print(body)
    return 0 if result["status"] in ("preflight_only_no_load","collected") else 1


if __name__=="__main__":
    sys.exit(main())
