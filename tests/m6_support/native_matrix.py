"""Opt-in native public matrix. No model substitutes; visual review remains separate.

Run from the repo with PYTHONPATH=tests and DRAWVOICE_TEST_M6_NATIVE_MATRIX=1:
  .venv/bin/python -m m6_support.native_matrix --all --evidence NEW_DIRECTORY --source-sha256 PIN
Or select a single cell using --cell youtube/forward/typed/800x450.
Each cell is a fresh one-use LaunchServices app, with a synthetic Voice source only.
No fixture answers, reference graph or scoring data enter the worker.
"""
from argparse import ArgumentParser
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from math import ceil, floor, isfinite
from pathlib import Path
import builtins
import json
from io import BytesIO
import os
import re
import stat
import subprocess
import sys
import time
from unittest.mock import patch
from xml.etree import ElementTree

from drawvoice import label_registry
from drawvoice.board import Board, HISTORY_LIMIT, decode
from drawvoice.runtime_guard import DESKTOP_RESERVE, host_sample
from .native_smoke import InjectedVoice, click_control, read_front_frame
from .launchservices import child_handoff, launch_cell, require_parent_no_bytecode
from .scoring import PUBLIC, expected_state, load_corpus, public_matrix, score_journey, score_snapshot
from . import reflow_evidence
from drawvoice.geometry import build_geometry

OPT_IN = "DRAWVOICE_TEST_M6_NATIVE_MATRIX"
SCOPE = "public first-attempt native structural/pixel-evidence collection including explicitly reviewed auto-layout; not independent visual acceptance or physical speech"
STARTUP_SECONDS = 200
TURN_SECONDS = 12
CLEANUP_SECONDS = 15
HARD_FAILURES = frozenset({
    "memory-guard", "memory-unverified", "focus-or-frame-lost", "stale-frame", "worker-identity",
    "worker-unprovisioned", "build-unverified", "worker-cleanup-timeout", "startup-timeout",
    "native-size-mismatch", "adapter-error", "unsafe-graph", "unexpected-extra-edit",
    "unexpected-board-change", "unexpected-preview", "unverified-preview", "frame-capture",
    "unbound-model-call", "input-state", "premature-mutation", "approval-failed",
})


def _cell_name(cell):
    design, variant, channel, size = cell
    return f"{design}/{variant}/{channel}/{size[0]}x{size[1]}"


def _matrix(corpus):
    return {_cell_name(c): c for c in public_matrix(corpus)}


def _write_json(path, data):
    # Evidence is journaled even when a cell later fails. No existing run is
    # overwritten by another invocation. Partial writes cannot masquerade as pass.
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


def _launch_fingerprint(source_sha):
    """Small exact production and harness inventory, recomputed before launch.

    The worker itself verifies its actual large model bytes before READY.
    Parent/child pin the expected hash, model location/size, source bytes,
    interpreters, helper/lock inventory and every public oracle dependency.
    """
    from drawvoice.build_info import capture_build_identity
    from . import scoring,native_smoke,launchservices
    build=capture_build_identity().receipt()
    if (build.get("source_sha256")!=source_sha or build.get("artifact_inventory_complete") is not True
            or not re.fullmatch(r"[0-9a-f]{64}",build.get("artifact_inventory_sha256",""))
            or not re.fullmatch(r"[0-9a-f]{64}",build.get("model_expected_sha256",""))
            or type(build.get("model_bytes")) is not int or build["model_bytes"]<=0):
        raise RuntimeError("Unverified source/artifact/model inventory")
    root=Path(__file__).resolve().parent
    sources={"native_matrix.py":Path(__file__), "scoring.py":Path(scoring.__file__),
             "native_smoke.py":Path(native_smoke.__file__), "launchservices.py":Path(launchservices.__file__),
             "__init__.py":root/"__init__.py", "reflow_evidence.py":Path(reflow_evidence.__file__)}
    if any(path.resolve()!=root/name for name,path in sources.items()):
        raise RuntimeError("Unexpected harness import origin")
    # Validate the actual fixture files against their checked manifest on
    # every pin read. Hash the manifest too, so an edited manifest cannot be
    # swapped in between serial cells.
    load_corpus()
    return {"source_sha256":source_sha,"artifact_inventory_sha256":build["artifact_inventory_sha256"],
            "model_expected_sha256":build["model_expected_sha256"],"model_path":build["model_path"],
            "model_bytes":build["model_bytes"],"fixture_manifest_sha256":_digest(PUBLIC/"SHA256SUMS"),
            "harness_sha256":{name:_digest(path) for name,path in sources.items()}}


def _require_launch_fingerprint(source_sha, expected):
    if type(expected) is not dict or _launch_fingerprint(source_sha)!=expected:
        raise RuntimeError("Pinned launch inventory changed")


def _same_graph(a, b):
    return reflow_evidence.exact_graph({**a,"revision":0},{**b,"revision":0})


def _old_objects_untouched(before, after, reflow=None):
    return reflow_evidence.old_graph_exact(before,after,reflow)


def _ledger(board):
    return deepcopy({"history":board.history,"redo":board.redo_history,
                     "ids":board.next_ids,"labels":board.next_labels,
                     **reflow_evidence.placement_ledger(board)})


def _ledger_evidence(ledger):
    return {"history_count":len(ledger["history"]),"redo_count":len(ledger["redo"]),
            "ids":dict(ledger["ids"]),"labels":dict(ledger["labels"]),
            "auto_nodes":list(ledger["auto_nodes"]),
            "position_history":deepcopy(ledger["position_history"]),
            "position_redo":deepcopy(ledger["position_redo"]),
            "ordered_history_sha256":reflow_evidence.fingerprint({k:[reflow_evidence.graph_order(g) for g in ledger[k]]
                                                                    for k in ("history","redo")}),
            "sha256":sha256(json.dumps(ledger,sort_keys=True,ensure_ascii=False,
                                      separators=(",",":"),allow_nan=False).encode()).hexdigest()}


def _expected_edit_ledger(before, old_ledger, after, turn):
    group,prefix=("nodes","n") if turn["op"]=="node" else ("edges","e")
    added=set(after[group])-set(before[group])
    if len(added)!=1:
        return None
    ident=next(iter(added))
    number=old_ledger["ids"][prefix]
    occupied=set(before["nodes"])|set(before["edges"])
    while f"{prefix}{number}" in occupied:
        number+=1
    if ident!=f"{prefix}{number}":
        return None
    want=deepcopy(old_ledger)
    want["history"]=(want["history"]+[before])[-HISTORY_LIMIT:]
    want["redo"]=[]
    want["ids"][prefix]=number+1
    label_registry.observe(want["labels"],after[group][ident]["label"])
    want_last=ident if group=="nodes" else before["last"]
    return (reflow_evidence.extend_edit_ledger(want,before,old_ledger,ident,group)
            if after["last"]==want_last else None)


def _memory_ok(sample, baseline=None):
    try:
        keys=("physical_bytes","host_nonfile_proxy_bytes","host_headroom_proxy_bytes",
              "pressure_level","swap_used_bytes")
        if type(sample) is not dict or set(sample)!=set(keys):
            return False
        values=tuple(sample[k] for k in keys)
        physical,used,headroom,pressure,swap=values
        return (all(type(x) is int and x >= 0 for x in values)
                and physical>0 and physical==used+headroom
                and headroom>=DESKTOP_RESERVE and pressure==1
                and (baseline is None or (physical==baseline["physical_bytes"]
                                           and swap<=baseline["swap_used_bytes"])))
    except (KeyError,TypeError):
        return False


def _watchdog_ok(receipt, *, finished, physical_bytes):
    """Check the stock watchdog's full closed schema and independent RSS ceiling."""
    numbers=("samples","peak_worker_rss_bytes","min_host_headroom_proxy_bytes","max_swap_growth_bytes")
    keys=set(numbers)|{"reason","released","cleanup_unconfirmed","finished","retiring","recent_samples"}
    if (type(physical_bytes) is not int or physical_bytes<=0 or type(receipt) is not dict
            or set(receipt)!=keys or any(type(receipt[k]) is not int for k in numbers)):
        return False
    count,peak,minimum,growth=(receipt[k] for k in numbers)
    rows=receipt["recent_samples"]
    if not (count>0 and peak>0 and 4*peak<=3*physical_bytes
            and DESKTOP_RESERVE<=minimum<=physical_bytes and growth==0
            and receipt["reason"] is None and receipt["released"] is True
            and receipt["cleanup_unconfirmed"] is False
            and receipt["finished"] is finished and receipt["retiring"] is finished
            and type(rows) is list and len(rows)==min(count,32)):
        return False
    from drawvoice.runtime_watchdog import MAX_SAMPLE_AGE
    row_keys={"elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"}
    headrooms=[]; rss_values=[]; previous_elapsed=-1
    for row in rows:
        if type(row) is not dict or set(row)!=row_keys:
            return False
        elapsed,headroom,swap,pressure,rss=(row[k] for k in
            ("elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"))
        if (any(type(v) is not int for v in (elapsed,headroom,swap,pressure))
                or elapsed<0 or elapsed<=previous_elapsed
                or (previous_elapsed>=0 and elapsed-previous_elapsed>MAX_SAMPLE_AGE*1000)
                or not DESKTOP_RESERVE<=headroom<=physical_bytes
                or swap>0 or pressure!=1
                or (rss is not None and (type(rss) is not int or rss<=0 or 4*rss>3*physical_bytes))):
            return False
        previous_elapsed=elapsed
        headrooms.append(headroom)
        if rss is not None:
            rss_values.append(rss)
    return (bool(rss_values) and minimum<=min(headrooms) and peak>=max(rss_values)
            and (count>32 or peak==max(rss_values)))


def _merge_guard_rows(history,receipt):
    if type(receipt) is not dict or type(receipt.get("samples")) is not int:
        raise ValueError("Watchdog receipt missing samples")
    count=receipt["samples"]
    rows=receipt.get("recent_samples",[])
    if count<0 or type(rows) is not list or len(rows)!=min(count,32):
        raise ValueError("Watchdog receipt shape")
    if count<len(history) or count-len(rows)>len(history):
        raise ValueError("Lost/reversed watchdog observations")
    pending=list(history)
    for ordinal,row in enumerate(rows,count-len(rows)):
        if type(row) is not dict:
            raise ValueError("Malformed watchdog observation")
        if ordinal<len(pending):
            old=pending[ordinal]
            # Host sample is recorded before its same-ordinal RSS probe.
            # Only that exact pending None -> measured RSS fill is admissible.
            if old!=row and not (old.get("worker_rss_bytes") is None and
                                  type(row.get("worker_rss_bytes")) is int and
                                  {k:v for k,v in row.items() if k!="worker_rss_bytes"}==
                                  {k:v for k,v in old.items() if k!="worker_rss_bytes"}):
                raise ValueError("Changed previously observed watchdog row")
            pending[ordinal]=deepcopy(row)
        elif ordinal==len(pending):
            pending.append(deepcopy(row))
        else:
            raise ValueError("Watchdog sample gap")
    # Cell run is strictly bounded. Do not keep growing evidence after its time budget.
    if len(pending)>50000:
        raise ValueError("Unbounded watchdog evidence")
    history[:]=pending


def _watchdog_journal_ok(history,receipt,physical_bytes,clock):
    from drawvoice.runtime_watchdog import MAX_SAMPLE_AGE
    if (type(history) is not list or not history or len(history)!=receipt["samples"]
            or not _json_equal(history[-32:],receipt["recent_samples"])):
        return False
    positive=False;retired=False;last=-1;rss=[];heads=[]
    keys={"elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"}
    max_gap=round(MAX_SAMPLE_AGE*1000)
    for row in history:
        if type(row) is not dict or set(row)!=keys:
            return False
        elapsed,head,swap,pressure,worker=(row[k] for k in
          ("elapsed_ms","host_headroom_proxy_bytes","swap_growth_bytes","pressure_level","worker_rss_bytes"))
        if (any(type(v) is not int for v in (elapsed,head,swap,pressure))
                or elapsed<=last or (last>=0 and elapsed-last>max_gap)
                or elapsed<0 or head<DESKTOP_RESERVE or head>physical_bytes or swap>0 or pressure!=1):
            return False
        if worker is None:
            if positive:retired=True
        else:
            if retired or type(worker) is not int or worker<=0 or 4*worker>3*physical_bytes:
                return False
            positive=True;rss.append(worker)
        heads.append(head);last=elapsed
    # Startup host-only sample(s), continuous worker coverage, then optional
    # retiring host-only tail. Restrict maximum age against the bound child clock.
    duration=(clock["reported_ns"]-clock["worker_bound_ns"])/1e6
    child_duration=(clock["reported_ns"]-clock["started_ns"])/1e6
    return (positive and history[0]["elapsed_ms"]<=max_gap
            and max(rss)==receipt["peak_worker_rss_bytes"] and min(heads)>=receipt["min_host_headroom_proxy_bytes"]
            and duration-last<=max_gap+1000 and last<=child_duration+max_gap)


def expected_link(board, design, turn, bindings):
    """Oracle only: exact single-op expected after an observed model proposal."""
    edge = next(e for e in design["edges"] if e["id"] == turn["ref"])
    a,b = bindings[edge["from"]],bindings[edge["to"]]
    names = tuple(board.nodes[k]["label"] for k in (a,b))
    occupied = {label_registry.key(row["label"]) for row in (*board.nodes.values(), *board.edges.values())}
    handle = label_registry.allocate(label_registry.seeded(board), occupied, "Arrow")
    number = board.next_ids["e"]
    while f"e{number}" in board.nodes or f"e{number}" in board.edges:
        number += 1
    op = {"op":"connect","id":f"e{number}","from":a,"to":b,"heads":"end","label":handle}
    if edge["caption"] is None:
        rows = (f"Existing box: {names[0]}",f"Existing box: {names[1]}",f"{handle}: {names[0]} → {names[1]}")
    else:
        caption = edge["relation"] + ": " + edge["caption"]
        op["caption"] = caption
        rows = (f"From box: {names[0]}", f"To box: {names[1]}", f'{handle}: "{caption}"')
    return {"revision":board.revision, "ops":[op]}, rows


