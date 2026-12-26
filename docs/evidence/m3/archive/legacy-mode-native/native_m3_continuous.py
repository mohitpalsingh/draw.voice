"""Native Start-once / discard-one / keep-listening regression. No real microphone.

.venv/bin/python -B tests/native_m3_continuous.py --size 800x450
Runs the production rules-only window, not a test-only command interpreter.
Only speech events are injected. The frame sampled is the app's own framebuffer.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.voice import VoiceEvent


class SyntheticMic:
    def __init__(self):
        self.events = []
        self.starts = 0
        self.capturing = False

    def start(self):
        assert not self.capturing, "unexpected restart"
        self.starts += 1
        self.capturing = True
        return self.starts

    def stop(self):
        self.capturing = False
        self.events.clear()

    def poll(self):
        events, self.events = self.events, []
        return events

    def emit(self, kind, turn, text="", *, session=1):
        self.events.append(VoiceEvent(session, kind, turn, text))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", choices=("800x450", "1280x720"), default="800x450")
    args = parser.parse_args()
    voice = SyntheticMic()
    checks = []
    frames = 0
    started = time.monotonic()

    def scenario(c):
        from pyglet.window import mouse, key
        ctl = c.controller

        def click(name):
            left, right, bottom, top = c.buttons[name]
            c.on_mouse_press(((left + right) / 2, (bottom + top) / 2, 0), mouse.LEFT, 0)

        def board_frame():
            image = c.get_image()
            w, h = image.size
            # Exclude transcript, mic badge and status; compare only the drawing.
            return hashlib.sha256(image.crop((w//40, h//6, w-w//40, h*3//4)).tobytes()).hexdigest()

        def stable():
            return (ctl.board.snapshot(), deepcopy(ctl.board.history),
                    deepcopy(ctl.board.redo_history), board_frame())

        def still_listening():
            assert voice.starts == 1 and voice.capturing and c.capture and ctl.session == 1
            assert c.mic_badge == "MIC ON", (c.mic_badge, ctl.phase, ctl.status)
            assert "resume listening" not in ctl.status.lower(), ctl.status

        def labels():
            return [node["label"] for node in ctl.board.nodes.values()]

        assert c.mic_badge == "MIC OFF" and not c.capture and not voice.starts
        click("mic")
        yield
        assert c.mic_badge == "MIC STARTING", c.mic_badge
        c.paste_text("Draw a box labeled Start")
        window = c.window._window
        window.dispatch_event("on_key_press", key.ENTER, 0)
        window.dispatch_pending_events()
        yield
        assert ctl.board.revision == 1 and labels() == ["Start"]
        assert c.mic_badge == "MIC STARTING", ("no ready event yet", c.mic_badge)
        voice.emit("ready", 0)
        yield
        still_listening()
        checks.append("one Start click, badge waits for capture readiness across typed edit")

        voice.emit("partial", 1, "Draw a box labeled NotFinal")
        yield
        assert ctl.partial and ctl.board.revision == 1
        voice.emit("final", 1, "Draw a box labeled RAM")
        yield
        assert ctl.board.revision == 2 and labels() == ["Start", "RAM"]
        still_listening()
        before = stable()
        checks.append("only the final transcript draws RAM")

        voice.emit("final", 2, "I like mangoes")
        yield
        assert stable() == before, ("rejected utterance edited board/history/frame", ctl.status)
        still_listening()
        assert not ctl.speech_paused
        checks.append("unrecognized instruction dropped without pausing")
        # No event on a natural pause; several fully drawn frames must leave capture armed.
        for _ in range(3):
            yield
            still_listening()
            assert stable() == before

        voice.emit("partial", 3, "Draw a box labeled Wrong")
        yield
        voice.emit("turn_dropped", 3, "No speech recognized.")
        yield
        assert stable() == before and not ctl.partial
        still_listening()
        voice.emit("final", 3, "Draw a box labeled LateCorrection")
        voice.emit("final", 1, "Draw a box labeled Duplicate")
        voice.emit("final", 100, "Draw a box labeled WrongSession", session=91)
        yield
        assert stable() == before
        still_listening()
        checks.append("pause, dropped recognition and late, duplicate or foreign finals kept the board")

        voice.emit("final", 4, "Draw a box labeled CPU")
        yield
        assert ctl.board.revision == 3 and labels() == ["Start", "RAM", "CPU"], ctl.status
        assert board_frame() != before[-1]
        still_listening()
        voice.emit("final", 5, "Connect RAM to CPU")
        yield
        nodes = {node["label"]: node_id for node_id, node in ctl.board.nodes.items()}
        assert ctl.board.revision == 4
        assert [(edge["from"], edge["to"]) for edge in ctl.board.edges.values()] == [(nodes["RAM"], nodes["CPU"])]
        still_listening()
        checks.append("fresh CPU and RAM-to-CPU commands applied on original capture without resume")

        before_stop = stable()
        click("stop")
        voice.emit("partial", 6, "Draw a box labeled Stale")
        voice.emit("final", 6, "Draw a box labeled Stale")
        yield
        assert ctl.session is None and not c.capture and not voice.capturing
        assert c.mic_badge == "MIC OFF" and voice.starts == 1
        assert not ctl.partial and stable() == before_stop
        checks.append("explicit Stop turns capture off and late speech cannot edit or restart")

    seq = None
    def observe(c):
        nonlocal seq, frames
        frames += 1
        assert time.monotonic() - started < 55, (checks, c.controller.status)
        if seq is None:
            seq = scenario(c)
        try:
            next(seq)
        except StopIteration:
            c.quit_interaction = True

    run_app(options(["--baseline", "--size", args.size]), voice=voice, after_frame=observe, hidden=True)
    assert len(checks) == 6
    print(json.dumps({"passed": True, "size": args.size, "checks": checks, "frames": frames,
                      "session_starts": voice.starts, "physical_mic": False, "model": False,
                      "seconds": round(time.monotonic() - started, 3)}))


if __name__ == "__main__":
    main()
