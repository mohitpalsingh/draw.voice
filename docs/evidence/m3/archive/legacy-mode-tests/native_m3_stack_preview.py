"""Hidden ManimGL exercise of --stack-preview with a fake worker and no devices.

From the repo root: .venv/bin/python -B tests/native_m3_stack_preview.py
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
from drawvoice.controller import STACK_PREVIEW_TIMEOUT_SECONDS
from native_m3_continuous import SyntheticMic


class StackWorker:
    def __init__(self):
        self.state = "starting"
        self.calls = []
        self.closed = False
        self.hold = threading.Event()
        self.hold.set()

    @property
    def ready(self):
        return self.state == "ready"

    def start(self):
        self.state = "ready"

    def infer(self, req, *, timeout):
        self.calls.append((req, timeout))
        if not self.hold.wait(8):
            raise RuntimeError("test driver timed out")
        return '{"intent":"stack"}'

    def cancel(self):
        pass  # Simulate a late worker response even after invalidation.

    def close(self):
        self.closed = True
        self.hold.set()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--size", choices=("800x450", "1280x720"), default="800x450")
    a = p.parse_args()
    voice, worker, checks = SyntheticMic(), StackWorker(), []

    def scenario(c):
        from pyglet.window import key, mouse

        ctl = c.controller

        def press(symbol):
            c.window._window.dispatch_event("on_key_press", symbol, 0)
            c.window._window.dispatch_pending_events()

        def typed(text):
            c.paste_text(text)
            press(key.ENTER)

        def click(name):
            l, r, b, t = c.buttons[name]
            c.on_mouse_press(((l + r) / 2, (b + t) / 2, 0), mouse.LEFT, 0)

        def until(predicate):
            deadline = time.monotonic() + 8
            while not predicate():
                assert time.monotonic() < deadline, (checks, ctl.status)
                yield

        def labels():
            return [node["label"] for node in ctl.board.nodes.values()]

        def no_panel():
            assert "apply" not in c.buttons and "cancel" not in c.buttons and ctl.proposal is None
            assert not any("How many boxes" in t.text for t in c.chrome if hasattr(t, "text"))

        def drawing_pixels():
            image = c.get_image()
            w, h = image.size
            return hashlib.sha256(image.crop((w//40, h//6, w-w//40, h*3//4)).tobytes()).hexdigest()

        yield from until(lambda: worker.ready)
        assert not c.capture and c.mic_badge == "MIC OFF"
        assert any("Stack assist" in t.text for t in c.chrome if hasattr(t, "text"))
        typed("Draw a box labeled RAM")
        yield
        assert labels() == ["RAM"] and not worker.calls
        click("mic")
        voice.emit("ready", 0)
        yield
        assert c.mic_badge == "MIC ON" and voice.starts == 1
        voice.emit("final", 1, "draw a stacked box with name DB")
        yield
        assert labels() == ["RAM", "DB"] and not worker.calls and not ctl.board.edges
        assert ctl.board.nodes["n2"]["instances"] == 3 and len(ctl.board.history) == 2
        assert c.mic_badge == "MIC ON"
        no_panel()
        voice.emit("final", 2, "draw a four-box stack named DB")
        yield
        assert labels() == ["RAM", "DB"] and not worker.calls
        no_panel()
        assert c.mic_badge == "MIC ON"
        checks.append("one opt-in; omitted count draws exactly three; conflicting count refuses with mic on")

        original = "draw a three-box stack called API"
        voice.emit("final", 3, original)
        yield from until(lambda: labels() == ["RAM", "DB", "API"])
        assert len(worker.calls) == 1 and worker.calls[0][1] == STACK_PREVIEW_TIMEOUT_SECONDS
        assert worker.calls[0][0].transcript == original
        assert ctl.board.nodes["n3"]["instances"] == 3 and len(ctl.board.history) == 3
        assert not ctl.board.edges and c.mic_badge == "MIC ON" and voice.starts == 1
        no_panel()
        assert ctl.status == "Stack drawn."
        checks.append("validated model intent draws one three-box stack in the native window without any panel")

        # Protect the native frame-ACK boundary even though manual Apply is gone.
        update_frame = c.update_frame
        previous = drawing_pixels()
        def fail_on_commit(*args, **kwargs):
            if ctl.staged is not None:
                raise RuntimeError("synthetic frame error")
            return update_frame(*args, **kwargs)
        c.update_frame = fail_on_commit
        typed("draw a three-box stack called Gateway")
        yield from until(lambda: "synthetic frame error" in ctl.status)
        c.update_frame = update_frame
        assert labels() == ["RAM", "DB", "API"] and len(ctl.board.history) == 3
        assert drawing_pixels() == previous
        no_panel()
        checks.append("forced native frame failure rolls back auto-drawing")

        # Removing stack review does not grant permission to clear the canvas.
        voice.emit("final", 4, "clear")
        yield
        assert ctl.clear_request is not None and labels() == ["RAM", "DB", "API"]
        assert c.mic_badge == "MIC ON" and voice.starts == 1
        checks.append("ordinary Clear still requires explicit confirmation")

        worker.hold.clear()
        typed("draw three parallel Buffer boxes as a stack")
        yield from until(lambda: len(worker.calls) == 3)
        yield from until(lambda: "timed out" in ctl.status)
        assert labels() == ["RAM", "DB", "API"]
        no_panel()
        voice.emit("final", 5, "draw a box labeled Cache")
        yield
        assert labels() == ["RAM", "DB", "API", "Cache"] and c.mic_badge == "MIC ON"
        worker.hold.set()
        yield
        click("stop")
        voice.emit("final", 6, "draw a box labeled Late")
        yield
        assert c.mic_badge == "MIC OFF" and worker.calls and len(worker.calls) == 3
        assert labels() == ["RAM", "DB", "API", "Cache"]
        no_panel()
        checks.append("pilot timeout is visible; later direct edit succeeds; Stop discards stale input")

    seq, started = None, time.monotonic()

    def observe(c):
        nonlocal seq
        assert time.monotonic() - started < 50, (checks, c.controller.status)
        assert not c.controller.proposal and "apply" not in c.buttons and "cancel" not in c.buttons
        if seq is None:
            seq = scenario(c)
        try:
            next(seq)
        except StopIteration:
            c.quit_interaction = True

    opts = options(["--stack-preview", "--model", "fixture-model", "--npu-python", "fixture-python",
                    "--size", a.size])
    run_app(opts, voice=voice, planner=worker, after_frame=observe, hidden=True)
    assert worker.closed and len(checks) == 5
    print(json.dumps({"passed": True, "size": a.size, "checks": checks,
                      "worker_calls": len(worker.calls), "physical_microphone": False,
                      "seconds": round(time.monotonic() - started, 3)}))


if __name__ == "__main__":
    main()
