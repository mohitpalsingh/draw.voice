"""Native and SVG check of default Gemma-first mode with injected text and replies.

This is not an acoustic or real-model benchmark. It opens only hidden production
windows, not a microphone or clipboard.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.geometry import H, W
from drawvoice.persistence import save_board
from drawvoice.viewport import to_scene
from native_d_model_first import FixtureWorker
from native_draw_fixtures import SyntheticMic


NS = {"s": "http://www.w3.org/2000/svg"}


def run(size):
    mic, worker = SyntheticMic(), FixtureWorker()
    checks, measurements = [], {}
    start = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="drawvoice-d-depth-") as tmp:
        root = Path(tmp)

        def scenario(c):
            from PIL import Image, ImageChops
            from pyglet.window import key, mouse

            ctl = c.controller

            def click(name):
                left, right, bottom, top = c.buttons[name]
                c.on_mouse_press(((left+right)/2, (bottom+top)/2, 0), mouse.LEFT, 0)

            def enter():
                c.window._window.dispatch_event("on_key_press", key.ENTER, 0)
                c.window._window.dispatch_pending_events()

            def until(check):
                deadline = time.monotonic() + 9
                while not check():
                    assert time.monotonic() < deadline, (checks, ctl.status, worker.calls)
                    yield

            def shot():
                return c.get_image().convert("RGB").resize((1280,720), Image.Resampling.BILINEAR)

            def stable():
                image = shot().crop((26,80,1254,590))
                return (ctl.board.snapshot(), deepcopy(ctl.board.history),
                        deepcopy(ctl.board.redo_history), hashlib.sha256(image.tobytes()).hexdigest())

            def send(text, prediction, *, speech=None):
                n = len(worker.calls)
                worker.reply = json.dumps({"command": prediction})
                if speech is None:
                    c.paste_text(text)
                    enter()
                else:
                    before = stable()
                    mic.emit("partial", speech, text)
                    yield
                    assert len(worker.calls) == n and ctl.review is None
                    mic.emit("final", speech, text)
                    yield from until(lambda: ctl.review is not None)
                    assert len(worker.calls) == n and c.draft == text and stable() == before
                    enter()
                yield from until(lambda: len(worker.calls) == n + 1 and c.inflight is None)
                assert worker.calls[n][0:2] == ("gemma_command", text)
                assert "apply" not in c.buttons and "cancel" not in c.buttons

            def draw_lines_and_ink(expected, former=None):
                edge, = c.layout.edges.values()
                assert edge.label is not None and edge.label.value == expected
                label, = [part for part in c.drawn if getattr(part, "text", None) == expected]
                assert former is None or not any(getattr(part,"text",None) == former for part in c.drawn)
                cx, cy = c.view.to_design(c.layout,(edge.label.x,edge.label.y))
                dx = edge.label.width/2 + 10
                dy = edge.label.size/2 + 9
                bounds = (round(cx-dx),round(cy-dy),round(cx+dx),round(cy+dy))
                assert 26 < bounds[0] < bounds[2] < W-26 and 80 < bounds[1] < bounds[3] < H-130

                # Isolate the known glyph run in the real frame. Removing only
                # that glyph run must remove visible ink, and restoring it must
                # restore exactly that crop. This checks more than scene data.
                with_text = shot().crop(bounds)
                original_members = list(c.drawn.submobjects)
                try:
                    c.drawn.remove(label)
                    c.update_frame(0, force_draw=True)
                    bare = shot().crop(bounds)
                finally:
                    c.drawn.set_submobjects(original_members)
                    c.update_frame(0, force_draw=True)
                diff = ImageChops.difference(with_text,bare)
                pixels = sum(max(pixel) > 16 for pixel in diff.getdata())
                assert pixels > 45 and diff.getbbox() is not None, (expected,pixels)
                assert shot().crop(bounds).tobytes() == with_text.tobytes()
                measurements[f"ink_pixels_{expected}"] = pixels

                # Export from the native app's acknowledged board, using its
                # production local-save callback, not a reconstruction of the model plan.
                filename = root / "safe-test.svg"
                c.file_chosen("export", filename)
                document = ET.parse(filename)
                text, = [item for item in document.findall(".//s:text",NS) if item.text == expected]
                assert abs(float(text.attrib["x"])-edge.label.x) < .011
                assert abs(float(text.attrib["data-center-y"])-edge.label.y) < .011
                if former is not None:
                    assert former not in [item.text for item in document.findall(".//s:text",NS)]
                arrow, = document.findall(".//s:polyline[@data-edge='e1']",NS)
                tip, = document.findall(".//s:polygon[@data-tip='e1']",NS)
                assert "marker-end" in arrow.attrib and "marker-start" not in arrow.attrib
                assert tip.attrib["points"].split()[0] == arrow.attrib["points"].split()[-1]
                start, end = edge.path[0], edge.path[-1]
                source, target = [c.layout.nodes[node].center for node in ("n1","n2")]
                assert math.dist(start,source) < math.dist(start,target)
                assert math.dist(end,target) < math.dist(end,source)
                native_tip = to_scene(c.view.to_design(c.layout,end))
                arrowheads = [glyph for glyph in c.drawn if not hasattr(glyph,"text")
                              and math.dist(tuple(glyph.get_start()),native_tip) < 1e-5
                              and glyph.get_fill_opacity() > .75]
                assert len(arrowheads) == 1, "Missing filled native arrowhead at the destination"

            yield from until(lambda: worker.ready and c.mic_badge == "MIC OFF")
            assert mic.starts == 0
            yield from send("create a CPU labeled box","BOX CPU")
            yield from send("make a box called RAM","BOX RAM")
            click("mic")
            mic.emit("ready",0)
            yield from until(lambda: c.mic_badge == "MIC ON")
            rev = ctl.board.revision
            yield from send("Draw an arrow from CPU to RAM labeled memory bus","CONNECT CPU -> RAM : memory bus",speech=1)
            assert ctl.board.revision == rev + 1 and len(ctl.board.history) == 3
            assert (ctl.board.edges["e1"]["from"],ctl.board.edges["e1"]["to"],ctl.board.edges["e1"]["label"],
                    ctl.board.edges["e1"]["heads"]) == ("n1","n2","memory bus","end"), ctl.status
            assert ctl.status == 'Applied: Connect "CPU" to "RAM" labeled "memory bus"'
            draw_lines_and_ink("memory bus")
            checks.append("default mode + typed seed + actual labeled one-way ink (injected speech, preview gate)")

            nodes = deepcopy(ctl.board.nodes)
            yield from send("Label the arrow from CPU to RAM as request traffic","RELABEL CPU -> RAM : request traffic")
            assert set(ctl.board.edges) == {"e1"} and ctl.board.nodes == nodes
            assert ctl.board.edges["e1"]["label"] == "request traffic"
            assert ctl.board.revision == rev + 2 and len(ctl.board.history) == 4
            draw_lines_and_ink("request traffic","memory bus")
            checks.append("typed relabel edits same edge exactly once; old glyph gone in native frame and SVG")

            # The same arrow command can't "helpfully" consume a relative
            # reference or invent direction for two unordered endpoints.
            pristine = stable()
            yield from send("Draw an arrow from CPU to RAM labeled duplicate bus",
                            "CONNECT CPU -> RAM : duplicate bus")
            assert stable() == pristine, ctl.status
            yield from send('Label the arrow between CPU and RAM as routed', "RELABEL CPU -> RAM : routed",speech=2)
            assert stable() == pristine, ctl.status
            yield from send('Give that arrow the name retry count', "RELABEL CPU -> RAM : retry count")
            assert stable() == pristine, ctl.status

            # Fixture-only local import of an ambiguous graph; separate from
            # testing whether the user's sentence can create that graph.
            from drawvoice.board import Board
            seeded = Board()
            seeded.apply({"revision":0,"ops":[
                {"op":"add","id":"n1","kind":"box","label":"CPU"},
                {"op":"add","id":"n2","kind":"box","label":"RAM","anchor":"n1","direction":"right"},
                {"op":"add","id":"n3","kind":"box","label":"RAM","anchor":"n1","direction":"up"}]})
            fixture = root / "synthetic-duplicate.json"
            save_board(fixture, seeded)
            c.file_chosen("open", fixture)
            yield from until(lambda: len(ctl.board.nodes) == 3 and not ctl.board.edges)
            ambiguous = stable()
            yield from send("Draw an arrow from CPU to RAM named memory bus","CONNECT CPU -> RAM : memory bus",speech=3)
            assert stable() == ambiguous, ctl.status
            assert c.mic_badge == "MIC ON" and mic.starts == 1
            checks.append("relative, unordered and duplicate references refuse without changing canvas/history or relaunching mic")

        seq = None

        def drive(c):
            nonlocal seq
            if seq is None:
                seq = scenario(c)
            assert time.monotonic()-start < 80,(checks,c.controller.status)
            try:
                next(seq)
            except StopIteration:
                c.quit_interaction = True

        run_app(options(["--size",size,"--review-voice"]),voice=mic,planner=worker,
                after_frame=drive,hidden=True)
    assert len(checks) == 3 and worker.state == "closed"
    return {"passed":True, "size":size, "checks":checks, "worker_calls":len(worker.calls),
            "seconds":round(time.monotonic()-start,3), "physical_mic":False, "real_model":False, **measurements}


def unavailable(size):
    from pyglet.window import key
    mic = SyntheticMic()
    def drive(c):
        assert c.mic_badge == "MIC OFF" and mic.starts == 0
        assert "Local Gemma setup was not found." in c.controller.status
        c.paste_text("Draw a box labeled CPU")
        c.on_key_press(key.ENTER,0)
        assert not c.controller.board.nodes and not c.controller.staged
        assert "Check the installation" in c.controller.status and not c.controller.model_request
        c.quit_interaction = True
    with patch("drawvoice.app.model_paths",side_effect=ValueError("Local Gemma setup was not found.")):
        run_app(options(["--size",size]),voice=mic,after_frame=drive,hidden=True)
    return {"passed":True,"mode":"missing-default-configuration","size":size,
            "no_model_or_mic":True,"no_silent_baseline":True,"visible_installation_hint":True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size",choices=("800x450","1280x720"),default="800x450")
    p.add_argument("--missing-config",action="store_true")
    a = p.parse_args()
    print(json.dumps((unavailable if a.missing_config else run)(a.size)))
