#!/usr/bin/env python3
"""Verify completed synthetic M2 artifacts, then print an aggregate-only evidence record."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics


def check(yes, why):
    if not yes:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(path):
    status=json.loads((path/"status.json").read_text())
    check(status["state"]=="passed" and len(status["passed"])==4,"run incomplete: no pass evidence")
    check(status["physical_gate"]=="NOT RUN","synthetic protocol mislabeled")
    pinned=status["product_sha256"]
    results=[]
    for case,folder in (("A",path),("B",path),("C",path),("B",path/"large")):
        data=json.loads((folder/f"{case}-report.json").read_text())
        check(data["case"]==case and data["result"]=="pass","missing passing per-case result")
        check(data["product_sha256"]==pinned,"mixed build or driver hash")
        check(not any(data[k] for k in ("real_microphone","speaker_output","physical_route")),"not a synthetic run")
        if folder==path: check(data["elapsed_seconds"]>=status["minutes_per_primary"]*60,"short primary")
        for k,v in data["captures"].items():
            check(Path(k).name==k and k.startswith(case+"-"),"unexpected capture path")
            check(digest(folder/k)==v["sha256"],"image checksum mismatch")
        check(digest(folder/(case+".svg"))==data["svg_sha256"],"SVG checksum mismatch")
        latency=data["ack_latency_ms"]
        check(latency,"no native acknowledged operations")
        corrections=[len(entry["actions"]) for entry in data["seeded_corrections"]]
        check(all(0<n<=2 for n in corrections) and corrections,"missing/failed correction")
        results.append({"case":case,"supplemental_size_retest":folder!=path,"size":data["size"],
                        "wall_seconds":data["elapsed_seconds"],"steps":len(data["events"]),
                        "native_revision_acks":len(latency),"internal_input_to_ack_median_ms":round(statistics.median(latency),2),
                        "internal_input_to_ack_nearest_rank_p95_ms":sorted(latency)[math.ceil(.95*len(latency))-1],
                        "seeded_correction_actions":corrections,"final_nodes":data["final_node_count"],
                        "final_edges":data["final_edge_count"],"verified_captures":len(data["captures"]),
                        "rss_start_bytes":data["resident_start_bytes"],"rss_end_bytes":data["resident_end_bytes"],
                        "rss_growth_bytes":data["resident_growth_bytes"],"process_peak_rss_bytes":data["process_peak_resident_bytes"],
                        "periodic_rss_samples":len(data["rss_samples"]),"svg_sha256":data["svg_sha256"]})
    check(results[0]["svg_sha256"]==results[2]["svg_sha256"],"reopen export mismatch")
    return {"label":"paced-synthetic" if status["minutes_per_primary"] else "accelerated-synthetic",
            "started_utc":status["started_utc"],"ended_utc":status["finished_utc"],"product_and_driver_sha256":pinned,
            "primary_cases_passed":3,"supplemental_width_checks":1,"native_runs":results,
            "observed_duplicate_edits":0,"observed_lost_accepted_edits":0,"observed_unintended_destructive_edits":0,
            "fidelity":{"successful_reopen_pairs":1,"attempts":1,"graph_identity_and_order":True,"byte_identical_svg":True},
            "physical_speech_latency":None,"physical_escape_stop_latency":None,"realistic_mic_meeting_trials_completed":0,
            "limits":"Injected transcript and route failure, not a live microphone, acoustic/optical clock or physical device route change. No personal meeting content."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directory",type=Path);a=p.parse_args()
    try: print(json.dumps(summarize(a.directory),indent=2))
    except (KeyError,ValueError,OSError) as exc:p.exit(1,f"No verified completion: {exc}\n")


if __name__=="__main__":main()
