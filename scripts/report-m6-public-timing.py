#!/usr/bin/env python3
"""Summarize a hash-bound M6 native public archive without opening the app.

Usage: python3 scripts/report-m6-public-timing.py ARCHIVE --inventory-sha256 SHA
The timestamps are harness observation times, not physical speech or click times.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def summary(values):
    ordered = sorted(values)
    if not ordered:
        return {"count": 0}
    return {"count": len(ordered), "median_ms": round(median(ordered), 2),
            "p95_ms": round(ordered[ceil(.95 * len(ordered)) - 1], 2),
            "max_ms": round(ordered[-1], 2)}


def report(root, inventory_sha):
    inventory_path = root / "raw-sha256.json"
    if digest(inventory_path) != inventory_sha:
        raise ValueError("Archive inventory hash does not match")
    inventory = json.loads(inventory_path.read_text())
    raw = root / "raw"
    if digest(raw / "matrix.json") != inventory["matrix.json"]:
        raise ValueError("Matrix hash does not match")
    matrix = json.loads((raw / "matrix.json").read_text())
    if not matrix["all_complete"]:
        raise ValueError("Incomplete native matrix")
    buckets = defaultdict(list)
    cells = sorted(p for p in raw.glob("*/report.json") if not p.parent.name.endswith("-launch"))
    if len(cells) != 48:
        raise ValueError("Expected exactly 48 native public cells")
    for path in cells:
        key = path.relative_to(raw).as_posix()
        if digest(path) != inventory[key]:
            raise ValueError("Cell report hash does not match: " + key)
        cell = json.loads(path.read_text())
        if not cell["complete"] or not cell["native_structural_pass"]:
            raise ValueError("Incomplete cell: " + key)
        for turn in cell["records"]:
            if turn["action"] not in ("node", "edge"):
                continue
            preview = turn.get("preview")
            visible = preview["observed_ns"] if preview else turn["frame"]["observed_ns"]
            ms = (visible - turn["issued_ns"]) / 1e6
            if ms < 0:
                raise ValueError("Non-monotonic observation times")
            channel = turn["diagnostic"]["input_channel"]
            size = "x".join(map(str, cell["native_viewport"]["logical"]))
            phase = "first_request" if turn["index"] == 1 else "warm"
            buckets[(channel, size, phase)].append(ms)
    return {"schema": "drawvoice.m6.public-timing/v1", "source_sha256": matrix["source_pin"],
            "inventory_sha256": inventory_sha,
            "scope": "Issued test input to observed native preview or committed frame. "
                     "First request in each cell separated. No acoustic latency or click-to-frame measurement.",
            "groups": {"/".join(k): summary(v) for k, v in sorted(buckets.items())}}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--inventory-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.archive, args.inventory_sha256), indent=2, sort_keys=True))
