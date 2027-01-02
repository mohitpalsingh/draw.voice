"""Bounded, host-only proposals for a previously validated single existing link.

Coordinates are never model input or model-authored operations. Only explicitly
automatic placement provenance is movable; a plan is immutable and one-use
through the normal Proposal identity and controller approval.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
import random
from time import monotonic
from collections import Counter
from unicodedata import normalize
from . import label_registry
from .board import Board, Rejected, require, check_placement, HISTORY_LIMIT, LIMIT, POSITION_LIMIT
from .geometry import Drawing, build_geometry
from .orthogonal_routes import check_deadline, RouteBudgetExceeded

MAX_NODES=15
MAX_MOVES=12
MAX_TRIALS=8
ANNEAL_STEPS=420


@dataclass(frozen=True, slots=True)
class Move:
    ident: str
    label: str
    old: tuple
    new: tuple

    def row(self):
        # Only finite coordinates exactly represented by the bounded display
        # formatter are eligible. No hidden precision behind a rounded preview.
        def point(p):
            return "("+",".join(format(v,".6f").rstrip("0").rstrip(".") or "0" for v in p)+")"
        return f"{self.label}  {point(self.old)} → {point(self.new)}"


@dataclass(frozen=True, slots=True)
class FrozenGeometry:
    nodes: tuple
    edges: tuple
    scale: float
    tx: float
    ty: float

    @classmethod
    def capture(cls,drawing):
        # Node/Edge/Lettering/Rect and their coordinates are already frozen.
        # Freeze their dictionaries too: no mutable candidate layout in a
        # presented approval ticket.
        return cls(tuple(drawing.nodes.items()),tuple(drawing.edges.items()),
                   drawing.scale,drawing.tx,drawing.ty)

    def drawing(self):
        return Drawing(dict(self.nodes),dict(self.edges),self.scale,self.tx,self.ty)


@dataclass(frozen=True, slots=True)
class ReflowPlan:
    base_sha: str
    document_sha: str
    target_sha: str
    moves: tuple
    geometry: FrozenGeometry

    @property
    def rows(self):
        return tuple(m.row() for m in self.moves)


def _digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                         allow_nan=False,separators=(",",":")).encode()).hexdigest()


def _key(board):
    return _digest((board.snapshot(),board.next_ids,board.next_labels,sorted(board.auto_nodes)))


def _ordered_snapshot(snapshot):
    """Bounded, type-sensitive snapshot, retaining actual node/edge order."""
    require(type(snapshot) is dict and set(snapshot)=={"revision","last","nodes","edges"}
            and type(snapshot["revision"]) is int and 0<=snapshot["revision"]<=2**53-1
            and (snapshot["last"] is None or type(snapshot["last"]) is str and len(snapshot["last"])<=32),
            "Invalid staged re-layout snapshot.")
    groups=[]
    for key,limit,fields in (
        ("nodes",LIMIT,("kind","label","x","y","instances","color")),
        ("edges",48,("from","to","heads","direction","label","color")),
    ):
        objects=snapshot[key]
        require(type(objects) is dict and len(objects)<=limit,"Invalid staged re-layout graph.")
        ordered=[]
        for ident,row in objects.items():
            require(type(ident) is str and 0<len(ident)<=32 and type(row) is dict,
                    "Invalid staged re-layout object.")
            allowed=set(fields)
            if key=="edges" and "caption" in row:
                allowed.add("caption")
            require(set(row)==allowed,"Unexpected staged re-layout object fields.")
            for name,value in row.items():
                if name in ("x","y"):
                    require(type(value) in (int,float) and -POSITION_LIMIT<=value<=POSITION_LIMIT,
                            "Invalid staged re-layout position.")
                elif name=="instances":
                    require(type(value) is int and 1<=value<=12,"Invalid staged re-layout count.")
                else:
                    require(type(value) is str and len(value)<=80,"Invalid staged re-layout text.")
            ordered.append((ident,row))
        groups.append(ordered)
    return (snapshot["revision"],snapshot["last"],*groups)


def _placement_history(board):
    require(type(board.history) is list and type(board.redo_history) is list
            and type(board.position_history) is list and type(board.position_redo) is list
            and len(board.history)==len(board.position_history)<=HISTORY_LIMIT
            and len(board.redo_history)==len(board.position_redo)<=HISTORY_LIMIT,
            "Invalid staged re-layout ledger.")
    history=[_ordered_snapshot(row) for row in board.history]
    redo=[_ordered_snapshot(row) for row in board.redo_history]
    def positions(rows):
        require(all(type(row) is frozenset and len(row)<=LIMIT
                    and all(type(i) is str and len(i)<=32 for i in row) for row in rows),
                "Invalid staged placement ledger.")
        return [sorted(row) for row in rows]
    return (history,redo,positions(board.position_history),positions(board.position_redo))


def stage_state_sha(board):
    """Full graph, allocators and history commitment for one approved host stage."""
    require(type(board) is Board,"Invalid staged re-layout board.")
    graph=_ordered_snapshot({"revision":board.revision,"last":board.last,
                             "nodes":board.nodes,"edges":board.edges})
    ledger=_placement_history(board)
    require(type(board.auto_nodes) is frozenset and len(board.auto_nodes)<=LIMIT
            and all(type(i) is str and len(i)<=32 for i in board.auto_nodes),
            "Invalid staged automatic positions.")
    for allocator,keys in ((board.next_ids,{"n","e"}),(board.next_labels,set(label_registry.DEFAULTS))):
        require(type(allocator) is dict and set(allocator)==keys
                and all(type(v) is int and 0<=v<=2**53-1 for v in allocator.values()),
                "Invalid staged re-layout allocator.")
    board._position_integrity()
    return _digest((graph,board.next_ids,board.next_labels,sorted(board.auto_nodes),ledger))


def _geometry_sha(geometry):
    require(type(geometry) is FrozenGeometry and type(geometry.nodes) is tuple
            and type(geometry.edges) is tuple and len(geometry.nodes)<=LIMIT and len(geometry.edges)<=48,
            "Invalid staged re-layout geometry.")
    return _digest(asdict(geometry))


@dataclass(frozen=True, slots=True)
class StageAuthority:
    """Controller-private commitment to the exact reviewed target and frame."""
    token: tuple
    board: Board
    candidate: Board
    plan: ReflowPlan
    base_state: str
    target_state: str
    geometry: FrozenGeometry
    geometry_sha: str

    def matches(self,board,candidate,token):
        try:
            owner=getattr(candidate,"_staged_by",None)
            return (type(self) is StageAuthority and token==self.token and board is self.board
                    and candidate is self.candidate and type(owner) is tuple and len(owner)==2
                    and owner[0] is board and type(owner[1]) is int and owner[1]==board.revision
                    and candidate.revision==board.revision+1
                    and stage_state_sha(board)==self.base_state and stage_state_sha(candidate)==self.target_state
                    and _key(board)==self.plan.base_sha and _key(candidate)==self.plan.target_sha
                    and getattr(candidate,"_reviewed_reflow_geometry",None) is self.geometry
                    and self.geometry==self.plan.geometry
                    and _geometry_sha(self.geometry)==self.geometry_sha)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RuntimeError,RecursionError):
            return False


def approve_stage(board,candidate,plan,token,base_state):
    """Capture the exact candidate only after the reviewed link/moves stage."""
    require(type(plan) is ReflowPlan and stage_state_sha(board)==base_state
            and _key(board)==plan.base_sha and _key(candidate)==plan.target_sha,
            "Reviewed re-layout state changed.")
    # Derive the expected transition independently, not from the candidate's
    # mutable history. One link approval is one history entry, no extra undo.
    expected_history=(board.history+[board.snapshot()])[-HISTORY_LIMIT:]
    expected_positions=(board.position_history+[board.auto_nodes])[-HISTORY_LIMIT:]
    observed_ledger=_placement_history(candidate)
    expected_ledger=([_ordered_snapshot(row) for row in expected_history],[],
                      [sorted(row) for row in expected_positions],[])
    require(_digest(observed_ledger)==_digest(expected_ledger)
            and candidate.auto_nodes==board.auto_nodes,
            "Reviewed re-layout ledger changed.")
    geometry=getattr(candidate,"_reviewed_reflow_geometry",None)
    require(type(geometry) is FrozenGeometry and geometry==plan.geometry,
            "Reviewed re-layout geometry changed.")
    authority=StageAuthority(token,board,candidate,plan,base_state,stage_state_sha(candidate),
                             geometry,_geometry_sha(geometry))
    require(authority.matches(board,candidate,token),"Reviewed re-layout target changed.")
    return authority


def _point(position):
    return (type(position) is tuple and len(position)==2
            and all(type(v) in (int,float) and math.isfinite(v)
                    and round(v,6)==v for v in position))


def eligible(board,document):
    try:
        ops=document["ops"]
        op=ops[0]
        return (type(board.auto_nodes) is frozenset and bool(board.auto_nodes)
                and board.auto_nodes<=board.nodes.keys()
                and all(board.nodes[i]["kind"]=="box" for i in board.auto_nodes)
                and len(board.nodes)<=MAX_NODES and len(ops)==1
                and op["op"]=="connect" and op["from"] in board.nodes and op["to"] in board.nodes
                and op.get("heads","end")=="end" and op.get("direction","auto")=="auto")
    except (KeyError,TypeError,IndexError):
        return False


def _apply_moves(board,candidate,moves):
    require(type(moves) is tuple and 0<len(moves)<=MAX_MOVES, "Missing or excessive re-layout preview.")
    ids=set()
    # Canonically equivalent Unicode spellings must not become two
    # indistinguishable visible handles in the same human review. Keep the
    # exact assigned label for display and semantics; normalize only for
    # this conservative ambiguity veto, including the newly proposed edge.
    def visible_name(label):
        return normalize("NFC",label_registry.key(normalize("NFC",label)))
    names=Counter(visible_name(obj["label"]) for obj in (*candidate.nodes.values(),*candidate.edges.values()))
    for move in moves:
        require(type(move) is Move and move.ident in board.auto_nodes and move.ident not in ids
                and move.ident in candidate.nodes and type(move.label) is str
                and board.nodes[move.ident]["label"]==move.label and names[visible_name(move.label)]==1
                and _point(move.old) and _point(move.new) and move.old!=move.new,
                "Invalid automatic re-layout proposal.")
        node=candidate.nodes[move.ident]
        require((node["x"],node["y"])==move.old and (board.nodes[move.ident]["x"],board.nodes[move.ident]["y"])==move.old,
                "Re-layout preview changed. Board retained.")
        node["x"],node["y"]=move.new
        ids.add(move.ident)
    check_placement(candidate.nodes,candidate.edges)


def stage_reflow(board,document,plan,*,deadline=None,validate_geometry=True):
    """Reconstruct exact reviewed candidate, with only the original link edit's history entry."""
    require(type(plan) is ReflowPlan and type(plan.geometry) is FrozenGeometry and eligible(board,document)
            and _key(board)==plan.base_sha and _digest(document)==plan.document_sha,
            "Re-layout preview expired or changed.")
    candidate=board.stage(document)
    _apply_moves(board,candidate,plan.moves)
    require(_key(candidate)==plan.target_sha,"Reviewed re-layout candidate no longer matches.")
    if validate_geometry:
        layout=FrozenGeometry.capture(build_geometry(candidate,deadline=deadline))
        require(layout==plan.geometry,"Reviewed re-layout geometry changed.")
        candidate._reviewed_reflow_geometry=layout
    return candidate


