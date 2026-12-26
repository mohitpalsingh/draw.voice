#!/usr/bin/env python3
"""Run fixed, synthetic M1 turns through the real window. Never opens a microphone."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from drawvoice.voice import VoiceEvent

TEN = (
    "Draw a box labeled RAM.",
    "Draw an upward arrow to a box labeled CPU.",
    "Draw a stack of three boxes labeled Workers.",
    "Connect CPU to Workers with a double-headed arrow labeled Jobs.",
    "Draw a box labeled Cache below Workers.",
    "Connect Workers to Cache with a one-way arrow labeled Read.",
    "Rename Cache to Redis.",
    "Draw a box labeled RAM.",
    "Connect RAM to Redis.",
    "Undo that.",
)
PAIR = (
    "Draw a box labeled API, then a forward arrow to another box labeled Gateway",
    "Connect this box to the previous box with a one-way arrow.",
    "Undo that.",
)


def require(value, reason):
    if not value:
        raise AssertionError(reason)


@dataclass
class FakeVoice:
    session: int = 0
    events: list = field(default_factory=list)

    def start(self):
        self.session += 1
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session

    def stop(self):
        self.events.clear()

    def poll(self):
        events, self.events = self.events, []
        return events


class Oracle:
    def __init__(self):
        self.first_ram = None
        self.cache_id = None
        self.original = None
        self.old = None

    def check(self, scenario, i, board, status):
        nodes, edges = board.nodes, board.edges
        labels = Counter(n["label"] for n in nodes.values())
        def node(name):
            return next((k for k, n in nodes.items() if n["label"] == name), None)
        def connection(a, b, heads, label):
            return any((nodes[e["from"]]["label"], nodes[e["to"]]["label"], e["heads"], e["label"])
                       == (a,b,heads,label) for e in edges.values())
        if scenario == "pair":
            require(labels == {"API":1, "Gateway":1}, "wrong pair of nodes")
            require(connection("API","Gateway","end","") and nodes[node("Gateway")]["x"] > nodes[node("API")]["x"], "wrong forward placement/edge")
            require(len(edges) == (2 if i == 1 else 1), "wrong distinct edge count")
            if i == 1:
                require(connection("Gateway","API","end",""), "missing reverse arrow")
            if i == 0:
                self.original = (board.snapshot()["nodes"], board.snapshot()["edges"])
            if i == 2:
                require(self.original == (nodes, edges), "undo failed to preserve original directed pair")
            require(board.revision == i + 1, "unexpected pair revision")
            return
        require(board.revision == (i+1 if i < 8 else i), f"turn {i+1} revision {board.revision}: {status}")
        expected = {"RAM": 2 if i in (7,8) else 1}
        if i >= 1: expected["CPU"] = 1
        if i >= 2: expected["Workers"] = 1
        if i >= 4: expected["Redis" if i >= 6 else "Cache"] = 1
        require(labels == expected, "unexpected nodes")
        require(len(edges) == (int(i>=1) + int(i>=3) + int(i>=5)), "unexpected edge count")
        if i == 0: self.first_ram = node("RAM")
        if i >= 1:
            require(connection("RAM","CPU","end","") and nodes[node("CPU")]["y"] > nodes[self.first_ram]["y"], "CPU not above first RAM and connected")
        if i >= 2:
            workers = nodes[node("Workers")]
            require(workers.get("instances") == 3 and workers["x"] > nodes[node("CPU")]["x"], "workers not a rightward stack of three")
        if i >= 3: require(connection("CPU","Workers","both","Jobs"), "incorrect Jobs link")
        if i == 4: self.cache_id = node("Cache")
        if i >= 4:
            require(nodes[self.cache_id]["y"] < nodes[node("Workers")]["y"], "cache placement or identity lost")
        if i >= 5: require(connection("Workers","Redis" if i>=6 else "Cache","end","Read"), "incorrect Read link")
        if i == 6: self.original = (board.snapshot()["nodes"], board.snapshot()["edges"])
        if i == 7: self.old = board.snapshot()
        if i == 8:
            require(self.old == board.snapshot(), "clarification mutated the graph")
            require("ram" in status.casefold() and any(word in status.casefold() for word in ("which","ambiguous","multiple","more than one","two","several")), "did not ask which RAM")
        if i == 9: require((nodes, edges) == self.original, "undo did not restore exactly the pre-duplicate graph")


def front_pixels(window):
    """Read only this window's already-presented OpenGL buffer, never desktop pixels."""
    from OpenGL import GL
    from PIL import Image
    w, h = window.get_framebuffer_size()
    previous = int(GL.glGetIntegerv(GL.GL_READ_FRAMEBUFFER_BINDING))
    GL.glBindFramebuffer(GL.GL_READ_FRAMEBUFFER, 0)
    source = int(GL.glGetIntegerv(GL.GL_READ_BUFFER))
    align = int(GL.glGetIntegerv(GL.GL_PACK_ALIGNMENT))
    try:
        GL.glReadBuffer(GL.GL_FRONT)
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
        raw = GL.glReadPixels(0, 0, w, h, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        image = Image.frombytes("RGB", (w,h), raw)
        return image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    finally:
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, align)
        GL.glReadBuffer(source)
        GL.glBindFramebuffer(GL.GL_READ_FRAMEBUFFER, previous)


