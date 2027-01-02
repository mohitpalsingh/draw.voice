"""Endpoint-choice controller adapter. It owns no worker or native UI itself.
The desktop dispatcher supplies correlated receipts and owned frame evidence.
"""
from dataclasses import dataclass
import json
import math

from choice_protocol import EndpointReview, Refuse, Scope, BoundAuthoredConnect, ExactExistingBinding, exact_existing_witness, need, witness_slots
from drawvoice.board import decode
from drawvoice.endpoint_transport import AuthoredConnect, ExactExistingConnect
from drawvoice.controller import CONFIRM_SECONDS, UNRECOGNIZED_REQUEST
from drawvoice.model_authority import MAX_REPLY_BYTES
from drawvoice.planner_contract import resolve_response
from drawvoice.voice import VoiceEvent

_RELATION='single-directed-uncaptioned-link'


@dataclass(frozen=True)
class Frame:
    """An injected observation in this proof, not production native evidence."""
    window:int
    focus_epoch:int
    sequence:int
    focused:bool=True
    drawable:tuple=()

    def same_owned_focus(self, other):
        return (type(other) is Frame and self.focused is True and other.focused is True
                and type(self.window) is int and self.window>0
                and (self.window,self.focus_epoch,self.drawable)==(other.window,other.focus_epoch,other.drawable)
                and type(self.sequence) is int and type(other.sequence) is int
                and other.sequence>=self.sequence>0)


@dataclass(frozen=True)
class ModelCall:
    request:object
    lane:str
    input_data:str


@dataclass(frozen=True)
class PaintedOptions:
    frame:Frame
    rows:tuple
    hits:tuple


def valid_bounds(b):
    return (type(b) is tuple and len(b)==4
            and all(type(x) in (int,float) and abs(x)<=100000 and math.isfinite(x) for x in b)
            and b[0]<b[1] and b[2]<b[3])


def hit_at(b, point):
    return (type(point) is tuple and len(point)==2
            and all(type(x) in (int,float) and abs(x)<=100000 and math.isfinite(x) for x in point)
            and b[0]<=point[0]<b[1] and b[2]<=point[1]<b[3])


def overlap(first,second):
    return (max(first[0],second[0])<min(first[1],second[1])
            and max(first[2],second[2])<min(first[3],second[3]))


