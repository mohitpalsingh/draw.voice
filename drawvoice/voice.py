"""Explicit on-device sessions. No capture on import/init and no transcript logging."""
from collections import deque
from dataclasses import dataclass
from pathlib import Path
import json
import subprocess
import threading

HELPER = Path(__file__).resolve().parents[1] / "build/draw.voice Speech.app/Contents/MacOS/DrawVoiceSpeech"

# Only these turn-local outcomes can leave the already-authorized continuous
# helper running. A session-level error with the same code is always fatal.
_DROPPABLE_TURN_CODES = frozenset({"no_speech", "no_final", "early_endpoint", "turn_too_long"})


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
        self._ptt = None
        self._armed = self._released = self._capture_stopped = False

    def start(self):
        return self._start(False)

    def start_ptt(self):
        """Explicit press; a PTT generation accepts at most one release/final."""
        return self._start(True)

    def _start(self, ptt):
        self.stop()
        if not self.helper.is_file():
            raise RuntimeError("Voice helper missing. Run scripts/build-voice.sh, or type.")
        with self._lock:
            session = self._generation
            self._ptt = session if ptt else None
            self._armed = self._released = self._capture_stopped = False
        threading.Thread(target=self._run, args=(session, ptt), daemon=True).start()
        return session

    def release_ptt(self, session):
        """Stop capture, not the already captured turn. Never submits a partial."""
        with self._lock:
            if session != self._ptt or session != self._generation or self._released:
                return False
            self._released = True
            proc = self._proc
            if not self._armed:
                # Permission or helper startup still pending. Fence that worker
                # before releasing the lock so it cannot subsequently open the mic.
                self._generation += 1
                self._ptt = None
                self._events.clear()
                self._events.extend((VoiceEvent(session,"capture_stopped"), VoiceEvent(session,"ptt_done")))
                self._terminate(proc)
                return True
            try:
                proc.stdin.write("finish\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                # The worker owns actual termination/reaping and reports failure.
                pass
        # Fail closed if either device shutdown or final recognition stalls.
        for delay, capture_only in ((.20, True), (4.0, False)):
            timer = threading.Timer(delay, self._ptt_watchdog, args=(session, proc, capture_only))
            timer.daemon = True
            timer.start()
        return True

    def _ptt_watchdog(self, session, proc, capture_only):
        with self._lock:
            if (session != self._generation or self._ptt != session or proc is not self._proc
                    or (capture_only and self._capture_stopped) or proc.poll() is not None):
                return
            try:
                proc.kill()  # fallback for an unresponsive helper; no partial delivery
            except ProcessLookupError:
                pass

    @staticmethod
    def _terminate(proc):
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
        except ProcessLookupError:
            return

        def finish():
            try:
                proc.wait(timeout=.15)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
        # Do not block the UI thread if Apple is slow during authorization or
        # shutdown. Hard Escape never waits for an utterance or promotes a draft.
        threading.Thread(target=finish, daemon=True).start()

    def stop(self):
        with self._lock:
            self._generation += 1
            self._ptt = None
            proc, self._proc = self._proc, None
            self._events.clear()
        self._terminate(proc)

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

    def _run(self, session, ptt=False):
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
            proc = self._spawn(session, "session", str(session), "ptt" if ptt else "speakers")
            if proc is None:
                return
            # The native helper already segments speech and assigns monotonically
            # increasing turn IDs. Do NOT stop the process on the first final.
            finalized = False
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
                        self._armed = True
                        proc.stdin.write("start\n")
                        proc.stdin.flush()
                    continue
                if ptt and kind == "capture_stopped":
                    with self._lock:
                        if session != self._generation:
                            return
                        if not self._released:
                            raise ValueError("Capture stopped before key release")
                        if self._capture_stopped:
                            continue
                        self._capture_stopped = True
                    if not self._emit(VoiceEvent(session, "capture_stopped")):
                        return
                    continue
                if ptt and kind == "utterance":
                    if not self._capture_stopped or type(turn) is not int or turn != 1:
                        raise ValueError("Premature PTT final")
                    if finalized:
                        continue
                    finalized = True
                if ptt and kind == "ptt_done":
                    if not self._capture_stopped:
                        raise ValueError("Unacknowledged capture shutdown")
                    self._emit(VoiceEvent(session, "ptt_done"))
                    return
                if kind == "idle" and not ptt:
                    if type(turn) is not int or turn < 1:
                        raise ValueError("Invalid idle turn")
                    if not self._emit(VoiceEvent(session, "turn_dropped", turn, "No command heard.")):
                        return
                    continue
                if kind in {"ready", "utterance", "partial", "error", "turn_error"}:
                    if kind in {"utterance", "partial", "turn_error"} and (type(turn) is not int or turn < 1):
                        raise ValueError("Invalid turn")
                    if not ptt and kind == "turn_error" and row.get("code") in _DROPPABLE_TURN_CODES:
                        if not self._emit(VoiceEvent(session, "turn_dropped", turn,
                                                     row.get("message") or "Turn not submitted.")):
                            return
                        continue
                    event = VoiceEvent(session, "final" if kind == "utterance" else kind, turn,
                                       row.get("text", row.get("message", "")))
                    if not self._emit(event) or kind in {"error", "turn_error"}:
                        return
            message = ("Push-to-talk closed without completing the local final. Type or try again."
                       if ptt else "Voice helper exited. Listening stopped; type or start a new session.")
            self._emit(VoiceEvent(session, "error", text=message))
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
