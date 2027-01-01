"""Inert proof of endpoint-choice custody. No application or inference integration.

Only closed typed operands or one exact, bounded voice-stem sentence
are in scope, never ASR quotes or arbitrary natural-name prefixes. This module never authors an operation,
schedules a worker, applies a stage, or produces acceptance evidence.
"""
from dataclasses import dataclass
import re
import json
from drawvoice.endpoint_transport import AuthoredConnect, AuthoredWorkerFence, ExactExistingConnect
from drawvoice.gemma_wire import ENDPOINT_VOICE_SENTENCE, exact_existing_literals, endpoint_id

_OPERAND = r"([A-Za-z][A-Za-z0-9]*(?: [A-Za-z0-9]+)*)(\*)?"
_CLOSED = re.compile(rf'"{_OPERAND}" sends requests to "{_OPERAND}"\.?')
_VOICE = ENDPOINT_VOICE_SENTENCE
_ROLES = ("source", "target")


class Refuse(ValueError):
    pass


def need(v):
    if not v:
        raise Refuse("no unambiguous current endpoint-choice evidence")


def key(s):
    return " ".join(s.split()).casefold()


@dataclass(frozen=True)
class Scope:
    document: str
    revision: int
    session: int | None
    turn: int
    generation: int
    selection_epoch: int
    draft_epoch: int
    # Ordered immutable rows of the ACKed document: id, label, kind ("plain_box",
    # "other"). Edges and other shapes are in the namespace, never in choices.
    names: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Slot:
    role: str
    candidates: tuple[tuple[str, str], ...]
    unresolved: bool


@dataclass(frozen=True)
class FreshCall:
    """Data-only callback ticket. The native owner would bind the real request ID."""
    origin: str
    scope: Scope
    transcript: str
    source: tuple[str, str]
    target: tuple[str, str]
    own_request: str


@dataclass(frozen=True, slots=True, init=False)
class BoundAuthoredConnect:
    """One immutable human binding of a previously model-authored opcode."""
    operation: AuthoredConnect
    worker: AuthoredWorkerFence
    scope: Scope
    source: tuple[str,str]
    target: tuple[str,str]
    selected_role: str
    selected: tuple[str,str]
    painted: object

    def __init__(self,*args,**kwargs):
        raise TypeError("Use owned authored choice binding.")

    def worker_current(self):
        return (type(self.worker) is AuthoredWorkerFence and self.worker is self.operation.worker
                and self.worker.current())

    def canonical(self):
        # Both resolved references belong to the same operand slots in the
        # authored operation. This serializes only that opcode and bindings.
        return f"{self.operation.opcode} {self.source[1]} -> {self.target[1]}"

    def matches_document(self,doc,canonical):
        if not (self.operation.opcode=="CONNECT" and canonical==self.canonical()
                and type(doc) is dict and set(doc)=={"revision","ops"} and doc["revision"]==self.scope.revision
                and type(doc["ops"]) is list and len(doc["ops"])==1):
            return False
        e=doc["ops"][0]
        return (type(e) is dict and set(e)=={"op","id","from","to","heads","label"}
                and e["op"]=="connect" and (e["from"],e["to"],e["heads"])==(self.source[0],self.target[0],"end"))


def witness_slots(original, scope, *, source, observed=None):
    typed = _CLOSED.fullmatch(original) if source=="typed" else None
    voice = _VOICE.fullmatch(original) if source=="voice" else None
    need(typed is not None or voice is not None)
    if typed:
        a,aw,b,bw=typed.groups()
        flags=(bool(aw),bool(bw))
        literals=(a+(aw or ""),b+(bw or ""))
        need(any(flags))
    else:
        a,b=voice.groups()
        if observed is not None:
            # The transcript comparison vetoes mismatched order/coverage.
            # Actual lookup uses the two verbatim model operands, not their
            # regex substitutes. No observed operation means no picker.
            need(type(observed) is tuple and len(observed)==2 and observed==(a,b))
            a,b=observed
        # A stem is eligible only when no exact normalized visible name
        # occupies that role. The other role must be a unique exact operand.
        occupied={key(n) for _,n,_ in scope.names}
        flags=(key(a) not in occupied,key(b) not in occupied)
        literals=(a,b)
        need(sum(flags)==1)
    originals=(a,b)
    need(all(0<len(n)<=24 for n in originals))
    need(len({i for i,_,_ in scope.names})==len(scope.names))
    counts={}
    for _,name,_ in scope.names:
        counts[key(name)]=counts.get(key(name),0)+1
    slots=[]
    for role,raw,use_prefix in zip(_ROLES,originals,flags):
        hits=[]
        for i,n,k in scope.names:
            if typed:
                match=n==raw or (use_prefix and n.startswith(raw+" "))
            elif use_prefix:
                match=key(n).startswith(key(raw)+" ")
            else:
                match=key(n)==key(raw)
            if match:
                hits.append((i,n,k))
        need(all(k=="plain_box" and counts[key(n)]==1 and len(n)<=24
                 and re.fullmatch(_OPERAND,n) is not None and not n.endswith("*") for _,n,k in hits))
        need(2<=len(hits)<=3 if use_prefix else len(hits)==1)
        slots.append(Slot(role,tuple((i,n) for i,n,_ in hits),use_prefix))
    return literals,tuple(slots)


