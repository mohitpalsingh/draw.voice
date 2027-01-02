"""Public graph oracle only. The app must never import this package or receive these facts."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import math
import re

PUBLIC = Path(__file__).parent / "public"
DESIGNS = ("youtube", "uber", "vllm", "ray", "netflix", "stripe")
VARIANTS = ("forward", "alternate")
RELATIONS = {"call", "control", "contains", "data", "event", "read", "write"}
# The generated voice handle is deliberately not the visible semantic caption.
AUTO_ARROW = re.compile(r"Arrow(?: [1-9][0-9]{0,8})?")
NODE_KEYS = {"kind", "label", "x", "y", "instances", "color"}
EDGE_KEYS = {"from", "to", "heads", "direction", "label", "color"}
LIVE_KEYS = {"revision", "last", "nodes", "edges"}
SCHEMAS = {"legacy-v2", "semantic-v3"}
OBJECT_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
COUNTERS = {"Box", "Stack", "Arrow", "Circle", "Text"}


def validate(design):
    """Reject ambiguous references or malformed fixtures before inspecting output."""
    nodes = {n["id"]: n for n in design["nodes"]}
    edges = {e["id"]: e for e in design["edges"]}
    if (len(nodes) != len(design["nodes"]) or len(edges) != len(design["edges"])
            or nodes.keys() & edges.keys()):
        raise ValueError("Duplicate source identity")
    owners = {}
    for n in nodes.values():
        if n["kind"] != "box" or type(n["instances"]) is not int or n["instances"] not in (1, 3):
            raise ValueError("Invalid box/stack reference")
        for name in (n["label"], *n["aliases"]):
            if not name or name.casefold() in owners:
                raise ValueError("Ambiguous reference alias: " + name)
            owners[name.casefold()] = n["id"]
    pairs, semantic_keys = set(), set()
    for e in edges.values():
        if e["from"] not in nodes or e["to"] not in nodes or e["from"] == e["to"]:
            raise ValueError("Dangling or self reference")
        if not (e["relation"] in RELATIONS and e["caption"]):
            if not (design.get("topology_only") and e["relation"] is None and e["caption"] is None):
                raise ValueError("Unspecified relationship")
        semantic = (e["from"], e["to"], e["relation"], e["caption"])
        if semantic in semantic_keys:
            raise ValueError("Duplicate source relationship")
        semantic_keys.add(semantic)
        pairs.add((e["from"], e["to"]))
    for fact in (*nodes.values(), *edges.values()):
        if fact["source"] not in design["source"]["anchors"]:
            raise ValueError("Unknown source anchor")
    for path in design["critical_paths"]:
        if len(path) < 2 or any(pair not in pairs for pair in zip(path, path[1:])):
            raise ValueError("Nonexistent critical path")
    for a, b in design["forbidden"]:
        if a not in nodes or b not in nodes or (a, b) in pairs:
            raise ValueError("Inconsistent forbidden shortcut")
    for steps in design["scripts"].values():
        seen = {"node": set(), "edge": set()}
        for t in steps:
            op, ident = t["op"], t["ref"]
            valid = nodes if op == "node" else edges
            if (op not in seen or ident not in valid or ident in seen[op] or
                t["approval"] is not (op == "edge") or t["mode"] != "Commands" or not t["text"].strip()):
                raise ValueError("Invalid sequential turn")
            if op == "edge" and not {edges[ident]["from"], edges[ident]["to"]} <= seen["node"]:
                raise ValueError("Arrow precedes endpoint")
            seen[op].add(ident)
        if seen["node"] != set(nodes) or seen["edge"] != set(edges):
            raise ValueError("Incomplete script")
    return design


def load_corpus():
    files = {f"{key}.{ext}" for key in DESIGNS for ext in ("dot", "json")}
    checked = set()
    for line in (PUBLIC / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        if name not in files or name in checked or hashlib.sha256((PUBLIC / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Public fixture fingerprint mismatch")
        checked.add(name)
    if checked != files:
        raise ValueError("Incomplete public freeze")
    result = {}
    for key in DESIGNS:
        design = validate(json.loads((PUBLIC / (key + ".json")).read_text()))
        if design["id"] != key or set(design["scripts"]) != set(VARIANTS):
            raise ValueError("Wrong design or missing script")
        result[key] = design
    return result


def public_matrix(corpus=None):
    """Planner-side matrix; never send the private harness context into the app."""
    corpus = corpus if corpus is not None else load_corpus()
    return [(design, variant, channel, size) for design in corpus for variant in VARIANTS
            for channel in ("typed", "injected_final") for size in ((800, 450), (1280, 720))]


def youtube_slice(design=None):
    """Smaller five-turn diagnostic. Job flow, end heads and identity, not captions."""
    source = design if design is not None else load_corpus()["youtube"]
    keep = ("coordinator", "queue", "worker")
    result = {**source, "id": "youtube-slice", "topology_only": True,
              "nodes": [n for n in source["nodes"] if n["id"] in keep],
              "edges": [{**e, "caption": None, "relation": None} for e in source["edges"]
                        if (e["from"], e["to"]) in zip(keep, keep[1:])],
              "critical_paths": [list(keep)], "forbidden": [["coordinator", "worker"]]}
    turns = [
        ("node", "coordinator", "Draw a box labelled Upload Coordinator."),
        ("node", "queue", "Draw a box called Job Queue."),
        ("node", "worker", "Draw a stacked box with label Transcoding Workers."),
        ("edge", result["edges"][0]["id"], "Upload Coordinator publishes a transcoding job to Job Queue."),
        ("edge", result["edges"][1]["id"], "Transcoding Workers consume jobs from Job Queue."),
    ]
    result["scripts"] = {"forward": [dict(op=o, ref=r, text=t, mode="Commands", approval=o == "edge")
                                      for o, r, t in turns]}
    return validate(result)


def expected_state(design, turns):
    """Prefix of frozen public turns -> logical graph. Not an app board or a model prompt."""
    selected = {(t["op"], t["ref"]) for t in turns}
    return {"nodes": {n["id"]: n for n in design["nodes"] if ("node", n["id"]) in selected},
            "edges": {e["id"]: e for e in design["edges"] if ("edge", e["id"]) in selected}}


def _rows(group):
    if isinstance(group, dict):  # Board.snapshot()
        return list(group.items())
    if isinstance(group, list):   # persistent document, where duplicate IDs are possible
        return [(row.get("id") if isinstance(row, dict) else None, row) for row in group]
    raise ValueError("Expected explicit node and edge collections")


def _metric(matched, drawn, required):
    return {"matched": matched, "drawn": drawn, "required": required,
            "precision": matched / drawn if drawn else None,
            "recall": matched / required if required else None}


def _snapshot_schema(actual, edge_schema):
    """A raw, acknowledged snapshot has no schema tag of its own.

    Trust semantic captions only once the caller has independently pinned the
    native program with v3 rendering/persistence, or when reading a strictly
    shaped, explicitly version-3 saved document. A v3 app can write v2 files
    for boards with no explicit caption. Never upgrade a v2 row by inference.
    """
    if edge_schema is not None and edge_schema not in SCHEMAS:
        raise ValueError("Unknown snapshot adapter")
    if not isinstance(actual, dict):
        raise ValueError("Expected an object")
    if set(actual) == LIVE_KEYS and all(type(actual[k]) is dict for k in ("nodes", "edges")):
        return edge_schema or "legacy-v2", False
    version = actual.get("version")
    if type(version) is not int or version not in (1, 2, 3, 4) or actual.get("format") != "draw.voice":
        raise ValueError("Unknown or unversioned saved snapshot")
    keys = LIVE_KEYS | {"format", "version", "next_ids"}
    if version >= 2:
        keys.add("next_labels")
    if version == 4:
        keys.add("auto_nodes")
    if set(actual) != keys or not all(type(actual[k]) is list for k in ("nodes", "edges")):
        raise ValueError("Unexpected saved document shape")
    next_ids = actual["next_ids"]
    if (type(next_ids) is not dict or set(next_ids) != {"n", "e"}
            or any(type(n) is not int or not 1 <= n <= 2**53-1 for n in next_ids.values())):
        raise ValueError("Invalid saved object allocator")
    if version >= 2:
        next_labels = actual["next_labels"]
        if (type(next_labels) is not dict or set(next_labels) != COUNTERS
                or any(type(n) is not int or not 0 <= n <= 10**9 for n in next_labels.values())):
            raise ValueError("Invalid saved voice-label allocator")
    if version==4:
        auto=actual["auto_nodes"]
        ids={n.get("id") for n in actual["nodes"] if isinstance(n,dict) and n.get("kind")=="box"}
        if (type(auto) is not list or not all(type(i) is str and i in ids for i in auto)
                or auto!=sorted(set(auto))):
            raise ValueError("Invalid automatic-placement provenance")
    if version >= 3 and edge_schema == "legacy-v2":
        raise ValueError("Semantic-caption document not supported by legacy adapter")
    return "semantic-v3" if version >= 3 else "legacy-v2", True


def _visible_name(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and value.strip() and all(c.isprintable() for c in value)


def _wire_relation(row, topology_only, schema):
    # Actual v3 geometry uses caption when present, otherwise label; v2 uses
    # only label. A v2 combined caption/handle cannot prove a separate voice
    # identity, nor can an unknown or unversioned shadow field.
    if "caption" not in row:
        return (None, None) if topology_only else ("unknown", None)
    if schema != "semantic-v3":
        return ("unexpected_caption", row["caption"])
    caption = row["caption"]
    if not _visible_name(caption):
        return ("unknown", caption)
    kind, sep, detail = caption.partition(": ")
    if topology_only or not sep or kind not in RELATIONS or not detail:
        return ("unexpected_caption", caption)
    return (kind, detail)


def score_snapshot(design, expected, actual, *, previous=None, edge_schema=None):
    """Score raw app/file output, never a normalized, inferred or model-supplied graph.

    Pass edge_schema="semantic-v3" for native snapshots ONLY after pinning and
    verifying that actual build's separate caption renderer/serializer.
    Saved files must have an explicit supported version and exact fields.
    """
    schema, persisted = _snapshot_schema(actual, edge_schema)
    previous = previous or {}
    node_rows, edge_rows = _rows(actual["nodes"]), _rows(actual["edges"])
    ids = Counter(i for i, _ in node_rows + edge_rows if isinstance(i, str) and i)
    names = Counter(" ".join(row["label"].split()).casefold()
                    for _, row in node_rows + edge_rows
                    if isinstance(row, dict) and isinstance(row.get("label"), str))
    errors = []
    if any(not isinstance(i, str) or not OBJECT_ID.fullmatch(i) or not isinstance(row, dict)
           or ("id" in row and row["id"] != i) for i, row in node_rows + edge_rows):
        errors.append("malformed_object")
    if any(n > 1 for n in ids.values()):
        errors.append("duplicate_id")
    if type(actual["revision"]) is not int or actual["revision"] < 0:
        errors.append("invalid_revision")
    if (not node_rows and actual["last"] is not None) or (node_rows and actual["last"] not in [i for i, _ in node_rows]):
        errors.append("invalid_last_node")
    want = expected["nodes"]
    by_label = {name: ref for ref, n in want.items() for name in (n["label"], *n["aliases"])}
    candidates = defaultdict(list)
    node_fields = NODE_KEYS | ({"id"} if persisted else set())
    for i, row in node_rows:
        if (not isinstance(row, dict) or set(row) != node_fields
                or not _visible_name(row.get("label"))
                or not all(type(row.get(a)) in (int, float)
                           and -4096 <= row[a] <= 4096 and math.isfinite(row[a]) for a in ("x", "y"))
                or row.get("color") not in ("blue", "green", "white", "red", "gold", "teal", "gray")):
            errors.append("malformed_node")
            continue
        if row["label"] in by_label:
            candidates[by_label[row["label"]]].append((i, row))
    bindings, reverse = {}, {}
    for ref, rows in candidates.items():
        if len(rows) != 1:
            errors.append("duplicate_node:" + ref)
            continue
        i, row = rows[0]
        n = want[ref]
        if not isinstance(i, str) or not OBJECT_ID.fullmatch(i) or ids.get(i) != 1:
            continue
        if names[" ".join(row["label"].split()).casefold()] != 1:
            errors.append("duplicate_handle:" + ref)
            continue
        if row.get("kind") != n["kind"] or type(row.get("instances")) is not int or row["instances"] != n["instances"]:
            errors.append("wrong_kind_or_count:" + ref)
            continue
        bindings[ref], reverse[i] = i, ref
    def key(e):
        return (e["from"], e["to"], e["relation"], e["caption"])
    needed = Counter(key(e) for e in expected["edges"].values())
    observed, ids_per_key = Counter(), defaultdict(list)
    rejected = []  # Every drawn but invalid row is an unmatched extra edge.
    top = bool(design.get("topology_only"))
    forbidden = set(map(tuple, design["forbidden"]))
    base_edge_fields = EDGE_KEYS | ({"id"} if persisted else set())
    for i, row in edge_rows:
        if not isinstance(row, dict):
            row = {}
        a, b = row.get("from"), row.get("to")
        pair = tuple(reverse.get(value, value) if isinstance(value, str) else None for value in (a, b))
        visible = row.get("caption") if schema == "semantic-v3" and "caption" in row else row.get("label")
        def reject(reason):
            errors.append(reason + ":" + str(i))
            rejected.append((*pair, reason, visible if isinstance(visible, str) else None))
        if not isinstance(i, str) or not OBJECT_ID.fullmatch(i) or ids[i] != 1:
            reject("invalid_edge_id")
            continue
        allowed_fields = base_edge_fields | ({"caption"} if schema == "semantic-v3" and "caption" in row else set())
        if (set(row) != allowed_fields
                or row.get("direction") not in ("auto", "right", "left", "up", "down")
                or row.get("color") not in ("blue", "green", "white", "red", "gold", "teal", "gray")):
            reject("malformed_edge")
            continue
        if not isinstance(a, str) or not isinstance(b, str) or a not in reverse or b not in reverse:
            reject("unbound_endpoint")
            continue
        if pair in forbidden:
            errors.append("forbidden:" + "->".join(pair))
        handle = row.get("label")
        # These public scripts request no renames, only fresh generated Arrow
        # handles. This also prevents a caption from masquerading as a handle.
        if not isinstance(handle, str) or not AUTO_ARROW.fullmatch(handle):
            reject("invalid_arrow_handle")
            continue
        if names[handle.casefold()] != 1:
            reject("duplicate_arrow_handle")
            continue
        if row.get("heads") != "end":
            reject("wrong_arrowheads")
            continue
        relation, caption = _wire_relation(row, top, schema)
        k = (*pair, relation, caption if isinstance(caption, str) else None)
        observed[k] += 1
        ids_per_key[k].append(i)
    for ref, edge in expected["edges"].items():
        k = key(edge)
        if needed[k] == 1 and observed[k] == 1:
            bindings[ref] = ids_per_key[k][0]
    for ref, i in bindings.items():
        if ref in previous and previous[ref] != i:
            errors.append("identity_changed:" + ref)
        if any(old == i and old_ref != ref for old_ref, old in previous.items()):
            errors.append("identity_reused:" + ref)
    if set(bindings).intersection(want) != set(want) or len(node_rows) != len(want):
        errors.append("node_mismatch")
    correct = needed & observed
    if rejected or observed != needed or len(edge_rows) != sum(needed.values()):
        errors.append("edge_mismatch")
    present = {(k[0], k[1]) for k in correct}
    for path in design["critical_paths"]:
        pairs = set(zip(path, path[1:]))
        if pairs <= {(k[0], k[1]) for k in needed} and not pairs <= present:
            errors.append("broken_critical_path:" + "->".join(path))
    return {"exact": not errors, "errors": errors, "bindings": bindings,
            "missing_nodes": sorted(set(want) - set(bindings)),
            "extra_nodes": [i for i, _ in node_rows if not isinstance(i, str) or i not in reverse],
            "edge_schema": schema,
            "missing_edges": list((needed-observed).elements()),
            "extra_edges": list((observed-needed).elements()) + rejected,
            "nodes": _metric(len(reverse), len(node_rows), len(want)),
            "edges": _metric(sum(correct.values()), len(edge_rows), sum(needed.values()))}


def score_journey(design, variant, snapshots, *, initial_revision=0, edge_schema=None):
    """First-attempt, in-order observations from an initially empty board.
    None marks an unrun turn; never stitch a rerun's observations into this attempt.
    This measures graph fidelity, NOT independent frame/approval/safety evidence.
    """
    steps, snapshots = design["scripts"][variant], list(snapshots)
    if len(snapshots) > len(steps):
        raise ValueError("Unexpected extra turns; do not discard operator rescues")
    seen, rows = {}, []
    totals = {kind: Counter() for kind in ("nodes", "edges")}
    gap = False
    for index, step in enumerate(steps):
        expected = expected_state(design, steps[:index+1])
        sample = snapshots[index] if index < len(snapshots) else None
        if sample is None:
            gap = True
            rows.append({"turn": index+1, "status": "unrun"})
            for name in totals:
                totals[name]["required"] += len(expected[name])
            continue
        try:
            result = score_snapshot(design, expected, sample, previous=seen, edge_schema=edge_schema)
        except (ValueError, KeyError, TypeError):
            drawn = {}
            for name in totals:
                group = sample.get(name) if isinstance(sample, dict) else None
                drawn[name] = len(group) if isinstance(group, (dict, list)) else 0
            result = {"exact": False, "errors": ["invalid_snapshot"], "bindings": {},
                      **{n: _metric(0, drawn[n], len(expected[n])) for n in totals}}
        if gap:
            result["errors"].append("missing_predecessor")
        if not isinstance(sample, dict) or type(sample.get("revision")) is not int or sample["revision"] != initial_revision+index+1:
            result["errors"].append("unexpected_revision")
        result["exact"] = not result["errors"]
        for ref, i in result["bindings"].items():
            seen.setdefault(ref, i)
        for name, tally in totals.items():
            for field in ("matched", "drawn", "required"):
                tally[field] += result[name][field]
        rows.append({"turn": index+1, "status": "exact" if result["exact"] else "failed", **result})
    return {"design": design["id"], "script": variant, "scheduled": len(steps),
            "topology_only": bool(design.get("topology_only")), "turns": rows,
            "first_nonpass": next((r["turn"] for r in rows if r["status"] != "exact"), None),
            "unrun": sum(r["status"] == "unrun" for r in rows),
            "public_graph_exact": all(r["status"] == "exact" for r in rows),
            **{name: _metric(t["matched"], t["drawn"], t["required"]) for name,t in totals.items()}}


def verify_source_artifact(design, path):
    """Check a separately held original; no network or redistribution is required."""
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(131072), b""):
            size += len(block)
            digest.update(block)
    card = design["source"]
    return size == card["raw_bytes"] and digest.hexdigest() == card["raw_sha256"]
