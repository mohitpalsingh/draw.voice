"""One correlated Gemma call for the current voice endpoint workflow."""
from copy import deepcopy
from dataclasses import dataclass, field
import json
import threading
import time
from uuid import uuid4
from .board import Rejected
from .gemma_wire import (AUTHORED_SYMBOLIC_CONNECT_KIND,AUTHORED_SYMBOLIC_CONNECT_SYSTEM,
    AUTHORED_SYMBOLIC_CONNECT_SCHEMA,EXACT_EXISTING_CONNECT_KIND,EXACT_EXISTING_CONNECT_SYSTEM,
    EXACT_EXISTING_CONNECT_SCHEMA,check_endpoint_response,check_worker_message,endpoint_id,
    endpoint_literal,endpoint_node,EndpointWriteRevoked)

def need(value):
    if not value:
        raise Rejected("Invalid, stale or incomplete endpoint transport phase.")


_NO_PROCESS_ATTRIBUTE=object()


@dataclass(frozen=True, slots=True, init=False)
class AuthoredWorkerFence:
    """Owned planner epoch plus actual process identity when exposed.

    LocalPlanner.endpoint_epoch checks a ready, live owned process. Only
    inert test doubles lacking a process attribute use planner/epoch alone;
    a real exposed but missing/changed process can never qualify.
    """
    epoch: int
    _planner: object=field(repr=False,compare=False)
    _process: object=field(repr=False,compare=False)
    _owner: object=field(repr=False,compare=False)

    def __init__(self,*args,**kwargs):
        raise TypeError("Use the admitted worker observation.")

    @classmethod
    def _capture(cls,planner,epoch,owner):
        need(type(epoch) is int and planner.endpoint_epoch()==epoch
             and (owner is None or (callable(owner) and owner() is planner)))
        process=getattr(planner,"proc",_NO_PROCESS_ATTRIBUTE)
        need(process is not None)
        obj=object.__new__(cls)
        for name,value in (("epoch",epoch),("_planner",planner),("_process",process),("_owner",owner)):
            object.__setattr__(obj,name,value)
        need(obj.current())
        return obj

    def identity_current(self):
        """Non-locking identity only, safe inside LocalPlanner admission lock.

        Do not call endpoint_epoch here: that would reacquire the planner's
        nonreentrant lock. Its existing admission/checked_write gates own
        live epoch, state and exact process validation at the actual write.
        """
        try:
            current=self._planner
            epoch=getattr(current,"_epoch",_NO_PROCESS_ATTRIBUTE)
            return ((self._owner is None or self._owner() is current)
                   and (epoch is _NO_PROCESS_ATTRIBUTE or (type(epoch) is int and epoch==self.epoch))
                   and getattr(current,"proc",_NO_PROCESS_ATTRIBUTE) is self._process)
        except (Rejected,ValueError,TypeError,AttributeError,RuntimeError,OSError):
            return False

    def publish(self, callback):
        """Linearize an authored operation's host-only ACK with its worker guard."""
        if not self.current():
            return False
        publish=getattr(self._planner,"publish_if_current",None)
        return bool(publish and publish(self.epoch,callback))

    def current(self):
        try:
            current=self._planner
            def epoch_current():
                e=current.endpoint_epoch()
                return type(e) is int and e==self.epoch
            def owner_current():
                return self._owner is None or self._owner() is current
            return (owner_current() and epoch_current()
                    and getattr(current,"proc",_NO_PROCESS_ATTRIBUTE) is self._process
                    and epoch_current()
                    and getattr(current,"proc",_NO_PROCESS_ATTRIBUTE) is self._process
                    and owner_current())
        except (Rejected,ValueError,TypeError,AttributeError,RuntimeError,OSError):
            return False


@dataclass(frozen=True, slots=True, init=False)
class AuthoredConnect:
    """Correlated whole CONNECT with verbatim model operands; still unbound."""
    opcode: str
    request_id: str
    original: str
    source: str
    target: str
    raw: str
    worker: AuthoredWorkerFence=field(repr=False,compare=False)

    def __init__(self,*args,**kwargs):
        raise TypeError("Use the correlated authored CONNECT observation.")

    @classmethod
    def _from_observed(cls,payload,raw,answer,worker):
        need(payload["kind"]==AUTHORED_SYMBOLIC_CONNECT_KIND
             and answer==check_endpoint_response(payload,raw)
             and type(worker) is AuthoredWorkerFence and worker.current())
        pair=answer["CONNECT"]
        need(type(pair) is list and len(pair)==2)
        obj=object.__new__(cls)
        for k,v in (("opcode",next(iter(answer))),("request_id",payload["request_id"]),
                    ("original",json.loads(payload["user"])["original"]),("source",pair[0]),("target",pair[1]),("raw",raw),
                    ("worker",worker)):
            object.__setattr__(obj,k,v)
        return obj