def compare_lettering(board, native, svg_path):
    """Compare actual system-rasterized SVG and native dark-ink extents in label ROIs."""
    import io
    import numpy as np
    from AppKit import NSImage
    from PIL import Image
    from drawvoice.geometry import build_geometry, W, H

    source = NSImage.alloc().initWithContentsOfFile_(str(svg_path.resolve()))
    require(source is not None, "system SVG rasterizer did not load the exported graph")
    ref = Image.open(io.BytesIO(bytes(source.TIFFRepresentation()))).convert("RGB")
    ref = ref.resize(native.size, Image.Resampling.LANCZOS)
    drawing = build_geometry(board)
    factor = (native.width/W, native.height/H)
    def ink_box(im, area, color):
        channels = np.asarray(im.crop(area).convert("RGB"), dtype=np.int16)
        target = np.array(list(bytes.fromhex(color[1:])), dtype=np.int16)
        y,x = np.where(np.max(np.abs(channels-target),axis=2) < 66)
        require(len(x)>0, f"no readable ink in {area}")
        return [int(x.min()),int(y.min()),int(x.max()-x.min()+1),int(y.max()-y.min()+1)]
    checks = []
    for node in drawing.nodes.values():
        for label in node.labels:
            r = label.box.grow(2)
            x0,y0=drawing.pt((r.x0,r.y0))
            x1,y1=drawing.pt((r.x1,r.y1))
            area = (round(x0*factor[0]), round(y0*factor[1]), round(x1*factor[0]), round(y1*factor[1]))
            a,b = ink_box(native, area, label.color), ink_box(ref, area, label.color)
            dx,dy = (abs(a[i]+a[i+2]/2-b[i]-b[i+2]/2) for i in (0,1))
            require(abs(a[2]-b[2]) <= max(3,b[2]*.22) and abs(a[3]-b[3]) <= max(2,b[3]*.25)
                    and max(dx,dy) <= max(3, native.width/240),
                    f"native/SVG label ink differs: {label.value!r} native={a}, SVG={b}, area={area}")
            checks.append({"label":label.value, "native_ink":a, "svg_ink":b, "roi":area})
    return checks


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=("800x450", "1280x720"), required=True)
    p.add_argument("--input", choices=("typed","injected"), required=True)
    p.add_argument("--scenario", choices=("ten","pair"), default="ten")
    p.add_argument("--visible", action="store_true", help="Show this synthetic test only; never use a live microphone.")
    p.add_argument("--out", required=True, type=Path, help="New directory for synthetic PNG/SVGs and checks.")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    from drawvoice.app import options, run_app
    from drawvoice.export import svg
    commands = TEN if a.scenario == "ten" else PAIR
    size = tuple(map(int, a.size.split("x")))
    voice, oracle = FakeVoice(), Oracle()
    rows = []
    summary = {"size": size, "input": a.input, "scenario": a.scenario, "visible": a.visible,
               "physical_microphone": False, "physical_input": False,
               "latency_source": "synthetic submission to first observed acknowledged frame, not acoustic/optical",
               "passed": False, "turns": rows}
    observed = {"submitted":False, "index":0, "frames":0, "started":time.monotonic(), "listening_requested":False}
    def observe(canvas):
        from pyglet.window import key
        ctrl = canvas.controller
        win = canvas.window._window
        observed["frames"] += 1
        if time.monotonic() - observed["started"] > 150:
            raise RuntimeError("script deadline exceeded")
        if len(rows) == len(commands):
            if a.input == "injected":
                canvas.on_key_press(key.ESCAPE, 0)
                require(ctrl.session is None, "Escape did not disarm capture")
            canvas.quit_interaction = True
            return
        if a.input == "injected" and not observed["listening_requested"]:
            require(ctrl.session is None, "microphone not initially muted")
            canvas.on_key_press(key.V, key.MOD_CTRL)
            observed["listening_requested"] = True
            return
        if a.input == "injected" and ctrl.phase == "preparing":
            return
        i = len(rows)
        if not observed["submitted"]:
            cmd = commands[i]
            observed["sent"] = time.monotonic()
            observed["submitted"] = True
            if a.input == "typed":
                canvas.on_text(cmd)
                canvas.on_key_press(key.ENTER, 0)
            else:
                require(ctrl.session is not None, "session stopped unexpectedly")
                voice.events.append(VoiceEvent(voice.session, "final", i+1, cmd))
            return
        if ctrl.pending or ctrl.active or ctrl.staged or ctrl.review:
            return
        if a.input == "injected" and ctrl.last_final != i+1:
            return
        latency = round((time.monotonic()-observed["sent"])*1000, 2)
        summary["last_state"] = {"turn": i+1, "revision": ctrl.board.revision, "phase": ctrl.phase, "status": ctrl.status, "draft": canvas.draft, "focused": canvas.focused}
        oracle.check(a.scenario, i, ctrl.board, ctrl.status)
        require(bool(win.visible) == a.visible, "window visibility mismatch")
        # Pyglet may express logical size in backing pixels in scaled-DPI mode.
        logical = list(win.get_size())
        native = getattr(win, "_nswindow", None)
        if native is not None:
            rect = native.contentView().bounds().size
            logical = [int(round(rect.width)), int(round(rect.height))]
        require(tuple(logical) == size, f"wrong native window viewport: {logical} vs {size}")
        front = front_pixels(win) if a.visible else None
        image = canvas.get_image().convert("RGB")
        require(image.size == size, f"native capture is {image.size}, not {size}")
        colors = image.getcolors(maxcolors=image.width * image.height)
        require(colors is not None and len(colors)>4, "empty native frame")
        tag = f"turn-{i+1:02}"
        image.save(a.out/(tag+".png"))
        if front is not None:
            unique = front.getcolors(maxcolors=front.width*front.height)
            require(unique is not None and len(unique) > 10, "no visible content in window front framebuffer")
            front.save(a.out/(tag+"-window.png"))
        svg_path = a.out/(tag+".svg")
        svg_path.write_text(svg(ctrl.board, width=size[0], height=size[1]), encoding="utf-8")
        if front is not None:
            from PIL import Image
            observed_image = front.resize(size, Image.Resampling.LANCZOS)
        else:
            observed_image = image
        ink = compare_lettering(ctrl.board, observed_image, svg_path)
        rows.append({"turn":i+1, "revision":ctrl.board.revision, "result":ctrl.status, "semantic_check":"passed",
                     "nodes":len(ctrl.board.nodes), "edges":len(ctrl.board.edges), "rgb_sha256":hashlib.sha256(image.tobytes()).hexdigest(),
                     "label_ink":ink, "logical_viewport":logical, "window_framebuffer":list(win.get_framebuffer_size()), "milliseconds":latency})
        observed["submitted"] = False
    try:
        run_app(options(["--baseline", "--size", a.size]), voice=voice, after_frame=observe, hidden=not a.visible)
        require(len(rows)==len(commands), "window closed before final turn")
        summary["passed"] = True
    except Exception as exc:
        summary["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        summary["observed_frames"] = observed["frames"]
        summary["completed"] = len(rows)
        (a.out/"results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)}/{len(commands)} native {a.input} turns at {a.size}; output {a.out}")

if __name__ == "__main__":
    run()
