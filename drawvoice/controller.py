"""UI-thread state machine. A board revision is published only after a native frame."""
from collections import deque
from dataclasses import dataclass, replace
from time import monotonic
from uuid import uuid4
import re
STACK_SIZE = 3
from .board import Board, LayoutRejected, Rejected

UNRECOGNIZED_REQUEST = "Please repeat that. I didn’t recognize the last request."
MAX_CHARS = 500
CONFIRM_SECONDS = 30
GEMMA_TIMEOUT_SECONDS = 2.
# Development hard cap including automatic repairs. This is not the
# original M4 latency target, which must still be measured separately.
GEMMA_TRANSACTION_SECONDS = 4.
STOP_LISTENING = {"cancel", "stop", "stop listening", "mic off", "microphone off"}
PTT_RETRY = ' Type a correction or start a new recording.'


class _PublicationExpired(Rejected):
    """The approved stage expired while waiting for the final worker fence."""


def control_text(text):
    return " ".join(text.strip().rstrip(".!?").casefold().split())


@dataclass(frozen=True)
class Turn:
    text: str
    source: str
    session: int | None
    turn: int = 0
    original: str | None = None  # preserve untrimmed model input
    accepted_at: float | None = None
    draft_generation: int = 0
    reviewed_through: int | None = None


@dataclass(frozen=True)
class InferenceTurn:
    request: object
    turn: Turn
    serial: int
    deadline: float
    turn_deadline: float | None = None
    review_bound: bool = False
    partial_epoch: int = 0
    generation: int = 0
    endpoint_binding: object = None  # immutable model-op/human ref binding, opt-in only
    worker_lease: object = None  # dispatcher-owned exact live worker epoch
    model_received_at: float | None = None
    approved_reflow: object = None  # controller-private StageAuthority; never model input


@dataclass(frozen=True)
class ModelDiagnostic:
    """Last local attempt outcome, without transcript, prompt, reply or exception text."""
    mode: str
    attempt: int | None
    reason: str
    input_channel: str = "unknown"
    stage: str = "model"


