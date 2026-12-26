"""UI-thread state machine. A board revision is published only after a native frame."""
from collections import deque
from dataclasses import dataclass, replace
from time import monotonic
import re
from .baseline import interpret, SPOKEN_ID_NUMBERS
from .board import Board, Rejected

MAX_CHARS = 500
CLEAR = {"clear", "clear canvas", "clear the canvas", "clear board", "clear the board"}
CONFIRM_CLEAR = {"confirm clear", "confirm clear canvas", "confirm clear the canvas"}
CONFIRM = CONFIRM_CLEAR | {"confirm delete"}
CONFIRM_SECONDS = 30
RESUME_HINT = ' Say “resume listening” to retry.'


@dataclass(frozen=True)
class DestructiveRequest:
    action: str
    target: str | None
    source: str
    session: int | None
    revision: int
    deadline: float


def control_text(text):
    return " ".join(text.strip().rstrip(".!?").casefold().split())


@dataclass(frozen=True)
class Turn:
    text: str
    source: str
    session: int | None
    turn: int = 0


@dataclass(frozen=True)
class ChoiceRequest:
    turn: Turn
    revision: int
    ids: tuple
    answers: tuple
    deadline: float
    direct_deletes: bool = False


def choice_number(text):
    """Exact selection controls, never grab a number embedded in drawing prose."""
    words = control_text(text).replace("-", " ")
    match = re.fullmatch(r"(?:choose |pick )?(?:option |number )?([a-z ]+|[0-9]{1,2})", words)
    if not match:
        return None
    value = match[1]
    return int(value) if value.isdecimal() else SPOKEN_ID_NUMBERS.get(value)


