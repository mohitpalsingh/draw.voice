"""Common desktop dispatcher joining stock and dedicated Gemma wire.
Frames/hit boxes remain owned native evidence, never model authority.
Only this dispatch owner can return a transport receipt to the endpoint adapter.
"""
from dataclasses import dataclass
import json
import threading

from choice_protocol import Refuse,key,witness_slots,exact_existing_witness
from endpoint_entry import EndpointEntry,ModelCall
from drawvoice.board import Rejected
from drawvoice.controller import UNRECOGNIZED_REQUEST
from drawvoice.endpoint_transport import EndpointRPC,MentionLink,ConfirmedEdge,AuthoredConnect,ExactExistingConnect
from drawvoice.gemma_wire import endpoint_id,endpoint_literal
from drawvoice.voice import VoiceEvent


@dataclass(frozen=True)
class Dispatch:
    request:object
    phase:str
    endpoint_call:object=None
    flow:object=None
    scope:object=None
    epoch:int|None=None
    deadline:float|None=None
    clicked_at:float|None=None
    selected:tuple|None=None


@dataclass(frozen=True)
class Receipt:
    job:Dispatch
    request_id:str
    epoch:int|None
    phase:str
    raw:str|None=None
    failed:bool=False
    link:MentionLink|None=None
    confirmed:ConfirmedEdge|None=None
    authored:AuthoredConnect|None=None
    exact:ExactExistingConnect|None=None


