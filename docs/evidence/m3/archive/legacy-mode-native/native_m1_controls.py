"""Explicit native controls smoke on the Mac (synthetic keys + fake ASR, no devices).
Run: .venv/bin/python -B tests/native_m1_controls.py
No permission prompts, user clipboard access, model, screen recording or audio.
"""
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.voice import VoiceEvent


class Synthetic:
    def __init__(self):
        self.session = 0
        self.events = []
        self.stopped = True

    def start(self):
        self.session += 1
        self.stopped = False
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session

    def stop(self):
        self.stopped = True
        self.events.clear()

    def poll(self):
        value, self.events = self.events, []
        return value


def main():
    fake, steps = Synthetic(), []
    started = time.monotonic()
    def check(c):
        from pyglet.window import key, mouse
        if time.monotonic() - started > 45:
            raise TimeoutError(f"step {len(steps)}, {c.controller.phase}: {c.controller.status}")
        ctl = c.controller
        win = c.window._window

        def press(symbol, mod=0):
            win.dispatch_event("on_key_press", symbol, mod)
            win.dispatch_pending_events()

        def transcript(value):
            win.dispatch_event("on_text", value)
            win.dispatch_pending_events()

        i = len(steps)
        if i == 0:
            assert ctl.session is None and fake.stopped
            c.paste_text("Draw a box labeled A\nthis note is not a second command.")
            press(key.ENTER)
            assert not ctl.staged and ctl.board.revision == 0
            steps.append("multiline paste refused atomically")
        elif i == 1:
            transcript("Draw a box labeled A" + " " * 490)
            transcript("Draw a box labeled Late")
            press(key.ENTER)
            assert not ctl.staged and ctl.board.revision == 0
            steps.append("oversized paste and its trailing bytes discarded")
        elif i == 2:
            c.paste_text("Draw a box labeled RAM.")
            assert ctl.board.revision == 0 and not ctl.pending and not ctl.active
            press(key.ENTER)
            steps.append("single command editable until Return")
        elif i == 3:
            assert ctl.board.revision == 1
            left, right, bottom, top = c.buttons["mic"]
            c.on_mouse_press(((left+right)/2,(bottom+top)/2,0),mouse.LEFT,0)
            assert fake.session == 1 and ctl.session == 1
            fake.events.append(VoiceEvent(1, "partial", 1, "Draw a box labeled Unheard"))
            steps.append("visible mic hit target opens only the synthetic stream")
        elif i == 4:
            assert ctl.partial and ctl.board.revision == 1
            press(key.ESCAPE)
            assert fake.stopped and ctl.session is None and not c.window.is_closing
            assert not c.quit_interaction and not ctl.partial
            press(key.V, key.MOD_CTRL)
            fake.events.append(VoiceEvent(1, "final", 1, "Draw a box labeled Ghost"))
            steps.append("native Escape stops midutterance without closing the window")
        elif i == 5:
            assert ctl.session == 2 and ctl.board.revision == 1
            fake.events.append(VoiceEvent(2, "final", 1, "Draw a box labeled CPU"))
            steps.append("fresh capture ignores expired final")
        elif i == 6:
            assert ctl.board.revision == 2
            transcript("Draw a box labeled Unshown")
            press(key.ENTER)
            assert ctl.staged
            win.dispatch_event("on_deactivate")
            win.dispatch_pending_events()
            assert fake.stopped and not ctl.staged and ctl.board.revision == 2
            steps.append("focus loss cancels a not-yet-shown typed transaction and capture")
        elif i == 7:
            win.dispatch_event("on_activate")
            win.dispatch_pending_events()
            assert ctl.session is None and fake.stopped
            press(key.Z,key.MOD_COMMAND)
            steps.append("regaining focus cannot restart the microphone; Cmd-Z is host undo")
        elif i == 8:
            assert ctl.board.revision == 3
            assert [n["label"] for n in ctl.board.nodes.values()] == ["RAM"]
            c.quit_interaction = True
            steps.append("same window retains RAM only")
    run_app(options(["--baseline","--size","800x450"]), voice=fake, after_frame=check, hidden=True)
    assert len(steps) == 9
    print(json.dumps({"passed":True,"checks":steps,"physical_mic":False,
                      "real_clipboard":False,"seconds":round(time.monotonic()-started,3)}))


if __name__=="__main__":
    main()
