"""Opt-in two-RPC endpoint transport, not registered with the stock app.
The caller's independently witnessed input and owned UI selection are required;
this module does not select endpoints, author operations, or stage a drawing.
"""
from copy import deepcopy
from dataclasses import dataclass, field
import json
import threading
import time
from uuid import uuid4

from .board import Rejected
from .gemma_wire import (
    ENDPOINT_INTENT_KIND, ENDPOINT_INTENT_SCHEMA, ENDPOINT_INTENT_SYSTEM,
    ENDPOINT_VOICE_ROLE_KIND, ENDPOINT_VOICE_ROLE_SCHEMA, ENDPOINT_VOICE_ROLE_SYSTEM,
    ENDPOINT_PLAN_KIND, ENDPOINT_PLAN_SYSTEM, TRANSACTION_SCHEMA,
    SYMBOLIC_EDGE_KIND,SYMBOLIC_EDGE_SCHEMA,SYMBOLIC_EDGE_SYSTEM,
    SYMBOLIC_CONFIRM_KIND,SYMBOLIC_CONFIRM_SYSTEM,ENDPOINT_VOICE_SENTENCE,
    SYMBOLIC_CONFIRM_V2_KIND,SYMBOLIC_CONFIRM_V2_SYSTEM,SYMBOLIC_CONFIRM_V2_SCHEMA,
    AUTHORED_SYMBOLIC_CONNECT_KIND,AUTHORED_SYMBOLIC_CONNECT_SYSTEM,AUTHORED_SYMBOLIC_CONNECT_SCHEMA,
    EXACT_EXISTING_CONNECT_KIND,EXACT_EXISTING_CONNECT_SYSTEM,EXACT_EXISTING_CONNECT_SCHEMA,
    check_endpoint_response, check_worker_message, endpoint_id, endpoint_literal, EndpointWriteRevoked, voice_endpoint_facts,
)


def need(value):
    if not value:
        raise Rejected("Invalid, stale or incomplete endpoint transport phase.")


@dataclass(frozen=True, slots=True, init=False)
class MentionLink:
    """Read-only observation of the worker. No operation, resolved IDs or apply method."""
    request_id: str
    source: str
    target: str
    raw: str

    def __init__(self, *args, **kwargs):
        raise TypeError("Use the correlated worker observation.")

    @classmethod
    def _from_observed(cls, payload, raw, answer):
        # Only called by the owning RPC after Planner has correlated the pipe
        # envelope and checked the worker epoch/deadline. Preserve original
        # bytes in the dispatch receipt rather than serializing the witness.
        need(payload["kind"]==SYMBOLIC_EDGE_KIND and answer==check_endpoint_response(payload,raw))
        operands=answer["edge"]
        m=ENDPOINT_VOICE_SENTENCE.fullmatch(json.loads(payload["user"])["original"])
        need(m is not None and len(operands)==2 and tuple(operands)==m.groups())
        obj=object.__new__(cls)
        for k,v in (("request_id",payload["request_id"]),("source",operands[0]),("target",operands[1]),("raw",raw)):
            object.__setattr__(obj,k,v)
        return obj


