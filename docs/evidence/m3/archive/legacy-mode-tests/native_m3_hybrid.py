"""Hidden Mac acceptance: real ManimGL frames, injected worker and speech, no devices.

From repo root: .venv/bin/python -B tests/native_m3_hybrid.py --size 800x450
Repeat with --size 1280x720; add --shadow to run the no-proposal control.
--images writes synthetic app framebuffer PNGs only, never a desktop screenshot.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.persistence import load_board
from native_m2_ptt import Simulated

LINK = "Please link RAM to CPU"
WIRE = '{"v":1,"status":"proposal","ops":[{"op":"connect","from":"n1","to":"n2"}]}'


class FixtureWorker:
    def __init__(self):
        self.warmed = threading.Event()
        self.hold = threading.Event()
        self.started = threading.Event()
        self.returned = threading.Event()
        self.hold.set()
        self.state, self.calls = "starting", []
        self.fail = self.closed = False
        self.cancels = 0

    @property
    def ready(self):
        return self.state == "ready"

    def start(self):
        self.warmed.wait(45)
        self.state = "ready"

    def infer(self, req, *, timeout):
        assert timeout == 1.
        self.calls.append(req.transcript)
        self.started.set()
        if not self.hold.wait(8):
            raise RuntimeError("test setup failed")
        self.returned.set()
        if self.fail:
            self.state = "failed"
            raise RuntimeError("simulated worker failure")
        return WIRE

    def cancel(self):
        # Worst-case IPC race: already computed response can arrive after cancellation.
        self.cancels += 1

    def close(self):
        self.closed = True
        self.hold.set()
        self.warmed.set()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--size", choices=("800x450","1280x720"), default="800x450")
    p.add_argument("--images", type=Path)
    p.add_argument("--shadow", action="store_true")
    a = p.parse_args()
    if a.images:
        a.images.mkdir(parents=True, exist_ok=True)
    worker, voice = FixtureWorker(), Simulated()
    checks, hashes = [], {}
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="drawvoice-m3-test-") as tmp:
        save, outgoing = Path(tmp)/"synthetic.drawvoice.json", Path(tmp)/"synthetic.svg"
        def scenario(c):
            from pyglet.window import key, mouse
            from drawvoice.viewport import to_scene
            ctl = c.controller
            def press(symbol,mod=0,kind="on_key_press"):
                c.window._window.dispatch_event(kind,symbol,mod)
                c.window._window.dispatch_pending_events()
            def typed(text):
                c.paste_text(text); press(key.ENTER)
            def point_click(pt):
                c.on_mouse_press(pt,mouse.LEFT,0)
                c.on_mouse_release(pt,mouse.LEFT,0)
            def click(name):
                x,x2,y,y2 = c.buttons[name]
                point_click(((x+x2)/2,(y+y2)/2,0.))
            def picture(name):
                im = c.get_image().convert("RGB")
                assert im.width >= int(a.size.split("x")[0])
                hashes[name] = hashlib.sha256(im.tobytes()).hexdigest()
                if a.images:
                    im.save(a.images/f"{a.size}-{name}.png")
            def ptt(text):
                press(key.F8); assert c.ptt_held
                press(key.F8,kind="on_key_release")
                voice.emit("capture_stopped"); voice.emit("final",text); voice.emit("ptt_done")
            def until(predicate):
                deadline = time.monotonic()+7
                while not predicate():
                    assert time.monotonic()<deadline,(checks,ctl.status,worker.calls,worker.state)
                    yield
            def proposal():
                typed(LINK)
                yield from until(lambda: ctl.proposal is not None and "apply" in c.buttons)
            def stale(method):
                # A late, valid reply is deliberately returned *after* the host invalidates it.
                worker.hold.clear(); worker.started.clear(); worker.returned.clear()
                typed(LINK)
                yield from until(worker.started.is_set)
                if method=="Escape":
                    press(key.ESCAPE)
                elif method=="selection":
                    point_click(to_scene(c.view.to_design(c.layout,c.layout.nodes["n1"].center)))
                    assert ctl.selected=="n1"
                elif method=="new direct edit":
                    typed("color RAM green")
                else:
                    c.file_chosen("open",save)
                worker.hold.set()
                yield from until(worker.returned.is_set)
                yield; yield
                assert not ctl.proposal and not ctl.board.edges and "apply" not in c.buttons
                checks.append(f"{method} invalidates in-flight inference")
            assert not worker.ready
            typed("draw a box labeled RAM then draw a box labeled CPU")
            yield
            assert list(ctl.board.nodes)==["n1","n2"] and ctl.board.revision==1 and not worker.calls
            checks.append("direct frame while worker prewarming")
            worker.warmed.set()
            yield from until(lambda:worker.ready)
            if a.shadow:
                before = ctl.board.snapshot(); typed(LINK)
                yield from until(lambda:ctl.shadow_status is not None)
                assert ctl.shadow_status=="proposal" and not ctl.proposal and "apply" not in c.buttons
                assert before==ctl.board.snapshot() and worker.calls==[LINK]
                checks.append("shadow inspects but cannot offer or publish")
                return
            yield from proposal()
            assert ctl.board.revision==1 and not ctl.board.edges and len(ctl.board.history)==1
            assert "RAM" in ctl.proposal_summary and "CPU" in ctl.proposal_summary
            assert ctl.proposal_summary.index("RAM") < ctl.proposal_summary.index("CPU")
            assert c.review_pages==1 and c.review_lines
            picture("preview")
            c.file_chosen("save",save); c.file_chosen("export",outgoing)
            assert not load_board(save).edges and "Proposed change" not in outgoing.read_text()
            typed("apply"); assert ctl.proposal and not ctl.staged
            # Rejected textual Apply stays editable. Deliberately discard that draft.
            c.draft = ""
            click("cancel"); yield
            assert not ctl.proposal and ctl.board.revision==1
            checks.append("review shows both endpoints; pending change excluded from file, SVG and history; cancel")
            yield from proposal()
            old = c.update_frame
            def fail(*args,**kwargs):
                if ctl.staged:
                    c.update_frame = old
                    raise RuntimeError("synthetic frame failure")
                return old(*args,**kwargs)
            c.update_frame = fail; click("apply")
            assert ctl.staged and not ctl.board.edges
            yield
            assert ctl.board.revision==1 and len(ctl.board.history)==1 and not ctl.board.edges
            checks.append("frame failure after reviewed Apply retains previous board and history")
            for method in ("Escape","selection","new direct edit","document replacement"):
                yield from stale(method)
            assert worker.cancels >= 2  # host can discard replies even if the worker has already returned
            assert ctl.selected is None and not ctl.board.edges
            yield from proposal()
            old_history = len(ctl.board.history)
            click("apply"); click("apply")
            assert ctl.staged and not ctl.board.edges
            yield
            assert len(ctl.board.history)==old_history+1 and len(ctl.board.edges)==1
            e=ctl.board.edges["e1"]
            assert (e["from"],e["to"],e["heads"])==("n1","n2","end")
            picture("accepted")
            c.file_chosen("save",save); before=load_board(save)
            typed("undo"); yield
            assert not ctl.board.edges
            typed("redo"); yield
            assert ctl.board.edges==before.edges
            c.file_chosen("open",save); yield
            assert ctl.board.nodes==before.nodes and ctl.board.edges==before.edges and not ctl.board.history
            checks.append("single visible transaction, undo/redo, save/open fidelity")
            worker.hold.clear(); worker.started.clear()
            typed(LINK); yield from until(worker.started.is_set)
            yield from until(lambda: "expired" in ctl.status.lower())
            assert not ctl.proposal and ctl.board.edges==before.edges
            typed("color RAM blue"); yield
            assert ctl.board.nodes["n1"]["color"]=="blue" and not ctl.proposal
            worker.returned.clear(); worker.hold.set(); yield from until(worker.returned.is_set); yield
            assert not ctl.proposal and ctl.board.edges==before.edges
            checks.append("1s timeout discards a late response; direct command remains responsive")
            worker.fail=True; typed(LINK)
            yield from until(lambda: worker.state=="failed")
            yield
            assert not ctl.proposal and ctl.board.edges==before.edges
            typed("draw a box labeled RAM"); yield
            assert "n3" in ctl.board.nodes and worker.state=="failed"
            checks.append("worker failure leaves graph intact; direct editing recovers")
            n=len(worker.calls)
            ptt("connect RAM to CPU"); yield
            assert ctl.choice_ids==("n1","n3") and ctl.session is None and c.mic_badge=="MIC OFF", ctl.status
            # Check real text mobject bounds against the window and control strip.
            fragments=[t for t in c.chrome if hasattr(t,"text") and "Which RAM" in t.text]
            assert fragments, ctl.status
            for t in fragments:
                assert t.get_left()[0]>=-7.11 and t.get_right()[0]<2.18
                assert t.get_bottom()[1]>-4.0 and t.get_top()[1]<-2.71
            picture("choice")
            ptt("the second one"); yield
            assert ctl.board.edges["e2"]["from"]=="n3" and ctl.board.edges["e2"]["to"]=="n2"
            assert not ctl.choice_ids and len(worker.calls)==n and voice.session==2
            checks.append("readable duplicate RAM clarification; next F8 answer picks exactly once without resume")
        seq = None
        def observe(c):
            nonlocal seq
            assert time.monotonic()-start<150,(checks,c.controller.status)
            if seq is None: seq=scenario(c)
            try: next(seq)
            except StopIteration: c.quit_interaction=True
        opts=options(["--ptt","--hybrid","shadow" if a.shadow else "preview",
                      "--model","fixture-path","--npu-python","fixture-path","--size",a.size])
        run_app(opts,voice=voice,planner=worker,after_frame=observe,hidden=True)
    assert worker.closed
    print(json.dumps(dict(passed=True,size=a.size,checks=checks,frames=hashes,
                          worker_calls=len(worker.calls),model="injected",physical_microphone=False,
                          seconds=round(time.monotonic()-start,3))))


if __name__=="__main__":
    main()
