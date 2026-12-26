"""Native F8, mode, focus and late-event regression. Fake ASR only, never opens a mic.

.venv/bin/python -B tests/native_m2_ptt.py --size 800x450
Optionally pass --images DIR for synthetic, app-rendered frames.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.voice import VoiceEvent


class Simulated:
    def __init__(self):
        self.events = []
        self.session = self.releases = 0

    def start(self):
        raise AssertionError("F8 must not start continuous capture")

    def start_ptt(self):
        self.session += 1
        self.events.append(VoiceEvent(self.session, "ready"))
        return self.session

    def release_ptt(self, session):
        assert session == self.session
        self.releases += 1

    def stop(self):
        self.events.clear()

    def poll(self):
        events, self.events = self.events, []
        return events

    def emit(self, kind, text="", turn=1, *, session=None):
        self.events.append(VoiceEvent(self.session if session is None else session, kind, turn, text))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", choices=("800x450", "1280x720"), default="800x450")
    ap.add_argument("--images", type=Path)
    args = ap.parse_args()
    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    voice = Simulated()
    count = 0
    badges = []

    def observe(c):
        nonlocal count
        from pyglet.window import key
        ctl = c.controller
        win = c.window._window
        def key_event(kind, symbol, mod=0):
            win.dispatch_event(kind, symbol, mod)
            win.dispatch_pending_events()
        def press(s, m=0): key_event("on_key_press",s,m)
        def release(s,m=0): key_event("on_key_release",s,m)
        def capture(tag):
            if args.images:
                c.get_image().save(args.images / f"{args.size}-{tag}.png")
        assert time.monotonic() - started < 45, (count, ctl.status)
        badges.append(c.mic_badge)
        if count == 0:
            assert ctl.session is None and c.mic_badge == "MIC OFF"
            c.paste_text("Draw a box labeled RAM"); press(key.ENTER)
        elif count == 1:
            assert ctl.board.revision == 1
            press(key.P,key.MOD_SHIFT | key.MOD_COMMAND)
            press(key.F8); press(key.F8)
            assert c.presenting and voice.session == 1
            voice.emit("partial","Draw a box labeled Wrong")
        elif count == 2:
            assert c.mic_badge == "MIC ON · HELD" and ctl.partial and ctl.board.revision == 1
            capture("present-held")
            release(key.F8); release(key.F8)
            assert voice.releases == 1 and c.ptt_finishing
        elif count == 3:
            assert c.mic_badge == "MIC CLOSING"
            press(key.F8)
            assert voice.session == 1  # no new capture during finalize
            voice.emit("capture_stopped")
        elif count == 4:
            assert c.mic_badge == "MIC OFF" and not c.capture and ctl.board.revision == 1
            voice.emit("final","Draw a box labeled CPU")
            voice.emit("final","Draw a box labeled DUPLICATE")
            voice.emit("ptt_done")
        elif count == 5:
            assert [n["label"] for n in ctl.board.nodes.values()] == ["RAM","CPU"], ctl.status
            assert ctl.session is None and not c.capture and c.mic_badge == "MIC OFF"
            capture("present-released")
            press(key.F8); release(key.F8); press(key.ESCAPE)
            voice.emit("final","Draw a box labeled Late")
            voice.emit("ptt_done")
        elif count == 6:
            assert ctl.board.revision == 2 and ctl.session is None and c.mic_badge == "MIC OFF"
            press(key.F8)
            win.dispatch_event("on_deactivate"); win.dispatch_pending_events()
            voice.emit("final","Draw a box labeled AfterBlur")
            win.dispatch_event("on_activate"); win.dispatch_pending_events()
        elif count == 7:
            assert ctl.board.revision == 2 and voice.session == 3 and ctl.session is None
            assert not c.capture and c.mic_badge == "MIC OFF"
            press(key.P,key.MOD_SHIFT | key.MOD_COMMAND)
            c.paste_text("Draw a box labeled Final"); press(key.ENTER)
            press(key.F8)
            assert voice.session == 3  # no restart over an edit awaiting visual ACK
        elif count == 8:
            assert ctl.board.revision == 3 and not c.presenting
            c.quit_interaction = True
        count += 1

    run_app(options(["--baseline","--ptt","--size",args.size]), voice=voice,after_frame=observe,hidden=True)
    assert count == 9
    print(json.dumps({"passed":True,"size":args.size,"native_frames_checked":count,
                      "badge_sequence":badges,"final_revision":3,
                      "physical_audio_or_mic":False,"seconds":round(time.monotonic()-started,3)}))


if __name__ == "__main__":
    main()