@dataclass(frozen=True, slots=True, init=False)
class ExactExistingConnect:
    """Distinct no-choice model-authored exact existing CONNECT."""
    opcode: str
    request_id: str
    original: str
    source: str
    target: str
    raw: str
    worker: AuthoredWorkerFence=field(repr=False,compare=False)

    def __init__(self,*args,**kwargs):
        raise TypeError("Use the correlated exact-existing CONNECT observation.")

    @classmethod
    def _from_observed(cls,payload,raw,answer,worker):
        need(payload["kind"]==EXACT_EXISTING_CONNECT_KIND
             and answer==check_endpoint_response(payload,raw)
             and type(worker) is AuthoredWorkerFence and worker.current())
        pair=answer["CONNECT"]
        need(type(pair) is list and len(pair)==2)
        obj=object.__new__(cls)
        for k,v in (("opcode",next(iter(answer))),("request_id",payload["request_id"]),
                    ("original",json.loads(payload["user"])["original"]),("source",pair[0]),("target",pair[1]),("raw",raw),
                    ("worker",worker)):
            object.__setattr__(obj,k,v)
        return obj



class EndpointRPC:
    """A single authored CONNECT on the existing local planner; no second call."""
    def __init__(self,planner,original,visible,witness,*,scope,accepted_at,clock=time.monotonic,
                 request_id=None,worker_owner=None,exact_existing=False):
        self._planner=planner
        self._epoch=planner.endpoint_epoch()
        self._clock=clock
        self._lock=threading.Lock()
        self._scope=scope
        self._accepted_at=accepted_at
        need(type(exact_existing) is bool and scope is not None)
        self._exact_existing=exact_existing
        self._authored_worker=AuthoredWorkerFence._capture(planner,self._epoch,worker_owner)
        table=deepcopy(visible)
        need(type(table) is list and 2<=len(table)<=24 and all(map(endpoint_node,table))
             and len({n["id"] for n in table})==len(table)
             and len({n["label"].casefold() for n in table})==len(table))
        kind=EXACT_EXISTING_CONNECT_KIND if exact_existing else AUTHORED_SYMBOLIC_CONNECT_KIND
        system=EXACT_EXISTING_CONNECT_SYSTEM if exact_existing else AUTHORED_SYMBOLIC_CONNECT_SYSTEM
        schema=EXACT_EXISTING_CONNECT_SCHEMA if exact_existing else AUTHORED_SYMBOLIC_CONNECT_SCHEMA
        self._initial=dict(kind=kind,request_id=request_id or uuid4().hex,system=system,
                           schema=deepcopy(schema),user=json.dumps({"original":original},ensure_ascii=False,
                           separators=(",",":"),allow_nan=False))
        check_worker_message(self._initial)
        need(type(witness) is tuple and len(witness)==2)
        names={v["id"]:v["label"] for v in table}
        self._expected=[]
        for row in witness:
            need(type(row) is tuple and len(row)==2)
            literal,ids=row
            need(type(literal) is str and endpoint_literal(literal)
                 and type(ids) is tuple and 1<=len(ids)<=3
                 and all(endpoint_id(i) and i in names for i in ids) and len(set(ids))==len(ids))
            self._expected.append(literal)
        ambiguous=sum(len(row[1])>1 for row in witness)
        need(ambiguous==0 if exact_existing else ambiguous==1)
        self._phase="new"
        self._dispatched=set()

    def cancel(self):
        with self._lock:
            self._phase="closed"

    def identify(self,*,scope,stock_deadline=None):
        with self._lock:
            need(scope is self._scope and self._phase=="new")
            self._phase="identifying"
        try:
            raw,answer=self._call(self._initial,self._accepted_at,"identifying",stock_deadline)
            kind=ExactExistingConnect if self._exact_existing else AuthoredConnect
            link=kind._from_observed(self._initial,raw,answer,self._authored_worker)
            need((link.source,link.target)==tuple(self._expected))
            with self._lock:
                need(self._phase=="identifying")
                self._phase="closed"
            return link
        except BaseException:
            self.cancel()
            raise


    def _call(self,payload,accepted,phase,stock_deadline):
        now=self._clock()
        need(type(accepted) in (int,float) and now>=accepted and now<accepted+4)
        deadline=min(now+2,accepted+4)
        if stock_deadline is not None:
            need(type(stock_deadline) in (int,float) and now<stock_deadline)
            deadline=min(deadline,stock_deadline)
        authored=self._authored_worker
        if authored is not None:
            # Verify the original actual owner before entering planner code.
            # Any change after this check is independently vetoed by the
            # locked admission and per-write identity-only checks below.
            need(authored.current())
        def admit():
            with self._lock:
                request_id=payload["request_id"]
                if (self._phase!=phase or request_id in self._dispatched or self._clock()>=deadline
                        or (authored is not None and not authored.identity_current())):
                    return False
                self._dispatched.add(request_id)
                return True
        def write_gate(send):
            # Cancel and each actual nonblocking write share this short lock.
            # No selector wait, model work, read, or drain takes place in it.
            with self._lock:
                if (self._phase!=phase or payload["request_id"] not in self._dispatched
                        or self._clock()>=deadline
                        or (authored is not None and not authored.identity_current())):
                    raise EndpointWriteRevoked("Endpoint request was revoked.")
                return None if send is None else send()
        raw=self._planner._infer_endpoint(payload,epoch=self._epoch,deadline=deadline,
                                          admit=admit,write_gate=write_gate)
        obj=check_endpoint_response(payload,raw)
        need(self._clock()<deadline and self._planner.endpoint_epoch()==self._epoch)
        return raw,obj
