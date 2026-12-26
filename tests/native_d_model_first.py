"""Exercise the sole Gemma-first flow via the real ManimGL window with no model or microphone.

Run twice: .venv/bin/python -B tests/native_d_model_first.py --size 800x450
           .venv/bin/python -B tests/native_d_model_first.py --size 1280x720
Fake replies test wiring, frame commit and recovery, not Gemma's accuracy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.controller import GEMMA_TIMEOUT_SECONDS
from native_draw_fixtures import SyntheticMic


class FixtureWorker:
    def __init__(self):
        self.state = "starting"
        self.calls = []
        self.release = threading.Event()
        self.release.set()
        self.reply = None

    @property
    def ready(self):
        return self.state == "ready"

    def start(self):
        self.state = "ready"

    def infer(self, req, *, timeout):
        self.calls.append((req.kind, req.transcript, timeout))
        # Intentionally completes even after cancellation, exercising stale-result handling.
        if not self.release.wait(7):
            raise AssertionError("fixture release missing")
        return self.reply

    def cancel(self):
        pass

    def close(self):
        self.release.set()
        self.state = "closed"


def test_window(size):
    voice, worker = SyntheticMic(), FixtureWorker()
    checks = []

    def scenario(c):
        from pyglet.window import key, mouse
        ctl = c.controller

        def click(name):
            left, right, bottom, top = c.buttons[name]
            c.on_mouse_press(((left+right)/2, (bottom+top)/2, 0), mouse.LEFT, 0)

        def typed(text):
            c.paste_text(text)
            c.window._window.dispatch_event("on_key_press", key.ENTER, 0)
            c.window._window.dispatch_pending_events()

        def until(check):
            expires = time.monotonic() + 7
            while not check():
                assert time.monotonic() < expires, (checks, ctl.status, worker.calls)
                yield

        def board_pixels():
            image = c.get_image().convert("RGB")
            w, h = image.size
            return hashlib.sha256(image.crop((w//40, h//6, w-w//40, h*3//4)).tobytes()).hexdigest()

        def no_apply():
            assert not ({"apply","cancel"} & c.buttons.keys())

        def chrome_has(text):
            return any(text in getattr(part, "text", "") for part in c.chrome)

        yield from until(lambda: worker.ready and chrome_has("Gemma · ready"))
        assert c.mic_badge == "MIC OFF" and not voice.starts
        previous = board_pixels()
        turn = 0
        click("mic")
        voice.emit("ready", 0)
        yield from until(lambda: c.mic_badge == "MIC ON")
        def command(phrase, raw, *, use_keys=False):
            nonlocal turn
            n = len(worker.calls)
            worker.reply = raw
            if use_keys:
                typed(phrase)
            else:
                turn += 1
                voice.emit("partial", turn, phrase)
                yield
                assert len(worker.calls) == n
                voice.emit("final", turn, phrase)
            yield from until(lambda: len(worker.calls) > n and c.inflight is None)
            assert len(worker.calls) == n + 1
            assert worker.calls[-1] == ("gemma_command", phrase, GEMMA_TIMEOUT_SECONDS)
            assert c.mic_badge == "MIC ON" and voice.starts == 1
            no_apply()

        for phrase, wire, canonical, use_keys in (
            ("draw a CPU labeled box", "BOX CPU", 'Draw a box labeled "CPU"', False),
            ("draw a box labeled RAM", "BOX RAM", 'Draw a box labeled "RAM"', True),
            ("draw a stacked box with name DB", "STACK DB", 'Draw a stack of 3 boxes labeled "DB"', False),
            ("make a connection from CPU to RAM", "CONNECT CPU -> RAM", 'Connect "CPU" to "RAM"', False)
        ):
            revision = ctl.board.revision
            yield from command(phrase, json.dumps({"command":wire}), use_keys=use_keys)
            assert ctl.board.revision == revision + 1
            assert ctl.status == f"Applied: {canonical}" and chrome_has(ctl.status), ctl.status
            cur = board_pixels()
            assert previous != cur
            previous = cur
        assert [(n["label"],n["instances"]) for n in ctl.board.nodes.values()] == [("CPU",1),("RAM",1),("DB",3)]
        edge, = ctl.board.edges.values()
        assert (edge["from"],edge["to"],edge["heads"]) == ("n1","n2","end")
        checks.append("one opt-in; four verbatim model turns; exact canonical commands and native frames")

        stable = ctl.board.snapshot(), len(ctl.board.history), previous
        for phrase, raw in (("what if it were different", '{"command":"NONE"}'),
                            ("draw a box named New", '{"command":"BOX New","extra":1}')):
            yield from command(phrase, raw)
            assert (ctl.board.snapshot(),len(ctl.board.history),board_pixels()) == stable
        checks.append("NONE and malformed responses leave pixels/history unchanged without rearming")

        saved = c.update_frame
        def failed_frame(*args, **kwargs):
            if ctl.staged is not None:
                raise RuntimeError("synthetic staging frame failure")
            return saved(*args, **kwargs)
        c.update_frame = failed_frame
        yield from command("create a Retry labeled box", '{"command":"BOX Retry"}')
        c.update_frame = saved
        assert "synthetic staging frame failure" in ctl.status
        assert (ctl.board.snapshot(),len(ctl.board.history),board_pixels()) == stable
        checks.append("a render failure never publishes the staged change")

        # The fence must also reject a reply that reaches the UI *after* Stop.
        worker.release.clear()
        n = len(worker.calls)
        worker.reply = '{"command":"BOX Late"}'
        typed("draw a box labeled Late")
        yield from until(lambda: len(worker.calls) == n + 1)
        click("stop")
        worker.release.set()
        for _ in range(4):
            yield
        assert (ctl.board.snapshot(),len(ctl.board.history),board_pixels()) == stable
        assert c.mic_badge == "MIC OFF" and voice.starts == 1 and not c.inflight
        no_apply()
        checks.append("Stop retires pending work and never resumes capture")

    steps = None
    start = time.monotonic()
    def drive(c):
        nonlocal steps
        if steps is None:
            steps = scenario(c)
        assert time.monotonic() - start < 70, (checks,c.controller.status)
        try:
            next(steps)
        except StopIteration:
            c.quit_interaction = True
    opt = options(["--size",size])
    run_app(opt, voice=voice, planner=worker, after_frame=drive, hidden=True)
    assert len(checks)==4 and worker.state == "closed"
    print(json.dumps({"passed":True,"size":size,"checks":checks,"worker_calls":len(worker.calls),
                      "physical_mic":False,"real_model":False,"seconds":round(time.monotonic()-start,3)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size",choices=("800x450","1280x720"),default="800x450")
    test_window(parser.parse_args().size)
