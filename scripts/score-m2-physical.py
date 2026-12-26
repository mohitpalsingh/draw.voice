#!/usr/bin/env python3
"""Score an aggregate-only physical trial report. No device access; no raw speech input."""
import argparse
import json
import math
import statistics
from pathlib import Path

SCENARIOS = ("A", "B", "C")
EVENTS = ("speaker_audio", "physical_route_change", "process_restart")


def fields(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names):
        raise ValueError("Unexpected or missing fields; use the generated blank template.")


def integer(n):
    return type(n) is int and n>=0


def measure(n):
    return type(n) in (int,float) and math.isfinite(n) and n>=0


def blank():
    return {"protocol":"draw.voice.physical.m2.v1","input":"physical","participant_consented":False,
            "runs":[{"id":s,"duration_seconds":None,"observed_events":[],
                     "expected_visible_speech_turns":None,"spoken_end_to_visible_ms":[],
                     "accepted_edits":None,"accepted_edits_lost":None,"duplicate_edits":None,
                     "unintended_destructive_edits":None,"correction_actions":[],
                     "save_reopen_checked":None,"graph_and_export_exact":None,"rss_start_bytes":None,
                     "rss_end_bytes":None,"rss_peak_bytes":None,"escape_to_capture_stopped_ms":[],
                     "microphone_active_after_stop":None}
                    for s in SCENARIOS]}


def score(doc):
    base=blank()
    fields(doc,base)
    if doc["protocol"]!=base["protocol"] or doc["input"]!="physical" or doc["participant_consented"] is not True:
        raise ValueError("Only an explicitly consented, observed physical trial may use this scorer.")
    if type(doc["runs"]) is not list or len(doc["runs"])!=3:
        raise ValueError("Three separate measured runs required.")
    lat=[]; stops=[]; defects=[]; events=set(); growth={}
    for i,row in enumerate(doc["runs"]):
        fields(row,base["runs"][i])
        name=row["id"]
        if name!=SCENARIOS[i]: raise ValueError("Expected three unique ordered runs: A, B, C.")
        counts=("accepted_edits","accepted_edits_lost","duplicate_edits","unintended_destructive_edits",
                "expected_visible_speech_turns","save_reopen_checked","graph_and_export_exact",
                "rss_start_bytes","rss_end_bytes","rss_peak_bytes")
        if not all(integer(row[k]) for k in counts) or not measure(row["duration_seconds"]):
            raise ValueError(f"{name}: missing or invalid measurement; never substitute zero.")
        if row["duration_seconds"]<1200: defects.append(f"{name}: under 20 minutes")
        for k in ("accepted_edits_lost","duplicate_edits","unintended_destructive_edits"):
            if row[k]: defects.append(f"{name}: {k} = {row[k]}")
        if row["accepted_edits"]<1: defects.append(f"{name}: no accepted edits observed")
        if row["accepted_edits_lost"]>row["accepted_edits"]: raise ValueError(f"{name}: inconsistent accepted edit counts")
        if row["save_reopen_checked"]<row["graph_and_export_exact"]: raise ValueError(f"{name}: inconsistent save/reopen counts")
        if not row["save_reopen_checked"] or row["graph_and_export_exact"]!=row["save_reopen_checked"]:
            defects.append(f"{name}: save/reopen fidelity unproven or mismatched")
        if row["rss_start_bytes"]==0 or row["rss_end_bytes"]==0 or row["rss_peak_bytes"]<max(row["rss_start_bytes"],row["rss_end_bytes"]):
            raise ValueError(f"{name}: incomplete memory measurements")
        growth[name]=row["rss_end_bytes"]-row["rss_start_bytes"]
        if type(row["observed_events"]) is not list or any(type(e) is not str or e not in EVENTS for e in row["observed_events"]):
            raise ValueError(f"{name}: record event codes only, not transcripts")
        events.update(row["observed_events"])
        if type(row["correction_actions"]) is not list or not all(integer(n) and n>=1 for n in row["correction_actions"]):
            raise ValueError(f"{name}: invalid correction efforts")
        if not row["correction_actions"] or max(row["correction_actions"])>2:
            defects.append(f"{name}: corrections unmeasured or >2 interactions")
        for k in ("spoken_end_to_visible_ms","escape_to_capture_stopped_ms"):
            if type(row[k]) is not list or not all(measure(n) for n in row[k]): raise ValueError(f"{name}: invalid {k}")
        if not row["spoken_end_to_visible_ms"] or len(row["spoken_end_to_visible_ms"])!=row["expected_visible_speech_turns"]:
            defects.append(f"{name}: missing or inconsistent latency observations")
        if not row["escape_to_capture_stopped_ms"]: defects.append(f"{name}: actual capture-stop not measured")
        if type(row["microphone_active_after_stop"]) is not bool: raise ValueError(f"{name}: actual microphone state unmeasured")
        if row["microphone_active_after_stop"]: defects.append(f"{name}: microphone active after Stop")
        lat.extend(row["spoken_end_to_visible_ms"])
        stops.extend(row["escape_to_capture_stopped_ms"])
    if set(EVENTS)!=events: defects.append("Missing physical event(s): "+", ".join(sorted(set(EVENTS)-events)))
    median=statistics.median(lat) if lat else None
    p95=sorted(lat)[math.ceil(.95*len(lat))-1] if lat else None
    if median is not None and median>1500: defects.append("speech-end to visible median >1500 ms")
    if p95 is not None and p95>3000: defects.append("speech-end to visible p95 >3000 ms")
    if stops and max(stops)>250: defects.append("Escape-to-capture-stopped >250 ms")
    return {"gate":"pass" if not defects else "fail","defects":defects,"observed_turns":len(lat),
            "median_ms":median,"nearest_rank_p95_ms":p95,"worst_capture_stop_ms":max(stops) if stops else None,
            "rss_growth_bytes":growth,"note":"M2 physical evidence only; does not sign the separate M1 physical trial."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template",action="store_true",help="Print an unmeasured private worksheet to stdout")
    parser.add_argument("report",nargs="?",type=Path)
    args=parser.parse_args()
    if args.template and args.report is None:
        print(json.dumps(blank(),indent=2));return 0
    if args.template or args.report is None: parser.error("choose --template or a local report")
    try: result=score(json.loads(args.report.read_text()))
    except (OSError,ValueError) as exc: parser.exit(2,f"Cannot score: {exc}\n")
    print(json.dumps(result,indent=2))
    return 0 if result["gate"]=="pass" else 1

if __name__=="__main__":
    raise SystemExit(main())