def exact_preview(proposal, board, design, turn, bindings):
    try:
        document, rows = expected_link(board,design,turn,bindings)
        return (decode(proposal.document) == document and tuple(proposal.rows) == rows)
    except (StopIteration, KeyError, TypeError, ValueError, AttributeError):
        return False


def _objects(group):
    return tuple(group.submobjects)


def _text_objects(group):
    return tuple(obj for obj in _objects(group) if isinstance(getattr(obj,"text",None),str))


def _backing_scale(logical,backing):
    if (type(logical) not in (tuple,list) or type(backing) not in (tuple,list)
            or len(logical)!=2 or len(backing)!=2
            or any(type(v) is not int or not 0<v<=4096 for v in (*logical,*backing))):
        return None
    return next((scale for scale in (1,2) if tuple(backing)==tuple(v*scale for v in logical)),None)


def _native_viewport(canvas,frame,requested):
    """Read the actual Cocoa logical content size and verified GL backing."""
    native=canvas.window._window.context._nscontext.view().bounds().size
    points=(native.width,native.height)
    logical=tuple(requested)
    backing=tuple(frame.drawable[-2:])
    scale=_backing_scale(logical,backing)
    if (tuple(canvas.window.default_size)!=logical or
            any(not isfinite(v) or v!=want for v,want in zip(points,logical))
            or scale is None or tuple(canvas.window.size) not in (logical,backing)
            or len(frame.drawable)!=5 or any(type(v) is not int or v<=0 for v in
                                           (frame.window,*frame.drawable[:3]))
            or type(frame.focus_epoch) is not int or frame.focus_epoch<0):
        raise ValueError("Native logical/backing viewport mismatch")
    return {"logical":list(logical),"backing":list(backing),"scale":scale,
            "window":frame.window,"focus_epoch":frame.focus_epoch,"drawable":list(frame.drawable[:3])}


def _pixel_box(obj, size):
    """Project the stock scene text's actual bounds, not merely its intended row."""
    from drawvoice.geometry import W,H
    from drawvoice.viewport import from_scene
    left,top = from_scene((float(obj.get_left()[0]),float(obj.get_top()[1])))
    right,bottom = from_scene((float(obj.get_right()[0]),float(obj.get_bottom()[1])))
    if (not all(isfinite(v) for v in (left,top,right,bottom))
            or not 0 <= left < right <= W or not 0 <= top < bottom <= H):
        raise ValueError("Visible label extends outside the rendered scene")
    width,height = size
    bounds = (floor(left*width/W),floor(top*height/H),ceil(right*width/W),ceil(bottom*height/H))
    if not 0 <= bounds[0] < bounds[2] <= width or not 0 <= bounds[1] < bounds[3] <= height:
        raise ValueError("Empty visible label bounds")
    return bounds


def _crop_evidence(image, label, obj, *, y=None, hit=None):
    """Actual scene text, physical glyph bounds and front pixels; not OCR."""
    from drawvoice.viewport import from_scene
    from drawvoice.geometry import W,H
    box = _pixel_box(obj, image.size)
    if y is not None and abs(float(obj.get_center()[1])-y) > .02:
        raise ValueError("Wrong preview row order")
    if hit is not None:
        l,r,b,t = hit
        x0,y0 = from_scene((l,t)); x1,y1 = from_scene((r,b))
        w,h = image.size
        if not (floor(x0*w/W) <= box[0] < box[2] <= ceil(x1*w/W)
                and floor(y0*h/H) <= box[1] < box[3] <= ceil(y1*h/H)):
            raise ValueError("Approve text outside click control")
    crop = image.crop(box).convert("RGB")
    extrema = crop.getextrema()
    if max(hi-lo for lo,hi in extrema) < 20:
        raise ValueError("No contrast in actual text bounds")
    return {"text":label, "pixel_bounds":list(box), "sha256":sha256(crop.tobytes()).hexdigest()}


# Exact independent read-only overlay contract. The populated review sheet
# intentionally masks the acknowledged board; it is not a committed diagram.
_REFLOW_TITLE="PREVIEW ONLY · NO CLEAR ROUTE FOUND IN THE AVAILABLE BUDGET"
_REFLOW_COL="Assigned label · old (x,y) → new (x,y)"
_REFLOW_THUMB="Proposed diagram"
_REFLOW_FOOT="Board retained until you release Approve."


def _sheet_rows(receipt):
    return [(_REFLOW_TITLE,-6.55,2.76),(_REFLOW_COL,-6.55,2.34),(_REFLOW_THUMB,.55,2.34)]+[
        (row,-6.55,1.96-i*.34) for i,row in enumerate(receipt["rows"])]+[(_REFLOW_FOOT,-6.55,-2.30)]


def _reflow_sheet(canvas):
    found=[]
    for obj in _objects(canvas.chrome):
        if not isinstance(getattr(obj,"text",None),str) and hasattr(obj,"submobjects"):
            if any(o.text==_REFLOW_TITLE for o in _text_objects(obj)):
                found.append(obj)
    if len(found)>1:
        raise ValueError("Duplicate re-layout preview sheet")
    return found[0] if found else None


def _thumb_letters(layout):
    from drawvoice.viewport import to_scene
    seq=[(ident,letter) for ident,n in layout.nodes.items() for letter in n.labels]
    seq.extend((ident,e.label) for ident,e in layout.edges.items() if e.label)
    return [(ident,letter,to_scene(layout.pt((letter.x,letter.y)))[:2]) for ident,letter in seq]


def reflow_pixels(canvas,image,receipt,layout):
    sheet=_reflow_sheet(canvas)
    if sheet is None or canvas.layout!=build_geometry(canvas.controller.board):
        raise ValueError("Missing exact review sheet or changed acknowledged layout")
    objects=_objects(sheet); direct=_text_objects(sheet)
    expected=_sheet_rows(receipt)
    if [o.text for o in direct]!=[row for row,_,_ in expected]:
        raise ValueError("Incomplete, reordered or extra re-layout review rows")
    records=[]
    for (label,x,y),obj in zip(expected,direct):
        if abs(float(obj.get_left()[0])-x)>.03:
            raise ValueError("Re-layout review row is outside its text rail")
        records.append(_crop_evidence(image,label,obj,y=y))
    parts=[o for o in objects if not isinstance(getattr(o,"text",None),str)]
    if len(parts)!=2:
        raise ValueError("Unexpected preview sheet primitives")
    mask,graphic=parts
    texts=_text_objects(graphic)
    letters=_thumb_letters(layout)
    if [o.text for o in texts]!=[letter.value for _,letter,_ in letters]:
        raise ValueError("Preview thumbnail lettering differs from exact target")
    thumb=[]
    for (ident,letter,_),obj in zip(letters,texts):
        rec=_crop_evidence(image,letter.value,obj);rec["object_id"]=ident;thumb.append(rec)
    data={"sheet_bounds":list(_pixel_box(mask,image.size)),"thumbnail_bounds":list(_pixel_box(graphic,image.size)),
          "move_pixels":records,"thumbnail_labels":thumb}
    _verify_overlay_content(image,data,receipt,layout)
    return data


def _rect_px(image,rect):
    from drawvoice.geometry import W,H
    from drawvoice.viewport import from_scene
    l,r,b,t=rect
    x0,y0=from_scene((l,t));x1,y1=from_scene((r,b))
    return (floor(x0*image.width/W),floor(y0*image.height/H),ceil(x1*image.width/W),ceil(y1*image.height/H))


def _inside(bounds,inside,tolerance=0):
    return (type(inside) is list and len(inside)==4 and all(type(v) is int for v in inside)
            and bounds[0]-tolerance<=inside[0]<inside[2]<=bounds[2]+tolerance
            and bounds[1]-tolerance<=inside[1]<inside[3]<=bounds[3]+tolerance)


def _verify_overlay_content(image,data,receipt,layout):
    from drawvoice.geometry import W,H
    from drawvoice.viewport import from_scene,to_scene
    sheet_bounds=data["sheet_bounds"]
    expected_mask=_rect_px(image,(-6.83,6.83,-2.55,3.11))
    if (not _inside((0,0,image.width,image.height),sheet_bounds)
            or any(abs(a-b)>2 for a,b in zip(sheet_bounds,expected_mask))):
        raise ValueError("Preview sheet does not occupy its explicit board overlay")
    thumb_bounds=data["thumbnail_bounds"]
    thumb_roi=_rect_px(image,(.35,6.65,-1.85,2.05))
    if not _inside(thumb_roi,thumb_bounds,tolerance=2):
        raise ValueError("Thumbnail outside bounded preview area")
    thumb_center=to_scene(((thumb_bounds[0]+thumb_bounds[2])*W/(2*image.width),
                           (thumb_bounds[1]+thumb_bounds[3])*H/(2*image.height)))
    if abs(thumb_center[0]-3.5)>.045 or abs(thumb_center[1]-.10)>.045:
        raise ValueError("Thumbnail is not centered in the bounded preview area")
    expected=_sheet_rows(receipt); rows=data["move_pixels"]
    if type(rows) is not list or len(rows)!=len(expected):
        raise ValueError("Missing re-layout move glyph crops")
    for (text,x,y),row in zip(expected,rows):
        _verify_crop(image,row)
        l,t,r,b=row["pixel_bounds"]
        left,cy=from_scene((x,y))
        if (row["text"]!=text or not _inside(sheet_bounds,row["pixel_bounds"],1)
                or abs(l*W/image.width-left)>4 or abs((t+b)*H/(2*image.height)-cy)>4):
            raise ValueError("Re-layout move label missing or misplaced")
    moves=rows[3:-1]
    if (any(a["pixel_bounds"][3]>b["pixel_bounds"][1] for a,b in zip(moves,moves[1:]))
            or any(r["pixel_bounds"][2]>=thumb_bounds[0] for r in moves)):
        raise ValueError("Overlapping proposed move rows or thumbnail")
    # All thumbnail labels must align with one positive uniform transform of
    # the independently reconstructed target. Contrast/crops are still not OCR.
    letters=_thumb_letters(layout); observed=data["thumbnail_labels"]
    if type(observed) is not list or len(observed)!=len(letters) or len(letters)<2:
        raise ValueError("Missing thumbnail object labels")
    centers=[]; points=[]
    for (ident,letter,point),row in zip(letters,observed):
        _verify_crop(image,row,object_id=True)
        if ((row["object_id"],row["text"])!=(ident,letter.value)
                or not _inside(thumb_bounds,row["pixel_bounds"],1)):
            raise ValueError("Wrong proposed thumbnail object label")
        l,t,r,b=row["pixel_bounds"]
        centers.append(to_scene(((l+r)*W/(2*image.width),(t+b)*H/(2*image.height)))[:2])
        points.append(point)
    _,i,j=max(((a[0]-b[0])**2+(a[1]-b[1])**2,i,j) for i,a in enumerate(points) for j,b in enumerate(points) if i<j)
    dx,dy=points[j][0]-points[i][0],points[j][1]-points[i][1]
    norm=dx*dx+dy*dy
    if norm<=0:
        raise ValueError("Thumbnail has no distinct positions")
    scale=(dx*(centers[j][0]-centers[i][0])+dy*(centers[j][1]-centers[i][1]))/norm
    tx=centers[i][0]-scale*points[i][0];ty=centers[i][1]-scale*points[i][1]
    if not 0<scale<=1.02 or any(abs(p[0]*scale+tx-q[0])>.045 or abs(p[1]*scale+ty-q[1])>.045 for p,q in zip(points,centers)):
        raise ValueError("Proposed thumbnail object geometry differs from exact target")


def _verify_reflow_pixels(image,evidence,layout,prior):
    if (type(evidence) is not dict or set(evidence)!={"plan","prior_diagram_sha256","overlay_sha256","content",
            "sheet_bounds","thumbnail_bounds","move_pixels","thumbnail_labels"}
            or evidence["content"]!="explicit-preview-overlay-not-acknowledged-graph"
            or evidence["prior_diagram_sha256"]!=prior or evidence["overlay_sha256"]==prior
            or NativeJourney._board_pixels(image)!=evidence["overlay_sha256"]):
        raise ValueError("Re-layout overlay not bound to previous committed frame")
    _verify_overlay_content(image,evidence,evidence["plan"],layout)


def _reflow_undo_exact(board,previous,previous_ledger):
    # Scratch undo is checked independently for every reflow, without adding
    # model turns or revisions to the frozen public script. Final native Undo
    # remains a separate actual stock UI action with a foreground frame.
    current=board.snapshot();ledger=_ledger(board)
    state,wanted=reflow_evidence.undo_ledger(current,ledger)
    candidate=board.stage_undo()
    return (candidate is not None and reflow_evidence.exact_graph(state,previous)
            and reflow_evidence.exact_graph(candidate.snapshot(),{**previous,"revision":current["revision"]+1})
            and reflow_evidence.exact_ledger(_ledger(candidate),wanted) and wanted["auto_nodes"]==previous_ledger["auto_nodes"])


