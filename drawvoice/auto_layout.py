"""Deterministic host placement for unanchored new nodes, never a semantic parser.

The model supplies the validated operation and label. Only the coordinates of
that new node are chosen here. The same pure geometry as the renderer must fit;
all existing node coordinates and directed endpoints remain untouched.
"""
from math import ceil, floor
from types import SimpleNamespace
from time import monotonic

from .board import LIMIT, POSITION_LIMIT, LayoutRejected, Rejected, check_placement
from .geometry import TIGHT, build_geometry
from .orthogonal_routes import ROUTING_SECONDS, RouteBudgetExceeded, check_deadline


def _ordinary_positions(nodes, last):
    """Old rightward placement first, then a bounded row-major wrap.

    The fractional lattice follows the last node, including after host drag.
    A wrapped row starts as far left as the current node span allows, without
    gratuitously extending it. Downward rows precede upward rows, following
    ordinary reading order. No coordinate is outside the Board's existing
    limits; search at most two bounded 13-by-11 lattices (last-node and
    original integer board grid).
    """
    ref = nodes.get(last)
    if ref is None and not nodes:
        yield 0, 0
        return
    if ref is None:
        # Legacy or caller-owned removal may have cleared the last pointer.
        # Use the newest surviving node, not a colliding origin.
        ref = next(reversed(nodes.values()))
    x, y = ref["x"], ref["y"]
    occupied = {(v["x"], v["y"]) for v in nodes.values()}
    xs, ys = zip(*occupied)
    left, right = max(-POSITION_LIMIT, max(xs)-6), min(POSITION_LIMIT, min(xs)+6)
    bottom, top = max(-POSITION_LIMIT, max(ys)-5), min(POSITION_LIMIT, min(ys)+5)
    columns = range(ceil(left-x), floor(right-x)+1)
    rows = range(ceil(bottom-y), floor(top-y)+1)
    min_x, max_x = min(xs), max(xs)

    def admissible(point):
        return (left <= point[0] <= right and bottom <= point[1] <= top
                and point not in occupied)

    yielded = set()
    # Exactly the previously implemented rightward first-free candidate.
    for step in range(1, LIMIT+1):
        point = x+step, y
        if point not in occupied:
            if admissible(point):
                yield point
                yielded.add(point)
            break

    # Stay within existing width when wrapping before widening the footprint.
    # Choose nearby rows first, preferring downward movement on equal distance.
    def row_order(i):
        return abs(i), i > 0

    candidates = {(x+dx, y+dy) for dy in rows for dx in columns}
    # A fractional host drag should not make ordinary integer-grid cells
    # unreachable. Include that original board lattice too.
    candidates.update((X,Y) for Y in range(ceil(bottom),floor(top)+1)
                      for X in range(ceil(left),floor(right)+1))
    def order(point):
        X, Y = point
        widening = not (min_x <= X <= max_x)
        side = 0 if min_x <= X <= max_x else min(abs(X-min_x), abs(X-max_x))
        # Finish a wrapped row left-to-right, reuse earlier holes, grow width
        # only after legal cells in the existing horizontal footprint.
        return widening, *row_order(Y-y), side, X

    for point in sorted(candidates, key=order):
        if point not in yielded and admissible(point):
            yield point


# Start ordinary diagrams rightward, then preserve a broad middle corridor for
# captions and arrows. This source-neutral sequence controls only new nodes;
# no previously placed or manually dragged object is moved.
_RING=tuple([(i,0) for i in range(4)]+[(i,-2.5) for i in reversed(range(4))]
            +[(i,-1.25) for i in range(4)])


def _positions(nodes,last,*,outer_bays=False):
    if not nodes:
        yield 0,0
        return
    first=next(iter(nodes.values())); ox,oy=first['x'],first['y']
    used={(v['x'],v['y']) for v in nodes.values()}
    translated=tuple((ox+x,oy+y) for x,y in _RING)
    # Once an entire captioned perimeter is occupied, leave one empty cell
    # between the existing dense graph and new perimeter bays. This avoids
    # immediately occupying the middle wire/annotation corridor. Exact fit
    # and collision checks still decide whether the additional bay can be used.
    extension=tuple((ox+x,oy+y) for x in (-2,5) for y in (0,-1.25,-2.5))
    inward=tuple((ox+x,oy+y) for x in (-1.5,4.5) for y in (0,-2.5))
    if outer_bays and set(translated[:8])<=used and used<=set(translated+extension+inward):
        ref=nodes.get(last,first)
        bays=sorted(extension,key=lambda p:abs(p[0]-ref['x'])+abs(p[1]-ref['y']))
        # After occupying a perimeter corner bay, keep its middle approach
        # corridor free for caption shafts. Prefer the opposite vertical
        # corner on that same flank, half a cell inward so existing total
        # diagram width need not grow. This mirror rule depends only on the
        # positions already occupied, never on labels or future edges.
        x,y=ref['x'],ref['y']
        opposite=()
        if x in (ox-2,ox+5) and y in (oy,oy-2.5):
            opposite=((ox-1.5 if x==ox-2 else ox+4.5,oy-2.5 if y==oy else oy),)
        pattern=opposite+tuple(bays)+translated
    else:pattern=translated if used<=set(translated) else ()
    offered=tuple(p for p in pattern if p not in used and all(-POSITION_LIMIT<=v<=POSITION_LIMIT for v in p))
    yield from offered
    for p in _ordinary_positions(nodes,last):
        if p not in offered:yield p


def default_position(nodes, edges, last, ident, spec):
    """Find the first existing-geometry-compatible cell without mutating inputs.

    A candidate that would require an unreadable fit, overlap or invalid edge
    route is not admitted. Explicit anchor/direction is handled by Board.apply
    and never enters this automatic search.
    """
    if len(nodes) >= LIMIT:
        raise Rejected("Canvas limit reached.")
    deadline = monotonic() + ROUTING_SECONDS
    candidate_nodes = dict(nodes)
    # Reserve the wider corridor only when the graph actually has explicit
    # captions; compact uncaptained boards keep their former 24-node packing.
    captioned=sum(bool(e.get("caption")) for e in edges.values())
    # An outer bay is warranted only for a genuinely dense captioned graph,
    # not a plain cluster or a diagram with just one labelled connection.
    positions=_positions(nodes,last,outer_bays=captioned>=len(nodes)) if captioned else _ordinary_positions(nodes,last)
    for x, y in positions:
        candidate_nodes[ident] = dict(spec, x=x, y=y)
        try:
            check_deadline(deadline)
            check_placement(candidate_nodes, edges)
            # Do the cheap node-only fit before trying existing wire routes.
            # A dense board may reject nearly every cell on this first check.
            build_geometry(SimpleNamespace(nodes=candidate_nodes, edges={}), deadline=deadline)
            if edges:
                build_geometry(SimpleNamespace(nodes=candidate_nodes, edges=edges), deadline=deadline)
            check_deadline(deadline)
        except RouteBudgetExceeded as exc:
            # A single budget covers all candidate placements. Do not spend
            # a fresh wall budget per cell or swallow this transient refusal.
            raise LayoutRejected("Automatic placement budget exhausted. Move an object and try again.") from exc
        except Rejected:
            continue
        return x, y
    raise LayoutRejected(TIGHT)
