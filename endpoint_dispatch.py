"""One dispatcher and one Gemma worker for ordinary and reviewed voice turns."""
from dataclasses import dataclass
import threading
from choice_protocol import Refuse,key,witness_slots,exact_existing_witness
from endpoint_entry import EndpointEntry,ModelCall
from drawvoice.board import Rejected
from drawvoice.controller import UNRECOGNIZED_REQUEST
from drawvoice.endpoint_transport import EndpointRPC,AuthoredConnect,ExactExistingConnect
from drawvoice.gemma_wire import endpoint_id,endpoint_literal
from drawvoice.voice import VoiceEvent

@dataclass(frozen=True)
class StockWorkerLease:
    planner:object
    epoch:int

    def worker_current(self):
        try:
            return self.planner.endpoint_epoch()==self.epoch
        except (Rejected,RuntimeError,ValueError,TypeError,AttributeError,OSError):
            return False

    def publish(self, callback):
        return self.planner.publish_if_current(self.epoch,callback)


@dataclass(frozen=True)
class Dispatch:
    request:object
    phase:str
    endpoint_call:object=None
    flow:object=None
    scope:object=None
    epoch:int|None=None
    deadline:float|None=None
    lease:StockWorkerLease|None=None

@dataclass(frozen=True)
class Receipt:
    job:Dispatch
    request_id:str
    epoch:int|None
    phase:str
    raw:str|None=None
    failed:bool=False
    authored:AuthoredConnect|None=None
    exact:ExactExistingConnect|None=None