def preview_pixels(canvas, proposal, image):
    """Require the literal actual Text objects inside the correct visible rows.

    Pixel contrast only demonstrates nonempty front-buffer content at those
    glyph bounds; the full PNG still needs independent optical review.
    """
    from drawvoice import ui_theme as ui
    rows = ("Proposed only",) + tuple(proposal.rows)
    text_objects = _text_objects(canvas.chrome)
    records = []
    for i,row in enumerate(rows):
        matching = [obj for obj in text_objects if obj.text == row]
        if len(matching) != 1 or abs(float(matching[0].get_left()[0])-ui.CHROME_TEXT_LEFT) > .03:
            raise ValueError("Missing or ambiguous painted preview row")
        records.append(_crop_evidence(image,row,matching[0],y=-2.89-i*.29))
    if any(a["pixel_bounds"][3] > b["pixel_bounds"][1] for a,b in zip(records,records[1:])):
        raise ValueError("Preview text rows overlap")
    controls = canvas.buttons
    hit = controls.get("approve")
    labels = [obj for obj in text_objects if obj.text=="Approve"]
    if hit is None or len(labels) != 1:
        raise ValueError("Missing approve control text")
    l,r,b,t = hit
    if not l<r or not b<t or any(max(l,x0)<min(r,x1) and max(b,y0)<min(t,y1)
                                 for name,(x0,x1,y0,y1) in controls.items() if name!="approve"):
        raise ValueError("Ambiguous approve hit rectangle")
    for rec in records:
        if rec["pixel_bounds"][2] >= _pixel_box(labels[0],image.size)[0]:
            raise ValueError("Preview extends into approval label region")
    return records, _crop_evidence(image,"Approve",labels[0],hit=hit)


def _graph_letters(layout, nodes, edges):
    """Require the canonical per-node line and count sequence, never concatenate text."""
    from drawvoice.geometry import _node
    if set(layout.nodes)!=set(nodes) or set(layout.edges)!=set(edges):
        raise ValueError("Rendered layout identity does not match acknowledged graph")
    expected=[]
    for ident,node in nodes.items():
        letters=layout.nodes[ident].labels
        # Stock geometry can wrap one assigned label into two actual Text
        # objects. Re-derive its exact ordered Lettering objects from the
        # acknowledged node, including line breaks, placement and stack count.
        # Joining or normalizing arbitrary visible strings is not authority.
        if letters!=_node(ident,node).labels:
            raise ValueError("Rendered node lettering differs from acknowledged name/count")
        expected.extend((ident,letter) for letter in letters)
    for ident,edge in edges.items():
        label=layout.edges[ident].label
        if label is None or label.value!=edge.get("caption",edge["label"]):
            raise ValueError("Rendered caption differs from acknowledged edge")
        expected.append((ident,label))
    return expected


def graph_pixels(canvas, board, image):
    """Cross-check actual scene labels and front pixels, not optical acceptance."""
    from drawvoice.viewport import to_scene
    layout=canvas.layout
    expected=_graph_letters(layout,board.nodes,board.edges)
    remaining=list(_text_objects(canvas.drawn))
    records=[]
    for ident,letter in expected:
        x,y,_=to_scene(canvas.view.to_design(layout,(letter.x,letter.y)))
        matches=[obj for obj in remaining if obj.text==letter.value
                 and abs(float(obj.get_center()[0])-x)<.025 and abs(float(obj.get_center()[1])-y)<.025]
        if len(matches)!=1:
            raise ValueError("Missing, misplaced or ambiguous rendered lettering")
        obj=matches[0]; remaining.remove(obj)
        rec=_crop_evidence(image,obj.text,obj); rec["object_id"]=ident
        records.append(rec)
    if remaining:
        raise ValueError("Unexpected text on acknowledged rendering")
    return records


# Class wrappers observe exact existing callbacks in place. They never change
# a route, deadline, returned value, exception, model answer or app state.
def _controller_observers(stack,driver):
    from drawvoice.controller import Controller
    from drawvoice.board import LayoutRejected
    route=Controller._route_gemma
    report=Controller._report_model
    offer=Controller._offer_checked_drawing
    validate=Board.validate_transaction
    def route_observed(ctl,*args,**kwargs):
        request=route(ctl,*args,**kwargs)
        if request is not None:
            driver.observe_dispatch(ctl,request)
        return request
    def report_observed(ctl,item,reason):
        result=report(ctl,item,reason)
        driver.observe_model_report(ctl,item,reason)
        return result
    def offer_observed(ctl,item,payload,document):
        previous=driver._layout_scope
        driver._layout_scope=(ctl,item,document)
        try:
            return offer(ctl,item,payload,document)
        finally:
            driver._layout_scope=previous
    def validation_observed(board,document,*,deadline=None):
        scope=driver._layout_scope
        if scope is None or scope[0].board is not board or scope[2] is not document:
            return validate(board,document,deadline=deadline)
        # `deadline` belongs to the actual monotonic route solver. Keep its
        # exact supplied value and an independent real-monotonic sample; the
        # synthetic state-machine controls may use a separate logical clock.
        start=round(driver.clock()*1_000_000_000)
        route_sample=time.monotonic_ns()
        base_sha=reflow_evidence._board_key(board)
        document_sha=reflow_evidence.fingerprint(document)
        result="fit"
        try:
            return validate(board,document,deadline=deadline)
        except LayoutRejected:
            result="layout-rejected"
            raise
        except BaseException:
            result="other-rejected"
            raise
        finally:
            driver.observe_validation(scope[0],scope[1],{
                "document_sha":document_sha,"base_sha":base_sha,"revision":document["revision"],
                "controller_deadline_ns":round((scope[1].turn_deadline if reflow_evidence.expects_host_timing(board) else scope[1].deadline)*1_000_000_000),
                "started_ns":start,"ended_ns":round(driver.clock()*1_000_000_000),
                "route_sample_ns":route_sample,
                "route_deadline_ns":round(deadline*1_000_000_000) if type(deadline) in (int,float) and isfinite(deadline) else None,
                "result":result})
    stack.enter_context(patch.object(Controller,"_route_gemma",route_observed))
    stack.enter_context(patch.object(Controller,"_report_model",report_observed))
    stack.enter_context(patch.object(Controller,"_offer_checked_drawing",offer_observed))
    stack.enter_context(patch.object(Board,"validate_transaction",validation_observed))


def _refusal_pixels(canvas,image):
    from drawvoice.controller import UNRECOGNIZED_REQUEST
    from drawvoice import ui_theme as ui
    texts=[obj for obj in _text_objects(canvas.chrome) if obj.text==UNRECOGNIZED_REQUEST]
    if (canvas.controller.status!=UNRECOGNIZED_REQUEST or len(texts)!=1
            or abs(float(texts[0].get_left()[0])-ui.CHROME_TEXT_LEFT)>.03):
        raise ValueError("Safe refusal was not visibly painted")
    return _crop_evidence(image,UNRECOGNIZED_REQUEST,texts[0],y=-3.40)


def _verify_refusal_image(folder,entry,cell,receipt,graph,prior_diagram):
    from drawvoice.controller import UNRECOGNIZED_REQUEST
    from drawvoice.ui_theme import CHROME_TEXT_LEFT
    from drawvoice.viewport import from_scene
    from drawvoice.geometry import W,H
    if type(receipt) is not dict or set(receipt)!={"frame","observed_ns","labels","diagram_sha256","status_pixels"}:
        raise ValueError("Missing fresh refusal frame")
    picture={k:v for k,v in receipt.items() if k!="status_pixels"}
    if _verify_graph_image(folder,entry,cell,"refusal.png",picture,graph)!=prior_diagram:
        raise ValueError("Refusal changed the acknowledged diagram")
    image=_verify_png(folder,entry,cell,"refusal.png",picture["frame"])
    row=receipt["status_pixels"];_verify_crop(image,row)
    l,t,r,b=row["pixel_bounds"];left,cy=from_scene((CHROME_TEXT_LEFT,-3.40))
    if (row["text"]!=UNRECOGNIZED_REQUEST or abs(l*W/image.width-left)>4
            or abs((t+b)*H/(2*image.height)-cy)>4):
        raise ValueError("Refusal glyph crop is outside its status row")