def exact_existing_witness(original,scope,*,observed=None):
    """Admission and later veto against two exact existing literal refs.

    No candidate picker, prefix search, new box, direction repair or operation
    generation. Known-only normal Describe remains stock.
    """
    from drawvoice.architecture import _direction,_literal_name,_existing_endpoint
    literals=exact_existing_literals(original)
    need(literals is not None and literals==_direction(original.strip().removesuffix("."))
         and all(map(_literal_name,literals)) and not all(map(_existing_endpoint,literals)))
    if observed is not None:
        need(type(observed) is tuple and observed==literals)
        literals=observed
    need(len({i for i,_,_ in scope.names})==len(scope.names))
    resolved=[]
    for literal in literals:
        matches=tuple((i,n,k) for i,n,k in scope.names if key(n)==key(literal))
        need(len(matches)==1)
        ident,name,kind=matches[0]
        need(kind=="plain_box" and name==literal and endpoint_id(ident))
        resolved.append((ident,name))
    need(resolved[0][0]!=resolved[1][0])
    return tuple(resolved)


@dataclass(frozen=True, slots=True, init=False)
class ExactExistingBinding:
    """No-choice exact binding of a distinct model-authored operation."""
    operation: ExactExistingConnect
    worker: AuthoredWorkerFence
    scope: Scope
    source: tuple[str,str]
    target: tuple[str,str]

    def __init__(self,*args,**kwargs):
        raise TypeError("Use the correlated exact existing operation.")

    @classmethod
    def from_observed(cls,operation,scope):
        need(type(operation) is ExactExistingConnect and operation.opcode=="CONNECT"
             and type(operation.worker) is AuthoredWorkerFence and operation.worker.current()
             and json.loads(operation.raw)=={"CONNECT":[operation.source,operation.target]})
        source,target=exact_existing_witness(operation.original,scope,
                                            observed=(operation.source,operation.target))
        v=object.__new__(cls)
        for k,x in (("operation",operation),("worker",operation.worker),("scope",scope),
                    ("source",source),("target",target)):
            object.__setattr__(v,k,x)
        return v

    def worker_current(self):
        return (type(self.worker) is AuthoredWorkerFence and self.worker is self.operation.worker
                and self.worker.current())

    def canonical(self):
        # Both full exact literal names on this lane are MODEL-originated.
        # The ACKed registry only establishes their exact identity/bounds.
        return f"{self.operation.opcode} {self.operation.source} -> {self.operation.target}"

    def matches_document(self,doc,canonical):
        if not (self.operation.opcode=="CONNECT" and canonical==self.canonical()
                and type(doc) is dict and set(doc)=={"revision","ops"} and doc["revision"]==self.scope.revision
                and type(doc["ops"]) is list and len(doc["ops"])==1):
            return False
        e=doc["ops"][0]
        return (type(e) is dict and set(e)=={"op","id","from","to","heads","label"}
                and e["op"]=="connect" and (e["from"],e["to"],e["heads"])==(self.source[0],self.target[0],"end"))