class EndpointEntry:
    """Dedicated one-plan authority, distinct from ordinary stock requests."""
    def __init__(self,ctl,*,delivery_authority):
        self.c=ctl
        self._delivery_authority=delivery_authority
        self.initial=self.ticket=self.choice=self.paint=None
        self.item=self.origin=self.home=None
        self.expiry=None
        self.source=self.session=self.voice_turn=None
        self.last_swap=None
        self.dispatch_frame=self.reply_frame=self.arrow=self.arrow_paint=None
        self.bound_arrow=None

    def _scope(self):
        c=self.c
        b=c.board
        current=tuple((i,n['label'],'plain_box' if n['kind']=='box' and n['instances']==1 else 'other')
                      for i,n in b.nodes.items())+tuple((i,e['label'],'other') for i,e in b.edges.items())
        return Scope(c._document(),b.revision,c.session,self.origin,c._generation,
                     c._selection_generation,c._draft_generation,current)

    def _owned(self, frame, *, waiting=False):
        c=self.c
        item=self.item
        return (item is not None and self.home.same_owned_focus(frame) and c.architecture
                and c.session==self.session and (self.source!="voice" or
                 (c._ptt is False and c._released_session is None))
                and c._generation==item.generation and c._serial==item.serial
                and item.partial_epoch==c._partial_epoch and not c.partial
                and item.turn.draft_generation==c._draft_generation and c._current(item)
                and not (c.staged or c.active or c.pending or c.review or c.proposal)
                and ((waiting and c._inference is None and c.clock()<self.expiry)
                     or (not waiting and c._inference is item and c.clock()<item.deadline)))

    def _refuse(self):
        c=self.c
        item=self.item
        authored_wait=bool(self.choice is not None and type(self.choice.authored) is AuthoredConnect)
        if self.choice:
            self.choice.cancel()
        self.paint=None
        self.choice=self.ticket=None
        # Never clear a newer request or overwrite its UI notice.
        if item is not None and c._inference is item:
            c._inference=c._repair_ready=None
        if item is not None and c._owns_refusal(item):
            if authored_wait:
                # Model reply already completed. A later refused/expired
                # human choice must not masquerade as an inference timeout.
                c._notice(UNRECOGNIZED_REQUEST)
            else:
                c._notice_unrecognized(item)
        self.initial=self.item=None
        return False


    def _dispatch(self,text,lane):
        c=self.c
        r=c.route(c.advance(),worker_ready=True)
        need(r is not None and r.transcript==text and r.architecture and r.whole_turn)
        self.item=c._inference
        need(self.item is not None and self.item.request is r and self.item.turn.source=="voice")
        return ModelCall(r,lane,json.dumps({"original_utterance":r.transcript},ensure_ascii=False,
                                          separators=(",",":")))

    def start(self,text,frame,*,source,captured=None):
        c=self.c
        if source!="voice" or type(captured) is not VoiceEvent or captured.kind!="final":
            return False
        if c.session is None or captured.session!=c.session or type(captured.turn) is not int or captured.turn<=c.last_final:
            return False
        in_order=captured.turn==c.last_final+1
        self._refuse()
        c.receive(captured)
        if not in_order or captured.text!=text or c.last_final!=captured.turn:
            return False
        try:
            need(type(text) is str and len(text)<=160 and c.architecture and frame.same_owned_focus(frame))
            need(c._ptt is False and c._released_session is None and c.session==captured.session
                 and len(c.pending)==1 and c.pending[0].original==text
                 and c.pending[0].turn==captured.turn and c.pending[0].source=="voice")
            need(not (c.active or c.staged or c.review or c.proposal or c._inference))
            self.home=frame
            self.last_swap=frame.sequence
            self.source="voice"
            self.session=c.session
            self.voice_turn=captured.turn
            lane="qualified_endpoint_intent"
            try:
                exact_existing_witness(text,self._scope())
                lane="exact_existing_connect"
            except (Refuse,ValueError,TypeError,AttributeError):
                witness_slots(text,self._scope(),source="voice")
            self.initial=self._dispatch(text,lane)
            self.origin=self.initial.request.binding.turn
            return self.initial
        except (Refuse,ValueError,TypeError,AttributeError):
            return self._refuse()

    def receive_initial(self,call,raw,frame,*,authority=None,authored=None,exact=None):
        if call is not self.initial or self.initial is None or authority is not self._delivery_authority:
            return False
        try:
            need(self._owned(frame) and type(raw) is str and len(raw.encode())<=MAX_REPLY_BYTES)
            e=decode(raw)
            t=call.request.transcript
            if call.lane=="exact_existing_connect":
                need(self.source=="voice" and type(exact) is ExactExistingConnect
                     and exact.request_id==call.request.request_id and exact.original==t and raw==exact.raw
                     and e=={"CONNECT":[exact.source,exact.target]})
                binding=ExactExistingBinding.from_observed(exact,self._scope())
                return self._preview_exact(binding,frame)
            need(call.lane=="qualified_endpoint_intent" and self.source=="voice"
                 and type(authored) is AuthoredConnect and authored.request_id==call.request.request_id
                 and authored.original==t and raw==authored.raw and authored.opcode=="CONNECT"
                 and e=={"CONNECT":[authored.source,authored.target]})
            candidate=EndpointReview.from_authored(authored,self._scope())
            self.choice=candidate
            self.last_swap=max(self.last_swap,frame.sequence)
            self.c._inference=None
            self.expiry=self.c.clock()+CONFIRM_SECONDS
            self.initial=None
            return candidate.rows()
        except (Refuse,ValueError,TypeError,KeyError,UnicodeError):
            return self._refuse()

    def present(self, frame, rows, hits):
        try:
            need(self.choice is not None and self._owned(frame,waiting=True)
                 and frame.sequence>self.last_swap)
            available = tuple((s.role,i,n) for s in self.choice.slots if s.unresolved
                              and s.role not in self.choice.selected for i,n in s.candidates)
            need(type(hits) is tuple and all(type(h) is tuple and len(h)==4
                 and valid_bounds(h[3]) for h in hits) and tuple(h[:3] for h in hits)==available)
            need(not any(overlap(a[3],b[3]) for i,a in enumerate(hits) for b in hits[:i]))
            p=PaintedOptions(frame,rows,hits)
            self.choice.present(p,self._scope(),rows)
            self.last_swap=frame.sequence
            self.paint=p
            return p
        except (Refuse,ValueError,TypeError,AttributeError):
            return self._refuse()

    def choose(self,ticket,frame,role,ident,label,*,point):
        if ticket is not self.paint or not isinstance(ticket,PaintedOptions):
            return False
        try:
            need(self.choice is not None and self._owned(frame,waiting=True)
                 and ticket.frame==frame and frame.sequence==self.last_swap)
            matching=[h[:3] for h in ticket.hits if hit_at(h[3],point)]
            need(matching==[(role,ident,label)])
            old=self.choice
            before=self._scope()
            old.choose(ticket,before,role,ident,label)
            self.paint=None
            if old.rows():
                return old.rows()
            return self._preview_bound(old,before,frame)
        except (Refuse,ValueError,TypeError,AttributeError,KeyError):
            return self._refuse()

    def _preview_exact(self,binding,frame):
        """Initial model-authored exact op, no human chooser/ticket or call."""
        c=self.c
        item=self.item
        need(type(binding) is ExactExistingBinding and self._owned(frame)
             and binding.scope==self._scope() and item.request.request_id==binding.operation.request_id
             and self.choice is None and self.paint is None)
        canonical=binding.canonical()
        encoded=json.dumps({"v":"plan","ops":[canonical]},ensure_ascii=False,separators=(",",":"))
        d=resolve_response(item.request,encoded,c.board,c._binding(item.turn,item.serial))
        need(d.status=="proposal" and binding.matches_document(d.document,d.canonical_text))
        source,target=binding.source[1],binding.target[1]
        edge,=d.document["ops"]
        rows=(f"Existing box: {source}",f"Existing box: {target}",f"{edge['label']}: {source} → {target}")
        need(all(len(row)<=65 for row in rows))
        payload=(json.dumps(d.document,ensure_ascii=False,separators=(",",":")),rows)
        c._inference=None
        c._offer_exact_endpoint_drawing(item,payload,d.document,binding=binding)
        prop=c.reviewable_proposal()
        need(prop is not None and prop.inference.endpoint_binding is binding)
        self.bound_arrow=binding
        self.arrow,self.reply_frame=prop,frame
        self.arrow_paint=None
        self.initial=self.choice=self.ticket=self.paint=self.item=None
        return prop

    def _preview_bound(self, review, before, frame):
        """A consumed human choice binds a model op. No new request or RPC."""
        c=self.c
        item=self.item
        need(self._owned(frame,waiting=True) and before==self._scope()
             and item.request.request_id==review.initial_id)
        bound=review.bind_authored(before)
        need(type(bound) is BoundAuthoredConnect and bound.operation.original==item.request.transcript)
        # Compile the retained model opcode with its exact existing ref
        # bindings. No host choice of verb, ordering, or other literal.
        canonical=bound.canonical()
        encoded=json.dumps({"v":"plan","ops":[canonical]},ensure_ascii=False,separators=(",",":"))
        d=resolve_response(item.request,encoded,c.board,c._binding(item.turn,item.serial))
        need(d.status=="proposal" and bound.matches_document(d.document,d.canonical_text))
        source,target=bound.source[1],bound.target[1]
        edge,=d.document["ops"]
        rows=(f"Existing box: {source}",f"Existing box: {target}",f"{edge['label']}: {source} → {target}")
        need(all(len(row)<=65 for row in rows))
        payload=(json.dumps(d.document,ensure_ascii=False,separators=(",",":")),rows)
        c._offer_bound_endpoint_drawing(item,payload,d.document,binding=bound,selection_expires=self.expiry)
        prop=c.reviewable_proposal()
        need(prop is not None and prop.inference.endpoint_binding is bound)
        self.bound_arrow=bound
        self.arrow,self.reply_frame=prop,frame
        self.arrow_paint=None
        self.choice=self.ticket=self.paint=self.item=None
        return prop


    def present_arrow(self, proposal, frame):
        c=self.c
        # Off-epoch, foreign or older callbacks cannot alter the currently
        # presented stock ticket even if we still retain an older owned token.
        if (proposal is None or proposal is not self.arrow or proposal is not c.proposal
                or proposal is not c.reviewable_proposal()):
            return False
        if (self.reply_frame is None or not self.reply_frame.same_owned_focus(frame)
                or frame.sequence <= self.reply_frame.sequence
                or (self.arrow_paint is not None and frame.sequence<=self.arrow_paint.sequence)):
            self.arrow_paint=None
            c.proposal_presented(None)
            if self.reply_frame is not None and not self.reply_frame.same_owned_focus(frame):
                c.description_draft_started()
                self.arrow=None
            return False
        self.arrow_paint=frame
        c.proposal_presented(proposal)
        return c._presented_proposal is proposal

    def approve_arrow(self, proposal, frame):
        c=self.c
        if (proposal is None or proposal is not self.arrow or self.arrow_paint is None
                or frame!=self.arrow_paint or proposal is not c.reviewable_proposal()
                or self.reply_frame is None or not self.reply_frame.same_owned_focus(frame)):
            return False
        binding=proposal.inference.endpoint_binding
        if binding is not None and (binding is not self.bound_arrow or
                binding.scope!=self._scope() or not binding.matches_document(decode(proposal.document),binding.canonical())):
            return False
        self.arrow_paint=None
        self.arrow=None
        return c.approve_proposal(proposal,endpoint_binding=binding)