class EndpointDispatch:
    """Explicit assembly. Shares a single worker slot with ordinary requests."""
    def __init__(self,ctl,planner,*,symbolic_voice=False,confirmed_edge=False,single_authored=False,exact_existing=False):
        if type(exact_existing) is not bool or (exact_existing and not single_authored):raise ValueError("Invalid exact existing lane.")
        self._exact_existing=exact_existing
        if type(single_authored) is not bool or (single_authored and (not symbolic_voice or confirmed_edge)):raise ValueError("Invalid authored lane.")
        self._single_authored=single_authored
        if type(confirmed_edge) is not bool or (confirmed_edge and not symbolic_voice):raise ValueError("Invalid confirmed lane.")
        self._confirmed_edge=confirmed_edge
        if type(symbolic_voice) is not bool:raise ValueError("Invalid endpoint lane.")
        self._symbolic_voice=symbolic_voice
        if ctl._endpoint_revoker is not None:
            raise ValueError("Controller already owns a dispatch fence.")
        self.c,self.planner=ctl,planner
        self._authority=object()
        self.entry=EndpointEntry(ctl,delivery_authority=self._authority,symbolic_voice=symbolic_voice,confirmed_edge=confirmed_edge,
                                 single_authored=single_authored,exact_existing=exact_existing)
        self._lock=threading.Lock()
        self._slot=threading.Lock()
        self._pending=self._handoff=self._completed=self._wire=self._scope=None
        ctl._endpoint_revoker=self._revoke
        ctl._endpoint_capture_end=self._capture_end

    def _capture_end(self):
        # A clean PTT release is not Stop. Never revoke a stock request
        # whose exact released-session binding the controller retains.
        # The dedicated lane's capture authority cannot cross this boundary.
        if self._wire is not None:
            self._revoke()

    def _revoke(self):
        with self._lock:
            flow=self._wire
            self._pending=self._handoff=self._completed=self._wire=self._scope=None
        if flow is not None:
            flow.cancel()

    def stop(self):
        # Same normal controller cancellation used for focus loss in Canvas.
        self.c.cancel()

    @staticmethod
    def _project(scope):
        # Count the FULL acknowledged namespace before projecting eligible
        # plain boxes; otherwise an arrow/stack can disappear from a collision.
        counts={}
        for _,label,_ in scope.names:
            k=key(label)
            counts[k]=counts.get(k,0)+1
        return [{"id":i,"label":n} for i,n,kind in scope.names
                if kind=="plain_box" and counts[key(n)]==1 and endpoint_id(i) and endpoint_literal(n)]

    def _issue(self, job, *, defer=False):
        with self._lock:
            if self._pending is not None or job.request is not self.c.model_request:
                return None
            self._pending=job
            self._handoff=job if defer else None
            return None if defer else job

    def _intent(self, call):
        try:
            scope=self.entry._scope()
            no_choice=call.lane=="exact_existing_connect"
            if no_choice:
                if not self._exact_existing or self.entry.source!="voice":raise Refuse("Invalid exact lane.")
                selected=exact_existing_witness(call.request.transcript,scope)
                exact=tuple((name,(ident,)) for ident,name in selected)
            else:
                literals,slots=witness_slots(call.request.transcript,scope,source=self.entry.source)
                exact=tuple((n,tuple(i for i,_ in slot.candidates)) for n,slot in zip(literals,slots))
            wire=EndpointRPC(self.planner,call.request.transcript,self._project(scope),exact,
                scope=scope,accepted_at=self.entry.item.turn.accepted_at,clock=self.c.clock,
                request_id=call.request.request_id,source=self.entry.source,symbolic_voice=self._symbolic_voice,
                confirmed_edge=self._confirmed_edge,single_authored=self._single_authored,
                worker_owner=lambda:self.planner,exact_existing=no_choice)
            with self._lock:
                self._wire,self._scope=wire,scope
            job=Dispatch(call.request,"intent",call,wire,scope,wire._epoch,self.c.model_deadline(call.request))
            issued=self._issue(job)
            if issued is None: raise Refuse("unowned initial dispatch")
            return issued
        except (Refuse,Rejected,ValueError,TypeError,AttributeError):
            self._revoke()
            self.entry._refuse()
            return None

    def _eligible_dedicated_voice(self, original):
        # Eligibility is a veto only. The host does not author a CONNECT or
        # resolve a model operand when no owned native admission is available.
        if (not self._symbolic_voice or not self.c.architecture
                or type(original) is not str or len(original)>160):
            return False
        try:
            witness_slots(original,self.entry._scope(),source="voice")
            return True
        except (Refuse,ValueError,TypeError,AttributeError):
            if not self._exact_existing:
                return False
        try:
            exact_existing_witness(original,self.entry._scope())
            return True
        except (Refuse,ValueError,TypeError,AttributeError):
            return False

    def _refuse_queued_ambiguity(self, *, event=None):
        """Never drain a known eligible dedicated final into the stock lane.

        Admission still requires genuine controller ingress. This only drops a
        current, whole, voice turn that cannot use its dedicated lane now.
        No operation/intent is synthesized. Clear, typed and out-of-lane turns
        remain queued under the stock controller.
        """
        c=self.c
        if not self._symbolic_voice or not c.architecture or c.review_voice or len(c.pending)!=1:
            return False
        turn=c.pending[0]
        if (turn.source!="voice" or turn.session is None or turn.turn!=c.last_final
                or turn.draft_generation!=c._draft_generation
                or not (turn.session==c.session or (c._ptt and turn.session==c._released_session))
                or type(turn.original) is not str or len(turn.original)>160):
            return False
        if event is not None and (type(event) is not VoiceEvent or event.kind!="final"
                or (event.session,event.turn,event.text)!=(turn.session,turn.turn,turn.original)):
            return False
        if not self._eligible_dedicated_voice(turn.original):
            return False
        # This is main-thread-only; no lock held across model work. The
        # submit boundary already invalidated all prior model approvals; do
        # not discard any unrelated stage or newer user's entry.
        if len(c.pending)!=1 or c.pending[0] is not turn:
            return False
        c.pending.popleft()
        self.entry._refuse()
        c._missed(turn.turn)
        if not (c.active or c.staged or c.review):
            c.phase="listening" if c.session is not None else "ready"
        c._notice(UNRECOGNIZED_REQUEST)
        return True

    def receive_while_busy(self,event):
        """Receive the real newest final exactly once, even during native drain."""
        self.c.receive(event)
        self._refuse_queued_ambiguity(event=event)

    def voice(self,event,frame):
        # Genuine newer finals supersede the old operation through controller
        # receive even while the worker drains. Eligible ambiguity is then
        # declined instead of becoming an unbound stock BOX+CONNECT.
        if (type(event) is not VoiceEvent or event.kind!="final" or self.c.review_voice
                or self._slot.locked() or not self.planner.ready):
            self.receive_while_busy(event)
            return self.pump()
        call=self.entry.start(event.text,frame,source="voice",captured=event)
        return self._intent(call) if isinstance(call,ModelCall) else self.pump()

    def typed(self,text,frame,*,endpoint_opt_in=False):
        if endpoint_opt_in and self.planner.ready and not self._slot.locked():
            call=self.entry.start(text,frame,source="typed")
            return self._intent(call) if isinstance(call,ModelCall) else None
        self.c.submit(text)
        return self.pump()

    def accepted(self, job, *, native_busy=False):
        """Route an exact already accepted controller turn, including Return."""
        c=self.c
        if job is None or c.active is None or job[0]!=c.active[0]:
            return None
        turn=c.active[1]
        original=turn.original if turn.original is not None else turn.text
        if (turn.source=="voice" and not c.pending
                and (turn.reviewed_through is not None or not c._prompt_superseded(turn))
                and self._eligible_dedicated_voice(original)):
            # Reviewed/PTT/released/otherwise unowned modes cannot borrow an
            # invisible chooser or exact-binding authority from stock. The
            # user saw the editable transcript first; refuse its *final* text.
            c._failure(UNRECOGNIZED_REQUEST)
            return None
        with self._lock:
            occupied=native_busy or self._slot.locked() or self._pending is not None
        # Consume active accepted turns even on a cold/dead worker. Readiness
        # arriving later must not execute a command the user saw refused.
        r=c.route(job,worker_ready=not occupied and self.planner.ready)
        return self._issue(Dispatch(r,"stock",deadline=c.model_deadline(r))) if r is not None else None

    def pump(self):
        """Main-thread tick: hand off one queued repair or one accepted final."""
        c=self.c
        c.expire_model()
        unavailable=None
        with self._lock:
            if self._slot.locked():
                return None
            waiting=self._handoff
            if waiting is not None:
                self._handoff=None
                if waiting is self._pending and waiting.request is c.model_request:
                    if self.planner.ready:
                        return waiting
                    unavailable=waiting.request
                if waiting is self._pending:
                    self._pending=None
            if self._pending is not None:
                return None
        if unavailable is not None:
            c.model_result(unavailable,None,"Local worker not ready.")
            return None
        # Queued dedicated ambiguity/exact without an owned frame may not
        # fall through to stock. Review mode first presents editable speech,
        # whose final edited text is checked by accepted() on explicit Return.
        if self._refuse_queued_ambiguity():
            return None
        return self.accepted(c.advance())

    def choose(self,ticket,frame,role,ident,label,*,point):
        if not self.planner.ready or self._slot.locked():
            return False
        clicked_at=self.c.clock()
        authored=self._single_authored and self.entry.source=="voice"
        if authored:
            # A late callback for an older paint cannot retire a newer
            # current chooser. Only the actual current painted token may be
            # considered for consuming this authority.
            if ticket is None or ticket is not self.entry.paint:
                return False
            # The initial receipt must still own this exact worker epoch and
            # ACKed scope. That is an authority check, never another model call.
            try:
                if (self._wire is None or self._scope!=self.entry._scope() or
                        self.planner.endpoint_epoch()!=self._wire._epoch):
                    return self.entry._refuse()
            except Rejected:
                return self.entry._refuse()
        next_action=self.entry.choose(ticket,frame,role,ident,label,point=point)
        if authored:
            self._revoke()
            # Only a locally checked review can result; never Dispatch/ModelCall.
            if isinstance(next_action,ModelCall):
                return self.entry._refuse()
            return next_action
        if not isinstance(next_action,ModelCall):
            return next_action
        flow,scope=self._wire,self._scope
        chosen=self.entry.ticket
        if flow is None or scope is None or chosen is None or chosen.scope!=scope:
            self._revoke()
            return self.entry._refuse()
        job=Dispatch(next_action.request,"plan",next_action,flow,scope,flow._epoch,
                     self.c.model_deadline(next_action.request),clicked_at,(chosen.source,chosen.target))
        issued=self._issue(job)
        if issued is None:
            self._revoke()
            return self.entry._refuse()
        return issued

    def execute(self, job):
        """Exactly one worker-owned call, runnable on a background thread."""
        if not self._slot.acquire(blocking=False):
            return None
        try:
            with self._lock:
                if (job is None or self._pending is not job or self._handoff is job
                        or self._completed is not None):
                    return None
            if job.request is not self.c.model_request:
                return None
            try:
                link=confirmed=authored=exact=None
                if job.phase=="intent":
                    observed=job.flow.identify(scope=job.scope,stock_deadline=job.deadline)
                    if job.endpoint_call.lane=="exact_existing_connect":
                        if type(observed) is not ExactExistingConnect or observed.request_id!=job.request.request_id:
                            raise Rejected("Missing verified exact existing CONNECT.")
                        raw,exact=observed.raw,observed
                    elif self._single_authored and self.entry.source=="voice":
                        if type(observed) is not AuthoredConnect or observed.request_id!=job.request.request_id:
                            raise Rejected("Missing verified authored CONNECT.")
                        raw,authored=observed.raw,observed
                    elif self._symbolic_voice and self.entry.source=="voice":
                        if type(observed) is not MentionLink or observed.request_id!=job.request.request_id:
                            raise Rejected("Missing verified symbolic edge.")
                        raw,link=observed.raw,observed
                    else:
                        raw=json.dumps(observed,ensure_ascii=False,separators=(",",":"))
                elif job.phase=="plan":
                    ident,observed=job.flow.plan(scope=job.scope,source=job.selected[0],target=job.selected[1],
                        clicked_at=job.clicked_at,request_id=job.request.request_id,stock_deadline=job.deadline)
                    if ident!=job.request.request_id:raise Rejected("Foreign endpoint reply.")
                    if self._confirmed_edge and self.entry.source=="voice":
                        if type(observed) is not ConfirmedEdge or observed.request_id!=ident:
                            raise Rejected("Missing verified confirmed edge.")
                        raw,confirmed=observed.raw,observed
                    else:
                        raw=observed
                elif job.phase=="stock":
                    remaining=min(2.,job.deadline-self.c.clock())
                    if remaining<=0:raise Rejected("Expired before dispatch.")
                    raw=self.planner.infer(job.request,timeout=remaining)
                else:
                    raise Rejected("Unknown dispatch phase.")
                result=Receipt(job,job.request.request_id,job.epoch,job.phase,raw,link=link,confirmed=confirmed,authored=authored,exact=exact)
            except (Rejected,ValueError,TypeError,AttributeError) as error:
                result=Receipt(job,job.request.request_id,job.epoch,job.phase,failed=True)
            with self._lock:
                if self._pending is not job:
                    return None
                self._completed=result
            return result
        finally:
            self._slot.release()

    def deliver(self,result,frame):
        """Main-thread handoff. A caller cannot substitute raw reply bytes."""
        with self._lock:
            if result is None or result is not self._completed or result.job is not self._pending:
                return False
            self._pending=self._completed=None
        job=result.job
        if (job.request is not self.c.model_request or result.request_id!=job.request.request_id
                or result.phase!=job.phase or result.epoch!=job.epoch):
            return False
        if job.phase=="stock":
            out=self.c.model_result(job.request,result.raw, "Local worker failed." if result.failed else None)
            retry=self.c.take_model_retry()
            if retry is not None:
                self._issue(Dispatch(retry,"stock",deadline=self.c.model_deadline(retry)),defer=True)
            return out
        try:
            live=(not result.failed and job.flow is self._wire and self.planner.endpoint_epoch()==job.epoch)
        except Rejected:
            live=False
        if not live:
            self._revoke()
            return self.entry._refuse()
        out=(self.entry.receive_initial(job.endpoint_call,result.raw,frame,authority=self._authority,link=result.link,authored=result.authored,exact=result.exact)
             if job.phase=="intent" else
             self.entry.receive_fresh(job.endpoint_call,result.raw,frame,authority=self._authority,confirmed=result.confirmed))
        if not out or job.phase=="plan" or job.endpoint_call.lane=="exact_existing_connect":
            self._revoke()
        return out