def _crossings(a,b,c,d):
    def cross(p,q,r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0


def _cost(pos,edges,cross_pairs):
    cost=sum(math.hypot(pos[a][0]-pos[b][0],(pos[a][1]-pos[b][1])*.7) for a,b in edges)
    return cost+6*sum(_crossings(pos[a],pos[b],pos[c],pos[d]) for a,b,c,d in cross_pairs)


def propose_reflow(board,document,*,deadline):
    """Try bounded source-neutral layouts until the original deadline expires.

    The admitted source graph + one already-authored existing link are the
    complete input. No fixture identifiers, label text, model samples, or
    graph corrections enter optimization.
    """
    if not eligible(board,document):
        return None
    try:
        check_deadline(deadline)
        candidate=board.stage(document)
        ids=list(candidate.nodes)
        index={k:i for i,k in enumerate(ids)}
        edges=[(index[e["from"]],index[e["to"]]) for e in candidate.edges.values()]
        cross_pairs=[(a,b,c,d) for i,(a,b) in enumerate(edges) for c,d in edges[:i]
                     if len({a,b,c,d})==4]
        movable=[i for i,k in enumerate(ids) if k in board.auto_nodes]
        fixed={i:(candidate.nodes[k]["x"],candidate.nodes[k]["y"])
               for i,k in enumerate(ids) if i not in movable}
        if len(movable)>MAX_MOVES:
            return None
        ox=(min(p[0] for p in fixed.values())+max(p[0] for p in fixed.values()))/2 if fixed else 0.
        oy=(min(p[1] for p in fixed.values())+max(p[1] for p in fixed.values()))/2 if fixed else 0.
        candidates=[]
        for cols,dx,dy in ((5,1.15,1.5),(4,1.4,1.55)):
            slots=[(round(ox+(x-(cols-1)/2)*dx,6),round(oy+(y-1)*dy,6))
                   for y in range(3) for x in range(cols)]
            slots=[p for p in slots if p not in fixed.values()]
            if len(slots)<len(movable):
                continue
            for seed in range(4):
                check_deadline(deadline)
                rng=random.Random(8000+seed*19+cols)
                order=list(range(len(slots)));rng.shuffle(order)
                def positions(order):
                    assigned=dict(fixed)
                    assigned.update((i,slots[j]) for i,j in zip(movable,order))
                    return tuple(assigned[i] for i in range(len(ids)))
                score=_cost(positions(order),edges,cross_pairs)
                best=(score,order[:])
                for j in range(ANNEAL_STEPS):
                    check_deadline(deadline)
                    a,b=rng.sample(range(len(order)),2);order[a],order[b]=order[b],order[a]
                    new=_cost(positions(order),edges,cross_pairs);temperature=1.5*(1-j/ANNEAL_STEPS)+.02
                    if new<=score or rng.random()<math.exp(min(0,(score-new)/temperature)):
                        score=new
                        if new<best[0]:best=(new,order[:])
                    else:order[a],order[b]=order[b],order[a]
                candidates.append((best[0],positions(best[1])))
        seen=set()
        for score,positions in sorted(candidates)[:MAX_TRIALS]:
            check_deadline(deadline)
            if positions in seen:continue
            seen.add(positions)
            moves=tuple(Move(k,board.nodes[k]["label"],(board.nodes[k]["x"],board.nodes[k]["y"]),p)
                        for k,p in zip(ids,positions)
                        if (board.nodes[k]["x"],board.nodes[k]["y"])!=p)
            try:
                # Each trial reconstructs the one original transaction on
                # scratch, preserving the same graph/history/allocator.
                trial=board.stage(document)
                _apply_moves(board,trial,moves)
                layout=build_geometry(trial,deadline=deadline)
                check_deadline(deadline)
                return ReflowPlan(_key(board),_digest(document),_key(trial),moves,FrozenGeometry.capture(layout))
            except Rejected:
                # A failed candidate is not a partial edit. All trials share
                # the same absolute time budget, including exhausted routes.
                check_deadline(deadline)
        return None
    except (Rejected,ValueError,TypeError,KeyError,OverflowError):
        return None
