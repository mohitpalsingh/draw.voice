"""UI-thread state machine. A board revision is published only after a native frame."""
from collections import deque
from dataclasses import dataclass, replace
from time import monotonic
from uuid import uuid4
import re
from .baseline import classify, interpret, SPOKEN_ID_NUMBERS, STACK_SIZE
from .board import Board, Rejected

MAX_CHARS = 500
CLEAR = {"clear", "clear canvas", "clear the canvas", "clear board", "clear the board"}
CONFIRM_CLEAR = {"confirm clear", "confirm clear canvas", "confirm clear the canvas"}
CONFIRM = CONFIRM_CLEAR | {"confirm delete", "confirm normalize labels"}
CONFIRM_SECONDS = 30
GEMMA_TIMEOUT_SECONDS = 2.
# Development hard cap including automatic repairs. This is not the
# original M4 latency target, which must still be measured separately.
GEMMA_TRANSACTION_SECONDS = 4.
STOP_LISTENING = {"cancel", "stop", "stop listening", "mic off", "microphone off"}
START_LISTENING = {"start listening", "mic on", "microphone on", "resume listening"}
PTT_RETRY = ' Type a correction or start a new recording.'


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
class LabelQuestion:
    """One unanswered host question. No transcript, model output or editable document."""
    kind: str
    document: str
    revision: int
    selection_generation: int
    generation: int
    serial: int
    source: str
    session: int | None
    voice_turn: int
    deadline: float


@dataclass(frozen=True)
class ExactLabelField:
    question: LabelQuestion
    capture_session: int | None


@dataclass(frozen=True)
class Turn:
    text: str
    source: str
    session: int | None
    turn: int = 0
    original: str | None = None  # preserve untrimmed model input
    label_question: LabelQuestion | None = None
    accepted_at: float | None = None


@dataclass(frozen=True)
class ChoiceRequest:
    turn: Turn
    revision: int
    ids: tuple
    answers: tuple
    deadline: float
    document_id: str
    direct_deletes: bool = False


def choice_number(text):
    """Exact selection controls, never grab a number embedded in drawing prose."""
    words = control_text(text).replace("-", " ")
    ordinal = re.fullmatch(r"(?:choose |pick )?(?:the )?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)(?: one| option| choice)?", words)
    if ordinal:
        return ("first second third fourth fifth sixth seventh eighth ninth tenth".split().index(ordinal[1]) + 1)
    match = re.fullmatch(r"(?:choose |pick )?(?:option |number )?([a-z ]+|[0-9]{1,2})", words)
    if not match:
        return None
    value = match[1]
    return int(value) if value.isdecimal() else SPOKEN_ID_NUMBERS.get(value)


@dataclass(frozen=True)
class InferenceTurn:
    request: object
    turn: Turn
    serial: int
    deadline: float
    turn_deadline: float | None = None


