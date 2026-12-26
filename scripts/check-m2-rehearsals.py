#!/usr/bin/env python3
"""Offline independent M2 native rehearsal. No microphone, speakers, model, clipboard or system screenshot.

Run with the renderer .venv. --minutes 20 paces each synthetic session for twenty
real minutes; this still is NOT a human/acoustic meeting trial. Fresh process C
must reopen A's file. Paths are supplied after simulated file-picker selection.
"""
import argparse
from datetime import datetime, timezone
from collections import Counter
from copy import deepcopy
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from drawvoice.voice import VoiceEvent

SCENARIOS = {"A": "1280x720", "B": "800x450", "C": "800x450"}


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def signature(board):
    # Preserve creation/draw order; unlike comparing sorted label sets this
    # catches reordered IDs, directed-edge rewiring and changed coordinates.
    return deepcopy({"nodes": list(map(list,board.nodes.items())),
                     "edges": list(map(list,board.edges.items()))})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rss_bytes():
    return int(subprocess.check_output(["/bin/ps", "-o", "rss=", "-p", str(os.getpid())]).strip())*1024


def atomic_json(path, value):
    tmp=path.with_suffix(".new")
    tmp.write_text(json.dumps(value,indent=2)+"\n")
    tmp.replace(path)


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def product_digest():
    files=sorted((ROOT/"drawvoice").glob("*.py"))+[ROOT/"native/main.swift", Path(__file__).resolve()]
    h=hashlib.sha256()
    for file in files:
        h.update(str(file.relative_to(ROOT)).encode()+b"\0"+file.read_bytes()+b"\0")
    return h.hexdigest()


def clean_margins(image):
    # These ROIs exclude the content area and intentionally include the HUD.
    # Blue edges/fills belong to the drawing, not to any editor controls.
    w,h=image.size
    colours={(55,91,118),(219,234,245)}
    for area in ((1256,85,1279,585),(1,85,24,585),(27,594,1253,630)):
        box=tuple(round(a*b) for a,b in zip(area,(w/1280,h/720,w/1280,h/720)))
        counts=image.crop(box).convert("RGB").getcolors(w*h)
        leaked=sum(n for n,c in counts if c in colours)
        require(leaked==0,f"diagram ink leaked outside board: {leaked} pixels in design region {area}")


def check_svg(path, board):
    root = ET.parse(path).getroot()
    nodes = [e.get("data-node") for e in root.iter() if "data-node" in e.attrib]
    edges = [e.get("data-edge") for e in root.iter() if "data-edge" in e.attrib]
    require(nodes == list(board.nodes) and edges == list(board.edges), "export lost/duplicated/reordered IDs")
    for e in root.iter():
        if e.tag.endswith("polyline") and "data-edge" in e.attrib:
            obj = board.edges[e.get("data-edge")]
            require(("marker-end" in e.attrib) == (obj["heads"] in ("both","end")), "wrong arrowhead")
            require(("marker-start" in e.attrib) == (obj["heads"] == "both"), "wrong reverse arrow")
    return sha(path.read_bytes())


class Synthetic:
    def __init__(self):
        self.session, self.events, self.running = 0, [], False
    def start(self):
        self.session += 1
        self.running = True
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session
    def stop(self):
        self.events.clear()
        self.running = False
    def poll(self):
        value, self.events = self.events, []
        return value
    def event(self, kind, n=0, text="", session=None):
        self.events.append(VoiceEvent(self.session if session is None else session, kind, n, text))