class Controller:
    def __init__(self, board=None, *, review_voice=False, clock=monotonic):
        self.clock = clock
        self.selected = None
        self._released_session = None
        self._choice = None
        self._answers = ()
        self._replacing = False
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
        self._released_session = None
        discarded = self._pending_discard()
        self.session = None
        self.last_final = 0
        self.partial = ""
        self.last_transcript = ""
        self.active = self.staged = self.review = self.clear_request = None
        self._choice, self._answers, self._replacing = None, (), False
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

    def end_capture(self, session):
        """Clean PTT release after terminal final delivery, not cancellation."""
        if session is None or self.session != session:
            return False
        self.session = None
        self._released_session = session
        self.partial = ""
        self.speech_paused = False
        if self.clear_request and self.clear_request.source == "voice" and self.clear_request.session == session:
            self.clear_request = replace(self.clear_request, source="typed", session=None)
            self.phase = "review"
            self._notice(f"Mic off. Type “confirm {self.clear_request.action}” to confirm that edit.")
        elif self.phase == "review":
            # Keep the original refusal visible, but never advise speaking after key-up.
            self.status = self.status.replace(RESUME_HINT, " Type a correction or start a new recording.")
        elif self.phase != "error" and not (self.active or self.pending or self.review or self._choice):
            self.phase = "ready"
            self._notice("Mic off. Ready.")
        return True

    def _context(self):
        ctx = self.board.context()
        if self.selected in self.board.nodes or self.selected in self.board.edges:
            ctx["selected"] = self.selected
        return ctx

    @property
    def choice_ids(self):
        request = self._choice
        if request and request.revision == self.board.revision and self.clock() < request.deadline:
            return request.ids
        return ()

    def select(self, object_id):
        if self.active or self.pending or self.review:
            self._notice("Finish the current command before selecting.")
            return False
        if object_id is not None and object_id not in self.board.nodes and object_id not in self.board.edges:
            return False
        if object_id is not None and self._choice:
            if not self.choice_ids:
                self._failure("That choice expired or the board changed. Repeat the command.")
                return False
            if object_id in self.choice_ids:
                return self.choose(self.choice_ids.index(object_id) + 1)
            self._notice("Click one of the numbered choices, or cancel.")
            return False
        self._choice = self.clear_request = None
        self.selected = object_id
        self._notice(f"Selected {object_id}." if object_id else "Selection cleared.")
        return True

    def choose(self, number):
        request = self._choice
        if not request or self.active or self.pending or self.review:
            return False
        ids = self.choice_ids
        if not ids:
            self._failure("That choice expired or the board changed. Repeat the command.")
            return False
        if type(number) is not int or not 1 <= number <= len(ids):
            self._notice(f"Choose a number from 1 to {len(ids)}, or click a numbered object.")
            return False
        self._choice = None
        self._answers = request.answers + ((ids, ids[number-1]),)
        self._serial += 1
        token = self._generation, self._serial
        self.active = (token, request.turn)
        self.phase = "applying"
        # This is resolution of the original request, not a fresh model invocation.
        answer, _ = interpret(request.turn.text, self._context(), self._answers)
        self.resolved(token, answer)
        return True

    def _confirm_numbered_delete(self, number, source, session):
        """Combine choice and explicit consent only for the advertised delete targets."""
        choice = self._choice
        if not choice or not choice.direct_deletes or not self.choice_ids:
            self._failure("No matching numbered delete to confirm.")
            return False
        owner = (choice.turn.source, choice.turn.session)
        if owner == ("voice", self._released_session) and self.session is None:
            owner = ("typed", None)
        if owner != (source, session):
            self._failure("Use the input that requested this deletion. Board retained.")
            return False
        if not self.choose(number):
            return False
        request = self.clear_request
        if request is None or request.action != "delete" or request.target != choice.ids[number-1]:
            self._failure("The delete target changed. Repeat the request.")
            return False
        self._start(Turn("confirm delete", source, session))
        return True

    def stage_host(self, candidate, message="Applied.", *, replacing=False):
        """Stage a UI-authored drag/open under the same native frame ACK as speech."""
        if self.active or self.pending or self.review or candidate is None:
            return False
        origin, rev = getattr(candidate, "_staged_by", (None, None))
        if origin is not self.board or rev != self.board.revision:
            self._notice("Board changed. Repeat the operation.")
            return False
        self._choice = self.clear_request = None
        self._replacing = replacing
        self._serial += 1
        token = self._generation, self._serial
        self.active = (token, Turn("", "host", None))
        self.staged = token, candidate, message
        self.phase = "applying"
        return True

    def receive(self, event):
        if self.session is None or event.session != self.session:
            return
        if event.kind == "capture_stopped":
            self.partial = ""
            if not self.active and not self.review and self.phase not in {"error", "review"}:
                self.phase, self.status = "processing", "Microphone stopped; finishing the local transcript."
            return
        if event.kind == "ptt_done":
            self.end_capture(event.session)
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
            self._choice = self.clear_request = None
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
        if self._choice:
            confirm_delete = ctl.startswith("confirm delete ")
            number = choice_number(ctl.removeprefix("confirm delete ") if confirm_delete else ctl)
            if number is not None:
                if source == "voice" and self.review_voice:
                    # Even a number captured by speech must go through transcript review.
                    if self.review or self.pending or self.active:
                        return False
                    self.review = Turn(text, source, self.session, turn)
                    self.phase = "review"
                    self._notice("Review the numbered choice, then press Return.")
                    return True
                if confirm_delete:
                    return self._confirm_numbered_delete(number, source, self.session if source == "voice" else None)
                return self.choose(number)
            if ctl in {"resume listening", "undo", "undo that", "redo", "redo that"} or source == "typed":
                self._choice = None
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
            if ctl not in {"undo", "undo that", "redo", "redo that"} | CONFIRM:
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
        if self._choice:
            ctl = control_text(text)
            confirm_delete = ctl.startswith("confirm delete ")
            number = choice_number(ctl.removeprefix("confirm delete ") if confirm_delete else ctl)
            if number is not None:
                if confirm_delete:
                    self._confirm_numbered_delete(number, turn.source, turn.session)
                else:
                    self.choose(number)
                return None
            self._choice = None
        return self._start(Turn(text.strip(), turn.source, turn.session, turn.turn))

    def _start(self, turn):
        self._answers = ()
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
        if ctl in {"undo", "undo that", "redo", "redo that"}:
            self.clear_request = None
            redo = ctl.startswith("redo")
            candidate = self.board.stage_redo() if redo else self.board.stage_undo()
            if candidate is None:
                self._failure("Nothing to redo." if redo else "Nothing to undo.")
            else:
                self.staged = (token, candidate, "Redone." if redo else "Undone.")
            return None
        if ctl in CONFIRM:
            request, self.clear_request = self.clear_request, None
            action = "clear" if ctl in CONFIRM_CLEAR else "delete"
            if (request is None or request.action != action or request.source != turn.source
                    or request.session != turn.session or request.revision != self.board.revision
                    or self.clock() >= request.deadline):
                self._failure(f"No matching {action} to confirm. Repeat the intended command.")
            else:
                op = {"op": action}
                if request.target is not None:
                    op["id"] = request.target
                self._stage(token, {"revision": self.board.revision, "ops": [op]})
            return None
        self.clear_request = None
        if ctl in CLEAR:
            self._ask_destructive(turn, "clear")
            return None
        return token, turn.text, self._context()

    def _ask_destructive(self, turn, action, target=None):
        if target is None:
            impact = f"Clear all {len(self.board.nodes)} nodes and {len(self.board.edges)} edges?"
        else:
            obj = (self.board.nodes | self.board.edges)[target]
            incident = sum(target in (e["from"], e["to"]) for e in self.board.edges.values())
            impact = f'Delete "{obj["label"][:16]}" ({target})'
            impact += f" and {incident} incident edge{'s' if incident != 1 else ''}?" if incident else "?"
        self._failure(f'{impact} Use “confirm {action}” within {CONFIRM_SECONDS}s.', advise=False)
        source, session = turn.source, turn.session
        if source == "voice" and self.session is None and session == self._released_session:
            # PTT can finish before its transcript is resolved. Only a typed
            # confirmation is then eligible; later voice sessions cannot confirm it.
            source, session = "typed", None
            self._notice(f'{impact} Mic off. Type “confirm {action}” within {CONFIRM_SECONDS}s.')
        self.clear_request = DestructiveRequest(action, target, source, session,
                                                self.board.revision, self.clock() + CONFIRM_SECONDS)

    def resolved(self, token, doc=None, error=None):
        if not self.active or self.active[0] != token:
            return
        if error:
            self._failure(str(error))
            return
        if not isinstance(doc, dict):
            self._failure("Invalid drawing response.")
            return
        turn, answers = self.active[1], self._answers
        trusted, ids = interpret(turn.text, self._context(), answers)
        if ids:
            # Even a confident model cannot silently pick a duplicate.
            self._failure(trusted["message"], advise=False)
            if all(i in self.board.nodes or i in self.board.edges for i in ids):
                # For a short list of direct delete targets disclose impact up front.
                # A plain number is still just a choice, not consent. A choice for an
                # endpoint of an edge, for instance, must not pre-authorize edge deletion.
                direct = (len(ids) <= 3 and control_text(turn.text).partition(" ")[0] in {"delete", "remove"}
                          and all(interpret(turn.text, self._context(), answers + ((ids, i),))[0] ==
                                  {"revision": self.board.revision, "ops": [{"op": "delete", "id": i}]}
                                  for i in ids))
                self._choice = ChoiceRequest(turn, self.board.revision, ids, answers,
                                             self.clock() + CONFIRM_SECONDS, direct)
                if direct:
                    def impact(i):
                        total = sum(i in (e["from"],e["to"]) for e in self.board.edges.values())
                        return f"{i} (+{total} edge{'s' if total != 1 else ''})" if total else i
                    legend = ", ".join(f"{n}: {impact(i)}" for n,i in enumerate(ids, 1))
                    self._notice(f"Delete which? {legend}. Use “confirm delete” and its number.")
            else:
                self._notice("Ambiguity inside a compound: split the command, then choose the target.")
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
        if isinstance(ops, list) and any(isinstance(op, dict) and op.get("op") == "delete" for op in ops):
            # An interpreter cannot authorize a delete, choose a different target or
            # smuggle one into a compound. Re-resolve the exact words on this revision.
            turn = self.active[1]
            if (len(ops) != 1 or control_text(turn.text).split(" ", 1)[0] not in {"delete", "remove"}
                    or trusted != doc):
                self._failure("Use a separate explicit delete command naming the target.")
            else:
                self._ask_destructive(turn, "delete", ops[0]["id"])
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
        if self._replacing or (self.selected not in self.board.nodes and self.selected not in self.board.edges):
            self.selected = None
        self._replacing = False
        self.staged = self.active = None
        self.phase = "listening" if self.session is not None else "ready"
        if not self.overload and not self.rejected_input:
            self.speech_paused = False
        elif self.speech_paused:
            self.phase = "review"
        self._notice(message)
        return True

    def _failure(self, message, *, advise=True):
        self._choice, self._answers, self._replacing = None, (), False
        self.active = self.staged = self.review = self.clear_request = None
        self.phase = "review"
        self.speech_paused = self.session is not None
        discarded = self._pending_discard()
        advice = RESUME_HINT if advise and self.speech_paused and len(message) < 115 else ""
        self._notice(message + discarded + advice)