class Controller:
    def __init__(self, board=None, *, review_voice=False, clock=monotonic, whole_turn=False):
        self.clock = clock
        self.whole_turn = whole_turn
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
        self.speech_paused = False  # legacy PTT gate only
        self._ptt = False
        self._voice_gap = None
        self.request_export = False
        self._document_owner = self.board
        self._document_id = uuid4().hex
        self._selection_generation = 0
        self._inference = self._model_stage = None
        self._repair_ready = None
        self._label_question = None
        self._label_field = self._label_field_stage = None
        self.route_reason = None

    def _pending_discard(self):
        count = len(self.pending)
        self.pending.clear()
        return f" Repeat {count} queued command{'s' if count != 1 else ''}." if count else ""

    def cancel(self, reason="Cancelled; listening stopped.", *, error=False):
        self._discard_model()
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
        self.speech_paused = False  # legacy PTT gate only
        self._ptt = False
        self._voice_gap = None
        self.request_export = False
        self.phase = "error" if error else "ready"
        self.status = reason + discarded

    def _notice(self, text):
        self.status = text
        if self.overload:
            self.status += " Input queue was full; repeat the unaccepted command."
        elif self.rejected_input and self.rejected_input not in text:
            self.status += " " + self.rejected_input

    @property
    def can_continue_choice(self):
        c = self._choice
        return bool(c and self.choice_ids and c.turn.source == "voice" and self.session is None
                    and self._released_session is not None and not c.direct_deletes
                    and not re.search(r"\b(?:delete|remove|clear)\b", c.turn.text, re.I))

    def begin(self, session, *, continue_choice=False, ptt=False):
        saved_choice = self._choice if continue_choice and self.can_continue_choice else None
        self.cancel()
        self._choice = saved_choice
        self._ptt = bool(ptt or continue_choice)
        self.session = session
        self.phase = "preparing"
        self.status = "Preparing on-device microphone…"

    def end_capture(self, session):
        """Clean PTT release after terminal final delivery, not cancellation."""
        if session is None or self.session != session:
            return False
        # Never transfer a conversational label slot to a different recording.
        self._label_question = self._label_field = None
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
            if PTT_RETRY not in self.status and not self._choice:
                self.status += PTT_RETRY
        elif self.phase != "error" and not (self.active or self.pending or self.review or self._choice
                                           or self._inference):
            self.phase = "ready"
            self._notice("Mic off. Ready.")
        return True

    @property
    def _continuous(self):
        return self.session is not None and not self._ptt

    def _missed(self, turn):
        """Keep listening. Fence only inferred references after the dropped turn.

        The range handles multiple drops interleaved with at most two already
        accepted commands. A frame for an earlier command cannot lift this fence.
        """
        if self._continuous:
            self._voice_gap = ((turn, turn) if self._voice_gap is None else
                               (min(self._voice_gap[0], turn), max(self._voice_gap[1], turn)))

    def _prompt_superseded(self, turn):
        # Never apply a number/confirmation spoken before the host actually
        # showed its prompt. A buffered fresh command is still its own intent.
        return (turn.source == "voice" and self._continuous and
                (bool(self.pending) or (self._voice_gap is not None and 0 < turn.turn < self._voice_gap[1])))

    def _context(self):
        ctx = self.board.context()
        turn = self.active[1] if self.active else None
        if (turn and turn.source == "voice" and self._continuous and self._voice_gap is not None
                and (not turn.turn or turn.turn > self._voice_gap[0])):
            ctx["explicit_voice_refs"] = True
        if self.selected in self.board.nodes or self.selected in self.board.edges:
            ctx["selected"] = self.selected
        return ctx

    @property
    def choice_ids(self):
        request = self._choice
        if (request and request.document_id == self._document() and request.revision == self.board.revision
                and self.clock() < request.deadline):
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
        if self.selected != object_id:
            self._discard_model()
            self._selection_generation += 1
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
        self._discard_model()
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
            self._ptt = True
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
        if event.kind == "turn_dropped" and self._continuous:
            self.last_final = event.turn  # a late partial/final cannot revive it
            self.partial = self.last_transcript = ""
            self._discard_model()
            self._choice = self.clear_request = None
            self._missed(event.turn)
            if not (self.active or self.review or self.pending):
                self.phase = "listening"
            self._notice("Skipped that utterance. Still listening.")
            return
        if event.kind == "partial":
            if isinstance(event.text, str):
                self.partial = event.text[:MAX_CHARS]
            return
        if event.kind != "final":
            return
        self.last_final = event.turn
        self.partial = ""
        self.last_transcript = (event.text if isinstance(event.text, str) and len(event.text) <= MAX_CHARS
                                else "")
        self.submit(event.text, source="voice", turn=event.turn)

    def submit(self, text, *, source="typed", turn=0):
        # A new final intent invalidates inference immediately, not when the
        # worker next polls. Partial transcripts never pass this boundary.
        # Consume the slot at the final-input boundary, before any early return:
        # even an invalid reply or a local control spends it. No word matching
        # here; Gemma still receives every drawing turn before interpretation.
        accepted_at = self.clock() if self.whole_turn else None
        slot, self._label_question = self._label_question, None
        if self.whole_turn:
            # Keep at most the latest queued final while the owned worker is
            # busy; a newer input revokes the old before it can publish.
            self.pending.clear()
            slot = None  # Only deliberate UI input owns an exact-label slot.
        if slot and not (self._label_current(slot) and slot.serial == self._serial
                         and slot.source == source
                         and (source != "voice" or turn == slot.voice_turn + 1)):
            slot = None
        if self.whole_turn or self._label_field_stage or not isinstance(text, str) or control_text(text) != "apply":
            self._discard_model()
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            # An unacceptable *later* final is not a failure of a previously
            # accepted command that may still be resolving or awaiting a frame.
            self._choice = self.clear_request = None
            self.rejected_input = ("Skipped empty or too long instruction. Still listening."
                                   if self._continuous and source == "voice"
                                   else "Empty or too long. Repeat a shorter command.")
            self.speech_paused = self.session is not None and self._ptt
            if source == "voice":
                self._missed(turn)
            if not (self.active or self.review or self.pending):
                self.phase = "listening" if self._continuous else "review"
            self._notice(self.rejected_input)
            return False
        original = text if text != text.strip() else None
        text = text.strip()
        ctl = control_text(text)
        if ctl == "apply":
            self._notice("There is no pending edit to apply.")
            return False
        if ctl in STOP_LISTENING:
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
            # Any new non-choice intent disarms the old numbered action.
            self._choice = None
        if self.clear_request is not None and ctl not in CONFIRM:
            self.clear_request = None
        if source == "voice" and self._continuous and ctl == "resume listening":
            # Compatibility with older instructions; no re-arming or implicit target.
            self._notice("Already listening.")
            return True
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
                self._notice("Command not applied. Type a correction or start a new recording.")
                return False
        if len(self.pending) >= 2:
            self.overload = True
            if source == "voice":
                self._missed(turn)
            self.speech_paused = self.session is not None and self._ptt
            self._notice("Not accepted.")
            return False
        if self.active is None and not self.pending and self.review is None:
            self.overload = False
            self.rejected_input = None
        self.pending.append(Turn(text, source, self.session if source == "voice" else None,
                                 turn, original, slot, accepted_at))
        return True

    def advance(self):
        """Prepare a finalized turn; the normal drawing path is route()."""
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
        # Review mode has not accepted a drawing yet. The user's editing
        # time ends at explicit Return, which accepts the exact revised turn.
        return self._start(replace(turn, text=text.strip(), original=text if text != text.strip() else None,
                                   accepted_at=self.clock() if self.whole_turn else turn.accepted_at))

    def _start(self, turn):
        self._answers = ()
        self._serial += 1
        token = (self._generation, self._serial)
        self.active = (token, turn)
        self.phase = "applying"
        self._notice("Applying drawing command…")
        ctl = control_text(turn.text)
        if ctl == "apply":
            self._failure("There is no pending edit to apply.", advise=False)
            return None
        if ctl in STOP_LISTENING:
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
        if self.whole_turn and ctl in {"normalize labels", "confirm normalize labels"}:
            request, self.clear_request = self.clear_request, None
            if turn.source != "typed":
                self._failure("Use the typed normalization command for a saved diagram.", advise=False)
                return None
            if ctl.startswith("confirm") and (request is None or request.action != "normalize"
                    or request.source != "typed" or request.revision != self.board.revision
                    or self.clock() >= request.deadline):
                self._failure("No current label normalization to confirm.", advise=False)
                return None
            try:
                candidate, changes = self.board.stage_label_normalization()
            except Rejected as exc:
                self._failure(str(exc), advise=False)
                return None
            if candidate is None:
                self._failure("All labels are already unique and nonempty.", advise=False)
                return None
            if ctl.startswith("confirm"):
                self.staged = (token, candidate, "Labels normalized. Undo restores original names.")
            else:
                self.active = None
                self.phase = "listening" if self.session is not None else "ready"
                self.clear_request = DestructiveRequest("normalize", None, "typed", None,
                                                       self.board.revision, self.clock() + CONFIRM_SECONDS)
                sample = "; ".join(f"{old or '(unnamed)'} → {new}" for _, old, new in changes[:3])
                self._notice(f"{len(changes)} label changes: {sample}. Type confirm normalize labels.")
            return None
        if not self.whole_turn and ctl in CONFIRM_CLEAR | {"confirm delete"}:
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
        if not self.whole_turn and ctl in CLEAR:
            self._ask_destructive(turn, "clear")
            return None
        return token, turn.text, self._context()

    def _document(self):
        if self.board is not self._document_owner:
            self._document_owner, self._document_id = self.board, uuid4().hex
        return self._document_id

    def _binding(self, turn, serial):
        from .planner_contract import Binding
        return Binding(self._document(), turn.session, serial, self.board.revision, self._selection_generation)

    def _current(self, inference):
        turn, req = inference.turn, inference.request
        slot = turn.label_question
        binding = self._binding(turn, inference.serial)
        if not req.whole_turn:
            return binding == req.binding and (slot is None or self._label_current(slot))
        from .planner_contract import current_board
        if turn.source == "voice":
            active_session = self.session == turn.session
            clean_release = self._ptt and self.session is None and self._released_session == turn.session
            if turn.session is None or self.last_final != turn.turn or not (active_session or clean_release):
                return False
        return current_board(req, self.board, binding)

    def _label_current(self, slot):
        return (self.clock() < slot.deadline and self._generation == slot.generation
                and self._document() == slot.document and self.board.revision == slot.revision
                and self._selection_generation == slot.selection_generation
                and (slot.source == "typed" or self.session == slot.session is not None))

    @property
    def awaiting_label(self):
        """Presentation only. Expired/superseded questions have no edit authority."""
        return bool(self._label_question and self._label_current(self._label_question))

    def dismiss_label_question(self):
        """A rejected editor draft or pre-existing input cannot answer an unseen question."""
        self._label_question = self._label_field = None

    @property
    def exact_label_prompt(self):
        """An opaque prompt token for the rendered label action, not a drawing command."""
        return self._label_question if self.awaiting_label else None

    def open_exact_label_field(self, shown_prompt):
        """The optional explicit field is blank and bound to this visible question only."""
        if (shown_prompt is None or shown_prompt is not self.exact_label_prompt
                or self.active or self.staged or self.pending
                or self.review or self._inference or self.partial):
            return None
        question = self._label_question
        if question.serial != self._serial:
            return None
        self._label_field = ExactLabelField(question, self.session)
        return self._label_field

    def _exact_field_current(self, field):
        question = field.question
        return (self._label_current(question) and self.session == field.capture_session
                and (question.source != "voice" or self.last_final == question.voice_turn))

    def exact_label_field_live(self, field):
        return bool(field is not None and self._label_field is field
                    and self.exact_label_prompt is field.question
                    and self._exact_field_current(field))

    def cancel_exact_label_field(self, field):
        # A stale UI can close itself without disarming a newer question.
        if field is not None and self._label_field is field:
            self._label_field = None
            if self._label_question is field.question:
                self._label_question = None
                self._notice("Label field closed. Enter a complete drawing request.")

    def submit_exact_label(self, field, text):
        """Only a user submission from the separate field can fill this literal slot."""
        if field is None or self._label_field is not field:
            return False
        question, self._label_question, self._label_field = self._label_question, None, None
        if (question is not field.question or question.serial != self._serial
                or not self._exact_field_current(field) or self.active or self.staged
                or self.pending or self.review or self._inference or self.partial):
            self._notice("That label field expired. Enter a complete new drawing request.")
            return False
        from .experiment_d import compile_literal_name
        try:
            canonical, doc = compile_literal_name(question.kind,text,self.board)
            if not self._model_supported_edit(doc):
                self._notice("That label did not yield one supported shape. Board retained.")
                return False
            candidate = self.board.stage(doc)
        except (ValueError, TypeError, KeyError) as exc:
            self._notice(f"Invalid drawing label. {exc}")
            return False
        self._serial += 1
        token = self._generation, self._serial
        self.active = (token, Turn("", "host", None))
        self._label_field_stage = field
        self.staged = token, candidate, f"Applied: {canonical}"
        self.phase = "applying"
        self._notice(f"Drawing: {canonical}")
        return True

    def _discard_model(self):
        """Invalidate model work without discarding an unrelated staged host edit."""
        self._inference = self._label_question = self._label_field = None
        self._repair_ready = None
        if self._model_stage or self._label_field_stage:
            self.active = self.staged = self._model_stage = self._label_field_stage = None

    @property
    def model_request(self):
        """Only the current ticket may occupy the optional worker slot."""
        return self._inference.request if self._inference else None

    def take_model_retry(self):
        """Consume an owned repair request once, only while the original turn is current."""
        self.expire_model()
        retry, self._repair_ready = self._repair_ready, None
        return retry if retry is not None and self.model_request is retry else None

    def model_deadline(self, request):
        inference = self._inference
        return inference.deadline if inference is not None and inference.request is request else None

    def route(self, job, *, worker_ready=False):
        """Dispatch a finished draw request to Gemma. Local controls stay local.

        Only the explicit destructive grammar can consult rules before Gemma.
        The renderer owns the single frame acknowledgment, never the worker.
        """
        if job is None:
            return None
        token, text, context = job
        if not self.active or self.active[0] != token:
            return None
        ctl = control_text(text)
        turn = self.active[1]
        if ctl in START_LISTENING:
            self.route_reason = "host_control"
            self.active = None
            self.phase = "listening" if self.session is not None else "ready"
            self._notice("Already listening." if self.session is not None else "Enable the microphone with MIC OFF.")
            return None
        if not self.whole_turn and ctl.partition(" ")[0] in {"delete", "remove"}:
            self.route_reason = "host_destructive"
            self.resolved(token, classify(text, context, self._answers).document)
            return None
        self.route_reason = "model_first"
        return self._route_gemma(turn, token[1], worker_ready=worker_ready)

    def _route_gemma(self, turn, serial, *, worker_ready):
        from .planner_contract import make_gemma_request
        if self.pending or self._prompt_superseded(turn):
            # Never ask Gemma to publish an already superseded turn, and never
            # discard the newer pending command merely because both were typed.
            self.active = None
            if turn.source == "voice":
                self._missed(turn.turn)
            self.phase = "listening" if self.session is not None else "ready"
            self._notice("A later instruction arrived. The earlier instruction was skipped.")
            return None
        turn_deadline = (turn.accepted_at + GEMMA_TRANSACTION_SECONDS
                         if self.whole_turn and turn.accepted_at is not None else None)
        if self.whole_turn and (turn_deadline is None or self.clock() >= turn_deadline):
            self._failure("The queued drawing command expired. Board retained.")
            return None
        if worker_ready is not True:
            self._failure("Gemma is not ready. No drawing command ran; board retained.")
            return None
        try:
            slot = turn.label_question
            if slot and (serial != slot.serial + 1 or not self._label_current(slot)):
                self._failure("That label question expired. Repeat the full drawing instruction.")
                return None
            request = make_gemma_request(turn.original if turn.original is not None else turn.text,
                                         self.board, self._binding(turn, serial),
                                         missing_label_kind=slot.kind if slot else None,
                                         whole_turn=self.whole_turn)
        except (ValueError, TypeError):
            self._failure("Gemma could not receive this instruction. Board retained.")
            return None
        self.active = None
        now = self.clock()
        if turn_deadline is not None and now >= turn_deadline:
            self._failure("The queued drawing command expired. Board retained.")
            return None
        deadline = now + GEMMA_TIMEOUT_SECONDS
        if turn_deadline is not None:
            deadline = min(deadline, turn_deadline)
        self._inference = InferenceTurn(request, turn, serial, deadline, turn_deadline)
        if turn.source == "voice":
            self._missed(turn.turn)
        self.phase = "listening" if self.session is not None else "ready"
        self._notice("Gemma is translating your drawing instruction.")
        return request

    def _model_supported_edit(self, document):
        # The contract grounds the full speech and compiles canonical text.
        # Publication permits only one box/stack, one one-way connector, or a
        # text change on one existing, uniquely identified one-way connector.
        if (type(document) is not dict or set(document) != {"revision", "ops"}
                or type(document["revision"]) is not int or document["revision"] != self.board.revision):
            return False
        ops = document["ops"]
        if type(ops) is not list or len(ops) != 1 or type(ops[0]) is not dict:
            return False
        op = ops[0]
        fields = set(op)
        if fields == {"op", "id", "kind", "label", "instances"} and op["op"] == "add":
            return (op["kind"] == "box" and type(op["instances"]) is int
                    and op["instances"] in (1, STACK_SIZE))
        if fields == {"op", "id", "from", "to", "heads", "label"} and op["op"] == "connect":
            return op["heads"] == "end" and type(op["label"]) is str and op["from"] != op["to"]
        if fields == {"op", "id", "value"} and op["op"] == "label":
            if type(op["id"]) is not str or type(op["value"]) is not str or not op["value"].strip():
                return False
            edge = self.board.edges.get(op["id"])
            if edge is None or edge["heads"] != "end":
                return False
            endpoints = edge["from"], edge["to"]
            return sum((e["from"], e["to"]) == endpoints for e in self.board.edges.values()) == 1
        return False

    def _model_supported_transaction(self, document):
        if (type(document) is not dict or set(document) != {"revision", "ops"}
                or type(document["revision"]) is not int or document["revision"] != self.board.revision
                or type(document["ops"]) is not list or not 1 <= len(document["ops"]) <= 8):
            return False
        addressable = set(self.board.nodes) | set(self.board.edges)
        for op in document["ops"]:
            if type(op) is not dict:
                return False
            if op.get("op") == "add":
                if (set(op) != {"op","id","kind","label","instances"} or op["kind"] != "box"
                        or type(op["label"]) is not str or type(op["instances"]) is not int
                        or op["instances"] not in (1, STACK_SIZE)):
                    return False
                addressable.add(op["id"])
            elif op.get("op") == "connect":
                if (set(op) != {"op","id","from","to","heads","label"} or op["heads"] != "end"
                        or type(op["label"]) is not str or op["from"] == op["to"]):
                    return False
                addressable.add(op["id"])
            elif op.get("op") == "label":
                if (set(op) != {"op","id","value"} or op["id"] not in addressable
                        or type(op["value"]) is not str or not op["value"].strip()):
                    return False
            else:
                return False
        return True

    def _queue_model_repair(self, item, raw, error):
        from .model_authority import MAX_ATTEMPTS
        from .planner_contract import make_repair_request
        now = self.clock()
        if (not item.request.whole_turn or item.request.attempt >= MAX_ATTEMPTS
                or item.turn_deadline is None or now >= item.turn_deadline
                or self.active or self.staged or self.review or self.pending or not self._current(item)):
            self._notice("Could not draw the complete command. Board retained.")
            return False
        try:
            retry = make_repair_request(item.request, raw, error)
        except (ValueError, TypeError, UnicodeError):
            self._notice("Could not repair the complete command. Board retained.")
            return False
        self._inference = replace(item, request=retry, deadline=min(now + GEMMA_TIMEOUT_SECONDS,
                                                                  item.turn_deadline))
        self._repair_ready = retry
        self._notice("Gemma is correcting the complete drawing command.")
        return False

    def expire_model(self):
        if self._label_question and not self.awaiting_label:
            self._label_question = self._label_field = None
            self._notice("That label question expired. Repeat the full drawing instruction.")
        if self._label_field_stage and self.staged:
            return not self.preflight_frame(self.staged[0])
        if self._model_stage and self._model_stage.turn.label_question and self.staged:
            # A reply may have been validated before the slot expired, but its
            # scene has not been presented yet. Drop it before building a frame.
            return not self.preflight_frame(self.staged[0])
        inference = self._inference
        if inference is None:
            return False
        current = self._current(inference)
        if current and self.clock() < inference.deadline:
            return False
        self._inference = self._repair_ready = None
        self._notice("Gemma translation timed out. Board retained." if current else
                     "Local request expired or changed. Board retained.")
        return True

    def model_result(self, request, raw=None, error=None):
        """Stage one grounded edit. Stale, stopped and superseded results cannot publish."""
        self.expire_model()
        item = self._inference
        if not item or item.request is not request:
            return False
        self._inference = self._repair_ready = None
        if error is not None:
            self._notice("Gemma translation unavailable. No drawing command ran; board retained.")
            return False
        from .model_authority import PlanError
        from .planner_contract import GEMMA_COMMAND_KIND, resolve_response
        try:
            decision = resolve_response(request, raw, self.board, self._binding(item.turn, item.serial))
            if decision.status == "clarify":
                kind = decision.missing_label_kind
                if (kind not in ("box", "stack") or decision.document is not None
                        or decision.canonical_text is not None or item.turn.label_question
                        or self.active or self.staged or self.review or self.pending or self.partial
                        or not self._current(item) or self.clock() >= item.deadline
                        or (item.turn.source == "voice" and self.session != item.turn.session)):
                    self._notice("Repeat the full drawing instruction and include its label.")
                    return False
                b = request.binding
                self._label_question = LabelQuestion(kind, b.document, b.revision, b.selection_generation,
                    self._generation, item.serial, item.turn.source, item.turn.session,
                    item.turn.turn, self.clock() + CONFIRM_SECONDS)
                self._notice(decision.message)
                return False  # no proposal, no staged frame, no undo entry
            if decision.status != "proposal":
                self._notice(decision.message or "No edit proposed. Repeat the drawing instruction.")
                return False
            technical = (self._model_supported_transaction if request.whole_turn else self._model_supported_edit)
            if (request.kind != GEMMA_COMMAND_KIND or not decision.canonical_text
                    or not technical(decision.document)):
                if request.whole_turn:
                    raise PlanError("unsupported-transaction")
                self._notice("Gemma did not return one supported drawing instruction. Board retained.")
                return False
            if request.whole_turn and (item.turn_deadline is None or self.clock() >= item.turn_deadline
                    or not self._current(item) or self.active or self.staged or self.review or self.pending):
                self._notice("The complete drawing command expired or changed. Board retained.")
                return False
            try:
                candidate = self.board.stage(decision.document)
            except Rejected:
                if request.whole_turn:
                    raise PlanError("board-constraint") from None
                raise
        except PlanError as exc:
            if exc.code in {"duplicate-label", "ambiguous-reference"}:
                self._notice("Label is already in use or ambiguous. Repeat the full command with a unique label.")
                return False
            return self._queue_model_repair(item, raw, exc)
        except (ValueError, TypeError, KeyError) as exc:
            self._notice(f"Drawing not applied: {exc}")
            return False
        publish_deadline = item.turn_deadline if item.turn_deadline is not None else item.deadline
        if (self.active or self.staged or self.review or self.pending or not self._current(item)
                or self.clock() >= publish_deadline):
            self._notice("Translation expired or the board changed. Board retained.")
            return False
        self._serial += 1
        token = self._generation, self._serial
        self.active, self._model_stage = (token, item.turn), item
        message = f"Applied: {decision.canonical_text}" if not request.whole_turn else "Applied complete drawing command."
        self.staged = token, candidate, message
        self.phase = "applying"
        self._notice(f"Drawing: {decision.canonical_text}" if not request.whole_turn else "Drawing complete transaction.")
        return True

    def _ask_destructive(self, turn, action, target=None):
        if self._prompt_superseded(turn):
            self._failure("A later utterance arrived before confirmation. Board retained.")
            return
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
        """Resolve trusted host work, including target choice and confirmation."""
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
            if self._prompt_superseded(turn):
                self._failure("A later utterance arrived before the choice. Name the target in a new command.")
                return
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
                                             self.clock() + CONFIRM_SECONDS, self._document(), direct)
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
        if doc != trusted:
            self._failure("Unverified drawing response. Board retained.")
            return
        self._stage(token, doc)

    def _stage(self, token, doc):
        try:
            candidate = self.board.stage(doc)
        except (ValueError, TypeError, KeyError) as exc:
            self._failure(str(exc))
            return
        self.staged = token, candidate, "Applied."

    def preflight_frame(self, token):
        """Validate the current stage without publishing it; safe to repeat at ACK."""
        if not self.staged or self.staged[0] != token:
            return False
        field = self._label_field_stage
        if field and (not self._exact_field_current(field) or self._serial != field.question.serial + 1):
            self._failure("Label field expired or changed. Repeat the full drawing instruction.")
            return False
        if (self._model_stage and self._model_stage.turn_deadline is not None
                and self.clock() >= self._model_stage.turn_deadline):
            self._failure("The complete drawing command expired before presentation. Board retained.")
            return False
        if self._model_stage and not self._current(self._model_stage):
            message = ("Label reply expired or changed. Repeat the full drawing instruction."
                       if self._model_stage.turn.label_question else
                       "Board or selection changed; proposed edit discarded.")
            self._failure(message)
            return False
        return True

    def ack(self, token, *, error=None):
        if not self.preflight_frame(token):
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
            if self.selected is not None:
                self._selection_generation += 1
            self.selected = None
        if self._replacing:
            self._document_id = uuid4().hex
        turn = self.active[1]
        if (turn.source == "voice" and self._voice_gap is not None
                and (not turn.turn or turn.turn > self._voice_gap[1]
                     or (self._model_stage is not None and turn.turn == self._voice_gap[1]))):
            self._voice_gap = None
        self._model_stage = self._label_field_stage = None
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
        turn = self.active[1] if self.active else self.review
        ordinary_voice = bool(self._continuous and turn and turn.source == "voice" and advise)
        if ordinary_voice:
            self._missed(turn.turn)
        self._model_stage = self._label_field_stage = self._label_field = None
        self._choice, self._answers, self._replacing = None, (), False
        self.active = self.staged = self.review = self.clear_request = None
        self.phase = "listening" if ordinary_voice else "review"
        self.speech_paused = self.session is not None and self._ptt
        # Never let already buffered answers confirm an unseen choice or deletion.
        # Independent subsequent commands may, however, follow a rejected voice turn.
        discarded = "" if ordinary_voice else self._pending_discard()
        note = " Still listening." if ordinary_voice and len(message) < 115 else ""
        self._notice(message + discarded + note)