class EndpointReview:
    def __init__(self, original, initial_id, observed_intent, scope, *, source):
        need(type(observed_intent) is dict)
        observed=(observed_intent.get("source"),observed_intent.get("target")) if source=="voice" else None
        names,slots=witness_slots(original,scope,source=source,observed=observed)
        # A captured model intent must cover the exact complete source text and
        # both operands in the same direction, with no added operation.
        need(type(initial_id) is str and initial_id and observed_intent=={
             "intent":"one directed link","source":names[0],"target":names[1]})
        self._initialize(original,initial_id,scope,slots)

    @classmethod
    def from_authored(cls,operation,scope):
        need(type(operation) is AuthoredConnect and operation.opcode=="CONNECT"
             and type(operation.worker) is AuthoredWorkerFence and operation.worker.current()
             and json.loads(operation.raw)=={"CONNECT":[operation.source,operation.target]})
        # Actual operands determine the slots. The original whole-transcript
        # comparator rejects mismatches before any displayed chooser.
        _,slots=witness_slots(operation.original,scope,source="voice",
                              observed=(operation.source,operation.target))
        review=cls.__new__(cls)
        review._initialize(operation.original,operation.request_id,scope,slots)
        review.authored=operation
        return review

    @classmethod
    def from_voice_role(cls,original,initial_id,model_role,scope):
        # This is UI display data derived from the original and exact ACKed
        # board, not a fabricated model payload or any drawable operation.
        _,slots=witness_slots(original,scope,source="voice")
        need(type(initial_id) is str and initial_id and type(model_role) is dict and set(model_role)=={"v"})
        ambiguous=tuple(slot.role for slot in slots if slot.unresolved)
        need(len(ambiguous)==1 and model_role["v"]==f"choose_{ambiguous[0]}")
        review=cls.__new__(cls)
        review._initialize(original,initial_id,scope,slots)
        return review

    def _initialize(self,original,initial_id,scope,slots):
        self.original, self.scope, self.initial_id = original,scope,initial_id
        self.slots = tuple(slots)
        self.painted = None
        self.closed = False
        self.selected = {s.role:s.candidates[0] for s in self.slots if not s.unresolved}
        self.fresh = None
        self.authored=self._authored_click=None

    def rows(self):
        return tuple((s.role,tuple(n for _,n in s.candidates))
                     for s in self.slots if s.unresolved and s.role not in self.selected)

    def present(self, token, current, rows):
        need(not self.closed and current==self.scope and token is not None
             and rows and rows==self.rows())
        self.painted = token

    def choose(self, token, current, role, ident, label):
        need(not self.closed and current==self.scope and token is not None
             and token is self.painted and role not in self.selected)
        slot = next((s for s in self.slots if s.role==role),None)
        need(slot is not None and slot.unresolved and (ident,label) in slot.candidates)
        self.selected[role] = (ident,label)
        if self.authored is not None:
            need(self._authored_click is None)
            self._authored_click=(token,role,(ident,label))
        self.painted = None  # Another slot needs another actual panel/ticket.

    def bind_authored(self,current):
        need(type(self.authored) is AuthoredConnect and not self.closed
             and self.fresh is None and current==self.scope and self.painted is None
             and self._authored_click is not None and set(self.selected)==set(_ROLES))
        op=self.authored
        need(type(op.worker) is AuthoredWorkerFence and op.worker.current())
        _,slots=witness_slots(op.original,current,source="voice",observed=(op.source,op.target))
        need(slots==self.slots and self.initial_id==op.request_id and self.original==op.original)
        painted,role,selected=self._authored_click
        ambiguous=tuple(s for s in slots if s.unresolved)
        need(len(ambiguous)==1 and ambiguous[0].role==role and selected in ambiguous[0].candidates
             and self.selected[role]==selected and painted is not None)
        # Keep exact binding for the OTHER operand. Human choice only affects
        # the unresolved role and cannot replace or reorder the other.
        other=next(s for s in slots if not s.unresolved)
        need(self.selected[other.role]==other.candidates[0])
        source,target=(self.selected[r] for r in _ROLES)
        need(source[0]!=target[0])
        bound=object.__new__(BoundAuthoredConnect)
        for k,v in (("operation",op),("worker",op.worker),("scope",current),("source",source),("target",target),
                    ("selected_role",role),("selected",selected),("painted",painted)):
            object.__setattr__(bound,k,v)
        self.cancel()  # one click disposition, no second inference or rebinding
        return bound

    def begin_fresh(self, current, request):
        need(self.authored is None and not self.closed and self.fresh is None and current==self.scope
             and set(self.selected)==set(_ROLES) and type(request) is str
             and request and request!=self.initial_id)
        a,b = (self.selected[role] for role in _ROLES)
        need(a[0]!=b[0])
        self.fresh = FreshCall(self.initial_id,self.scope,self.original,a,b,request)
        return self.fresh

    def cancel(self):
        self.closed=True
        self.painted=None

    def accept_model_observation(self, ticket, current, replied_to, doc, canonical):
        """Compare the captured fresh Gemma plan and compiled exact identities.

        True could only be the prerequisite to a separately painted arrow
        preview and approval; it is never a stage or edit.
        """
        need(not self.closed and self.fresh is not None and ticket is self.fresh
             and current==self.scope and replied_to==ticket.own_request)
        self.cancel()  # one disposition, even on an invalid plan
        a,b=ticket.source,ticket.target
        need(canonical==f"CONNECT {a[1]} -> {b[1]}" and type(doc) is dict
             and set(doc)=={"revision","ops"} and doc["revision"]==current.revision
             and type(doc["ops"]) is list and len(doc["ops"])==1)
        e=doc["ops"][0]
        need(type(e) is dict and set(e)=={"op","id","from","to","heads","label"}
             and e["op"]=="connect" and (e["from"],e["to"],e["heads"])==(a[0],b[0],"end"))
        return True