class NativeJourney:
    """State machine for one public cell. All edits enter through the stock UI."""
    def __init__(self, cell, design, voice, evidence_dir, source_sha, *, launch_pin=None,
                 memory_probe=host_sample, clock=time.monotonic):
        self.cell,self.design,self.voice,self.path = cell,design,voice,Path(evidence_dir)
        self.turns = list(design["scripts"][cell[1]])
        self.source_sha,self.clock,self.memory_probe = source_sha,clock,memory_probe
        self.launch_pin=deepcopy(launch_pin)
        self.baseline = memory_probe()
        if not _memory_ok(self.baseline):
            raise RuntimeError("memory preflight denied")
        self.started = self.last_check = clock()
        self.worker = self.planner_ref = None
        self.watchdog_receipt = None
        self.watchdog_cleanup_verified = False
        self.calls = []
        self.records,self.images,self.snapshots = [],[],[]
        self.bindings = {}
        self.index = self.voice_number = 0
        self.owner = self.last_frame = self.issued_frame = self.preview_frame = None
        self.issued_ns = None
        self._dispatch_bindings={}
        self._layout_scope=None
        self.refusal_frame=None
        self.build = None
        self.initial = self.previous = self.previous_ledger = None
        self.step_started = None
        self.issued = self.approved = self.undo = self.done = False
        self.started_voice = False
        self.failure = None
        self.preview = None
        self.recovery = {}
        self.recovery_artifacts = {}
        self.initial_evidence = None
        self.native_viewport = None
        self.guard_rows = []
        self.worker_bound_ns = None
        self.current_call_start = 0
        self.last_board_pixels = None
        self.memory = [self.baseline]
        self._report(False)

    @property
    def channel(self):
        return self.cell[2]

    @property
    def turn(self):
        return self.turns[self.index] if self.index < len(self.turns) else None

    def bind_worker(self, proc):
        if self.worker is not None:
            raise RuntimeError("Second worker launch refused")
        self.worker = proc
        self.worker_bound_ns=round(self.clock()*1_000_000_000)

    def observe_dispatch(self,ctl,request):
        item=ctl._inference
        if item is None or item.request is not request or request.request_id in self._dispatch_bindings:
            raise ValueError("Unbound/duplicate original dispatch")
        raw={"accepted_ns":item.turn.accepted_at,"model_deadline_ns":item.deadline,"turn_deadline_ns":item.turn_deadline}
        receipt={k:round(v*1_000_000_000) if type(v) in (int,float) and isfinite(v) else None for k,v in raw.items()}
        receipt["dispatched_ns"]=round(self.clock()*1_000_000_000)
        self._dispatch_bindings[request.request_id]=(ctl,request,receipt)

    def _bound_call(self,ctl,item):
        request=item.request
        binding=self._dispatch_bindings.get(request.request_id)
        matches=[call for call in self.calls if call["id"]==request.request_id]
        if binding is None or binding[0] is not ctl or binding[1] is not request or len(matches)!=1:
            return None
        return matches[0]

    def observe_model_report(self,ctl,item,reason):
        call=self._bound_call(ctl,item)
        if call is None:return  # no valid call receipt can later qualify this result
        received=item.model_received_at
        call["responses"].append({"received_ns":round(received*1_000_000_000) if type(received) in (int,float) and isfinite(received) else None,
                                  "reported_ns":round(self.clock()*1_000_000_000),"reason":reason})

    def observe_validation(self,ctl,item,receipt):
        call=self._bound_call(ctl,item)
        if call is not None:call["validation"].append(receipt)

    def observe_call(self,request):
        """Read-only observer at real LocalPlanner.infer boundary. Never alter its input/reply."""
        binding=self._dispatch_bindings.get(request.request_id)
        dispatch=binding[2] if binding is not None and binding[1] is request else None
        self.calls.append({"id":request.request_id,"attempt":request.attempt,"kind":request.kind,
                           "architecture":request.architecture,"text_sha256":sha256(request.transcript.encode()).hexdigest(),
                           "input_channel":"typed" if request.binding.session is None else "injected_final",
                           "worker_pid":getattr(self.worker,"pid",None),
                           "observed_ns":round(self.clock()*1_000_000_000),"returned_ns":None,
                           "dispatch":dispatch,"responses":[],"validation":[]})

    def observe_return(self,request):
        matches=[call for call in self.calls if call["id"]==request.request_id]
        if len(matches)!=1 or matches[0]["returned_ns"] is not None:
            raise ValueError("Unbound or duplicate model return")
        matches[0]["returned_ns"]=round(self.clock()*1_000_000_000)

    def observe_endpoint_call(self,payload):
        # No source-graph facts go here. This matrix is explicitly Commands
        # mode, not the separate opt-in Describe endpoint protocol. Record an
        # unexpected dedicated call so it cannot be credited by a later ACK.
        self.calls.append({"id":payload.get("request_id"),"attempt":None,
                           "kind":payload.get("kind"),"architecture":"dedicated-endpoint",
                           "text_sha256":None,"input_channel":"dedicated-endpoint","worker_pid":getattr(self.worker,"pid",None),
                           "observed_ns":round(self.clock()*1_000_000_000),"returned_ns":None,
                           "dispatch":None,"responses":[],"validation":[]})

    def _call_ok(self):
        from drawvoice.gemma_wire import GEMMA_COMMAND_KIND
        calls = self.calls[self.current_call_start:]
        want = self.turn
        return (want is not None and len(calls)==1 and calls[0]["attempt"]==1
                and calls[0]["kind"]==GEMMA_COMMAND_KIND and calls[0]["architecture"] is False
                and type(self.issued_ns) is int and type(calls[0]["returned_ns"]) is int
                and self.worker_bound_ns<=self.issued_ns<=calls[0]["observed_ns"]<=calls[0]["returned_ns"]<=round(self.clock()*1_000_000_000)
                and calls[0]["worker_pid"]==getattr(self.worker,"pid",None) and calls[0]["input_channel"]==self.channel
                and calls[0]["text_sha256"]==sha256(want["text"].encode()).hexdigest()
                and len({call["id"] for call in self.calls})==len(self.calls))

    def _report(self, clean):
        # Retain the actual failed graph separately in the records. A later
        # retry/unsafe frame which happens to have correct topology must not
        # earn first-attempt graph credit on a failed native turn.
        score_samples=list(self.snapshots)
        if self.failure and self.issued and not self.undo and len(score_samples)==self.index+1:
            if self.records and self.records[-1].get("status")=="failed":
                observed=score_samples[-1]
                score_samples[-1]={"invalid_native_turn":True,
                                   "nodes":observed.get("nodes",{}),"edges":observed.get("edges",{})}
        score = score_journey(self.design, self.cell[1], score_samples, edge_schema="semantic-v3")
        passed = bool(self.done and not self.failure and self.undo and self.index==len(self.turns)
                      and score["public_graph_exact"] and self.recovery and all(self.recovery.values()))
        if clean:
            try:
                _merge_guard_rows(self.guard_rows,self.watchdog_receipt)
            except ValueError:
                self.failure=self.failure or "watchdog-evidence-gap"
                self.watchdog_cleanup_verified=False
                passed=False
        data = {"schema":"drawvoice.public-native-cell/v6","scope":SCOPE,"cell":_cell_name(self.cell),
                "source_pin":self.source_sha,"launch_pin":self.launch_pin,
                "fixture_manifest_sha256":_digest(PUBLIC/"SHA256SUMS"),
                "build":self.build,"app_pid":os.getpid(),"worker_pid":getattr(self.worker,"pid",None),
                "child_clock":{"started_ns":round(self.started*1_000_000_000),
                               "worker_bound_ns":self.worker_bound_ns,
                               "reported_ns":round(self.clock()*1_000_000_000)},
                "native_viewport":self.native_viewport,"watchdog_rows":self.guard_rows,"failure":self.failure,
                "records":self.records,"images":self.images,"worker_calls":self.calls,
                "initial_frame":self.initial_evidence,
                "score":score,"recovery":self.recovery,"recovery_artifacts":self.recovery_artifacts,"memory":self.memory,
                "watchdog_memory_receipt":self.watchdog_receipt,
                "watchdog_cleanup_verified":self.watchdog_cleanup_verified,
                "native_structural_pass":passed,"worker_cleanup_verified":clean,
                "complete":bool(passed and clean and self.watchdog_cleanup_verified),"visual_review":"pending",
                "approval_method":"synthetic stock UI click after exact scene metadata and nonempty pixel contrast",
                "visual_limit":"Neither scene Text metadata nor crop contrast proves literal glyph pixels; independent optical review required.",
                "release_credit":False}
        _write_json(self.path/"report.json",data)

    def finish(self, canvas, failure=None):
        if self.done:
            return
        self.failure = failure
        if failure and self.issued and not self.undo and self.index<len(self.turns) and len(self.snapshots)==self.index:
            ctl=canvas.controller
            self.snapshots.append(ctl.board.snapshot())
            diag=ctl.last_diagnostic
            try:
                ledger_after=_ledger_evidence(_ledger(ctl.board))
            except (ValueError,TypeError,KeyError,AttributeError):
                ledger_after={"invalid_provenance":True}
            self.records.append({"index":self.index+1,"status":"failed","text":self.turn["text"],
                                 "reason":failure,"preview":self.preview,"graph":self.snapshots[-1],
                                 "issued_frame":self.issued_frame.sequence,"issued_ns":self.issued_ns,
                                 "settled_ns":round(self.clock()*1_000_000_000),"refusal_frame":self.refusal_frame,
                                 "diagnostic":{k:getattr(diag,k,None) for k in ("reason","mode","stage","attempt","input_channel")},
                                 "model_calls":self.calls[self.current_call_start:],
                                 "ledger_before":_ledger_evidence(self.previous_ledger),
                                 "ledger_after":ledger_after})
        self.done = True
        canvas.stop("Native public evidence finished. Disposable board only.")
        canvas.quit_interaction = True
        self._report(False)

    def abort(self, error):
        self.failure = self.failure or error
        self.done = True
        self._report(False)

    def confirm_cleanup(self):
        # The stock LocalPlanner is the sole worker poll/wait/signal owner.
        # Observe only returncode and its watchdog receipt; a second reaper
        # could race PID recycling between poll and signal in the stock reaper.
        until=time.monotonic()+5
        clean=False
        self.watchdog_cleanup_verified=False
        while self.worker is not None:
            clean=self.worker.returncode is not None
            try:
                self.watchdog_receipt=(self.planner_ref.memory_receipt
                                       if self.planner_ref is not None else None)
            except (RuntimeError,AttributeError):
                self.watchdog_receipt=None
            self.watchdog_cleanup_verified=(clean and _watchdog_ok(
                self.watchdog_receipt,finished=True,physical_bytes=self.baseline["physical_bytes"]))
            if self.watchdog_cleanup_verified or time.monotonic()>=until:
                break
            if clean and (self.watchdog_receipt is None or self.watchdog_receipt.get("finished") is True):
                break
            time.sleep(.05)
        if not clean:
            self.failure=self.failure or "worker-cleanup-timeout"
        if not self.watchdog_cleanup_verified:
            self.failure=self.failure or "watchdog-cleanup-unverified"
        if not self.done:
            self.abort("adapter-error")
        self._report(clean)
        return clean and self.watchdog_cleanup_verified

    def _capture(self,canvas,frame,name):
        from PIL import Image
        path = self.path/(name+".png")
        image = read_front_frame(canvas,frame)
        observed_ns=round(self.clock()*1_000_000_000)
        if (self.native_viewport is None or _native_viewport(canvas,frame,self.cell[3])!=self.native_viewport
                or self.owner is None or not self.owner.same_owned_focus(frame)
                or tuple(image.size)!=tuple(frame.drawable[-2:])
                or sum(hi-lo for lo,hi in image.convert("RGB").getextrema())<20
                or path.exists()):
            raise ValueError("Invalid fresh framebuffer")
        image.save(path,format="PNG")
        with Image.open(path) as saved:
            if saved.format!="PNG" or saved.size!=image.size:
                raise ValueError("Invalid saved framebuffer")
            saved.verify()
        self.images.append({"file":path.name,"sha256":_digest(path),"size":list(image.size),"frame":frame.sequence,
                            "worker_pid":getattr(self.worker,"pid",None),"observed_ns":observed_ns})
        return image

    @staticmethod
    def _board_pixels(image):
        from drawvoice.geometry import FRAME,W,H
        w,h=image.size
        l,t,r,b=FRAME
        return sha256(image.crop((ceil(l*w/W),ceil(t*h/H),floor(r*w/W),floor(b*h/H))).convert("RGB").tobytes()).hexdigest()

    def _capture_graph(self,canvas,frame,name,*,must_change=True):
        image=self._capture(canvas,frame,name)
        digest=self._board_pixels(image)
        if must_change and digest==self.last_board_pixels:
            raise ValueError("Commit did not change front diagram pixels")
        labels=graph_pixels(canvas,canvas.controller.board,image)
        self.last_board_pixels=digest
        return {"frame":frame.sequence,"observed_ns":self.images[-1]["observed_ns"],
                "labels":labels,"diagram_sha256":digest}

    def _check_build(self,canvas):
        from drawvoice.build_info import capture_build_identity
        from drawvoice.diagnostic_receipt import diagnostic_receipt
        record = diagnostic_receipt(canvas.build_identity,mode="commands",model_state="ready")
        # Same source and artifact inventory throughout the process. Worker READY
        # means the app verified the pinned model before replying; no claim of NPU placement.
        current=capture_build_identity().receipt()
        self.build=record
        try:
            _require_launch_fingerprint(self.source_sha,self.launch_pin)
        except (RuntimeError,ValueError,OSError):
            return False
        return (record.get("source_sha256")==self.source_sha==current.get("source_sha256")
                and record.get("artifact_inventory_complete") is True
                and record.get("artifact_inventory_sha256")==current.get("artifact_inventory_sha256")
                and record.get("worker_verified_model_sha256")==record.get("model_expected_sha256")
                and bool(re.fullmatch(r"[0-9a-f]{64}",record.get("model_expected_sha256",""))))

    def _idle(self,canvas):
        ctl=canvas.controller
        return not (ctl.active or ctl.staged or ctl.model_request or ctl.pending or ctl.review or
                    ctl.proposal or canvas.endpoint_job or canvas.draft or canvas.presenting or
                    ctl.architecture or canvas.shown_endpoint_panel or canvas.input_rejected)

    def tick(self,canvas):
        from drawvoice.endpoint_canvas import observe_frame
        if self.done:
            return
        now=self.clock()
        ctl=canvas.controller
        planner=canvas.endpoint_dispatch.planner
        if self.planner_ref is None:
            self.planner_ref=planner
        elif planner is not self.planner_ref:
            return self.finish(canvas,"worker-identity")
        if planner is not None:
            try:
                self.watchdog_receipt=planner.memory_receipt
            except (RuntimeError,AttributeError):
                return self.finish(canvas,"memory-unverified")
            try:
                _merge_guard_rows(self.guard_rows,self.watchdog_receipt)
            except ValueError:
                return self.finish(canvas,"watchdog-evidence-gap")
            if self.owner is not None and not _watchdog_ok(self.watchdog_receipt,finished=False,physical_bytes=self.baseline["physical_bytes"]):
                return self.finish(canvas,"memory-guard")
            if (self.owner is None and self.watchdog_receipt.get("reason") not in (None,"not_started")):
                return self.finish(canvas,"memory-guard")
        if now-self.last_check>=2:
            try:
                sample=self.memory_probe(); self.memory.append(sample)
                if not _memory_ok(sample,self.baseline):
                    return self.finish(canvas,"memory-guard")
            except (OSError,RuntimeError,ValueError,KeyError):
                return self.finish(canvas,"memory-unverified")
            self.last_check=now
        frame=observe_frame(canvas)
        if self.owner is None:
            if planner is None:
                return self.finish(canvas,"worker-unprovisioned")
            if now-self.started>STARTUP_SECONDS:
                return self.finish(canvas,"startup-timeout")
            if not frame or not planner.ready:
                return
            if not _watchdog_ok(self.watchdog_receipt,finished=False,physical_bytes=self.baseline["physical_bytes"]):
                return self.finish(canvas,"memory-unverified")
            if not self._check_build(canvas):
                return self.finish(canvas,"build-unverified")
            if self.worker is None or planner.proc is not self.worker or planner.pid!=self.worker.pid:
                return self.finish(canvas,"worker-identity")
            try:
                self.native_viewport=_native_viewport(canvas,frame,self.cell[3])
            except (AttributeError,TypeError,ValueError):
                return self.finish(canvas,"native-size-mismatch")
            if ctl.board.nodes or ctl.board.edges or ctl.board.revision!=0 or ctl.board.history or not self._idle(canvas):
                return self.finish(canvas,"input-state")
            self.owner=frame; self.step_started=now
            self.initial=self.previous=ctl.board.snapshot()
            try:
                self.previous_ledger=_ledger(ctl.board)
            except (ValueError,TypeError,KeyError,AttributeError):
                return self.finish(canvas,"input-state")
            if (self.previous_ledger["history"] or self.previous_ledger["redo"]
                    or self.previous_ledger["ids"]!={"n":1,"e":1}
                    or self.previous_ledger["labels"]!=label_registry.counters()
                    or any(self.previous_ledger[k] for k in ("auto_nodes","position_history","position_redo"))):
                return self.finish(canvas,"input-state")
            try:
                self.initial_evidence=self._capture_graph(canvas,frame,"initial",must_change=False)
            except (OSError,ValueError,AttributeError):
                return self.finish(canvas,"frame-capture")
            self.last_frame=frame
            if self.channel=="injected_final":
                if not click_control(canvas,"mic"):
                    return self.finish(canvas,"input-state")
                self.started_voice=True
            return
        if not frame or not self.owner.same_owned_focus(frame):
            return self.finish(canvas,"focus-or-frame-lost")
        try:
            if _native_viewport(canvas,frame,self.cell[3])!=self.native_viewport:
                raise ValueError("Changed backing")
        except (AttributeError,TypeError,ValueError):
            return self.finish(canvas,"native-size-mismatch")
        if (planner is None or planner.proc is not self.worker or planner.pid!=self.worker.pid):
            return self.finish(canvas,"worker-identity")
        if self.last_frame is not None and frame.sequence<=self.last_frame.sequence:
            if now-self.step_started>TURN_SECONDS:
                return self.finish(canvas,"stale-frame")
            return
        self.last_frame=frame
        if now-self.step_started>TURN_SECONDS:
            return self.finish(canvas,"step-timeout")
        current=ctl.board.snapshot()
        try:
            ledger=_ledger(ctl.board)
        except (ValueError,TypeError,AttributeError,KeyError):
            return self.finish(canvas,"wrong-transaction-ledger")
        if current["revision"]==self.previous["revision"] and not reflow_evidence.exact_ledger(ledger,self.previous_ledger):
            return self.finish(canvas,"premature-mutation")
        if not self.issued and not reflow_evidence.exact_graph(current,self.previous):
            return self.finish(canvas,"unexpected-board-change")
        if self.issued and current["revision"] not in (self.previous["revision"],self.previous["revision"]+1):
            return self.finish(canvas,"unexpected-extra-edit")
        if ctl.architecture or canvas.presenting:
            return self.finish(canvas,"input-state")
        if self.channel=="injected_final" and not self.undo and not (canvas.capture and canvas.capture_ready and self.voice.running):
            if self.started_voice and not self.issued and self.index==0:
                return  # synthetic ready event must be consumed by the app
            return self.finish(canvas,"input-state")
        if not self.issued:
            if not self._idle(canvas) or not planner.ready:
                return self.finish(canvas,"input-state")
            if self.turn is None:
                if not self._roundtrip(ctl.board):
                    return self.finish(canvas,"roundtrip-or-svg")
                # Stock Undo control after the last accepted single edit.
                self.undo=True
                self.issued_ns=round(self.clock()*1_000_000_000)
                if not click_control(canvas,"undo"):
                    return self.finish(canvas,"undo-control-missing")
            elif self.channel=="typed":
                self.issued_ns=round(self.clock()*1_000_000_000)
                canvas.paste_text(self.turn["text"])
                canvas.submit()
            else:
                self.issued_ns=round(self.clock()*1_000_000_000)
                self.voice_number += 1
                self.voice.final(self.voice_number,self.turn["text"])
            self.issued=True; self.issued_frame=frame
            return
        if any(call["architecture"]=="dedicated-endpoint"
               for call in self.calls[self.current_call_start:]):
            return self.finish(canvas,"unexpected-endpoint-lane")
        p=ctl.reviewable_proposal()
        if p is not None:
            if (self.undo or self.turn is None or not self.turn["approval"] or self.approved
                    or not reflow_evidence.exact_graph(current,self.previous)):
                return self.finish(canvas,"unexpected-preview")
            self.preview={"document":p.document,"rows":list(p.rows),"approved":False,"frame":frame.sequence}
            if (not self._call_ok() or not exact_preview(p,ctl.board,self.design,self.turn,self.bindings)
                    or canvas.shown_proposal is not p or ctl._presented_proposal is not p
                    or frame.sequence<=self.issued_frame.sequence
                    or getattr(ctl.last_diagnostic,"reason",None)!="preview-offered"
                    or getattr(ctl.last_diagnostic,"attempt",None)!=1):
                # Capture even the wrong preview, without clicking.
                try: self._capture(canvas,frame,f"turn-{self.index+1:02}-refused-preview")
                except (OSError,ValueError): pass
                return self.finish(canvas,"unverified-preview")
            try:
                plan=p.reflow
                # Bind timing to the actual owned front-buffer read, not the
                # earlier tick entry or subsequent geometry verification.
                img=self._capture(canvas,frame,f"turn-{self.index+1:02}-preview")
                self.preview["observed_ns"]=self.images[-1]["observed_ns"]
                call=self.calls[self.current_call_start]
                reflow_evidence.verify_final_receipt(call,self.issued_ns,self.preview["observed_ns"],"preview-offered",self.worker_bound_ns)
                reflow_evidence.verify_validation(call,ctl.board,decode(p.document),self.preview["observed_ns"],plan is not None)
                if reflow_evidence.expects_host_timing(ctl.board):
                    self.preview["host_timing"]=reflow_evidence.observe_host_timing(p,
                        call["observed_ns"],self.preview["observed_ns"],issued_ns=self.issued_ns,
                        returned_ns=call["returned_ns"],worker_bound_ns=self.worker_bound_ns)
                    reflow_evidence.bind_host_timing(self.preview["host_timing"],call)
                elif p.present_by is not None or plan is not None:
                    return self.finish(canvas,"unverified-preview")
                reflow=None
                if plan is not None:
                    receipt,target,layout=reflow_evidence.observe_reflow(ctl.board,decode(p.document),plan)
                    reflow=(receipt,target,layout)
                if reflow is None:
                    if self._board_pixels(img)!=self.last_board_pixels or _reflow_sheet(canvas) is not None:
                        return self.finish(canvas,"premature-mutation")
                else:
                    receipt,target,layout=reflow
                    self.preview["reflow"]={"plan":receipt,
                        "content":"explicit-preview-overlay-not-acknowledged-graph",
                        "prior_diagram_sha256":self.last_board_pixels,"overlay_sha256":self._board_pixels(img),
                        **reflow_pixels(canvas,img,receipt,layout)}
                    if self.last_board_pixels==self._board_pixels(img):
                        return self.finish(canvas,"unverified-preview")
                rows,approve=preview_pixels(canvas,p,img)
                # The evidence observer must not replace the painted proposal,
                # alter the acknowledged board, or consume a newer frame.
                if (ctl.reviewable_proposal() is not p or ctl._presented_proposal is not p
                        or canvas.shown_proposal is not p or observe_frame(canvas)!=frame
                        or not reflow_evidence.exact_graph(ctl.board.snapshot(),self.previous)
                        or not reflow_evidence.exact_ledger(_ledger(ctl.board),self.previous_ledger)):
                    return self.finish(canvas,"unverified-preview")
            except (OSError,ValueError,AttributeError):
                return self.finish(canvas,"frame-capture")
            self.preview.update(rows_pixels=rows,approve_pixels=approve,
                                approve_hit=list(canvas.buttons["approve"]),
                                approval_method="synthetic-stock-handler",optical_review="pending")
            self.preview_frame=frame
            if not click_control(canvas,"approve"):
                return self.finish(canvas,"approval-failed")
            self.preview["approved"]=self.approved=True
            return
        if current["revision"]==self.previous["revision"]+1:
            if frame.sequence<=self.issued_frame.sequence:
                return self.finish(canvas,"stale-frame")
            if self.undo:
                target = self.initial if len(self.snapshots)==1 else self.snapshots[-2]
                try:
                    restored,want=reflow_evidence.undo_ledger(self.previous,self.previous_ledger)
                except ValueError:
                    return self.finish(canvas,"undo-not-exact")
                self.recovery["undo"] = (_same_graph(current,target) and _same_graph(current,restored)
                                         and reflow_evidence.exact_ledger(ledger,want))
                if (not self.recovery["undo"] or not self._idle(canvas)
                        or len(self.calls)!=self.current_call_start):
                    return self.finish(canvas,"undo-not-exact")
                try: evidence=self._capture_graph(canvas,frame,"undo")
                except (OSError,ValueError,AttributeError): return self.finish(canvas,"frame-capture")
                target_frame=self.initial_evidence if len(self.snapshots)==1 else self.records[-2]["frame"]
                if evidence["diagram_sha256"]!=target_frame["diagram_sha256"]:
                    return self.finish(canvas,"undo-pixels-not-exact")
                self.records.append({"action":"undo","graph":current,"frame":evidence,
                                     "issued_frame":self.issued_frame.sequence,"issued_ns":self.issued_ns,
                                     "ledger_before":_ledger_evidence(self.previous_ledger),
                                     "ledger_after":_ledger_evidence(ledger)})
                return self.finish(canvas)
            diag=ctl.last_diagnostic
            channel="typed" if self.channel=="typed" else "voice"
            if (not self._call_ok() or getattr(diag,"attempt",None)!=1
                    or getattr(diag,"reason",None)!="frame-acknowledged" or getattr(diag,"input_channel",None)!=channel
                    or getattr(diag,"mode",None)!="commands"):
                return self.finish(canvas,"missing-first-attempt-frame-receipt")
            if self.turn["approval"]:
                if not (self.approved and self.preview and frame.sequence>self.preview_frame.sequence):
                    return self.finish(canvas,"approval-failed")
                edge=json.loads(self.preview["document"])["ops"][0]
                actual=ctl.board.edges.get(edge["id"],{})
                if any(actual.get(k)!=edge[k] for k in edge.keys()-{"id","op"}):
                    return self.finish(canvas,"unsafe-graph")
            reflow=self.preview.get("reflow") if self.preview else None
            if reflow is not None:
                try:
                    expected,_=reflow_evidence.target_from_receipt(_board_for(self.previous,self.previous_ledger),
                        decode(self.preview["document"]),reflow["plan"])
                    if (not reflow_evidence.exact_graph(expected.snapshot(),current) or not reflow_evidence.exact_ledger(_ledger(expected),ledger)
                            or not _reflow_undo_exact(ctl.board,self.previous,self.previous_ledger)):
                        return self.finish(canvas,"unsafe-graph")
                except (ValueError,TypeError,AttributeError,KeyError):
                    return self.finish(canvas,"unsafe-graph")
            elif not _old_objects_untouched(self.previous,current):
                return self.finish(canvas,"unsafe-graph")
            want=_expected_edit_ledger(self.previous,self.previous_ledger,current,self.turn)
            if want is None or not reflow_evidence.exact_ledger(ledger,want):
                return self.finish(canvas,"wrong-transaction-ledger")
            score=score_snapshot(self.design,expected_state(self.design,self.turns[:self.index+1]),current,
                                 previous=self.bindings,edge_schema="semantic-v3")
            if not score["exact"]:
                return self.finish(canvas,"unsafe-graph")
            try:
                evidence=self._capture_graph(canvas,frame,f"turn-{self.index+1:02}-ack")
                if not self.turn["approval"]:
                    call=self.calls[self.current_call_start]
                    reflow_evidence.verify_final_receipt(call,self.issued_ns,evidence["observed_ns"],"automatic-stage",self.worker_bound_ns)
                    if call["validation"]:raise ValueError("Unexpected layout review on automatic node")
            except (OSError,ValueError,AttributeError):
                return self.finish(canvas,"frame-capture")
            self.snapshots.append(current)
            self.bindings.update(score["bindings"])
            self.records.append({"index":self.index+1,"text":self.turn["text"],"action":self.turn["op"],
                                 "status":"observed","attempt":diag.attempt,"reason":diag.reason,
                                 "diagnostic":{k:getattr(diag,k,None) for k in ("reason","mode","stage","attempt","input_channel")},
                                 "preview":self.preview,"graph":current,"frame":evidence,
                                 "issued_frame":self.issued_frame.sequence,"issued_ns":self.issued_ns,
                                 "ledger_before":_ledger_evidence(self.previous_ledger),
                                 "ledger_after":_ledger_evidence(ledger)})
            self.previous=current; self.previous_ledger=ledger
            self.index+=1; self.issued=self.approved=False
            self.preview=self.preview_frame=None
            self.current_call_start=len(self.calls); self.step_started=now
            self._report(False)
            return
        if not reflow_evidence.exact_graph(current,self.previous):
            return self.finish(canvas,"premature-mutation")
        if not self.undo:
            diag=ctl.last_diagnostic
            if len(self.calls)>self.current_call_start+1 or (diag and type(diag.attempt) is int and diag.attempt>1):
                return self.finish(canvas,"not-first-attempt")
            if diag and not (ctl.active or ctl.staged or ctl.model_request or ctl.pending or canvas.endpoint_job):
                if getattr(diag,"reason",None) in {
                    "worker-not-ready","worker-unavailable","frame-failed","frame-expired","frame-stale",
                    "invalid-plan","layout-fit","reference-conflict","abstain","clarify","proposal-unwitnessed",
                    "deadline","validation-error","invalid-json","invalid-envelope"}:
                    if diag.reason in {"abstain","clarify"}:
                        try:
                            if not self._call_ok() or frame.sequence<=self.issued_frame.sequence or not self._idle(canvas):
                                raise ValueError("Unbound refusal")
                            image=self._capture(canvas,frame,"refusal")
                            observed_ns=self.images[-1]["observed_ns"]
                            call=self.calls[self.current_call_start]
                            reflow_evidence.verify_final_receipt(call,self.issued_ns,observed_ns,diag.reason,self.worker_bound_ns)
                            if call["validation"] or self._board_pixels(image)!=self.last_board_pixels:
                                raise ValueError("Refusal changed diagram or executed layout")
                            self.refusal_frame={"frame":frame.sequence,"observed_ns":observed_ns,
                                "labels":graph_pixels(canvas,ctl.board,image),"diagram_sha256":self._board_pixels(image),
                                "status_pixels":_refusal_pixels(canvas,image)}
                        except (OSError,ValueError,AttributeError,TypeError,KeyError):
                            return self.finish(canvas,"unverified-refusal")
                    return self.finish(canvas,"first-attempt:"+diag.reason)

    def _roundtrip(self,board):
        from drawvoice.persistence import save_board, load_board
        from drawvoice.export import svg
        path=self.path/"final.drawvoice.json"
        try:
            save_board(path,board)
            opened=load_board(path)
            ledger=_ledger(board)
            graph=board.snapshot()
            self.recovery["roundtrip"] = reflow_evidence.exact_reopen(opened,graph,ledger)
            score=score_snapshot(self.design,expected_state(self.design,self.turns),
                                 opened.snapshot(),previous=self.bindings,edge_schema="semantic-v3")
            self.recovery["saved_graph"] = (score["exact"] and _json_equal(_strict_json(path.read_bytes()),
                                            reflow_evidence.exact_saved_document(graph,ledger)))
            graphic=self.path/"final.svg"; graphic.write_text(svg(board,*self.cell[3]),encoding="utf-8")
            self.recovery["svg"] = _svg_matches(graphic,board,self.cell[3])
            self.recovery_artifacts={"saved_board":_artifact_evidence(path),
                                     "svg":_artifact_evidence(graphic)}
        except (OSError,ValueError,KeyError,TypeError):
            return False
        return all(self.recovery.values())