class EndpointDispatch:
    def __init__(self,ctl,planner):
        if ctl._endpoint_revoker is not None:
            raise ValueError("Controller already owns a dispatch fence.")
        self.c,self.planner=ctl,planner
        self._authority=object()
        self.entry=EndpointEntry(ctl,delivery_authority=self._authority)
        self._lock=threading.Lock()
        self._slot=threading.Lock()
        self._pending=self._handoff=self._completed=self._wire=self._scope=None
        ctl._endpoint_revoker=self._revoke
        ctl._endpoint_capture_end=self._capture_end

    def _capture_end(self):
        if self._wire is not None:
            self._revoke()

    def _revoke(self):
        with self._lock:
            flow=self._wire
            self._pending=self._handoff=self._completed=self._wire=self._scope=None
        if flow is not None:
            flow.cancel()

    def stop(self):
        self.c.cancel()

    @staticmethod
    def _project(scope):
        counts={}
        for _,label,_ in scope.names:
            k=key(label)
            counts[k]=counts.get(k,0)+1
        return [{"id":i,"label":n} for i,n,kind in scope.names
                if kind=="plain_box" and counts[key(n)]==1 and endpoint_id(i) and endpoint_literal(n)]

    def _issue(self,job,*,defer=False):
        with self._lock:
            if self._pending is not None or job.request is not self.c.model_request:
                return None
            self._pending=job
            self._handoff=job if defer else None
            return None if defer else job

    def _stock(self,request,*,lease=None,defer=False):
        try:
            if self.planner is None:
                raise Rejected("No local worker.")
            if lease is None:
                lease=StockWorkerLease(self.planner,self.planner.endpoint_epoch())
            if lease.planner is not self.planner or not lease.worker_current():
                raise Rejected("Local worker epoch changed.")
            if not self.c.bind_worker_request(request,lease):
                return None
            return self._issue(Dispatch(request,"stock",epoch=lease.epoch,
                                       deadline=self.c.model_deadline(request),lease=lease),defer=defer)
        except (Rejected,RuntimeError,ValueError,TypeError,AttributeError,OSError):
            self.c.model_result(request,None,"Local worker unavailable.")
            return None

    def _intent(self,call):
        try:
            scope=self.entry._scope()
            exact=call.lane=="exact_existing_connect"
            if exact:
                selected=exact_existing_witness(call.request.transcript,scope)
                witness=tuple((name,(ident,)) for ident,name in selected)
            else:
                literals,slots=witness_slots(call.request.transcript,scope,source="voice")
                witness=tuple((n,tuple(i for i,_ in slot.candidates)) for n,slot in zip(literals,slots))
            flow=EndpointRPC(self.planner,call.request.transcript,self._project(scope),witness,
                scope=scope,accepted_at=self.entry.item.turn.accepted_at,clock=self.c.clock,
                request_id=call.request.request_id,worker_owner=lambda:self.planner,exact_existing=exact)
            with self._lock:
                self._wire,self._scope=flow,scope
            job=Dispatch(call.request,"intent",call,flow,scope,flow._epoch,self.c.model_deadline(call.request))
            issued=self._issue(job)
            if issued is None:
                raise Refuse("unowned initial dispatch")
            return issued
        except (Refuse,Rejected,ValueError,TypeError,AttributeError):
            self._revoke()
            self.entry._refuse()
            return None

    def _eligible_dedicated_voice(self,original):
        if not self.c.architecture or type(original) is not str or len(original)>160:
            return False
        try:
            witness_slots(original,self.entry._scope(),source="voice")
            return True
        except (Refuse,ValueError,TypeError,AttributeError):
            pass
        try:
            exact_existing_witness(original,self.entry._scope())
            return True
        except (Refuse,ValueError,TypeError,AttributeError):
            return False

    def _refuse_queued_ambiguity(self,*,event=None):
        c=self.c
        if not c.architecture or c.review_voice or len(c.pending)!=1:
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
        self.c.receive(event)
        self._refuse_queued_ambiguity(event=event)

    def voice(self,event,frame):
        if (type(event) is not VoiceEvent or event.kind!="final" or self.c.review_voice
                or self._slot.locked() or self.planner is None or not self.planner.ready):
            self.receive_while_busy(event)
            return self.pump()
        call=self.entry.start(event.text,frame,source="voice",captured=event)
        return self._intent(call) if isinstance(call,ModelCall) else self.pump()

    def accepted(self,job,*,native_busy=False):
        c=self.c
        if job is None or c.active is None or job[0]!=c.active[0]:
            return None
        turn=c.active[1]
        original=turn.original if turn.original is not None else turn.text
        if (turn.source=="voice" and not c.pending
                and (turn.reviewed_through is not None or not c._prompt_superseded(turn))
                and self._eligible_dedicated_voice(original)):
            c._failure(UNRECOGNIZED_REQUEST)
            return None
        with self._lock:
            occupied=native_busy or self._slot.locked() or self._pending is not None
        r=c.route(job,worker_ready=not occupied and self.planner is not None and self.planner.ready)
        return self._stock(r) if r is not None else None

    def pump(self):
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
                    if self.planner is not None and self.planner.ready:
                        return waiting
                    unavailable=waiting.request
                if waiting is self._pending:
                    self._pending=None
            if self._pending is not None:
                return None
        if unavailable is not None:
            c.model_result(unavailable,None,"Local worker not ready.")
            return None
        if self._refuse_queued_ambiguity():
            return None
        return self.accepted(c.advance())

    def choose(self,ticket,frame,role,ident,label,*,point):
        if self.planner is None or not self.planner.ready or self._slot.locked():
            return False
        if ticket is None or ticket is not self.entry.paint:
            return False
        try:
            if (self._wire is None or self._scope!=self.entry._scope() or
                    self.planner.endpoint_epoch()!=self._wire._epoch):
                return self.entry._refuse()
        except Rejected:
            return self.entry._refuse()
        action=self.entry.choose(ticket,frame,role,ident,label,point=point)
        self._revoke()
        if isinstance(action,ModelCall):
            return self.entry._refuse()
        return action

    def execute(self,job):
        if not self._slot.acquire(blocking=False):
            return None
        try:
            with self._lock:
                if job is None or self._pending is not job or self._handoff is job or self._completed is not None:
                    return None
            if job.request is not self.c.model_request:
                return None
            try:
                authored=exact=None
                if job.phase=="intent":
                    observed=job.flow.identify(scope=job.scope,stock_deadline=job.deadline)
                    if job.endpoint_call.lane=="exact_existing_connect":
                        if type(observed) is not ExactExistingConnect or observed.request_id!=job.request.request_id:
                            raise Rejected("Missing verified exact existing CONNECT.")
                        raw,exact=observed.raw,observed
                    else:
                        if type(observed) is not AuthoredConnect or observed.request_id!=job.request.request_id:
                            raise Rejected("Missing verified authored CONNECT.")
                        raw,authored=observed.raw,observed
                elif job.phase=="stock":
                    remaining=min(2.,job.deadline-self.c.clock())
                    if (remaining<=0 or job.lease is None or job.lease.planner is not self.planner
                            or not job.lease.worker_current()):
                        raise Rejected("Expired or revoked before dispatch.")
                    raw=self.planner.infer(job.request,timeout=remaining)
                    if not job.lease.worker_current():
                        raise Rejected("Worker revoked after inference.")
                else:
                    raise Rejected("Unknown dispatch phase.")
                result=Receipt(job,job.request.request_id,job.epoch,job.phase,raw,authored=authored,exact=exact)
            except (Rejected,ValueError,TypeError,AttributeError):
                result=Receipt(job,job.request.request_id,job.epoch,job.phase,failed=True)
            with self._lock:
                if self._pending is not job:
                    return None
                self._completed=result
            return result
        finally:
            self._slot.release()

    def deliver(self,result,frame):
        with self._lock:
            if result is None or result is not self._completed or result.job is not self._pending:
                return False
            self._pending=self._completed=None
        job=result.job
        if (job.request is not self.c.model_request or result.request_id!=job.request.request_id
                or result.phase!=job.phase or result.epoch!=job.epoch):
            return False
        if job.phase=="stock":
            live=(job.lease is not None and job.lease.planner is self.planner
                  and job.lease.worker_current())
            out=self.c.model_result(job.request,result.raw if live else None,
                                    "Local worker failed or revoked." if result.failed or not live else None)
            retry=self.c.take_model_retry()
            if retry is not None:
                self._stock(retry,lease=job.lease,defer=True)
            return out
        try:
            live=not result.failed and job.flow is self._wire and self.planner.endpoint_epoch()==job.epoch
        except Rejected:
            live=False
        if not live:
            self._revoke()
            return self.entry._refuse()
        out=self.entry.receive_initial(job.endpoint_call,result.raw,frame,authority=self._authority,
                                       authored=result.authored,exact=result.exact)
        if not out or job.endpoint_call.lane=="exact_existing_connect":
            self._revoke()
        return out
