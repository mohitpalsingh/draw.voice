"""Native drag transaction rehearsal on a synthetic graph; no files, audio or microphone."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app
from drawvoice.baseline import propose
from drawvoice.board import Board
from drawvoice.viewport import to_scene


class NoVoice:
    def start(self): raise AssertionError("Microphone must stay closed")
    start_ptt = start
    def stop(self): pass
    def poll(self): return ()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--size', choices=('800x450','1280x720'), default='800x450')
    args = ap.parse_args()
    checks, snaps = [], {}
    started = time.monotonic()

    def observe(c):
        from pyglet.window import key, mouse
        ctl,b = c.controller,c.controller.board
        def enter(text):
            c.paste_text(text)
            c.on_key_press(key.ENTER,0)
        def pt(x,y):
            return to_scene(c.view.from_logical(c.layout,(x,y)))
        def press(x,y):
            c.on_mouse_press(pt(x,y),mouse.LEFT,0)
            assert c.gesture and c.gesture[0] == 'drag', (x,y,c.gesture,ctl.status)
        def drag(x,y):
            c.on_mouse_drag(pt(x,y),(0.,0.,0.),mouse.LEFT,0)
        def release(x,y):
            c.on_mouse_release(pt(x,y),mouse.LEFT,0)
        def pos(i):
            return tuple(b.nodes[i][a] for a in ('x','y'))
        def step(name):
            checks.append(name)
        i=len(checks)
        assert time.monotonic()-started < 40, (i,ctl.status)
        if i==0:
            enter('Draw a box labeled RAM, then a forward arrow to a box labeled CPU.')
            step('typed two-node one-arrow fixture')
        elif i==1:
            assert b.revision==1 and pos('n2')==(1,0)
            snaps['graph']=b.snapshot();snaps['wire']=c.layout.edges['e1'].path
            press(1.1,0.05); drag(1.45,.55)
            assert b.revision==1 and len(b.history)==1
            c.change_view(c.view.pan(c.layout,-28,9))
            release(1.45,.55)
            assert not ctl.staged and not c.gesture and b.snapshot()==snaps['graph']
            step('view change cancels a pending drop')
        elif i==2:
            press(1,0);drag(1.375,.5)
            c.on_deactivate()
            release(1.375,.5)
            c.on_activate()
            assert not ctl.staged and b.snapshot()==snaps['graph'] and not c.gesture
            step('focus loss discards preview without moving anything')
        elif i==3:
            press(1,0);drag(.1,.1);release(.1,.1)
            assert not ctl.staged and b.snapshot()==snaps['graph']
            assert ctl.selected=='n2' and 'not applied' in ctl.status.lower(),ctl.status
            step('collision fails without graph change or lost selection')
        elif i==4:
            press(1.125,.0625);drag(1.625,.5625);release(1.625,.5625)
            assert ctl.staged and pos('n2')==(1,0)
            step('off-center grab stages without jumping the node under the pointer')
        elif i==5:
            assert pos('n2')==(1.5,.5) and b.revision==2
            assert b.edges==snaps['graph']['edges']
            assert c.layout.edges['e1'].path[-1]!=snaps['wire'][-1]
            snaps['moved']=c.layout.edges['e1'].path
            enter('undo')
            step('one visible drop reroutes the same connector exactly once')
        elif i==6:
            assert pos('n2')==(1,0) and c.layout.edges['e1'].path==snaps['wire']
            enter('redo')
            step('undo restores original anchor and connector route')
        elif i==7:
            assert pos('n2')==(1.5,.5) and c.layout.edges['e1'].path==snaps['moved']
            press(1.5,.5)
            loaded=Board()
            loaded.apply(propose('Draw a box labeled Other, then add a box labeled New.',loaded.context()))
            candidate=b.stage_open(loaded)
            assert ctl.stage_host(candidate,'Opened replacement.',replacing=True)
            c.open_pending=candidate
            step('redo restores moved route; open stages with colliding document IDs')
        elif i==8:
            assert b.nodes['n2']['label']=='New' and pos('n2')==(1,0)
            release(1.75,.5)
            assert not ctl.staged and not c.gesture and b.history==[] and b.redo_history==[]
            assert not c.capture
            step('stale drag cannot modify reused node ID in replacement document')
            c.quit_interaction=True

    run_app(options(['--baseline','--size',args.size]),voice=NoVoice(),after_frame=observe,hidden=True)
    assert len(checks)==9
    print(json.dumps(dict(passed=True,checks=checks,size=args.size,seconds=round(time.monotonic()-started,3),
                          physical_input_or_audio=False)))


if __name__=='__main__': main()