def trial(name, out, minutes, size=None):
    fingerprint=product_digest()
    pinned=os.environ.get("DRAWVOICE_QA_BUILD")
    require(not pinned or pinned==fingerprint, "product changed before child startup; refusing mixed-build evidence")
    from drawvoice.app import options, run_app
    from drawvoice.viewport import to_scene
    from drawvoice.geometry import FRAME
    from pyglet.window import key, mouse
    spec = importlib.util.spec_from_file_location("m1front", ROOT/"scripts/check-m1-native.py")
    helper = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = helper
    spec.loader.exec_module(helper)
    voice = Synthetic()
    t0 = time.monotonic()
    began = None
    size = size or SCENARIOS[name]
    metrics = {"case":name, "size":size, "input":"synthetic keyboard, pointer, or injected voice events",
               "real_microphone":False, "speaker_output":False, "physical_route":False,
               "events":[], "seeded_corrections":[], "ack_latency_ms":[], "captures":{}}
    iterator = None
    last_heartbeat=-100
    metrics["product_sha256"]=fingerprint
    metrics["rss_samples"]=[]

    def observe(c):
        nonlocal iterator, began, last_heartbeat
        if iterator is None:
            began = time.monotonic()
            metrics["resident_start_bytes"] = rss_bytes()
            iterator = exercise(c)
        now=time.monotonic()
        if now-last_heartbeat>=30:
            require(product_digest()==fingerprint,"product changed mid-run; retain evidence and restart when stable")
            rss=rss_bytes()
            metrics["rss_samples"].append({"elapsed_s":round(now-began,2),"bytes":rss})
            atomic_json(out/"heartbeat.json",{"status":"running","case":name,"seconds_this_case":round(now-began,2),
                        "target_seconds":minutes*60,"pid":os.getpid(),"utc":utc(),"rss_bytes":rss,
                        "last_step":metrics["events"][-1] if metrics["events"] else "startup"})
            last_heartbeat=now
        try:
            next(iterator)
        except StopIteration:
            c.quit_interaction = True
        if time.monotonic()-t0 > minutes*60+120:
            raise TimeoutError(f"{name}: {metrics['events'][-2:]}: {c.controller.status}")

    def exercise(c):
        ctl, board = c.controller, c.controller.board
        def step(label):
            metrics["events"].append(label)
        def press(k, mod=0):
            win = c.window._window
            win.dispatch_event("on_key_press", k, mod)
            win.dispatch_pending_events()
        def typed(text):
            win = c.window._window
            win.dispatch_event("on_text", text)
            win.dispatch_pending_events()
            press(key.ENTER)
        def act(label, fun, change):
            rev = board.revision
            tm = time.monotonic()
            fun()
            yield
            while ctl.active or ctl.pending or ctl.staged or ctl.review:
                if time.monotonic()-tm > 5:
                    raise AssertionError(f"{label}: busy: {ctl.phase}: {ctl.status}")
                yield
            require(board.revision == rev + change,
                    f"{name}/{label}: expected revision {rev}+{change}, got {board.revision}: {ctl.status}")
            if change:
                metrics["ack_latency_ms"].append(round(1000*(time.monotonic()-tm),2))
            step(label)
        def cmd(text, change=1):
            return act(text,lambda:typed(text),change)
        def graph(labels, links):
            require(Counter(n["label"] for n in board.nodes.values()) == Counter(labels), "unexpected node by label")
            require(Counter((board.nodes[e["from"]]["label"],board.nodes[e["to"]]["label"])
                            for e in board.edges.values()) == Counter(links), "unexpected directed edge")
        def ident(label):
            return next(i for i,n in board.nodes.items() if n["label"] == label)
        def exact(old, reason):
            require(signature(board) == old, reason)
        def capture(label):
            img = helper.front_pixels(c.window._window)
            path = out / f"{name}-{label}.png"
            img.save(path)
            if label in ("zoom-selected","lower-boundary"):
                clean_margins(img)
            metrics["captures"][path.name] = {"sha256":sha(path.read_bytes()),"pixels":list(img.size),"state":label}
        def vis(label):
            img = helper.front_pixels(c.window._window)
            png = out / f"{name}-{label}.png"
            img.save(png)
            w,h = img.size
            points = 0
            # For every expected label, require a real dark glyph in its text-only
            # ROI and the whole ROI inside the board (excludes box/panel strokes).
            for node in c.layout.nodes.values():
                for line in node.labels:
                    r = line.box
                    p0 = c.view.to_design(c.layout,(r.x0,r.y0)); p1 = c.view.to_design(c.layout,(r.x1,r.y1))
                    require(FRAME[0]-1 <= p0[0] < p1[0] <= FRAME[2]+1 and
                            FRAME[1]-1 <= p0[1] < p1[1] <= FRAME[3]+1, f"clipped label {line.value}")
                    px = (math.floor(p0[0]*w/1280),math.floor(p0[1]*h/720),
                          math.ceil(p1[0]*w/1280),math.ceil(p1[1]*h/720))
                    roi=img.crop(px).convert("RGB")
                    target=tuple(bytes.fromhex(line.color.removeprefix("#")))
                    ink=sum(1 for rgb in (roi.get_flattened_data() if hasattr(roi,"get_flattened_data") else roi.getdata()) if max(abs(a-b) for a,b in zip(rgb,target)) < 68)
                    require(ink >= 3, f"no visible ink for {line.value!r} at {px}")
                    points += 1
            require(points>=3, "not enough independent plotted labels")
            metrics["captures"][png.name]={"sha256":sha(png.read_bytes()), "node_text_rois":points,
                                           "pixels":list(img.size)}
        def pace(part):
            # Never alter the OS clock. Long runs service the real UI continuously.
            while time.monotonic()-began < minutes*60*part:
                yield
        def correction(label,actions):
            require(1 <= len(actions) <= 2, "seeded correction exceeded gate")
            metrics["seeded_corrections"].append({"mistake":label,"actions":actions})
        require(not c.capture and ctl.session is None and not voice.running, "startup not muted")
        require(not board.nodes and not board.edges,"dirty new window")
        step("started from a new empty, muted process")
        if name=="A":
            yield from cmd("Draw a box labeled API")
            yield from cmd("Draw a forward arrow to a box labeled Router")
            yield from cmd("Draw a forward arrow to a box labeled Databse")
            anchor = ident("Databse")
            old_edges = deepcopy(board.edges)
            yield from cmd("Rename Databse to Database")
            require(ident("Database")==anchor and board.edges==old_edges,"renaming rewired or replaced node")
            correction("misnamed store",["rename"])
            yield from pace(.33)
            prior = signature(board)
            yield from cmd("Draw a box labeled Cache below Router")
            with_cache = signature(board)
            yield from act("undo misplaced cache",lambda:press(key.Z,key.MOD_COMMAND),1)
            exact(prior, "undo of accidental cache changed existing graph")
            correction("misplaced cache",["undo"])
            yield from act("redo cache for new design",lambda:press(key.Z,key.MOD_COMMAND|key.MOD_SHIFT),1)
            exact(with_cache, "redo did not restore identical graph")
            router = ident("Router")
            before = deepcopy(board.nodes[router])
            def drag():
                source = c.view.from_logical(c.layout,(before["x"],before["y"]))
                end = c.view.from_logical(c.layout,(before["x"],before["y"]+.4))
                require(c.view.hit(c.layout, source)==router, "cannot pick visible Router")
                c.on_mouse_press(to_scene(source),mouse.LEFT,0)
                c.on_mouse_drag(to_scene(end),(0,0,0),mouse.LEFT,0)
                c.on_mouse_release(to_scene(end),mouse.LEFT,0)
            yield from act("pointer drag Router",drag,1)
            require(ctl.selected==router and board.nodes[router]["y"]>before["y"] and
                    board.edges==old_edges, "move changed selection or endpoints")
            graph(["API","Router","Database","Cache"],[("API","Router"),("Router","Database")])
            g = signature(board)
            press(key.EQUAL,key.MOD_COMMAND)
            yield
            zoom = c.view
            c.on_mouse_press(to_scene((640,335)),mouse.RIGHT,0)
            c.on_mouse_drag(to_scene((688,365)),(0,0,0),mouse.RIGHT,0)
            c.on_mouse_release(to_scene((688,365)),mouse.RIGHT,0)
            yield
            require(c.view != zoom, "pan did not change view")
            press(key._0,key.MOD_COMMAND)
            press(key.P,key.MOD_COMMAND|key.MOD_SHIFT)
            yield
            require(c.presenting and c.view.centered and "OFF" in c.mic_badge, "fit/presentation mic state")
            exact(g, "view controls mutated diagram")
            vis("present-fit")
            press(key.P,key.MOD_COMMAND|key.MOD_SHIFT)
            yield from pace(.68)
            c.file_chosen("save",out/"handoff.drawvoice.json")
            c.file_chosen("export",out/"A.svg")
            require((out/"handoff.drawvoice.json").is_file(),"requested save absent")
            metrics["svg_sha256"]=check_svg(out/"A.svg",board)
            (out/"A-oracle.json").write_text(json.dumps(g))
            step("explicit save and export of dragged diagram")
        elif name=="B":
            yield from cmd("Draw a box labeled Ingress")
            yield from cmd("Draw a stack of three boxes labeled Workers")
            yield from cmd("Connect Ingress to Workers")
            yield from cmd("Draw a box labeled Ingress")
            first,second = [k for k,n in board.nodes.items() if n["label"]=="Ingress"]
            workers=ident("Workers")
            require(board.nodes[workers]["instances"]==3,"missing three-worker stack")
            yield from cmd("Connect Workers to Ingress",0)
            require(set(ctl.choice_ids)=={first,second}, "ambiguous ingress was not listed")
            capture("choices")
            choice=ctl.choice_ids.index(second)+1
            yield from cmd(str(choice))
            require(Counter((e["from"],e["to"]) for e in board.edges.values()) ==
                    Counter([(first,workers),(workers,second)]), "wrong numbered target")
            correction("two Ingress targets",["choose number"])
            solid=signature(board)
            press(key.EQUAL,key.MOD_COMMAND);yield
            target = to_scene(c.view.to_design(c.layout,c.layout.nodes[workers].center))
            c.on_mouse_press(target,mouse.LEFT,0); c.on_mouse_release(target,mouse.LEFT,0);yield
            require(ctl.selected==workers,"zoomed three-worker selection does not follow pointer")
            capture("zoom-selected")
            press(key._0,key.MOD_COMMAND); yield
            yield from cmd("clear board",0)
            require(ctl.clear_request is not None,"destructive preview absent")
            press(key.ESCAPE)
            yield
            yield from cmd("confirm clear",0)
            exact(solid,"expired destructive action changed graph")
            yield from pace(.33)
            press(key.V,key.MOD_CTRL)
            yield
            require(voice.running and c.capture and ctl.session==voice.session,"opt-in synthetic capture didn't start")
            press(key.P,key.MOD_COMMAND|key.MOD_SHIFT);yield
            require(c.presenting and c.capture,"presentation lost synthetic microphone")
            capture("presentation-listening")
            press(key.P,key.MOD_COMMAND|key.MOD_SHIFT);yield
            session=voice.session
            voice.event("partial",1,"Draw a box labeled Replica")
            yield
            exact(solid,"partial changed graph")
            def finals():
                voice.event("final",1,"Draw a box labeled Replica below Workers")
                voice.event("final",1,"Draw a box labeled Replica below Workers")
            yield from act("deliver same ASR final twice",finals,1)
            require(sum(n["label"]=="Replica" for n in board.nodes.values())==1,"duplicated final applied twice")
            fixed=signature(board)
            voice.event("error",text="Synthetic input route changed")
            yield
            require(not voice.running and ctl.session is None and not c.capture, "route-loss did not stop")
            # Audio-like text delivered while off is ignored, not tested as acoustic audio.
            voice.event("final",2,"clear board",session=session)
            voice.event("final",3,"confirm clear",session=session)
            yield
            exact(fixed,"background expired voice changed graph")
            press(key.V,key.MOD_CTRL)
            yield
            voice.event("final",4,"Draw a box labeled Expired",session=session)
            yield
            press(key.ESCAPE)
            yield
            require(not c.capture and ctl.session is None and not voice.running,"stop did not cancel synthetic device")
            exact(fixed,"stale final survived restart")
            yield from cmd("Color Workers green")
            yield from pace(.68)
            press(key._0,key.MOD_COMMAND); yield
            vis("stack-fit")
            c.file_chosen("export",out/"B.svg")
            metrics["svg_sha256"]=check_svg(out/"B.svg",board)
            graph(["Ingress","Ingress","Workers","Replica"],[("Ingress","Workers"),("Workers","Ingress")])
        else:
            old=json.loads((out/"A-oracle.json").read_text())
            yield from act("fresh-process local reopen",lambda:c.file_chosen("open",out/"handoff.drawvoice.json"),1)
            exact(old,"restart did not reproduce stable IDs/order/attributes exactly")
            c.file_chosen("export",out/"C.svg")
            metrics["svg_sha256"]=check_svg(out/"C.svg",board)
            require((out/"C.svg").read_bytes()==(out/"A.svg").read_bytes(),"reopened SVG differs byte-for-byte")
            metrics["fidelity"]={"matched_graphs":1,"attempts":1,"svg_bytes_equal":True}
            yield from pace(.33)
            (out/"bad.drawvoice.json").write_text('{"version":"wrong"}')
            yield from act("invalid open",lambda:c.file_chosen("open",out/"bad.drawvoice.json"),0)
            exact(old,"invalid open replaced board")
            yield from cmd("Rename Router to Wrong")
            yield from cmd("Undo")
            exact(old,"undo failed to restore reopened diagram")
            # Force a real node to straddle the bottom HUD; a middle/right drag
            # moves only the camera. Verify drawing colours never enter the HUD.
            k=ident("Router")
            a=c.view.to_design(c.layout,c.layout.nodes[k].center)
            c.on_mouse_press(to_scene(a),mouse.RIGHT,0)
            c.on_mouse_drag(to_scene((a[0],589)),(0,0,0),mouse.RIGHT,0)
            c.on_mouse_release(to_scene((a[0],589)),mouse.RIGHT,0);yield
            y=c.view.to_design(c.layout,c.layout.nodes[k].center)[1]
            require(abs(y-589)<2,"bottom HUD spill check did not actually cross the boundary")
            capture("lower-boundary")
            correction("renamed wrong component",["undo"])
            yield from pace(.68)
            press(key._0,key.MOD_COMMAND);yield
            vis("restored-fit")
            require(not c.capture and not voice.running,"fresh process unexpectedly opened mic")
        yield from pace(1.)
        metrics["elapsed_seconds"]=round(time.monotonic()-began,3)
        metrics["resident_end_bytes"]=rss_bytes()
        metrics["resident_growth_bytes"]=metrics["resident_end_bytes"]-metrics["resident_start_bytes"]
        metrics["process_peak_resident_bytes"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss # Darwin bytes
        require(product_digest()==fingerprint,"product changed before final frame")
        metrics["last_revision"]=board.revision
        metrics["final_node_count"], metrics["final_edge_count"]=len(board.nodes),len(board.edges)
        step("final graph and state independently checked")
    startargs = options(["--baseline","--size",size])
    run_app(startargs,voice=voice,after_frame=observe,hidden=True)
    require("last_revision" in metrics,"native loop exited before completion")
    metrics["result"]="pass"
    (out/f"{name}-report.json").write_text(json.dumps(metrics,indent=2)+"\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path,help="New evidence directory (does not overwrite an old run)")
    p.add_argument("--minutes",type=float,default=0.,help="Wall-clock duration per synthetic session, 0–20")
    p.add_argument("--case",choices=SCENARIOS,help=argparse.SUPPRESS)
    p.add_argument("--visual-size",choices=("1280x720","800x450"),help=argparse.SUPPRESS)
    a=p.parse_args()
    if not 0 <= a.minutes <= 20:
        p.error("minutes out of bounds")
    if a.case:
        trial(a.case,a.out,a.minutes,a.visual_size)
        return
    a.out.mkdir(parents=True,exist_ok=False)
    build=product_digest()
    env=dict(os.environ,DRAWVOICE_QA_BUILD=build)
    session={"state":"running","supervisor_pid":os.getpid(),"started_utc":utc(),"minutes_per_primary":a.minutes,
             "product_sha256":build,"passed":[],"physical_gate":"NOT RUN"}
    atomic_json(a.out/"status.json",session)
    try:
        jobs=[(case,a.out,a.minutes,SCENARIOS[case]) for case in SCENARIOS]
        jobs.append(("B",a.out/"large",0,"1280x720"))
        for case,folder,minutes,size in jobs:
            if folder!=a.out:
                folder.mkdir()
            session["current"]={"case":case,"size":size}
            atomic_json(a.out/"status.json",session)
            subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),"--case",case,
                            "--minutes",str(minutes),"--visual-size",size,"--out",str(folder)],check=True,
                           env=env,timeout=minutes*60+150)
            session["passed"].append({"case":case,"size":size})
        session["state"]="passed"
    except BaseException as exc:
        session["state"]="failed";session["failure"]=str(exc)
        raise
    finally:
        session.pop("current",None)
        session["finished_utc"]=utc()
        atomic_json(a.out/"status.json",session)
    runs=[json.loads((a.out/f"{c}-report.json").read_text()) for c in SCENARIOS]
    print(json.dumps({"passed_cases":len(runs),"real_microphone":False,"speaker_audio":False,
                      "seconds_by_case":[r["elapsed_seconds"] for r in runs],
                      "physical_gate":"NOT RUN"},indent=2))

if __name__=="__main__":
    main()
