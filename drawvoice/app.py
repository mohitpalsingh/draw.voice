"""Voice-first command canvas using native ManimGL. Run with python -m drawvoice.app."""
import argparse
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time
from .board import Board, Rejected
from .planner import LocalPlanner
from .voice import Voice

def main():
    p=argparse.ArgumentParser(description="draw.voice")
    p.add_argument("--baseline",action="store_true",help="Explicit rule-based command baseline, no model.")
    p.add_argument("--model",default=os.environ.get("DRAWVOICE_MODEL"))
    p.add_argument("--npu-python",default=os.environ.get("DRAWVOICE_NPU_PYTHON"))
    p.add_argument("--cache",default=str(Path.home()/ "Library/Caches/draw.voice"))
    p.add_argument("--review-voice",action="store_true",help="Review finalized speech before applying it.")
    p.add_argument("--fixture-png",type=Path,help="Draw a trusted synthetic scene in a hidden window; no model or mic.")
    a=p.parse_args()
    if not (a.baseline or a.fixture_png) and not (a.model and a.npu_python):
        p.error("Set --model and --npu-python or choose --baseline explicitly.")
    planner=None if a.baseline or a.fixture_png else LocalPlanner(a.npu_python,a.model,a.cache)
    board=Board()
    voice=Voice()
    result=queue.Queue()
    temp=tempfile.TemporaryDirectory(prefix="drawvoice-")
    config=Path(temp.name)/"manim.yml"
    config.write_text("directories:\n  base: "+json.dumps(temp.name)+"\n  cache: "+json.dumps(temp.name+"/glyphs")+"\n")
    sys.argv=["manimgl","--config_file",str(config)]
    import moderngl_window.context.pyglet.window as backend
    if a.fixture_png:
        Original=backend.PygletWrapper
        class Hidden(Original):
            def __init__(self,*args,**kwargs):
                kwargs["visible"]=False
                super().__init__(*args,**kwargs)
                if self.visible:raise RuntimeError("Test window is not hidden.")
        backend.PygletWrapper=Hidden
    import numpy as np
    from manimlib import Scene, VGroup, Text, Line
    from manimlib.window import Window
    from pyglet.window import key
    from .render import scene_group
    from .baseline import propose as baseline

    class Canvas(Scene):
        default_camera_config={"background_color":"#10141C","fps":30}
        def __str__(self):return "draw.voice"
        def setup(self):
            self.drawn=VGroup(); self.chrome=VGroup(); self.seen=-1
            self.draft="";self.status="Control-V to speak or type a drawing command."
            self.busy=False; self.listening=False; self.ticket=0;self.chrome_key=None
            self.focused=True
            self.window._window.push_handlers(on_text=self.on_text,on_deactivate=self.on_deactivate,on_activate=self.on_activate)
        def construct(self):
            if a.fixture_png:
                board.apply({"revision":0,"ops":[
                    {"op":"add","id":"ram","kind":"box","label":"RAM"},
                    {"op":"add","id":"cpu","kind":"box","label":"CPU","anchor":"ram","direction":"up"},
                    {"op":"connect","id":"bus","from":"ram","to":"cpu","heads":"both","label":"Memory bus"}]})
                self.refresh()
                self.update_frame(0,force_draw=True)
                self.camera.get_image().save(a.fixture_png)
                self.quit_interaction=True
        def interact(self):
            if a.fixture_png:return
            while not self.quit_interaction and not self.window.is_closing:
                self.window._window.dispatch_events()
                if self.quit_interaction or self.window.is_closing:break
                self.refresh()
                self.update_frame(0,force_draw=True)
                time.sleep(1/30)
        def on_text(self,value):
            if self.focused and not self.busy and not self.listening and value.isprintable():
                self.draft=(self.draft+value)[:500]
        def on_deactivate(self):
            if self.listening:
                voice.stop();self.listening=False;self.status="Listening stopped."
            self.focused=False
        def on_activate(self):self.focused=True
        def submit(self):
            cmd=self.draft.strip()
            if not cmd or self.busy:return
            if cmd.lower() in ("undo","undo that"):
                self.status="Undone." if board.undo() else "Nothing to undo."
                self.draft="";return
            self.busy=True; self.ticket+=1;t=self.ticket;context=board.context()
            self.status="Interpreting command locally..."
            def work():
                try:r=planner.propose(cmd,context) if planner else baseline(cmd,context);result.put((t,r,None))
                except Exception as e:result.put((t,None,str(e)[:170]))
            threading.Thread(target=work,daemon=True).start()
        def on_key_press(self,symbol,modifiers):
            if symbol==key.ESCAPE:
                voice.stop();self.listening=False
                if self.busy:self.ticket+=1;self.busy=False
                self.draft="";self.status="Cancelled. Board retained."
                return
            if symbol==key.V and modifiers&key.MOD_CTRL:
                if self.busy:return
                if self.listening:voice.stop();self.listening=False;self.status="Listening stopped."
                else:
                    self.draft="";self.listening=True;self.status="Preparing local microphone..."
                    try:voice.start()
                    except Exception as e:self.listening=False;self.status=str(e)
                return
            if self.busy or self.listening:return
            if symbol in (key.ENTER,getattr(key,"NUM_ENTER",None)):self.submit()
            elif symbol==key.BACKSPACE:self.draft=self.draft[:-1]
            elif symbol==key.Z and modifiers&key.MOD_COMMAND:
                self.status="Undone." if board.undo() else "Nothing to undo."
            elif symbol==key.V and modifiers&key.MOD_COMMAND:
                try:
                    from AppKit import NSPasteboard, NSPasteboardTypeString
                    v=NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)
                    if v:self.draft=(self.draft+" ".join(str(v).split()))[:500]
                except Exception:self.status="Clipboard unavailable."
        def refresh(self):
            for event,value in voice.poll():
                if event=="partial":self.draft=value[:500];self.status="Listening..."
                if event=="final":
                    self.draft=value[:500];self.listening=False;voice.stop()
                    if a.review_voice:self.status="Review transcript, then press Return."
                    else:self.submit()
                if event=="error":self.listening=False;voice.stop();self.status=value[:170]
            while not result.empty():
                t,r,err=result.get_nowait()
                if t!=self.ticket:continue
                self.busy=False
                if err:self.status=err
                else:
                    try:
                        self.status=board.apply(r)
                        self.draft=""
                    except (Rejected,TypeError,KeyError) as e:self.status=str(e)
            if board.revision!=self.seen:
                self.remove(self.drawn)
                self.drawn=scene_group(board);self.add(self.drawn);self.seen=board.revision
            sig=(self.status,self.draft,self.busy,self.listening)
            if sig!=self.chrome_key:
                self.remove(self.chrome)
                def txt(s,x,y,size=22,width=13.3,color="#A3A7AD"):
                    t=Text(s,font="Arial",font_size=size,disable_ligatures=True).set_color(color)
                    if t.get_width()>width:t.set_width(width)
                    t.move_to(np.array([x,y,0.]));return t
                g=VGroup(txt("draw.voice",-5.45,3.54,30,2.5,"#EDEFF4"),
                    txt("RULE BASELINE" if a.baseline else "LOCAL ANE • GEMMA E2B",4.7,3.54,20,4.1),
                    Line(np.array([-6.8,-2.8,0]),np.array([6.8,-2.8,0]),stroke_color="#364152",stroke_width=1),
                    txt(self.draft or "Type a command  |  Control-V: speak",0,-3.02,25,13.3,"#EDEFF4"),
                    txt(self.status or "Ready",0,-3.45,18,13.3),
                    txt("Return: apply   •   Cmd-Z: undo   •   Esc: cancel",0,-3.77,17,13.3))
                self.chrome=g;self.add(g);self.chrome_key=sig
    w=None
    try:
        w=Window(size=(1200,675),position_string="OO",monitor_index=0)
        canvas=Canvas(window=w,skip_animations=False,camera_config={"resolution":(1200,675)})
        canvas.run()
    finally:
        voice.stop()
        if planner:planner.close()
        if w:
            try:w.destroy()
            except Exception:pass
        temp.cleanup()

if __name__=="__main__":main()