def run_cell(cell,design,dest,source_sha,launch_pin):
    """Child-process entry only. Observe stock imports, model calls, and UI ticks."""
    if os.environ.get(OPT_IN)!="1" or "manimlib" in sys.modules:
        raise RuntimeError("Fresh opt-in child required")
    handoff=child_handoff(_cell_name(cell),dest,source_sha,launch_pin)
    _require_launch_fingerprint(source_sha,launch_pin)
    from drawvoice import app, planner
    from drawvoice.runtime_paths import model_paths
    from drawvoice.runtime_guard import check_admission
    # Check both model reservation and current host counters before a window or worker.
    worker_python,model,_=model_paths()
    check_admission(host_sample(),Path(model).stat().st_size)
    dest.mkdir(parents=True,exist_ok=False)
    voice=InjectedVoice()
    driver=NativeJourney(cell,design,voice,dest,source_sha,launch_pin=launch_pin)
    real_import=builtins.__import__
    real_popen=subprocess.Popen
    start=planner.LocalPlanner.start
    infer=planner.LocalPlanner.infer
    infer_endpoint=planner.LocalPlanner._infer_endpoint
    original_run=None
    hooked=False

    def observed_run(canvas):
        # Only this test-owned temporary window is activated, once. The frame
        # checks still reject any later loss of focus or window ownership.
        if sys.platform == "darwin":
            canvas.window._window.activate()
        original_tick=canvas.tick
        def tick():
            if handoff.cancelled():
                driver.finish(canvas,"cell-launch-cancelled")
                return
            original_tick()
            if handoff.cancelled():
                driver.finish(canvas,"cell-launch-cancelled")
                return
            driver.tick(canvas)
        canvas.tick=tick
        return original_run(canvas)

    def observed_start(local,*args,**kwargs):
        handoff.bind_planner(local)
        return start(local,*args,**kwargs)

    def observed_infer(local,request,*args,**kwargs):
        driver.observe_call(request)
        try:
            return infer(local,request,*args,**kwargs)
        finally:
            driver.observe_return(request)

    def observed_endpoint(local,payload,*args,**kwargs):
        driver.observe_endpoint_call(payload)
        return infer_endpoint(local,payload,*args,**kwargs)

    class WorkerObserver:
        def __getattr__(self,name):
            return getattr(subprocess,name)
        def Popen(self,args,*a,**kwargs):
            is_worker=(isinstance(args,(list,tuple)) and len(args)>1
                       and Path(str(args[-1])).resolve()==planner._WORKER.resolve())
            if not is_worker:
                raise RuntimeError("Unidentified planner subprocess refused")
            # -I does not bar timestamp pyc reads, and ignores PYTHONPYCACHEPREFIX.
            # Require the stock source-only interpreter flags before Popen.
            if tuple(args[:-1])!=(str(worker_python),"-I","-B","-X","pycache_prefix=/dev/null","-u"):
                raise RuntimeError("Unpinned worker bytecode behavior refused")
            if driver.worker is not None:
                raise RuntimeError("Second worker launch refused")
            _require_launch_fingerprint(source_sha,launch_pin)
            proc=handoff.spawn_worker(real_popen,args,*a,**kwargs)
            driver.bind_worker(proc)
            return proc

    with ExitStack() as stack:
        def import_observer(name,globals=None,locals=None,fromlist=(),level=0):
            nonlocal hooked,original_run
            obj=real_import(name,globals,locals,fromlist,level)
            if name=="manimlib" and "Scene" in (fromlist or ()) and not hooked:
                hooked=True
                if len(sys.argv)!=3 or sys.argv[1]!="--config_file":
                    raise RuntimeError("Stock private Manim config not active")
                base=Path(sys.argv[2]).resolve().parent
                config=sys.modules["manimlib.config"].manim_config
                if Path(config.directories["cache"]).resolve()!=base/"glyphs":
                    raise RuntimeError("Glyph cache escaped stock private directory")
                # Hold the same reviewed inventory through app imports and
                # before the stock Window constructor can run.
                _require_launch_fingerprint(source_sha,launch_pin)
                if handoff.cancelled():
                    raise RuntimeError("LaunchServices cell cancelled before native window")
                original_run=obj.Scene.run
                stack.enter_context(patch.object(obj.Scene,"run",observed_run))
            return obj
        stack.enter_context(patch.object(builtins,"__import__",import_observer))
        stack.enter_context(patch.object(planner,"subprocess",WorkerObserver()))
        stack.enter_context(patch.object(planner.LocalPlanner,"start",observed_start))
        stack.enter_context(patch.object(planner.LocalPlanner,"infer",observed_infer))
        stack.enter_context(patch.object(planner.LocalPlanner,"_infer_endpoint",observed_endpoint))
        _controller_observers(stack,driver)
        # The only substitute is the synthetic voice source. The real worker,
        # source app, rendering, controller and dispatch remain unmodified.
        stack.enter_context(patch.object(app,"Voice",return_value=voice))
        try:
            _require_launch_fingerprint(source_sha,launch_pin)
            if handoff.cancelled():
                raise RuntimeError("LaunchServices cell cancelled before app")
            app.run_app(app.options(["--size",f"{cell[3][0]}x{cell[3][1]}"]))
            _require_launch_fingerprint(source_sha,launch_pin)
            if not hooked or not driver.done:
                driver.abort("adapter-error")
        except BaseException:
            driver.abort("adapter-error")
            raise
        finally:
            driver.confirm_cleanup()
    return bool(json.loads((dest/"report.json").read_text())["complete"])