class Controller:
    def __init__(self, board=None, *, review_voice=False, clock=monotonic):
        self.clock = clock
        self.reserve_repair_window = False
        self.selected = None
        self._released_session = None
        self._replacing = False
        self.board = board if board is not None else Board()
        self.review_voice = review_voice
        self.session = None
        self.last_final = 0
        self.partial = ""
        self.last_transcript = ""
        self.pending = deque()
        self._review_held = None
        self.active = None
        self.staged = None
        self.review = None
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
        self._approved_export = None
        self._document_owner = self.board
        self._document_id = uuid4().hex
        self._selection_generation = 0
        self._draft_generation = 0
        self._partial_epoch = 0
        self._inference = self._model_stage = None
        self._repair_ready = None
        self.route_reason = None
        self.last_model_diagnostic = None
        self.last_diagnostic = None
        self.architecture = False
        self.proposal = self._presented_proposal = None

    _endpoint_revoker = None  # one optional dispatcher owner
    _endpoint_capture_end = None


    def _pending_discard(self):
        count = len(self.pending) + int(self._review_held is not None)
        self.pending.clear()
        self._review_held = None
        return f" Repeat {count} queued command{'s' if count != 1 else ''}." if count else ""

    def cancel(self, reason="Cancelled; listening stopped.", *, error=False):
        # Stop cancels work, not the last content-free terminal receipt.
        # A proposed frame is not an acknowledged edit.
        frame, inference = self._model_stage, self._inference
        self._discard_model(preserve_diagnostic=True)
        if frame is not None:
            self._report_frame(frame, "frame-cancelled")
        elif inference is not None:
            self._report_flow(inference.turn.source, "request-cancelled", stage="model",
                              mode="describe" if inference.request.architecture else "commands",
                              attempt=inference.request.attempt)
        self._generation += 1
        self.architecture = False
        self._released_session = None
        discarded = self._pending_discard()
        self.session = None
        self.last_final = 0
        self.partial = ""
        self.last_transcript = ""
        self.active = self.staged = self.review = None
        self._replacing = False
        self.overload = False
        self.rejected_input = None
        self.speech_paused = False  # legacy PTT gate only
        self._ptt = False
        self._voice_gap = None
        self.request_export = False
        self._approved_export = None
        self.phase = "error" if error else "ready"
        self.status = reason + discarded

    def _notice(self, text):
        self.status = text
        if self.overload:
            self.status += " Input queue was full; repeat the unaccepted command."
        elif self.rejected_input and self.rejected_input not in text:
            self.status += " " + self.rejected_input


    def begin(self, session, *, ptt=False):
        mode = self.architecture
        self.cancel()
        self.last_model_diagnostic = self.last_diagnostic = None
        self.architecture = mode
        self._ptt = bool(ptt)
        self.session = session
        self.phase = "preparing"
        self.status = "Preparing on-device microphone…"

    def end_capture(self, session):
        """A clean PTT release preserves only the accepted stock turn."""
        if session is None or self.session != session:
            return False
        if self._endpoint_capture_end is not None:
            self._endpoint_capture_end()
        elif self._endpoint_revoker is not None:
            self._endpoint_revoker()
        self.session = None
        self._released_session = session
        self.partial = ""
        self.speech_paused = False
        if self.showing_repeat_notice:
            self.phase = "ready"
        elif self.phase == "review":
            if PTT_RETRY not in self.status:
                self.status += PTT_RETRY
        elif self.phase != "error" and not (self.active or self.pending or self.review or self._inference):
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

    def _discard_unrouted_commands(self):
        """A newer draft fences queued input as well as in-flight model work."""
        if self.review is not None:
            return  # Preserve the explicit transcript-review workflow.
        turns = list(self.pending)
        self.pending.clear()
        if self._review_held is not None:
            turns.append(self._review_held)
            self._review_held = None
        if self.active and self.staged is None and self.active[1].source != "host":
            turns.append(self.active[1])
            self.active = None
        for turn in turns:
            if turn.source == "voice":
                self._missed(turn.turn)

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


    def select(self, object_id):
        if self.active or self.pending or self.review:
            self._notice("Finish the current command before selecting.")
            return False
        if object_id is not None and object_id not in self.board.nodes and object_id not in self.board.edges:
            return False
        if self.selected != object_id:
            self._discard_model()
            self._selection_generation += 1
        self.selected = object_id
        self._notice(f"Selected {object_id}." if object_id else "Selection cleared.")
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
            if (not self.active and not self.review and self.phase not in {"error", "review"}
                    and not self.showing_repeat_notice):
                self.phase, self.status = "processing", "Microphone stopped; finishing the local transcript."
            return
        if event.kind == "ptt_done":
            self.end_capture(event.session)
            return
        if event.kind in {"error", "turn_error"}:
            mode = "describe" if self.architecture else "commands"
            self.cancel((event.text or "Voice unavailable.") + " Listening stopped.", error=True)
            self._report_flow("voice", "speech-error" if event.kind == "turn_error" else
                              "voice-unavailable", mode=mode, stage="input")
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
            self._report_flow("voice", "speech-dropped", stage="input")
            self._missed(event.turn)
            self.pending.clear()
            self._review_held = None
            if not (self.active or self.review or self.pending):
                self.phase = "listening"
            if not self.review:
                self._notice("Skipped that utterance. Still listening.")
            return
        if event.kind == "partial":
            if isinstance(event.text, str) and event.text:
                self._partial_epoch += 1  # Do not revive an older notice when a partial is erased.
            if event.text:
                self._discard_unrouted_commands()
            if event.text and (self.architecture or self.proposal or self._approved_review
                               or self._review_inflight or self._inference or self._model_stage):
                # A new utterance supersedes even a direct box/stack that is
                # translating or awaiting its frame ACK. Never publish the old
                # edit while the speaker is correcting it.
                self._discard_model()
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
        # All finalized text is input data; no local English command interpreter.
        accepted_at = self.clock()
        if source not in ("typed", "voice"):
            return False
        if source == "voice" and (self.session is None or turn != self.last_final):
            return False
        self._discard_model()
        self.pending.clear()
        self._review_held = None
        if type(text) is not str or not text.strip() or len(text) > MAX_CHARS:
            self._report_flow(source, "invalid-input", stage="input")
            if self.review is None:
                self._notice(UNRECOGNIZED_REQUEST)
            return False
        self.pending.append(Turn(text.strip(), source, self.session if source == "voice" else None,
                                 turn, text, accepted_at, self._draft_generation))
        return True

    def advance(self):
        """Prepare a finalized turn; the normal drawing path is route()."""
        if self.active or self.review or self.request_export:
            return None
        carry_repeat = False
        if self._review_held is not None:
            # Let the already reviewed request complete before revealing retained speech.
            if self._inference or self.staged or self.reviewable_proposal():
                return None
            carry_repeat = self.showing_repeat_notice
            self.pending.append(self._review_held)
            self._review_held = None
        if not self.pending:
            return None
        turn = self.pending.popleft()
        if turn.source == "voice" and self.review_voice:
            self.review = turn
            self.phase = "review"
            notice = "Review this transcript, then press Return."
            self._notice(f"{UNRECOGNIZED_REQUEST} {notice}" if carry_repeat else notice)
            return None
        return self._start(turn)

    def confirm_review(self, text):
        turn, self.review = self.review, None
        if turn is None:
            return None
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
            self._notice(UNRECOGNIZED_REQUEST)
            return None
        reviewed_through = self.last_final
        self._review_held = self.pending.pop() if self.pending else None
        self.pending.clear()
        return self._start(replace(turn, text=text.strip(), original=text if text != text.strip() else None,
                                   accepted_at=self.clock(), draft_generation=self._draft_generation,
                                   reviewed_through=reviewed_through))

    def _start(self, turn):
        self._serial += 1
        token = (self._generation, self._serial)
        self.active = (token, turn)
        self.phase = "applying"
        self._notice("Applying drawing command…")
        return token, turn.text, self._context()

    def _document(self):
        if self.board is not self._document_owner:
            self._document_owner, self._document_id = self.board, uuid4().hex
        return self._document_id

    def _binding(self, turn, serial):
        from .planner_contract import Binding
        return Binding(self._document(), turn.session, serial, self.board.revision, self._selection_generation)

    def _current(self, inference):
        from .planner_contract import current_board
        turn, req = inference.turn, inference.request
        # A newer draft or spoken partial invalidates all model-authored edits,
        # including direct Commands, before either preview or frame ACK.
        if (self._draft_generation != turn.draft_generation
                or self._partial_epoch != inference.partial_epoch):
            return False
        binding = self._binding(turn, inference.serial)
        if turn.source == "voice":
            active_session = self.session == turn.session
            clean_release = self._ptt and self.session is None and self._released_session == turn.session
            boundary = turn.turn if turn.reviewed_through is None else turn.reviewed_through
            if turn.session is None or self.last_final != boundary or not (active_session or clean_release):
                return False
        return current_board(req, self.board, binding)


    def _discard_model(self, *, preserve_diagnostic=False):
        """Invalidate model work without discarding an unrelated staged host edit."""
        if self._endpoint_revoker is not None:
            self._endpoint_revoker()
        self.proposal = self._presented_proposal = None
        if self._approved_export is not None:
            self._approved_export = None
            self.request_export = False
        if not preserve_diagnostic:
            self.last_model_diagnostic = self.last_diagnostic = None
        self._inference = None
        self._repair_ready = None
        if self._model_stage:
            self.active = self.staged = self._model_stage = None

    @property
    def model_request(self):
        """Only the current ticket may occupy the optional worker slot."""
        return self._inference.request if self._inference else None

    def take_model_retry(self):
        """Consume an owned repair request once, only while the original turn is current."""
        self.expire_model()
        retry, self._repair_ready = self._repair_ready, None
        return retry if retry is not None and self.model_request is retry else None

    def bind_worker_request(self, request, lease):
        """Bind the production dispatch to one worker epoch, never replace it."""
        item=self._inference
        if item is None or item.request is not request or lease is None:
            return False
        if item.worker_lease is not None:
            return item.worker_lease is lease
        self._inference=replace(item,worker_lease=lease)
        return True

    def model_deadline(self, request):
        inference = self._inference
        return inference.deadline if inference is not None and inference.request is request else None

    def route(self, job, *, worker_ready=False):
        """Dispatch every accepted drawing turn to the one Gemma planner."""
        if job is None:
            return None
        token, text, context = job
        if not self.active or self.active[0] != token:
            return None
        self.route_reason = "model_first"
        return self._route_gemma(self.active[1], token[1], worker_ready=worker_ready)

    def _route_gemma(self, turn, serial, *, worker_ready):
        from .planner_contract import make_gemma_request
        if self.pending or (turn.reviewed_through is None and self._prompt_superseded(turn)):
            # Never ask Gemma to publish an already superseded turn, and never
            # discard the newer pending command merely because both were typed.
            self.active = None
            if turn.source == "voice":
                self._missed(turn.turn)
            self.phase = "listening" if self.session is not None else "ready"
            self._notice("A later instruction arrived. The earlier instruction was skipped.")
            return None
        turn_deadline = (turn.accepted_at + GEMMA_TRANSACTION_SECONDS
                         if turn.accepted_at is not None else None)
        if turn_deadline is None or self.clock() >= turn_deadline:
            self._failure("The queued drawing command expired. Board retained.")
            self._report_flow(turn.source, "input-expired", stage="dispatch")
            return None
        if worker_ready is not True:
            self._failure("Gemma is not ready. No drawing command ran; board retained.")
            self._report_flow(turn.source, "worker-not-ready", stage="dispatch")
            return None
        try:
            request = make_gemma_request(turn.original if turn.original is not None else turn.text,
                                         self.board, self._binding(turn, serial), architecture=self.architecture)
        except (ValueError, TypeError):
            self._failure("Gemma could not receive this instruction. Board retained.")
            self._report_flow(turn.source, "request-invalid", stage="dispatch")
            return None
        self.active = None
        now = self.clock()
        if turn_deadline is not None and now >= turn_deadline:
            self._failure("The queued drawing command expired. Board retained.")
            self._report_flow(turn.source, "input-expired", stage="dispatch")
            return None
        deadline = now + GEMMA_TIMEOUT_SECONDS
        if turn_deadline is not None:
            deadline = min(deadline, turn_deadline)
        self._inference = InferenceTurn(request, turn, serial, deadline, turn_deadline, partial_epoch=self._partial_epoch, generation=self._generation)
        if turn.source == "voice":
            self._missed(turn.turn)
        self.phase = "listening" if self.session is not None else "ready"
        self._notice("Gemma is translating your drawing instruction.")
        return request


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
                expected = {"op","id","from","to","heads","label"}
                if "caption" in op:
                    expected.add("caption")
                    if type(op["caption"]) is not str or not 0 < len(op["caption"].strip()) <= 80:
                        return False
                if (set(op) != expected or op["heads"] != "end"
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

    @property
    def showing_repeat_notice(self):
        return self.status.startswith(UNRECOGNIZED_REQUEST)

    def _owns_refusal(self, item):
        return (self._generation == item.generation and self._serial == item.serial
                and not self.partial and self._partial_epoch == item.partial_epoch
                and self._draft_generation == item.turn.draft_generation
                and self.architecture == item.request.architecture
                and not (self.active or self.staged or self.review or self.pending or self._inference)
                and self._current(item))

    def _notice_unrecognized(self, item, hint=None):
        """Only this live turn owns the repeat notice; never overwrite a newer draft."""
        if not self._owns_refusal(item):
            return
        if self.clock() >= item.deadline:
            self._report_model(item, "deadline")
            self._notice("Gemma translation timed out. Board retained.")
            return
        if self.session is None and item.turn.source == "voice":
            self.phase = "ready"
        self._notice(f"{UNRECOGNIZED_REQUEST} {hint}" if hint else UNRECOGNIZED_REQUEST)

    def _queue_model_repair(self, item, raw, error):
        from .model_authority import MAX_ATTEMPTS
        from .planner_contract import CAPTION_REPAIR_CODE, make_repair_request
        now = self.clock()
        if not self._owns_refusal(item):
            return False
        if (item.turn_deadline is None or now >= item.turn_deadline
                or self.active or self.staged or self.review or self.pending or not self._current(item)):
            self._notice("The drawing request expired or changed. Board retained.")
            return False
        fit_hint = "The proposed drawing could not fit this board clearly." if error.code == "layout-fit" else None
        # A shortened RPC can retire the desktop worker even on a valid
        # rejection. Admit optional repairs only with a full attempt window.
        if (item.request.attempt >= MAX_ATTEMPTS or
                (self.reserve_repair_window and item.turn_deadline - now < GEMMA_TIMEOUT_SECONDS)):
            self._notice_unrecognized(item, fit_hint)
            return False
        try:
            retry = make_repair_request(item.request, raw, error)
        except (ValueError, TypeError, UnicodeError):
            self._notice_unrecognized(item, fit_hint)
            return False
        self._inference = replace(item, request=retry,
                                  deadline=min(now + GEMMA_TIMEOUT_SECONDS, item.turn_deadline),
                                  model_received_at=None,
                                  review_bound=item.review_bound or error.code == CAPTION_REPAIR_CODE)
        self._repair_ready = retry
        self._notice("The proposed drawing did not fit the board. Gemma is correcting it."
                     if fit_hint else "Gemma is correcting the complete drawing command.")
        return False

    def _report_flow(self, source, reason, *, stage, mode=None, attempt=None):
        self.last_diagnostic = ModelDiagnostic(
            mode or ("describe" if self.architecture else "commands"), attempt, reason, source, stage)

    def _report_model(self, item, reason):
        self._report_flow(item.turn.source, reason, stage="model",
                          mode="describe" if item.request.architecture else "commands",
                          attempt=item.request.attempt)
        self.last_model_diagnostic = self.last_diagnostic

    def _report_frame(self, item, reason):
        if item is not None:
            self._report_flow(item.turn.source, reason, stage="presentation",
                              mode="describe" if item.request.architecture else "commands",
                              attempt=item.request.attempt)

    def _fail_frame(self, message, reason):
        item = self._model_stage
        self._failure(message)
        self._report_frame(item, reason)

    def expire_model(self):
        inference = self._inference
        if inference is None:
            return False
        current = self._current(inference)
        if current and self.clock() < inference.deadline:
            return False
        if self._endpoint_revoker is not None:
            self._endpoint_revoker()
        self._inference = self._repair_ready = None
        self._report_model(inference, "deadline" if current else "stale-turn")
        self._notice("Gemma translation timed out. Board retained." if current else
                     "Local request expired or changed. Board retained.")
        return True

    def model_result(self, request, raw=None, error=None):
        """Stage one grounded edit. Stale, stopped and superseded results cannot publish."""
        if self._inference is None or self._inference.request is not request:
            return False  # A late callback must not expire a newer request.
        self.expire_model()
        item = self._inference
        if not item or item.request is not request:
            return False
        received=self.clock()
        if received>=item.deadline:
            self.expire_model()
            return False
        item=replace(item,model_received_at=received)
        self._inference = self._repair_ready = None
        if not self._bound_worker_current(item):
            self._report_model(item, "worker-revoked")
            self._notice("Gemma worker changed. No drawing command ran; board retained.")
            return False
        if error is not None:
            self._report_model(item, "worker-unavailable")
            self._notice("Gemma translation unavailable. No drawing command ran; board retained.")
            return False
        from .model_authority import PlanError
        from .planner_contract import CAPTION_REPAIR_CODE, GEMMA_COMMAND_KIND, resolve_response
        try:
            decision = resolve_response(request, raw, self.board, self._binding(item.turn, item.serial))
            if decision.status == "control":
                # Full closed control emitted by Gemma, not interpreted by host.
                from .entry_controls import control_payload
                payload=control_payload(decision.canonical_text, request.transcript, item.turn.source, self.board)
                return self._offer_proposal(item,payload)
            if decision.status == "clarify":
                self._report_model(item, "clarify")
                self._notice_unrecognized(item)
                return False
            if decision.status != "proposal":
                self._report_model(item, "clarify" if decision.status == "restatement" else "abstain")
                self._notice_unrecognized(item)
                return False
            technical = self._model_supported_transaction
            if (request.kind != GEMMA_COMMAND_KIND or not decision.canonical_text
                    or not technical(decision.document)):
                raise PlanError("unsupported-transaction")
            if (item.turn_deadline is None or self.clock() >= item.turn_deadline
                    or not self._current(item) or self.active or self.staged or self.review or self.pending):
                if self._owns_refusal(item):
                    self._report_model(item, "deadline")
                    self._notice("Gemma translation timed out. Board retained.")
                return False
            if request.architecture:
                from .architecture import review_payload
                payload = review_payload(decision, self.board, request.transcript)
                return self._offer_checked_drawing(item, payload, decision.document)
            from .commands_authority import (
                check_authority, plain_link_has_unrequested_caption, review_explicit_link,
                review_explicit_node_rename, review_explicit_rename, review_spoken_box)
            if not check_authority(request.transcript, decision.document, decision.canonical_text,
                                   source=item.turn.source):
                if (self._draft_generation == item.turn.draft_generation and not self.partial
                        and plain_link_has_unrequested_caption(decision, self.board, request.transcript)):
                    raise PlanError(CAPTION_REPAIR_CODE, 1)
                preview = (review_spoken_box(decision, request.transcript, source=item.turn.source)
                           or review_explicit_link(decision, self.board, request.transcript)
                           or review_explicit_node_rename(decision, self.board, request.transcript)
                           or review_explicit_rename(decision, self.board, request.transcript))
                return self._offer_checked_drawing(item, preview, decision.document)
            try:
                candidate = self.board.stage(decision.document)
            except LayoutRejected:
                raise PlanError("layout-fit") from None
            except Rejected:
                raise PlanError("board-constraint") from None
        except PlanError as exc:
            if exc.code in {"duplicate-label", "ambiguous-reference"}:
                self._report_model(item, "reference-conflict")
                self._notice_unrecognized(item, None if request.architecture else "Use a unique visible label.")
                return False
            reason = (exc.code if exc.code in ("invalid-json", "invalid-envelope", CAPTION_REPAIR_CODE,
                                               "copy-literal-label-case", "layout-fit", "board-constraint",
                                               "invalid-caption", "duplicate-directed-arrow")
                      else "invalid-plan")
            self._report_model(item, reason)
            return self._queue_model_repair(item, raw, exc)
        except (ValueError, TypeError, KeyError):
            self._report_model(item, "validation-error")
            self._notice_unrecognized(item)
            return False
        publish_deadline = item.turn_deadline if item.turn_deadline is not None else item.deadline
        if (self.active or self.staged or self.review or self.pending or not self._current(item)
                or self.clock() >= publish_deadline):
            self._report_model(item, "stale-turn")
            self._notice("Translation expired or the board changed. Board retained.")
            return False
        self._serial += 1
        token = self._generation, self._serial
        self.active, self._model_stage = (token, item.turn), item
        message = "Applied complete drawing command."
        self.staged = token, candidate, message
        self.phase = "applying"
        self._notice("Drawing complete transaction.")
        self._report_model(item, "automatic-stage")
        return True

    def set_architecture(self, enabled):
        """Deliberate UI switch; no board change. Invalidate old captures/work."""
        if type(enabled) is not bool:
            return False
        self.cancel("Describe: review one directed request before drawing." if enabled else
                    "Commands: technical boxes draw automatically; links and box renames require approval.")
        self.architecture = enabled
        return True

    def _offer_checked_drawing(self, item, payload, document):
        from .reflow import eligible,propose_reflow
        # A valid *already received* Commands reply can use the remainder of
        # its existing 4s transaction for host-only validation/preview.
        # This does not extend the 2s model-response deadline, dispatch a
        # second RPC, extend the transaction, or affect dedicated endpoints.
        host_only=(payload is not None and not item.request.architecture and eligible(self.board,document)
                   and item.model_received_at is not None and item.model_received_at<item.deadline
                   and item.turn_deadline is not None and item.turn.accepted_at is not None
                   and item.turn_deadline<=item.turn.accepted_at+GEMMA_TRANSACTION_SECONDS)
        until=item.turn_deadline if host_only else item.deadline
        if payload is not None and self.clock() < until and self._owns_refusal(item):
            from .model_authority import PlanError
            remaining=until-self.clock()
            deadline=monotonic()+max(0.,remaining)
            try:
                self.board.validate_transaction(document,deadline=deadline)
            except LayoutRejected:
                # Only the existing Commands single-link review lane. A new
                # box, a multi-op plan, or a dedicated endpoint binding must
                # never implicitly gain authority to move existing objects.
                if host_only:
                    from .reflow import stage_state_sha
                    try:
                        base_state=stage_state_sha(self.board)
                    except Rejected:
                        self._notice("Re-layout placement history changed. Board retained.")
                        return False
                    plan=propose_reflow(self.board,document,deadline=deadline)
                    if plan is not None and monotonic()<deadline and self.clock()<until:
                        return self._offer_proposal(item,payload,_reflow=plan,_host_until=until,
                                                    _reflow_base_state=base_state)
                    self._report_model(item,"layout-fit")
                    if self._owns_refusal(item):
                        self._notice("No clear route or safe re-layout found in the original turn budget. Board retained.")
                    return False
                raise PlanError("layout-fit") from None
            except Rejected:
                raise PlanError("board-constraint") from None
        return self._offer_proposal(item, payload, _host_until=until if host_only else None)

    def _offer_exact_endpoint_drawing(self,item,payload,document,*,binding):
        """Initial exact existing model op, no picker or human choice lease."""
        from choice_protocol import ExactExistingBinding
        if (self._endpoint_revoker is None or type(binding) is not ExactExistingBinding
                or not isinstance(item,InferenceTurn) or item.endpoint_binding is not None
                or item.turn.source!="voice" or not item.request.architecture or not item.request.whole_turn
                or not self._owns_refusal(item) or payload is None or self.clock()>=item.deadline
                or binding.operation.request_id!=item.request.request_id
                or binding.operation.original!=item.request.transcript
                or (binding.scope.document,binding.scope.revision,binding.scope.session,
                    binding.scope.turn,binding.scope.generation,binding.scope.selection_epoch,
                    binding.scope.draft_epoch)!=(self._document(),self.board.revision,self.session,
                    item.request.binding.turn,self._generation,self._selection_generation,self._draft_generation)
                or not binding.matches_document(document,binding.canonical()) or not binding.worker_current()):
            return False
        from .board import decode
        edge=document["ops"][0]
        rows=(f"Existing box: {binding.source[1]}",f"Existing box: {binding.target[1]}",
              f"{edge['label']}: {binding.source[1]} → {binding.target[1]}")
        if (type(payload) is not tuple or len(payload)!=2 or payload[1]!=rows or decode(payload[0])!=document):
            return False
        # Same original inference deadline and separate actual arrow approval.
        # Provenance survives into stage/ACK; no synthetic picker is allowed.
        return self._offer_checked_drawing(replace(item,endpoint_binding=binding),payload,document)

    def _offer_bound_endpoint_drawing(self,item,payload,document,*,binding,selection_expires):
        """One already-completed authored RPC, separately timed human selection.

        No new inference, serial, request or deadline. The original inference
        receipt stays on the review. Only this exact consumed reference-choice
        binding supplies the distinct human selection window.
        """
        from choice_protocol import BoundAuthoredConnect
        if (self._endpoint_revoker is None or type(binding) is not BoundAuthoredConnect
                or not isinstance(item,InferenceTurn) or item.endpoint_binding is not None
                or not item.request.architecture or not item.request.whole_turn
                or not self._owns_refusal(item) or payload is None
                or type(selection_expires) not in (float,int)
                or not self.clock()<selection_expires<=self.clock()+CONFIRM_SECONDS
                or binding.operation.request_id!=item.request.request_id
                or binding.operation.original!=item.request.transcript
                or (binding.scope.document,binding.scope.revision,binding.scope.session,
                    binding.scope.turn,binding.scope.generation,binding.scope.selection_epoch,
                    binding.scope.draft_epoch)!=(self._document(),self.board.revision,self.session,
                    item.request.binding.turn,self._generation,self._selection_generation,self._draft_generation)
                or not binding.matches_document(document,binding.canonical())
                or not binding.worker_current()):
            return False
        # The reviewed display and actual checked transaction must be one
        # immutable effect, not a separate draft loosely tied to the binding.
        from .board import decode
        edge=document["ops"][0]
        rows=(f"Existing box: {binding.source[1]}",f"Existing box: {binding.target[1]}",
              f"{edge['label']}: {binding.source[1]} → {binding.target[1]}")
        if (type(payload) is not tuple or len(payload)!=2 or payload[1]!=rows
                or decode(payload[0])!=document):
            return False
        from .model_authority import PlanError
        try:
            self.board.validate_transaction(document)
        except LayoutRejected:
            raise PlanError("layout-fit") from None
        except Rejected:
            raise PlanError("board-constraint") from None
        # This is only a review deadline for the consumed click, never the
        # model inference clock. The request and original inference budget
        # stay unchanged in the review/stage record.
        return self._offer_proposal(replace(item,endpoint_binding=binding),payload,
                                    _selection_until=selection_expires)

    def _offer_proposal(self, item, payload, *, _selection_until=None, _reflow=None, _host_until=None,
                        _reflow_base_state=None):
        from .architecture import Proposal
        if not self._owns_refusal(item):
            return False  # Never overwrite Stop, the next request, or a newer draft.
        if _selection_until is not None and item.endpoint_binding is None:
            return False
        if _reflow is not None:
            from .reflow import ReflowPlan,stage_state_sha
            if type(_reflow) is not ReflowPlan or _host_until is None or item.request.architecture or item.endpoint_binding is not None:
                return False
            try:
                if type(_reflow_base_state) is not str or stage_state_sha(self.board)!=_reflow_base_state:
                    return False
            except Rejected:
                return False
        elif _reflow_base_state is not None:
            return False
        if _host_until is not None and (
                _selection_until is not None or item.request.architecture or item.endpoint_binding is not None
                or item.model_received_at is None or not item.model_received_at<item.deadline
                or item.turn.accepted_at is None or _host_until!=item.turn_deadline
                or _host_until>item.turn.accepted_at+GEMMA_TRANSACTION_SECONDS):
            return False
        if not self._bound_worker_current(item):
            self._notice(UNRECOGNIZED_REQUEST)
            return False
        until=_host_until if _host_until is not None else item.deadline if _selection_until is None else _selection_until
        if payload is None or self.clock() >= until:
            if _host_until is not None and self.clock()>=until:
                self._report_model(item,"layout-fit")
                self._notice("Drawing preview exceeded the original turn budget. Board retained.")
            elif _selection_until is not None and self.clock() >= until:
                # The authored RPC finished successfully. Human choice
                # processing expired; never attribute it to model latency.
                self._report_model(item, "human-choice-expired")
                self._notice(UNRECOGNIZED_REQUEST)
            else:
                self._report_model(item, "proposal-unwitnessed")
                self._notice_unrecognized(item)  # Distinguish current but late inference.
            return False
        self._report_model(item, "preview-offered")
        self.proposal = Proposal(item, self.clock() + CONFIRM_SECONDS, *payload,
                                 reflow=_reflow,present_by=_host_until,reflow_base_state_sha=_reflow_base_state)
        self.phase = "review"
        self._notice("Review the proposed changes. Nothing drawn.")
        return False

    @property
    def _review_inflight(self):
        return bool(self._inference and self._inference.review_bound)

    @property
    def _approved_review(self):
        return bool(self._model_stage and self._model_stage.review_bound)

    @staticmethod
    def _bound_worker_current(item):
        try:
            return all(owner is None or owner.worker_current()
                       for owner in (item.worker_lease, item.endpoint_binding))
        except (Rejected, RuntimeError, ValueError, TypeError, AttributeError, OSError):
            return False

    def reviewable_proposal(self):
        p = self.proposal
        if (p and p.present_by is not None and self._presented_proposal is not p
                and self.clock()>=p.present_by):
            self.proposal=self._presented_proposal=None
            self._notice("Drawing preview exceeded the original turn budget. Nothing drawn.")
            return None
        if p and not self._bound_worker_current(p.inference):
            self.proposal=self._presented_proposal=None
            self._notice(UNRECOGNIZED_REQUEST)
            return None
        if p and (self.architecture != p.inference.request.architecture
                  or self.clock() >= p.expires or self.partial
                  or self._draft_generation != p.inference.turn.draft_generation
                  or self.pending or self.active or self._serial != p.inference.serial
                  or not self._current(p.inference)):
            self.proposal = self._presented_proposal = None
            self._notice("Proposal expired or changed. Nothing drawn.")
        return self.proposal

    def proposal_presented(self, shown):
        """Native adapter calls only after a successful foreground frame swap."""
        self._presented_proposal = shown if self.reviewable_proposal() is shown else None

    def description_draft_started(self):
        # A correction may begin and be erased before an in-flight model
        # returns. Fence every model-authored edit, including direct boxes.
        self._draft_generation += 1
        self._discard_unrouted_commands()
        if (self.architecture or self.proposal or self._approved_review or self._review_inflight
                or self._inference or self._model_stage):
            self._discard_model()

    def approve_proposal(self, shown, *, endpoint_binding=None):
        """Only an explicit UI click on this presented ticket can stage the proposal."""
        p = self.reviewable_proposal()
        if shown is None or p is not shown or self._presented_proposal is not shown:
            return False
        if p.inference.endpoint_binding is not endpoint_binding:
            return False  # bound arrow requires its own painted endpoint approval
        self.proposal = self._presented_proposal = None
        from .entry_controls import approved_control
        if p.document.startswith("control:"):
            return approved_control(self,p)
        import json
        approved_reflow=None
        try:
            document=json.loads(p.document)
            if p.reflow is None:
                candidate=self.board.stage(document)
            else:
                from .reflow import stage_reflow,stage_state_sha,approve_stage
                if stage_state_sha(self.board)!=p.reflow_base_state_sha:
                    raise Rejected("Reviewed re-layout state changed.")
                deadline=monotonic()+max(0.,p.expires-self.clock())
                candidate=stage_reflow(self.board,document,p.reflow,deadline=deadline)
                approved_reflow=approve_stage(self.board,candidate,p.reflow,
                                              (self._generation,self._serial+1),p.reflow_base_state_sha)
        except Rejected:
            self._notice("The whole proposal could not fit. Board unchanged.")
            return False
        if not self._bound_worker_current(p.inference):
            # Scratch validation may outlive the worker that authored the
            # bound operation. Discard the candidate before any stage.
            self._notice(UNRECOGNIZED_REQUEST)
            return False
        self._serial += 1
        token = self._generation, self._serial
        self.active = token, p.inference.turn
        # Human reading time is not inference time. Approved edits still check
        # document/session/revision/selection and their review deadline at ACK.
        self._model_stage = replace(p.inference, turn_deadline=p.expires, review_bound=True,
                                    approved_reflow=approved_reflow)
        self.staged = token, candidate, "Applied reviewed proposal."
        self.phase = "applying"
        return True

    def queue_approved_export(self, proposal):
        # Called only by the approved model-control transaction.
        self._approved_export = proposal
        self.request_export = True
        return True

    def export_still_current(self, proposal):
        item = proposal.inference
        return (proposal.document == "control:EXPORT" and self.clock() < proposal.expires
                and self.architecture == item.request.architecture
                and self._generation == item.generation and self._serial == item.serial
                and self._draft_generation == item.turn.draft_generation and not self.partial
                and not (self.active or self.staged or self.review or self.pending or self._inference)
                and self._current(item))

    def take_export_request(self):
        # A legacy internal export can still request the normal user file panel.
        if not self.request_export:
            return False, None
        self.request_export = False
        approval, self._approved_export = self._approved_export, None
        if approval is not None and not self.export_still_current(approval):
            self._notice("Export approval expired or changed. No file was written.")
            return False, None
        return True, approval

    def detach_export_review(self, approval):
        if approval is None or not self.export_still_current(approval):
            return None
        turn, self._review_held = self._review_held, None
        if not (self.review_voice and turn and turn.source == "voice" and turn.session is not None
                and turn.turn == self.last_final):
            return None
        return turn

    def restore_export_review(self, turn, generation, board, revision):
        # Stop revokes captured/model work. This handed-back text only owns an
        # unconfirmed review, never an automatic resume or authority to apply.
        if (turn is None or generation != self._generation or self.board is not board
                or self.board.revision != revision or self.session is not None
                or self.active or self.staged or self.review or self.pending or self._inference):
            return False
        self._released_session, self._ptt, self.last_final = turn.session, True, turn.turn
        self.review = turn
        self.phase = "review"
        self._notice(self.status + " Review the queued transcript, then press Return.")
        return True

    def undo_from_ui(self):
        return self._direct_history(False)

    def redo_from_ui(self):
        return self._direct_history(True)

    def _direct_history(self, redo):
        if self.active or self.staged or self.review:
            return False
        candidate = self.board.stage_redo() if redo else self.board.stage_undo()
        if candidate is None:
            if not (self._inference or self.reviewable_proposal() or self.pending or self._review_held):
                self.phase = "listening" if self.session is not None else "ready"
                self._notice("Nothing to redo." if redo else "Nothing to undo.")
            return False
        self._discard_model()
        self.pending.clear()
        self._review_held = None
        return self.stage_host(candidate, "Redone." if redo else "Undone.")


    def preflight_frame(self, token):
        """Validate the current stage without publishing it; safe to repeat at ACK."""
        if not self.staged or self.staged[0] != token:
            return False
        if (self._model_stage and self._model_stage.turn_deadline is not None
                and self.clock() >= self._model_stage.turn_deadline):
            self._fail_frame("The complete drawing command expired before presentation. Board retained.", "frame-expired")
            return False
        if self._approved_review and (self.partial or
                self.architecture != self._model_stage.request.architecture
                or self._draft_generation != self._model_stage.turn.draft_generation
                or self.pending or self._serial != self._model_stage.serial + 1):
            self._fail_frame("Proposal changed before presentation. Board retained.", "frame-stale")
            return False
        if self._model_stage and not self._current(self._model_stage):
            self._fail_frame("Board or selection changed; proposed edit discarded.", "frame-stale")
            return False
        if not self._reviewed_stage_current(token,self.staged[1]):
            self._fail_frame("Reviewed re-layout target changed. Board retained.", "frame-stale")
            return False
        if self._model_stage and not self._bound_worker_current(self._model_stage):
            # Native preflight happens before entering the staged frame, and
            # ACK repeats it after swap. Both gates retain the authored worker.
            # A stale stage is cleared, never published; Canvas rolls back a
            # candidate already entered for which ACK now fails.
            self._fail_frame(UNRECOGNIZED_REQUEST, "worker-stale")
            return False
        return True

    def _reviewed_stage_current(self,token,candidate):
        authority=self._model_stage.approved_reflow if self._model_stage is not None else None
        if authority is None:
            # A frozen re-layout geometry has no authority on an ordinary
            # host/model stage, even if the caller copied the candidate.
            return not hasattr(candidate,"_reviewed_reflow_geometry")
        from .reflow import StageAuthority
        return (type(authority) is StageAuthority and self.staged is not None
                and self.staged[0]==token and self.staged[1] is candidate
                and authority.matches(self.board,candidate,token))

    def ack(self, token, *, error=None):
        if not self.preflight_frame(token):
            return False
        if error:
            self._fail_frame(f"Board retained. {error}", "frame-failed")
            return False
        _, candidate, message = self.staged
        try:
            item=self._model_stage
            owner=(item.worker_lease or getattr(item.endpoint_binding,"worker",None)) if item else None
            def publish():
                # The worker fence owns the final publish callback. Recheck
                # the private exact target there, not only at the previous
                # frame preflight, before the mutable Board receives it.
                if (self.staged is None or self.staged[0]!=token or self.staged[1] is not candidate
                        or self._model_stage is not item or not self._reviewed_stage_current(token,candidate)):
                    raise Rejected("Reviewed re-layout target changed. Board retained.")
                # This callback may wait behind the worker/watchdog lock
                # after preflight. Do not reenter the planner; check the
                # controller's original immutable deadline immediately at
                # the publication point, after the exact-stage verification.
                if item is not None and item.turn_deadline is not None and self.clock()>=item.turn_deadline:
                    raise _PublicationExpired("The complete drawing command expired before publication. Board retained.")
                self.board.ack(candidate)
                return True
            if owner is None:
                publish()  # host edits and explicitly injected offline tests
            else:
                if not owner.publish(publish):
                    self._fail_frame(UNRECOGNIZED_REQUEST, "worker-stale")
                    return False
        except _PublicationExpired as exc:
            self._fail_frame(str(exc), "frame-expired")
            return False
        except Rejected as exc:
            self._fail_frame(str(exc), "board-ack-failed")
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
        self._report_frame(self._model_stage, "frame-acknowledged")
        self._model_stage = None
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
        self._model_stage = None
        self._replacing = False
        self.active = self.staged = self.review = None
        self.phase = "listening" if ordinary_voice else "review"
        self.speech_paused = self.session is not None and self._ptt
        # Never let already buffered answers confirm an unseen choice or deletion.
        # Independent subsequent commands may, however, follow a rejected voice turn.
        discarded = "" if ordinary_voice else self._pending_discard()
        note = " Still listening." if ordinary_voice and len(message) < 115 else ""
        self._notice(message + discarded + note)