@dataclass(frozen=True, slots=True, init=False)
class ConfirmedEdge:
    """Fresh, verified model-authored CONNECT; never created by a click or first hop."""
    request_id: str
    source: str
    target: str
    raw: str

    def __init__(self, *args, **kwargs):
        raise TypeError("Use the correlated confirmed worker observation.")

    @classmethod
    def _from_observed(cls,payload,raw,answer):
        need(payload["kind"]==SYMBOLIC_CONFIRM_V2_KIND and answer==check_endpoint_response(payload,raw))
        pair=answer["CONNECT"]
        need(type(pair) is list and len(pair)==2)
        obj=object.__new__(cls)
        for k,v in (("request_id",payload["request_id"]),("source",pair[0]),("target",pair[1]),("raw",raw)):
            object.__setattr__(obj,k,v)
        return obj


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
    """One initial RPC, then one separately authorized confirmed RPC.

    The caller supplies an immutable scope ticket and an independent witness
    of both literal operands and their visible candidate IDs. This class has
    no authority to establish current UI scope or that the choice was painted.
    """
    def __init__(self,planner,original,visible,witness,*,scope,accepted_at,clock=time.monotonic,request_id=None,source="typed",symbolic_voice=False,confirmed_edge=False,single_authored=False,worker_owner=None,exact_existing=False):
        self._planner=planner
        self._epoch=planner.endpoint_epoch()
        self._clock=clock
        self._lock=threading.Lock()
        self._scope=scope
        self._accepted_at=accepted_at
        table=deepcopy(visible)
        self._original=original
        need(type(source) is str and source in ("voice","typed"))
        need(type(symbolic_voice) is bool)
        need(type(confirmed_edge) is bool and (not confirmed_edge or symbolic_voice))
        need(type(single_authored) is bool and (not single_authored or (symbolic_voice and not confirmed_edge)))
        self._symbolic=(source=="voice" and symbolic_voice)
        self._confirmed_edge=(self._symbolic and confirmed_edge)
        self._single_authored=(self._symbolic and single_authored)
        need(type(exact_existing) is bool and (not exact_existing or self._single_authored))
        self._exact_existing=exact_existing
        self._authored_worker=AuthoredWorkerFence._capture(planner,self._epoch,worker_owner) if self._single_authored else None
        self._mention_link=None
        if self._symbolic:
            # Keep inventory bounds even though the first model input contains
            # no roster or match data. All candidate IDs remain host-local.
            from .gemma_wire import endpoint_node
            need(type(table) is list and 2<=len(table)<=24 and all(map(endpoint_node,table))
                 and len({n['id'] for n in table})==len(table)
                 and len({n['label'].casefold() for n in table})==len(table))
            self._initial=self._payload(EXACT_EXISTING_CONNECT_KIND if self._exact_existing else
                                        AUTHORED_SYMBOLIC_CONNECT_KIND if self._single_authored else
                                        SYMBOLIC_EDGE_KIND,dict(original=original),request_id)
        else:
            self._initial=self._payload(ENDPOINT_VOICE_ROLE_KIND if source=="voice" else ENDPOINT_INTENT_KIND,
                                        dict(original=original,visible=table),request_id)
        need(type(witness) is tuple and len(witness)==2 and scope is not None)
        self._expected=[]
        self._names={v["id"]:v["label"] for v in table}
        for row in witness:
            need(type(row) is tuple and len(row)==2)
            literal,ids=row
            need(type(literal) is str and endpoint_literal(literal.removesuffix("*"))
                 and type(ids) is tuple and 1<=len(ids)<=3
                 and all(endpoint_id(i) and i in self._names for i in ids)
                 and len(set(ids))==len(ids))
            self._expected.append([literal,*ids])
        ambiguous=tuple(role for role,row in zip(("source","target"),self._expected) if len(row)>2)
        need((not ambiguous) if self._exact_existing else
             (ambiguous and (source=="typed" or len(ambiguous)==1)))
        self._choice=(None if self._symbolic else {"v":f"choose_{ambiguous[0]}"} if source=="voice" else
                      dict(v="choice",a=True,s=self._expected[0],t=self._expected[1]))
        self._phase="new"
        self._ready_at=None
        self._dispatched=set()

    @staticmethod
    def _payload(kind,data,request_id=None):
        forms={EXACT_EXISTING_CONNECT_KIND:(EXACT_EXISTING_CONNECT_SYSTEM,EXACT_EXISTING_CONNECT_SCHEMA),
               AUTHORED_SYMBOLIC_CONNECT_KIND:(AUTHORED_SYMBOLIC_CONNECT_SYSTEM,AUTHORED_SYMBOLIC_CONNECT_SCHEMA),
               SYMBOLIC_EDGE_KIND:(SYMBOLIC_EDGE_SYSTEM,SYMBOLIC_EDGE_SCHEMA),
               SYMBOLIC_CONFIRM_KIND:(SYMBOLIC_CONFIRM_SYSTEM,TRANSACTION_SCHEMA),
               SYMBOLIC_CONFIRM_V2_KIND:(SYMBOLIC_CONFIRM_V2_SYSTEM,SYMBOLIC_CONFIRM_V2_SCHEMA),
               ENDPOINT_INTENT_KIND:(ENDPOINT_INTENT_SYSTEM,ENDPOINT_INTENT_SCHEMA),
               ENDPOINT_VOICE_ROLE_KIND:(ENDPOINT_VOICE_ROLE_SYSTEM,ENDPOINT_VOICE_ROLE_SCHEMA),
               ENDPOINT_PLAN_KIND:(ENDPOINT_PLAN_SYSTEM,TRANSACTION_SCHEMA)}
        need(kind in forms)
        system,schema=forms[kind]
        if kind==ENDPOINT_VOICE_ROLE_KIND:
            need(set(data)=={"original","visible"})
            data=dict(data,observed=voice_endpoint_facts(data["original"],data["visible"]))
        res=dict(kind=kind,request_id=uuid4().hex if request_id is None else request_id,user=json.dumps(data,ensure_ascii=False,
                 separators=(",",":"),allow_nan=False),
                 system=system,schema=deepcopy(schema))
        check_worker_message(res)
        return res

    def cancel(self):
        with self._lock:
            self._phase="closed"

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

    def identify(self,*,scope,stock_deadline=None):
        with self._lock:
            need(scope is self._scope and self._phase=="new")
            self._phase="identifying"
        try:
            raw,answer=self._call(self._initial,self._accepted_at,"identifying",stock_deadline)
            link=None
            if self._symbolic:
                link=(ExactExistingConnect._from_observed(self._initial,raw,answer,self._authored_worker)
                      if self._exact_existing else AuthoredConnect._from_observed(self._initial,raw,answer,self._authored_worker)
                      if self._single_authored else MentionLink._from_observed(self._initial,raw,answer))
                need((link.source,link.target)==tuple(row[0] for row in self._expected))
            with self._lock:
                need(self._phase=="identifying")
                if self._symbolic:
                    self._mention_link=link
                else:
                    need(answer==self._choice)
                self._ready_at=self._clock()
                # The authored-one-call lane is complete at model boundary.
                # No future plan call can be dispatched from it.
                self._phase="closed" if self._single_authored else "awaiting_owned_choice"
            return link if self._symbolic else deepcopy(answer)
        except BaseException:
            self.cancel()
            raise

    def plan(self,*,scope,source,target,clicked_at,request_id=None,stock_deadline=None):
        """Supply only the UI-issued exact role selections after choice paint."""
        with self._lock:
            need(scope is self._scope and self._phase=="awaiting_owned_choice")
            self._phase="confirming"
        try:
            need(type(clicked_at) in (int,float) and self._ready_at<=clicked_at<self._ready_at+30
                 and self._clock()<self._ready_at+30)
            for selected,proof in zip((source,target),self._expected):
                need(type(selected) is tuple and len(selected)==2 and endpoint_id(selected[0])
                     and selected[0] in proof[1:] and selected[1]==self._names[selected[0]])
            data=dict(original=self._original,s=dict(id=source[0],label=source[1]),
                      t=dict(id=target[0],label=target[1]))
            if self._symbolic:
                # The first model response names the two symbols. The
                # user selects an identity; that is not a second model plan.
                need(type(self._mention_link) is MentionLink)
                data["s"]["mention"]=self._mention_link.source
                data["t"]["mention"]=self._mention_link.target
                request=self._payload(SYMBOLIC_CONFIRM_V2_KIND if self._confirmed_edge else
                                      SYMBOLIC_CONFIRM_KIND,data,request_id)
            else:
                request=self._payload(ENDPOINT_PLAN_KIND,data,request_id)
            need(request["request_id"]!=self._initial["request_id"])
            raw,answer=self._call(request,clicked_at,"confirming",stock_deadline)
            result=ConfirmedEdge._from_observed(request,raw,answer) if self._confirmed_edge else raw
            with self._lock:
                need(self._phase=="confirming" and
                     (type(result) is ConfirmedEdge if self._confirmed_edge else answer["v"]=="plan"))
                self._phase="closed"
            return request["request_id"],result
        except BaseException:
            self.cancel()
            raise