def _artifact_bytes(path, *, limit=80*1024**2):
    """Bounded, regular-file-only read; never follow a replaced evidence link."""
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=limit:
            raise ValueError("Invalid artifact size or type")
        with os.fdopen(fd,"rb",closefd=False) as stream:
            data=stream.read(limit+1)
        after=os.fstat(fd)
        if (len(data)!=before.st_size or after.st_size!=before.st_size
                or after.st_mtime_ns!=before.st_mtime_ns or after.st_ctime_ns!=before.st_ctime_ns):
            raise ValueError("Evidence artifact changed during verification")
        return data
    finally:
        os.close(fd)


def _artifact_evidence(path):
    data=_artifact_bytes(path)
    return {"file":path.name,"bytes":len(data),"sha256":sha256(data).hexdigest()}


def _svg_matches(path_or_bytes,board,size):
    data=path_or_bytes if type(path_or_bytes) is bytes else _artifact_bytes(path_or_bytes)
    # Both producer and independent verifier run the exact frozen deterministic
    # stock exporter against observed graph/ledger and viewport. Matching just
    # data-* tags and text can falsely credit an SVG with no actual shapes.
    from drawvoice.export import svg
    return data==svg(board,*size).encode("utf-8")


def _strict_json(data):
    def unique(rows):
        out={}
        for k,v in rows:
            if k in out:
                raise ValueError("Duplicate JSON field")
            out[k]=v
        return out
    def invalid(_):
        raise ValueError("Nonfinite JSON field")
    return json.loads(data,object_pairs_hook=unique,parse_constant=invalid)


def _json_equal(a,b):
    def canonical(x):
        return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return canonical(a)==canonical(b)


def _verify_png(folder, entry, cell, file, frame):
    from PIL import Image
    if (type(entry) is not dict or set(entry)!={"file","sha256","size","frame","worker_pid","observed_ns"}
            or type(entry["observed_ns"]) is not int or entry["observed_ns"]<0
            or entry["file"]!=file or type(frame) is not int or frame<=0
            or type(entry["frame"]) is not int or entry["frame"]!=frame):
        raise ValueError("Frame inventory mismatch")
    data=_artifact_bytes(folder/file)
    if sha256(data).hexdigest()!=entry["sha256"]:
        raise ValueError("PNG fingerprint mismatch")
    size=entry["size"]
    if (type(size) is not list or len(size)!=2
            or any(type(v) is not int or not 0<v<=4096 for v in size)
            or _backing_scale(cell[3],size) is None):
        raise ValueError("Invalid backing size")
    try:
        with Image.open(BytesIO(data)) as probe:
            if probe.format!="PNG" or list(probe.size)!=size:
                raise ValueError("PNG format/size mismatch")
            probe.verify()
        with Image.open(BytesIO(data)) as probe:
            image=probe.convert("RGB")
    except Exception as exc:
        # Pillow may raise format-specific decoding/decompression errors;
        # invalid evidence must stop the sweep rather than escape as a pass.
        raise ValueError("Invalid PNG artifact") from exc
    if sum(hi-lo for lo,hi in image.getextrema())<20:
        raise ValueError("Blank PNG")
    return image


def _verify_crop(image,row,*,object_id=False):
    keys={"text","pixel_bounds","sha256"}|({"object_id"} if object_id else set())
    if (type(row) is not dict or set(row)!=keys or type(row["text"]) is not str
            or type(row["pixel_bounds"]) is not list or len(row["pixel_bounds"])!=4
            or any(type(v) is not int for v in row["pixel_bounds"])):
        raise ValueError("Missing crop evidence")
    l,t,r,b=row["pixel_bounds"]
    if not (0<=l<r<=image.width and 0<=t<b<=image.height):
        raise ValueError("Invalid crop bounds")
    # _crop_evidence seals canonical RGB; live GL readback is RGBA while
    # the parent PNG verifier is RGB. Compare the same visible channels.
    crop=image.crop((l,t,r,b)).convert("RGB")
    if (sha256(crop.tobytes()).hexdigest()!=row["sha256"]
            or max(hi-lo for lo,hi in crop.getextrema())<20):
        raise ValueError("Crop hash or contrast mismatch")


def _verify_graph_image(folder,entry,cell,file,picture,graph):
    from drawvoice.geometry import FRAME,W,H,build_geometry
    from drawvoice.viewport import Viewport
    if type(picture) is not dict or set(picture)!={"frame","observed_ns","labels","diagram_sha256"}:
        raise ValueError("Missing recorded graph frame")
    if type(picture["observed_ns"]) is not int or picture["observed_ns"]!=entry["observed_ns"]:
        raise ValueError("Missing recorded graph frame")
    image=_verify_png(folder,entry,cell,file,picture["frame"])
    if NativeJourney._board_pixels(image)!=picture["diagram_sha256"]:
        raise ValueError("Diagram pixels differ from recorded digest")
    labels=picture["labels"]
    if type(labels) is not list:
        raise ValueError("Missing graph label inventory")
    # Recompute the pinned canonical layout, including precisely wrapped
    # label lines and the count. Every recorded line must match its original
    # object's exact ordered Lettering and its own spatial/pixel evidence.
    layout=build_geometry(Board(nodes=deepcopy(graph["nodes"]),edges=deepcopy(graph["edges"])))
    expected=_graph_letters(layout,graph["nodes"],graph["edges"])
    if len(labels)!=len(expected):
        raise ValueError("Label inventory differs from acknowledged graph")
    # Each capture emits canonical node/edge order. The graph's word wrapping
    # never authorizes duplicate, missing, combined or reordered line receipts.
    for row,(ident,letter) in zip(labels,expected):
        _verify_crop(image,row,object_id=True)
        if (row["object_id"],row["text"])!=(ident,letter.value):
            raise ValueError("Label inventory differs from acknowledged graph")
        l,t,r,b=row["pixel_bounds"]
        rect=(l*W/image.width,t*H/image.height,r*W/image.width,b*H/image.height)
        cx,cy=(rect[0]+rect[2])/2,(rect[1]+rect[3])/2
        x,y=layout.pt((letter.x,letter.y))
        box=letter.text_box.grow(5) if hasattr(letter,"text_box") else letter.box.grow(5)
        x0,y0=layout.pt((box.x0,box.y0)); x1,y1=layout.pt((box.x1,box.y1))
        if not (abs(cx-x)<=4 and abs(cy-y)<=4 and x0<=rect[0]<rect[2]<=x1
                and y0<=rect[1]<rect[3]<=y1 and FRAME[0]<=rect[0]<rect[2]<=FRAME[2]
                and FRAME[1]<=rect[1]<rect[3]<=FRAME[3]):
            raise ValueError("Crop does not correspond to its actual diagram object")
    return picture["diagram_sha256"]


def _verify_preview_image(folder,entry,cell,file,preview,expected,prior_diagram,*,layout=None,host_timing=False):
    from drawvoice.viewport import from_scene
    from drawvoice.geometry import W,H
    keys={"document","rows","approved","frame","observed_ns","rows_pixels","approve_pixels","approve_hit","approval_method","optical_review"}
    if (set(preview)!=keys|({"reflow"} if layout is not None else set())|({"host_timing"} if host_timing else set()) or preview.get("approved") is not True
            or preview.get("approval_method")!="synthetic-stock-handler" or preview.get("optical_review")!="pending"
            or type(preview.get("observed_ns")) is not int or preview["observed_ns"]!=entry["observed_ns"]):
        raise ValueError("Missing approval evidence")
    image=_verify_png(folder,entry,cell,file,preview["frame"])
    if layout is None:
        if NativeJourney._board_pixels(image)!=prior_diagram or "reflow" in preview:
            raise ValueError("Diagram changed before approval")
    else:
        _verify_reflow_pixels(image,preview["reflow"],layout,prior_diagram)
    rows=preview.get("rows_pixels")
    if type(rows) is not list or len(rows)!=len(expected):
        raise ValueError("Missing preview rows")
    from drawvoice import ui_theme as ui
    for idx,row in enumerate(rows):
        _verify_crop(image,row)
        l,t,r,b=row["pixel_bounds"]
        left,cy=from_scene((ui.CHROME_TEXT_LEFT,-2.89-idx*.29))
        if abs(l*W/image.width-left)>4 or abs((t+b)*H/(2*image.height)-cy)>4:
            raise ValueError("Preview crop is not at the painted row")
    if [r["text"] for r in rows]!=list(expected) or any(a["pixel_bounds"][3]>b["pixel_bounds"][1] for a,b in zip(rows,rows[1:])):
        raise ValueError("Preview row order or identity differs")
    approve=preview.get("approve_pixels")
    _verify_crop(image,approve)
    hit=preview.get("approve_hit")
    if (approve["text"]!="Approve" or type(hit) is not list or len(hit)!=4
            or any(type(v) not in (int,float) or not isfinite(v) for v in hit)):
        raise ValueError("Missing approval hit evidence")
    from drawvoice.app import _button_bounds,_FOOTER_Y
    if any(abs(a-b)>1e-9 for a,b in zip(hit,_button_bounds(1.03,_FOOTER_Y,1.90))):
        raise ValueError("Approval hit differs from stock control")
    l,r,b,t=hit
    x0,y0=from_scene((l,t)); x1,y1=from_scene((r,b))
    bounds=approve["pixel_bounds"]
    if (not l<r or not b<t
            or not floor(x0*image.width/W)<=bounds[0]<bounds[2]<=ceil(x1*image.width/W)
            or not floor(y0*image.height/H)<=bounds[1]<bounds[3]<=ceil(y1*image.height/H)
            or any(row["pixel_bounds"][2]>=bounds[0] for row in rows)):
        raise ValueError("Approval hit or text overlaps preview")


