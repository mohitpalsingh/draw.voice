"""Explicit on-device sessions. No capture on import/init and no transcript logging."""
from collections import deque
from dataclasses import dataclass
from pathlib import Path
import json
import subprocess
import threading

HELPER = Path(__file__).resolve().parents[1] / "build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech"


@dataclass(frozen=True)
class VoiceEvent:
    session: int
    kind: str
    turn: int = 0
    text: str = ""


class Voice:
    """Bridge a single explicit consent/capture generation to a bounded mailbox."""
    def __init__(self, helper=HELPER, popen=subprocess.Popen):
        self.helper = Path(helper)
        self._popen = popen
        self._lock = threading.Lock()
        self._events = deque()
        self._proc = None
        self._generation = 0

    def start(self):
        self.stop()
        if not self.helper.is_file():
            raise RuntimeError("Voice helper missing. Run scripts/build-voice.sh, or type.")
        with self._lock:
            session = self._generation
        threading.Thread(target=self._run, args=(session,), daemon=True).start()
        return session

    def stop(self):
        with self._lock:
            self._generation += 1
            proc, self._proc = self._proc, None
            self._events.clear()
        # Do not block the UI on TCC or a helper waiting for an Apple callback.
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass

    def poll(self):
        with self._lock:
            result = tuple(self._events)
            self._events.clear()
        return result

    def _emit(self, event):
        with self._lock:
            if event.session != self._generation:
                return False
            if (event.kind == "partial" and self._events and
                    (self._events[-1].kind, self._events[-1].turn) == ("partial", event.turn)):
                self._events.pop()
            if len(self._events) >= 32:
                self._events.clear()
                self._events.append(VoiceEvent(event.session, "error", text=
                    "Voice input overflow; listening stopped. Check the board and repeat unshown commands."))
                return False
            self._events.append(event)
            return True

    def _spawn(self, session, *args):
        with self._lock:
            if session != self._generation:
                return None
            self._proc = self._popen([str(self.helper), *args], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1)
            return self._proc

    def _run(self, session):
        proc = None
        try:
            proc = self._spawn(session, "authorize")
            if proc is None:
                return
            out, _ = proc.communicate(timeout=75)
            auth = json.loads(out)
            if proc.returncode or not auth.get("ready"):
                self._emit(VoiceEvent(session, "error", text=auth.get("message") or
                                      "Local microphone or speech permission unavailable. Type instead."))
                return
            proc = self._spawn(session, "session", str(session), "speakers")
            if proc is None:
                return
            # The native helper already segments speech and assigns monotonically
            # increasing turn IDs. Do NOT stop the process on the first final.
            for line in proc.stdout:
                row = json.loads(line)
                if row.get("stream") != session:
                    continue
                kind = row.get("event")
                turn = row.get("turn", 0)
                if kind == "armed":
                    with self._lock:
                        if session != self._generation:
                            return
                        proc.stdin.write("start\n")
                        proc.stdin.flush()
                    continue
                if kind in {"ready", "utterance", "partial", "error", "turn_error"}:
                    if kind in {"utterance", "partial"} and (type(turn) is not int or turn < 1):
                        raise ValueError("Invalid turn")
                    event = VoiceEvent(session, "final" if kind == "utterance" else kind, turn,
                                       row.get("text", row.get("message", "")))
                    if not self._emit(event) or kind in {"error", "turn_error"}:
                        return
            self._emit(VoiceEvent(session, "error", text=
                                  "Voice helper exited. Listening stopped; type or start a new session."))
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            self._emit(VoiceEvent(session, "error", text=
                                  "Voice helper unavailable. Check local Speech Recognition and microphone permissions, or type."))
        finally:
            if proc is not None:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                except OSError:
                    pass
                for name in ("stdin", "stdout"):
                    stream = getattr(proc, name, None)
                    if stream is not None:
                        stream.close()
                with self._lock:
                    if self._proc is proc:
                        self._proc = None
