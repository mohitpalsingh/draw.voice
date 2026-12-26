"""UI-thread state machine. A board revision is published only after a native frame."""
from collections import deque
from dataclasses import dataclass
from .board import Board, Rejected

MAX_CHARS = 500
CLEAR = {"clear", "clear canvas", "clear the canvas", "clear board", "clear the board"}
CONFIRM = {"confirm clear", "confirm clear canvas", "confirm clear the canvas"}


def control_text(text):
    return " ".join(text.strip().rstrip(".!?").casefold().split())


@dataclass(frozen=True)
class Turn:
    text: str
    source: str
    session: int | None
    turn: int = 0


class Controller:
    def __init__(self, board=None, *, review_voice=False):
        self.board = board if board is not None else Board()
        self.review_voice = review_voice
        self.session = None
        self.last_final = 0
        self.partial = ""
        self.last_transcript = ""
        self.pending = deque()
        self.active = None
        self.staged = None
        self.review = None
        self.clear_request = None
        self._generation = 0
        self._serial = 0
        self.phase = "ready"
        self.status = "Ready. Type a command or enable the microphone."
        self.overload = False
        self.rejected_input = None
        self.speech_paused = False
        self.request_export = False

    def _pending_discard(self):
        count = len(self.pending)
        self.pending.clear()
        return f" Repeat {count} queued command{'s' if count != 1 else ''}." if count else ""

    def cancel(self, reason="Cancelled; listening stopped.", *, error=False):
        self._generation += 1
        discarded = self._pending_discard()
        self.session = None
        self.last_final = 0
        self.partial = ""
        self.last_transcript = ""
        self.active = self.staged = self.review = self.clear_request = None
        self.overload = False
        self.rejected_input = None
        self.speech_paused = False
        self.request_export = False
        self.phase = "error" if error else "ready"
        self.status = reason + discarded

    def _notice(self, text):
        self.status = text
        if self.overload:
            self.status += " Input queue was full; repeat the unaccepted command."
        elif self.rejected_input and self.rejected_input not in text:
            self.status += " " + self.rejected_input

    def begin(self, session):
        self.cancel()
        self.session = session
        self.phase = "preparing"
        self.status = "Preparing on-device microphone…"

    def receive(self, event):
        if self.session is None or event.session != self.session:
            return
        if event.kind in {"error", "turn_error"}:
            self.cancel((event.text or "Voice unavailable.") + " Listening stopped.", error=True)
            return
        if event.kind == "ready":
            if self.phase == "preparing":
                self.phase = "listening"
                self.status = "Listening on this Mac."
            return
        if type(event.turn) is not int or event.turn <= self.last_final or event.turn < 1:
            return
        if event.kind == "partial":
            if isinstance(event.text, str):
                self.partial = event.text[:MAX_CHARS]
            return
        if event.kind != "final":
            return
        self.last_final = event.turn
        self.partial = ""
        if isinstance(event.text, str) and len(event.text) <= MAX_CHARS:
            self.last_transcript = event.text
        self.submit(event.text, source="voice", turn=event.turn)

    def submit(self, text, *, source="typed", turn=0):
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            # An unacceptable *later* final is not a failure of a previously
            # accepted command that may still be resolving or awaiting a frame.
            self.clear_request = None
            self.rejected_input = "Empty or too long. Repeat a shorter command."
            self.speech_paused = self.session is not None
            if not (self.active or self.review or self.pending):
                self.phase = "review"
            self._notice(self.rejected_input)
            return False
        text = text.strip()
        ctl = control_text(text)
        if ctl in {"cancel", "stop listening"}:
            self.cancel("Cancelled; listening stopped.")
            return True
        if self.clear_request is not None and ctl not in CONFIRM:
            self.clear_request = None
        if source == "voice" and self.speech_paused:
            if ctl == "resume listening":
                if self.active or self.pending or self.review:
                    self._notice("Finish the current commands before resuming.")
                else:
                    self.overload = self.speech_paused = False
                    self.rejected_input = None
                    self.phase, self.status = "listening", "Listening. Repeat the intended command."
                return True
            if ctl not in {"undo", "undo that"} | CONFIRM:
                self._notice('Command not applied. Say “resume listening”, then repeat it, or type the correction.')
                return False
        if len(self.pending) >= 2:
            self.overload = True
            self.speech_paused = self.session is not None
            self._notice("Not accepted.")
            return False
        if self.active is None and not self.pending and self.review is None:
            self.overload = False
            self.rejected_input = None
        self.pending.append(Turn(text, source, self.session if source == "voice" else None, turn))
        return True

    def advance(self):
        """Returns (token, original text, acknowledged context) for one planner call."""
        if self.active or self.review or not self.pending:
            return None
        turn = self.pending.popleft()
        if turn.source == "voice" and self.review_voice:
            self.review = turn
            self.phase = "review"
            self._notice("Review this transcript, then press Return.")
            return None
        return self._start(turn)

    def confirm_review(self, text):
        turn, self.review = self.review, None
        if turn is None:
            return None
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            self._failure("Invalid transcript. Repeat the command.")
            return None
        return self._start(Turn(text.strip(), turn.source, turn.session, turn.turn))

    def _start(self, turn):
        self._serial += 1
        token = (self._generation, self._serial)
        self.active = (token, turn)
        self.phase = "applying"
        self._notice("Applying drawing command…")
        ctl = control_text(turn.text)
        if ctl in {"stop listening", "cancel"}:
            self.cancel()
            return None
        if ctl in {"export", "export svg"}:
            self.clear_request = self.active = None
            self.request_export = True
            self.phase = "listening" if self.session is not None else "ready"
            return None
        if ctl in {"undo", "undo that"}:
            self.clear_request = None
            candidate = self.board.stage_undo()
            if candidate is None:
                self._failure("Nothing to undo.")
            else:
                self.staged = (token, candidate, "Undone.")
            return None
        if ctl in CONFIRM:
            expected = (turn.session, self.board.revision)
            if self.clear_request is None or self.clear_request != expected:
                self._failure("No matching clear to confirm.")
            else:
                self.clear_request = None
                self._stage(token, {"revision": self.board.revision, "ops": [{"op": "clear"}]})
            return None
        self.clear_request = None
        if ctl in CLEAR:
            if turn.source == "voice":
                self._failure('Say “confirm clear” to clear the board.')
                self.clear_request = (turn.session, self.board.revision)
            else:
                self._stage(token, {"revision": self.board.revision, "ops": [{"op": "clear"}]})
            return None
        return token, turn.text, self.board.context()

    def resolved(self, token, doc=None, error=None):
        if not self.active or self.active[0] != token:
            return
        if error:
            self._failure(str(error))
            return
        if not isinstance(doc, dict):
            self._failure("Invalid drawing response.")
            return
        if doc.get("status") == "clarify":
            try:
                message = self.board.apply(doc)  # clarify is validated but has no graph effects
            except (ValueError, TypeError, KeyError):
                message = "Repeat the command and name the target."
            self._failure(message)
            return
        # Clear is an exact host control. A model/compound can never smuggle it in.
        ops = doc.get("ops")
        if isinstance(ops, list) and any(isinstance(op, dict) and op.get("op") == "clear" for op in ops):
            self._failure("Use a separate explicit clear command.")
            return
        self._stage(token, doc)

    def _stage(self, token, doc):
        try:
            candidate = self.board.stage(doc)
        except (ValueError, TypeError, KeyError) as exc:
            self._failure(str(exc))
            return
        self.staged = token, candidate, "Applied."

    def ack(self, token, *, error=None):
        if not self.staged or self.staged[0] != token:
            return False
        if error:
            self._failure(f"Board retained. {error}")
            return False
        _, candidate, message = self.staged
        try:
            self.board.ack(candidate)
        except Rejected as exc:
            self._failure(str(exc))
            return False
        self.staged = self.active = None
        self.phase = "listening" if self.session is not None else "ready"
        if not self.overload and not self.rejected_input:
            self.speech_paused = False
        elif self.speech_paused:
            self.phase = "review"
        self._notice(message)
        return True

    def _failure(self, message):
        self.active = self.staged = self.review = self.clear_request = None
        self.phase = "review"
        self.speech_paused = self.session is not None
        discarded = self._pending_discard()
        advice = ' Say “resume listening” to retry.' if self.speech_paused and len(message) < 115 else ""
        self._notice(message + discarded + advice)