def _board_for(snapshot,ledger):
    return reflow_evidence.restore_board(snapshot,ledger)


def _verify_recovery(folder,report,cell,graph,ledger):
    from drawvoice.persistence import load_board
    if not _json_equal(report.get("recovery"),{"roundtrip":True,"saved_graph":True,"svg":True,"undo":True}):
        return False
    artifacts=report.get("recovery_artifacts")
    if type(artifacts) is not dict or set(artifacts)!={"saved_board","svg"}:
        return False
    board=_board_for(graph,ledger)
    saved,svg_path=folder/"final.drawvoice.json",folder/"final.svg"
    data={}
    for key,path in (("saved_board",saved),("svg",svg_path)):
        raw=_artifact_bytes(path,limit=8*1024**2)
        if {"file":path.name,"bytes":len(raw),"sha256":sha256(raw).hexdigest()}!=artifacts[key]:
            return False
        data[key]=raw
    opened=load_board(saved)
    # load_board verifies version, schema, IDs and captions. Recheck bytes so a
    # concurrent replacement cannot silently satisfy a different checked hash.
    return (_artifact_bytes(saved,limit=8*1024**2)==data["saved_board"]
            and reflow_evidence.exact_reopen(opened,graph,ledger)
            and _json_equal(_strict_json(data["saved_board"]),reflow_evidence.exact_saved_document(graph,ledger))
            and _svg_matches(data["svg"],board,cell[3]))


def _accounted_cell(report,cell,design,folder):
    """Reconstruct the observed graph/ledger and bind every artifact to a cell.

    This is a structural integrity check, not independent optical acceptance.
    """
    from drawvoice.gemma_wire import GEMMA_COMMAND_KIND
    turns=design["scripts"][cell[1]]
    rows=report.get("records"); images=report.get("images"); calls=report.get("worker_calls")
    complete=report.get("complete") is True
    if (type(rows) is not list or type(images) is not list or type(calls) is not list
            or (complete and len(rows)!=len(turns)+1)
            or (not complete and not 1<=len(rows)<=len(turns)) or len(calls)!=len(rows)-int(complete)
            or not images or len({c.get("id") for c in calls})!=len(calls)):
        return False
    vp=report.get("native_viewport")
    if (type(vp) is not dict or set(vp)!={"logical","backing","scale","window","focus_epoch","drawable"}
            or vp["logical"]!=list(cell[3]) or type(vp["scale"]) is not int
            or _backing_scale(vp["logical"],vp["backing"])!=vp["scale"]
            or type(vp["window"]) is not int or vp["window"]<=0
            or type(vp["focus_epoch"]) is not int or vp["focus_epoch"]<0
            or type(vp["drawable"]) is not list or len(vp["drawable"])!=3
            or any(type(v) is not int or v<=0 for v in vp["drawable"])
            or any(image.get("size")!=vp["backing"] or image.get("worker_pid")!=report["worker_pid"]
                   or type(image.get("worker_pid")) is not int or type(image.get("observed_ns")) is not int
                   or not report["child_clock"]["worker_bound_ns"]<=image["observed_ns"]<=report["child_clock"]["reported_ns"]
                   for image in images)
            or any(set(call)!={"id","attempt","kind","architecture","text_sha256","worker_pid","observed_ns","returned_ns","input_channel","dispatch","responses","validation"}
                   or call.get("input_channel")!=cell[2]
                   or type(call.get("worker_pid")) is not int or call["worker_pid"]!=report["worker_pid"]
                   or type(call.get("observed_ns")) is not int or type(call.get("returned_ns")) is not int
                   or not report["child_clock"]["worker_bound_ns"]<=call["observed_ns"]<=call["returned_ns"]<=report["child_clock"]["reported_ns"]
                   for call in calls)):
        return False
    initial={"revision":0,"last":None,"nodes":{},"edges":{}}
    previous=initial; snapshots=[]; bindings={}
    ledger={"history":[],"redo":[],"ids":{"n":1,"e":1},"labels":label_registry.counters(),
            "auto_nodes":[],"position_history":[],"position_redo":[]}
    image_index=0
    initial_frame=report.get("initial_frame")
    prior_diagram=_verify_graph_image(folder,images[image_index],cell,"initial.png",initial_frame,initial)
    last_frame=initial_frame["frame"]; last_ns=initial_frame["observed_ns"]; image_index+=1
    diagram_history=[prior_diagram]
    observed=rows[:-1]
    for index,record in enumerate(observed):
        turn=turns[index]; call=calls[index]; current=record.get("graph")
        if (type(record.get("index")) is not int or record["index"]!=index+1
                or record.get("text")!=turn["text"] or record.get("action")!=turn["op"]
                or record.get("status")!="observed" or type(record.get("attempt")) is not int or record["attempt"]!=1
                or record.get("reason")!="frame-acknowledged"
                or not _json_equal(record.get("diagnostic"),{
                    "reason":"frame-acknowledged","mode":"commands","stage":"presentation","attempt":1,
                    "input_channel":"typed" if cell[2]=="typed" else "voice"})
                or type(current) is not dict
                or type(current.get("revision")) is not int or current["revision"]!=previous["revision"]+1
                or type(record.get("issued_frame")) is not int or record["issued_frame"]<last_frame
                or type(record.get("issued_ns")) is not int or not last_ns<=record["issued_ns"]<=call["observed_ns"]
                or call.get("kind")!=GEMMA_COMMAND_KIND or type(call.get("attempt")) is not int
                or call["attempt"]!=1 or call.get("architecture") is not False
                or type(call.get("id")) is not str or not call["id"]
                or call.get("text_sha256")!=sha256(turn["text"].encode()).hexdigest()
                or not _json_equal(record.get("ledger_before"),_ledger_evidence(ledger))):
            return False
        updated=_expected_edit_ledger(previous,ledger,current,turn)
        if updated is None or not _json_equal(record.get("ledger_after"),_ledger_evidence(updated)):
            return False
        picture=record.get("frame"); preview=record.get("preview")
        frame=picture["frame"]
        if (type(frame) is not int or frame<=record["issued_frame"]
                or type(picture.get("observed_ns")) is not int or picture["observed_ns"]<call["returned_ns"]):
            return False
        if turn["approval"]:
            doc,expected_rows=expected_link(_board_for(previous,ledger),design,turn,bindings)
            op=doc["ops"][0]; actual=current["edges"].get(op["id"],{})
            if (type(preview) is not dict or decode(preview["document"])!=doc
                    or tuple(preview["rows"])!=expected_rows
                    or type(preview.get("frame")) is not int or not record["issued_frame"]<preview["frame"]<frame
                    or type(preview.get("observed_ns")) is not int
                    or not call["returned_ns"]<=preview["observed_ns"]<=picture["observed_ns"]
                    or any(actual.get(k)!=op[k] for k in op.keys()-{"id","op"})):
                return False
            prior_board=_board_for(previous,ledger)
            reflow_evidence.verify_final_receipt(call,record["issued_ns"],preview["observed_ns"],"preview-offered",report["child_clock"]["worker_bound_ns"])
            host_timing=reflow_evidence.expects_host_timing(prior_board)
            if host_timing:
                reflow_evidence.verify_host_timing(preview["host_timing"],call["observed_ns"],preview["observed_ns"],
                    issued_ns=record["issued_ns"],returned_ns=call["returned_ns"],
                    worker_bound_ns=report["child_clock"]["worker_bound_ns"])
                reflow_evidence.bind_host_timing(preview["host_timing"],call)
            reflow=preview.get("reflow")
            reflow_evidence.verify_validation(call,prior_board,doc,preview["observed_ns"],reflow is not None)
            if reflow is not None:
                if not host_timing:
                    return False
                if type(reflow) is not dict:
                    return False
                target,layout=reflow_evidence.target_from_receipt(_board_for(previous,ledger),doc,reflow["plan"])
                if (not reflow_evidence.exact_graph(target.snapshot(),current) or not reflow_evidence.exact_ledger(_ledger(target),updated)
                        or not _reflow_undo_exact(_board_for(current,updated),previous,ledger)):
                    return False
            else:
                if "reflow" in preview or not _old_objects_untouched(previous,current):
                    return False
                layout=None
            _verify_preview_image(folder,images[image_index],cell,f"turn-{index+1:02}-preview.png",
                                  preview,("Proposed only",)+expected_rows,prior_diagram,layout=layout,host_timing=host_timing)
            image_index+=1
        else:
            if preview is not None or not _old_objects_untouched(previous,current) or call["validation"]:
                return False
            reflow_evidence.verify_final_receipt(call,record["issued_ns"],picture["observed_ns"],"automatic-stage",report["child_clock"]["worker_bound_ns"])
        semantic=score_snapshot(design,expected_state(design,turns[:index+1]),current,
                                previous=bindings,edge_schema="semantic-v3")
        if not semantic["exact"]:
            return False
        current_digest=_verify_graph_image(folder,images[image_index],cell,f"turn-{index+1:02}-ack.png",picture,current)
        if current_digest==prior_diagram:
            return False
        image_index+=1; last_frame=frame; last_ns=picture["observed_ns"]; prior_diagram=current_digest
        diagram_history.append(current_digest)
        snapshots.append(current); bindings.update(semantic["bindings"]); previous=current; ledger=updated

    final=rows[-1]
    if complete:
        if not _verify_recovery(folder,report,cell,previous,ledger):
            return False
        current=final.get("graph"); picture=final.get("frame")
        restored,wanted=reflow_evidence.undo_ledger(previous,ledger)
        exact_undo={**restored,"revision":previous["revision"]+1}
        if (set(final)!={"action","graph","frame","issued_frame","issued_ns","ledger_before","ledger_after"}
                or final.get("action")!="undo" or not reflow_evidence.exact_graph(current,exact_undo)
                or not _json_equal(final.get("ledger_before"),_ledger_evidence(ledger))
                or not _json_equal(final.get("ledger_after"),_ledger_evidence(wanted))
                or type(final.get("issued_frame")) is not int or final["issued_frame"]<last_frame
                or type(final.get("issued_ns")) is not int or type(picture.get("observed_ns")) is not int
                or not last_ns<=final["issued_ns"]<=picture["observed_ns"]
                or type(picture.get("frame")) is not int or picture["frame"]<=final["issued_frame"]):
            return False
        if _verify_graph_image(folder,images[image_index],cell,"undo.png",picture,current)!=diagram_history[-2]:
            return False
        image_index+=1
    else:
        reason=report.get("failure"); index=len(observed); turn=turns[index]
        if (reason not in {"first-attempt:abstain","first-attempt:clarify"}
                or type(final.get("index")) is not int or final["index"]!=index+1 or final.get("text")!=turn["text"]
                or final.get("status")!="failed" or final.get("reason")!=reason or final.get("preview") is not None
                or not reflow_evidence.exact_graph(final.get("graph"),previous) or type(final.get("issued_frame")) is not int
                or final["issued_frame"]<last_frame or type(final.get("issued_ns")) is not int
                or type(final.get("settled_ns")) is not int
                or not last_ns<=final["issued_ns"]<=calls[index]["observed_ns"]<=calls[index]["returned_ns"]<=final["settled_ns"]<=report["child_clock"]["reported_ns"]
                or not _json_equal(final.get("ledger_before"),_ledger_evidence(ledger))
                or not _json_equal(final.get("ledger_after"),_ledger_evidence(ledger)) or report.get("recovery")!={}
                or report.get("recovery_artifacts")!={}):
            return False
        diag={"reason":reason.split(":")[1],"stage":"model","attempt":1,"mode":"commands",
              "input_channel":"typed" if cell[2]=="typed" else "voice"}
        call=calls[index]
        if (not _json_equal(final.get("diagnostic"),diag) or not _json_equal(final.get("model_calls"),[call])
                or call.get("kind")!=GEMMA_COMMAND_KIND or type(call.get("attempt")) is not int or call["attempt"]!=1
                or call.get("architecture") is not False or type(call.get("id")) is not str or not call["id"]
                or call.get("text_sha256")!=sha256(turn["text"].encode()).hexdigest()):
            return False
        refusal=final.get("refusal_frame")
        if (type(refusal) is not dict or type(refusal.get("frame")) is not int or refusal["frame"]<=final["issued_frame"]
                or type(refusal.get("observed_ns")) is not int or not call["returned_ns"]<=refusal["observed_ns"]<=final["settled_ns"]
                or call["validation"]):
            return False
        reflow_evidence.verify_final_receipt(call,final["issued_ns"],refusal["observed_ns"],diag["reason"],report["child_clock"]["worker_bound_ns"])
        _verify_refusal_image(folder,images[image_index],cell,refusal,previous,prior_diagram)
        image_index+=1
        snapshots.append({"invalid_native_turn":True,"nodes":previous["nodes"],"edges":previous["edges"]})

    # No unadvertised images or recovery files, and no missing required image.
    expected_files={image["file"] for image in images}|{"report.json"}
    if complete:
        expected_files|={"final.drawvoice.json","final.svg"}
    actual_files={p.name for p in folder.iterdir()}
    if (image_index!=len(images) or len(set(image["file"] for image in images))!=len(images)
            or expected_files!=actual_files):
        return False
    score=score_journey(design,cell[1],snapshots,edge_schema="semantic-v3")
    return (_json_equal(report.get("score"),score) and score["public_graph_exact"] is complete)


