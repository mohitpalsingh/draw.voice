"""Hidden production ManimGL window, synthetic speech and controlled model replies."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from native_d_model_first import FixtureWorker
from native_draw_fixtures import SyntheticMic


def run(size):
    voice, worker = SyntheticMic(), FixtureWorker()
    checks=[]
    start=time.monotonic()

    def scenario(canvas):
        from pyglet.window import key, mouse
        ctl=canvas.controller
        def until(predicate):
            deadline=time.monotonic()+8
            while not predicate():
                assert time.monotonic()<deadline,(checks,ctl.status,worker.calls)
                yield
        def typed(text):
            canvas.paste_text(text)
            canvas.window._window.dispatch_event("on_key_press",key.ENTER,0)
            canvas.window._window.dispatch_pending_events()
        def click(name):
            l,r,b,t=canvas.buttons[name]
            canvas.on_mouse_press(((l+r)/2,(b+t)/2,0),mouse.LEFT,0)
        def pixels():
            return hashlib.sha256(canvas.get_image().convert("RGB").tobytes()).hexdigest()
        yield from until(lambda:worker.ready)
        yield
        previous=pixels()
        worker.reply=json.dumps({"v":"plan","ops":["BOX @","BOX @","CONNECT $1 -> $2"]})
        typed("Draw two unnamed boxes and connect the first to the second")
        yield from until(lambda:ctl.board.revision==1 and canvas.inflight is None)
        assert [n["label"] for n in ctl.board.nodes.values()]==["Box","Box 1"]
        assert ctl.board.edges["e1"]["label"]=="Arrow"
        assert len(ctl.board.history)==1 and pixels()!=previous
        checks.append("typed unnamed batch, one acknowledged native frame")
        click("mic");voice.emit("ready",0)
        yield from until(lambda:canvas.mic_badge=="MIC ON")
        worker.reply=json.dumps({"v":"plan","ops":["RENAME Arrow : Jobs"]})
        voice.emit("final",1,"Rename Arrow to Jobs")
        yield from until(lambda:ctl.board.revision==2 and canvas.inflight is None)
        assert ctl.board.edges["e1"]["label"]=="Jobs"
        assert (ctl.board.edges["e1"]["from"],ctl.board.edges["e1"]["to"])==("n1","n2")
        checks.append("injected final renames same edge")
        typed("undo")
        yield from until(lambda:ctl.board.revision==3)
        assert ctl.board.edges["e1"]["label"]=="Arrow"
        checks.append("native undo restores label")
        before=ctl.board.snapshot()
        worker.release.clear()
        count=len(worker.calls)
        worker.reply=json.dumps({"v":"plan","ops":["BOX @"]})
        typed("Draw a box")
        yield from until(lambda:len(worker.calls)>count)
        click("stop");worker.release.set()
        yield from until(lambda:canvas.inflight is None)
        assert ctl.board.snapshot()==before and canvas.mic_badge=="MIC OFF"
        checks.append("Stop blocks late default allocation")

    steps=None
    def drive(canvas):
        nonlocal steps
        if steps is None:steps=scenario(canvas)
        assert time.monotonic()-start<55,(checks,canvas.controller.status)
        try:next(steps)
        except StopIteration:canvas.quit_interaction=True
    run_app(options(["--size",size]),voice=voice,planner=worker,after_frame=drive,hidden=True)
    assert len(checks)==4
    print(json.dumps({"passed":True,"size":size,"checks":checks,"physical_mic":False,"real_model":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--size",choices=("800x450","1280x720"),required=True)
    run(p.parse_args().size)
