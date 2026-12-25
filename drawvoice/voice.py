"""Explicit one-utterance local ASR, without audio storage or automatic dispatch."""
from pathlib import Path
import subprocess
import threading
import json
import queue

HELPER=Path(__file__).resolve().parents[1]/"build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech"

class Voice:
    def __init__(self):
        self.proc=None
        self.events=queue.Queue()
        self.generation=0
    def start(self):
        self.stop()
        if not HELPER.is_file(): raise RuntimeError("Run scripts/build-voice.sh before using voice.")
        self.generation+=1
        gen=self.generation
        def worker():
            try:
                # Permission prompts occur after the explicit Voice action only.
                auth=subprocess.run([str(HELPER),"authorize"],capture_output=True,text=True,timeout=90)
                if gen!=self.generation: return
                if auth.returncode or not json.loads(auth.stdout).get("ready"):
                    self.events.put((gen,"error","Local microphone or speech permission unavailable.")); return
                proc=subprocess.Popen([str(HELPER),"session",str(gen),"speakers"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                if gen!=self.generation:
                    proc.terminate(); proc.wait(); return
                self.proc=proc
                for line in proc.stdout:
                    r=json.loads(line); event=r.get("event")
                    if event=="armed":
                        proc.stdin.write("start\n"); proc.stdin.flush()
                    elif event=="utterance":
                        self.events.put((gen,"final",r.get("text","")))
                        break
                    elif event=="partial":self.events.put((gen,"partial",r.get("text","")))
                    elif event in ("error","turn_error"):
                        self.events.put((gen,"error",r.get("message","Voice unavailable"))); break
                if proc.poll() is None: proc.terminate()
                proc.wait()
            except Exception as e:
                self.events.put((gen,"error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def stop(self):
        self.generation+=1
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc=None
    def poll(self):
        while True:
            try: gen,event,value=self.events.get_nowait()
            except queue.Empty: return
            if gen==self.generation: yield event,value
