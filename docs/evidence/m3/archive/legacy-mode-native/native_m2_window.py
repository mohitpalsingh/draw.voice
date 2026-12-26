"""Real ManimGL clipping/exit regression, no microphone, picker or real desktop reads."""
import argparse
import json
from pathlib import Path
import sys
import time
from unittest.mock import MagicMock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drawvoice.app import options, run_app


class Muted:
    def start(self): raise AssertionError("Never open a speech device")
    def stop(self): pass
    def poll(self): return []


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--size",choices=("1280x720","800x450"),required=True)
    p.add_argument("--images",type=Path)
    a=p.parse_args()
    if a.images: a.images.mkdir(exist_ok=True,parents=True)
    count=0
    original=None
    started=time.monotonic()
    margins={}
    def test(c):
        nonlocal count,original
        import numpy as np
        from AppKit import NSAlertThirdButtonReturn
        from pyglet.window import key
        ctl=c.controller
        def modal(result,via_key):
            alert=MagicMock()
            alert.alloc.return_value.init.return_value.runModal.return_value=result
            with patch("AppKit.NSAlert",alert):
                w=c.window._window
                if via_key: w.dispatch_event("on_key_press",key.Q,key.MOD_COMMAND)
                else: w.dispatch_event("on_close")
                w.dispatch_pending_events()
            assert alert.alloc.call_count==1, "exit did not confirm: someone else consumed it"
        def compare(tag):
            im=c.get_image().convert("RGB")
            if a.images: im.save(a.images/f"{a.size}-{tag}.png")
            cur=np.asarray(im,dtype=np.int16)
            h,w=cur.shape[:2]
            mask=np.ones((h,w),dtype=bool)
            mask[int(79*h/720):int(591*h/720)+1,int(25*w/1280):int(1255*w/1280)+1]=False
            dist=abs(cur-original).max(axis=2)
            different=int((dist[mask]>2).sum())
            margins[tag]=different
            assert different==0, (tag,different,"ink leaked beyond the drawing viewport")
            assert (dist[~mask]>10).sum()>40,"test did not move visible drawing"
        if count==0:
            c.paste_text("Draw a stack of three boxes labeled Workers")
            c.submit()
        elif count==1:
            assert ctl.board.revision==1
            original=np.asarray(c.get_image().convert("RGB"),dtype=np.int16)
            c.change_view(c.view.pan(c.layout,700,0))
        elif count==2:
            compare("right-clip")
            c.change_view(c.view.fit().pan(c.layout,0,300))
        elif count==3:
            compare("bottom-clip")
            modal(0,False)  # abort/unknown != explicit discard
            assert not c.quit_interaction and ctl.board.revision==1
            modal(NSAlertThirdButtonReturn,True)
            assert c.quit_interaction
        count+=1
    run_app(options(["--baseline","--size",a.size]),voice=Muted(),after_frame=test,hidden=True)
    assert count==4
    print(json.dumps({"pass":True,"size":a.size,"margin_changed_pixels":margins,
                      "dirty_window_close":"cancel and explicit discard verified","mic":False,
                      "elapsed_seconds":round(time.monotonic()-started,3)}))


if __name__=="__main__": main()