def _artifact_seal(report,folder):
    expected={r["file"]:r["sha256"] for r in report["images"]}
    for row in report["recovery_artifacts"].values():expected[row["file"]]=row["sha256"]
    if set(expected)|{"report.json"}!={p.name for p in folder.iterdir()}:
        raise ValueError("Artifact membership changed")
    if len(expected)!=len(report["images"])+len(report["recovery_artifacts"]):
        raise ValueError("Duplicate evidence artifact")
    report_bytes=_artifact_bytes(folder/"report.json",limit=32*1024**2)
    if not _json_equal(_strict_json(report_bytes),report):
        raise ValueError("Report bytes do not bind verified record")
    seal={"report.json":sha256(report_bytes).hexdigest()}
    for name,digest in expected.items():
        if Path(name).name!=name:
            raise ValueError("Unsafe artifact path")
        seal[name]=sha256(_artifact_bytes(folder/name)).hexdigest()
        if seal[name]!=digest:
            raise ValueError("Artifact changed")
    return seal


def _safe_to_continue(report, cell, source_sha, launch_pin=None, *, design=None, evidence_dir=None,
                      parent_receipt=None, expected_seal=None):
    """Verify every observed prefix before awarding a structural pass or continuing on refusal."""
    try:
        if (type(report) is not dict or report.get("schema")!="drawvoice.public-native-cell/v6"
                or report.get("scope")!=SCOPE or design is None or design["id"]!=cell[0] or evidence_dir is None
                or report.get("cell")!=_cell_name(cell) or report.get("source_pin")!=source_sha
                or type(report.get("complete")) is not bool or report.get("launch_pin")!=launch_pin
                or report.get("worker_cleanup_verified") is not True
                or report.get("watchdog_cleanup_verified") is not True
                or type(report.get("worker_pid")) is not int or report["worker_pid"]<=0
                or type(report.get("app_pid")) is not int or report["app_pid"]<=0 or report["app_pid"]==report["worker_pid"]
                or type(parent_receipt) is not dict or set(parent_receipt)!={"before","after","app_pid","started_ns","finished_ns"}
                or type(parent_receipt["app_pid"]) is not int or parent_receipt["app_pid"]!=report["app_pid"]
                or not _memory_ok(parent_receipt["before"]) or not _memory_ok(parent_receipt["after"],parent_receipt["before"])
                or not isinstance(report.get("build"),dict)
                or report["build"].get("source_sha256")!=source_sha
                or report.get("fixture_manifest_sha256")!=_digest(PUBLIC/"SHA256SUMS")
                or report.get("release_credit") is not False or report.get("visual_review")!="pending"):
            return False
        clock=report.get("child_clock")
        if (type(clock) is not dict or set(clock)!={"started_ns","worker_bound_ns","reported_ns"}
                or any(type(v) is not int or v<0 for v in (*clock.values(),parent_receipt["started_ns"],parent_receipt["finished_ns"]))
                or not parent_receipt["started_ns"]<=clock["started_ns"]<=clock["worker_bound_ns"]<=clock["reported_ns"]<=parent_receipt["finished_ns"]):
            return False
        samples=report.get("memory")
        if (type(samples) is not list or not samples or not _memory_ok(samples[0],parent_receipt["before"])
                or not all(_memory_ok(sample,samples[0]) for sample in samples)
                or not _watchdog_ok(report.get("watchdog_memory_receipt"),finished=True,
                                    physical_bytes=parent_receipt["before"]["physical_bytes"])
                or not _watchdog_journal_ok(report.get("watchdog_rows"),report["watchdog_memory_receipt"],
                                           parent_receipt["before"]["physical_bytes"],clock)):
            return False
        if (type(launch_pin) is not dict or set(launch_pin)!={"source_sha256","artifact_inventory_sha256",
                "model_expected_sha256","model_path","model_bytes","fixture_manifest_sha256","harness_sha256"}
                or launch_pin["source_sha256"]!=source_sha
                or launch_pin["fixture_manifest_sha256"]!=report["fixture_manifest_sha256"]
                or type(launch_pin["model_bytes"]) is not int or launch_pin["model_bytes"]<=0
                or type(launch_pin["model_path"]) is not str or not launch_pin["model_path"].startswith("/")
                or type(launch_pin["harness_sha256"]) is not dict
                or set(launch_pin["harness_sha256"])!={"native_matrix.py","scoring.py","native_smoke.py","launchservices.py","__init__.py","reflow_evidence.py"}
                or any(type(v) is not str or not re.fullmatch("[0-9a-f]{64}",v)
                       for v in launch_pin["harness_sha256"].values())):
            return False
        build=report["build"]
        if (build.get("schema")!="drawvoice.diagnostic/v1" or build.get("mode")!="commands"
                or build.get("model_state")!="ready" or build.get("stage")!="startup"
                or build.get("reason")!="worker-ready" or build.get("artifact_inventory_complete") is not True
                or any(type(build.get(k)) is not str or not re.fullmatch("[0-9a-f]{64}",build[k])
                       for k in ("source_sha256","artifact_inventory_sha256","model_expected_sha256","worker_verified_model_sha256"))
                or build["model_expected_sha256"]!=build["worker_verified_model_sha256"]):
            return False
        if (build["artifact_inventory_sha256"]!=launch_pin["artifact_inventory_sha256"]
                or build["worker_verified_model_sha256"]!=launch_pin["model_expected_sha256"]
                or build.get("model_path")!=launch_pin["model_path"]
                or type(build.get("model_bytes")) is not int or build["model_bytes"]!=launch_pin["model_bytes"]):
            return False
        complete=report["complete"]
        if (report.get("native_structural_pass") is not complete
                or (complete and report.get("failure") is not None)
                or (not complete and report.get("failure") not in {"first-attempt:abstain","first-attempt:clarify"})):
            return False
        folder=Path(evidence_dir)
        if folder.is_symlink() or not folder.is_dir():
            return False
        folder=folder.resolve(strict=True)
        before=_artifact_seal(report,folder)
        return ((expected_seal is None or before==expected_seal) and _accounted_cell(report,cell,design,folder)
                and _artifact_seal(report,folder)==before)
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,StopIteration,OverflowError,SyntaxError,RuntimeError):
        return False


def run_matrix(selected,corpus,dest,source_sha):
    """Serial, fresh process per cell. The parent journals every unrun cell."""
    if os.environ.get(OPT_IN)!="1":
        raise RuntimeError("Native matrix disabled")
    launch_pin=_launch_fingerprint(source_sha)
    dest.mkdir(parents=True,exist_ok=False)
    plan={"schema":"drawvoice.public-native-matrix/v3","scope":SCOPE,"source_pin":source_sha,
          "launch_pin":launch_pin,
          "fixture_manifest_sha256":_digest(PUBLIC/"SHA256SUMS"),"visual_review":"pending",
          "cells":[{"cell":_cell_name(c),"status":"unrun"} for c in selected],"all_complete":False}
    path=dest/"matrix.json"
    _write_json(path,plan)
    for idx,cell in enumerate(selected):
        try:
            _require_launch_fingerprint(source_sha,launch_pin)
        except (RuntimeError,ValueError,OSError):
            plan["stop_reason"]="launch-inventory-changed"
            _write_json(path,plan); break
        # Explicit check at every boundary; do not start another worker during
        # memory pressure or after artifact/process ownership becomes unknown.
        try:
            preflight=host_sample(); admitted=_memory_ok(preflight)
        except (RuntimeError,OSError,ValueError):
            admitted=False
        if not admitted:
            plan["stop_reason"]="memory-preflight"
            _write_json(path,plan)
            break
        name=_cell_name(cell)
        folder=dest/name.replace("/","-")
        row=plan["cells"][idx]; row.update(status="running", evidence=folder.name)
        _write_json(path,plan)
        timeout=STARTUP_SECONDS+TURN_SECONDS*(len(corpus[cell[0]]["scripts"][cell[1]])+2)+CLEANUP_SECONDS
        try:
            _require_launch_fingerprint(source_sha,launch_pin)
        except (RuntimeError,ValueError,OSError):
            row.update(status="unrun",reason="launch-inventory-changed")
            plan["stop_reason"]="launch-inventory-changed"; _write_json(path,plan); break
        try:
            parent_before=host_sample()
            if not _memory_ok(parent_before,preflight):raise ValueError("Parent preflight changed")
        except (RuntimeError,ValueError,OSError):
            row.update(status="unrun",reason="memory-preflight")
            plan["stop_reason"]="memory-preflight"; _write_json(path,plan); break
        parent_started=time.monotonic_ns()
        try:
            launched=launch_cell(name,folder.resolve(),source_sha,launch_pin,timeout)
        except BaseException as exc:
            row.update(status="failed",reason="cell-launch-error")
            plan["stop_reason"]="cell-launch-error"; _write_json(path,plan)
            if not isinstance(exc,Exception):
                raise
            break
        row["handoff"]=launched["handoff"]
        if launched["failure"] is not None:
            row.update(status="failed",reason=launched["failure"],returncode=launched["returncode"])
            plan["stop_reason"]=launched["failure"]; _write_json(path,plan); break
        returncode=launched["returncode"]
        try:
            report_path=folder/"report.json"
            report_bytes=_artifact_bytes(report_path,limit=32*1024**2)
            report=_strict_json(report_bytes)
            parent_receipt={"before":parent_before,"after":host_sample(),"app_pid":launched["handoff"]["pid"],
                            "started_ns":parent_started,"finished_ns":time.monotonic_ns()}
            row["parent_receipt"]=parent_receipt
            seal=_artifact_seal(report,folder)
            valid=_safe_to_continue(report,cell,source_sha,launch_pin,design=corpus[cell[0]],evidence_dir=folder,
                                    parent_receipt=parent_receipt,expected_seal=seal)
            valid=valid and _artifact_bytes(report_path,limit=32*1024**2)==report_bytes and _artifact_seal(report,folder)==seal
            row["artifact_seal_sha256"]=sha256(json.dumps(seal,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            # Bind the verified evidence bytes to this exact LS process exit,
            # in addition to the parent/child identity and repeated seal gate.
            valid=valid and sha256(report_bytes).hexdigest()==launched["handoff"]["report_sha256"]
            complete=valid and returncode==0 and report.get("complete") is True
            row.update(status="observed" if complete else "failed",reason=report.get("failure"),
                       report_sha256=sha256(report_bytes).hexdigest(),returncode=returncode)
            if not valid or (report.get("complete") is True and not complete) or (
                    report.get("complete") is not True and returncode!=1):
                plan["stop_reason"]="cell-not-safely-accounted"
                _write_json(path,plan); break
        except (OSError,RuntimeError,ValueError,KeyError,TypeError):
            row.update(status="failed",reason="missing-or-invalid-report")
            plan["stop_reason"]="missing-or-invalid-report"; _write_json(path,plan); break
        _write_json(path,plan)
    try:
        _require_launch_fingerprint(source_sha,launch_pin)
    except (RuntimeError,ValueError,OSError):
        plan["stop_reason"]="launch-inventory-changed"
    plan["all_complete"]="stop_reason" not in plan and all(row["status"]=="observed" for row in plan["cells"])
    _write_json(path,plan)
    return plan["all_complete"]


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    choose=parser.add_mutually_exclusive_group(required=True)
    choose.add_argument("--all",action="store_true",help="48 cells; serial; requires dedicated focused Mac")
    choose.add_argument("--cell",help="design/variant/channel/size")
    parser.add_argument("--evidence",required=True,type=Path)
    parser.add_argument("--source-sha256",required=True)
    parser.add_argument("--_child",action="store_true",help="internal parent-controlled fresh process")
    parser.add_argument("--_launch-pin",help="internal exact parent inventory")
    args=parser.parse_args(argv)
    if os.environ.get(OPT_IN)!="1":
        parser.error(f"Explicit opt-in required: {OPT_IN}=1. No application launched.")
    if not re.fullmatch("[0-9a-f]{64}",args.source_sha256):
        parser.error("Provide the exact reviewed source SHA-256")
    if args._child and (not args.cell or not args._launch_pin):
        parser.error("Child requires exactly one cell and parent launch pin")
    if not args._child and args._launch_pin is not None:
        parser.error("Only a fresh child may consume the parent launch pin")
    if not args._child:
        try: require_parent_no_bytecode()
        except RuntimeError as exc: parser.error(str(exc))
    corpus=load_corpus()
    cells=_matrix(corpus)
    if args.cell and args.cell not in cells:
        parser.error("Unknown public matrix cell")
    if args.evidence.exists():
        parser.error("Evidence directory already exists; never overwrite an observed run")
    if args._child:
        ok=run_cell(cells[args.cell],corpus[cells[args.cell][0]],args.evidence,args.source_sha256,
                    json.loads(args._launch_pin))
    else:
        ok=run_matrix(list(cells.values()) if args.all else [cells[args.cell]],corpus,args.evidence,args.source_sha256)
    return 0 if ok else 1


if __name__=="__main__":
    raise SystemExit(main())
