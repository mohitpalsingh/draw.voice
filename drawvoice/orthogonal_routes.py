"""Bounded rectilinear visibility search for otherwise rejected connectors.

No interpretation, placement or rendering occurs here. A crossing is permitted
only where two independent straight shafts meet at right angles, clear of their
ends, labels, and any other crossing. The later shaft has an actual empty gap,
not a background-colored stroke (which would hide the canvas grid or other ink).
"""
from bisect import bisect_left, bisect_right
from heapq import heappop, heappush
from itertools import count
import math
from time import monotonic

from .board import Rejected

GAP = 7.0
CROSS_MARGIN = 15.0
WIRE_CLEAR = 8.0
BEND_COST = 20.0
CROSS_COST = 90.0
STEP = 24.0
MAX_AXIS = 150
MAX_VISITS = 36000
MAX_CANDIDATES = 96
MAX_BENDS = 10
ROUTING_SECONDS = .9


class RouteBudgetExceeded(Rejected):
    """The deterministic search is not allowed to stall the desktop."""


def check_deadline(deadline):
    if monotonic() >= deadline:
        raise RouteBudgetExceeded("Connector routing budget exhausted. Move an object and try again.")


def visible_segments(edge):
    """Return polylines with actual holes at validated crossings.

    Keep the original single polyline for old/no-crossing routes; this preserves
    their original appearance, arrow-tip attachment and SVG metadata.
    """
    if not edge.gaps:
        return (edge.path,)
    paths, current = [], [edge.path[0]]
    for a, b in zip(edge.path, edge.path[1:]):
        axis = 0 if a[1] == b[1] else 1
        length = abs(b[axis]-a[axis])
        sign = 1 if b[axis] > a[axis] else -1
        hits = sorted((sign*(p[axis]-a[axis]), p) for p in edge.gaps
                      if p[1-axis] == a[1-axis] and 0 < sign*(p[axis]-a[axis]) < length)
        for _, p in hits:
            before = list(p); before[axis] -= sign*GAP
            after = list(p); after[axis] += sign*GAP
            current.append(tuple(before)); paths.append(tuple(current))
            current = [tuple(after)]
        current.append(b)
    if len(current) > 1:
        paths.append(tuple(current))
    return tuple(paths)


def _axis(a, b):
    if a[0] == b[0] and a[1] != b[1]:
        return 1
    if a[1] == b[1] and a[0] != b[0]:
        return 0
    return None


def _direction(a,b):
    axis=_axis(a,b)
    return 2*axis+int(a[axis]<b[axis])


def _near(a, b, distance):
    return math.dist(a,b) < distance


def _cross(a,b,c,d):
    """Strictly interior crossing center or None; no end touching or T join."""
    ax, bx = _axis(a,b), _axis(c,d)
    if ax is None or bx is None or ax == bx:
        return None
    p = (c[0],a[1]) if ax == 0 else (a[0],c[1])
    if (min(a[ax], b[ax]) + CROSS_MARGIN <= p[ax] <= max(a[ax], b[ax]) - CROSS_MARGIN and
            min(c[bx], d[bx]) + CROSS_MARGIN <= p[bx] <= max(c[bx], d[bx]) - CROSS_MARGIN):
        return p
    return None


def route_extent(nodes,placed):
    from .geometry import bounds, union
    rectangles=([n.outer for n in nodes.values()]+[bounds(e.path).grow(7) for e in placed.values()]
                +[e.label.box for e in placed.values() if e.label])
    return union(rectangles) if rectangles else None


def fit_predicate(nodes,placed,path,*,extent=None):
    """Compute a path's remaining frame capacity once for candidate captions."""
    from .geometry import FRAME, bounds, union
    base=route_extent(nodes,placed) if extent is None else extent
    route=bounds(path).grow(7)
    ext=union([base,route]) if base is not None else route
    def accepts(label):
        r=label.box if label else ext
        x0,x1=min(ext.x0,r.x0)-4,max(ext.x1,r.x1)+4
        y0,y1=min(ext.y0,r.y0)-4,max(ext.y1,r.y1)+4
        # Match build_geometry's strict arithmetic, including the .87 boundary.
        return min(1.,(FRAME[2]-FRAME[0])/max(1.,x1-x0),
                   (FRAME[3]-FRAME[1])/max(1.,y1-y0))>=.87
    return accepts


def fits_route(nodes, placed, path, label):
    """The same .87 fit floor, including arrow tips and caption rectangle."""
    return fit_predicate(nodes,placed,path)(label)


def _blocked_grid(xs,ys,obstacles,wires):
    # Mark the same strict occupied rectangles on sorted axes using range
    # fills. This replaces a full obstacles-times-vertices scan while preserving
    # every clearance predicate exactly, including near-wire corner exclusions.
    blocked=[bytearray(len(xs)) for _ in ys]
    def block(x0,y0,x1,y1):
        i,j=bisect_right(xs,x0),bisect_left(xs,x1)
        u,v=bisect_right(ys,y0),bisect_left(ys,y1)
        if i>=j:return
        ones=b'\x01'*(j-i)
        for k in range(u,v):blocked[k][i:j]=ones
    for r in obstacles:block(r.x0,r.y0,r.x1,r.y1)
    for a,b,_ in wires:
        if a[0]==b[0]:block(a[0]-WIRE_CLEAR-1.25,min(a[1],b[1])-WIRE_CLEAR,
                             a[0]+WIRE_CLEAR+1.25,max(a[1],b[1])+WIRE_CLEAR)
        else:block(min(a[0],b[0])-WIRE_CLEAR,a[1]-WIRE_CLEAR-1.25,
                   max(a[0],b[0])+WIRE_CLEAR,a[1]+WIRE_CLEAR+1.25)
    return blocked


def route_edge(key, edge, nodes, placed, rank, *, deadline=None):
    from .geometry import (Edge, DIRS, FRAME, _port, _simplify, _label_for,
                           span, padded_span, bounds, union)
    deadline=min(monotonic()+ROUTING_SECONDS,deadline) if deadline is not None else monotonic()+ROUTING_SECONDS
    check_deadline(deadline)

    def fail():
        raise Rejected("No clear connector or label route. Move an object and try again.")

    src, dst = nodes[edge['from']], nodes[edge['to']]
    text = edge.get('caption', edge['label'])
    width = 360 if 'caption' in edge else 255
    labels = [e.label.box.grow(4) for e in placed.values() if e.label]
    node_obstacles=[(n,n.outer.grow(7)) for n in nodes.values()]
    obstacles = [rect for _,rect in node_obstacles] + labels
    occupied = [n.outer.grow(5) for n in nodes.values()] + labels
    crossing_clearance=[r.grow(CROSS_MARGIN) for r in occupied]
    wires = [(a,b,span(a,b).grow(WIRE_CLEAR)) for e in placed.values() for a,b in zip(e.path,e.path[1:])]
    old_gaps = [p for e in placed.values() for p in e.gaps]
    wire_boxes = [span(a,b).grow(3.1) for a,b,_ in wires]
    extent = route_extent(nodes,placed)
    maxw=(FRAME[2]-FRAME[0])/.87-15
    maxh=(FRAME[3]-FRAME[1])/.87-15
    lo_x, hi_x = max(extent.x0-145.,extent.x1-maxw), min(extent.x1+145.,extent.x0+maxw)
    lo_y, hi_y = max(extent.y0-145.,extent.y1-maxh), min(extent.y1+145.,extent.y0+maxh)
    if lo_x>=hi_x or lo_y>=hi_y:
        fail()

    # Port positions are deterministic and grounded in actual node perimeters.
    # Additional lanes are legal only when they are safely away from corners.
    preferred=(0,-15,15,-25,25)[min(rank,4)]
    lane_values=tuple(dict.fromkeys((preferred,0,-15,15,-25,25)))
    def terminals(n):
        for direction in DIRS:
            dx,dy=direction
            half=(n.front.y1-n.front.y0 if dx else n.front.x1-n.front.x0)/2
            for lane in lane_values:
                if abs(lane)>half-12:
                    continue
                p=_port(n,direction,lane)
                q=(p[0]+dx*20,p[1]+dy*20)
                # A straight terminal stub is never allowed to cross a wire or
                # touch another node, even on the shared end of a reverse link.
                box=span(p,q).grow(2)
                if any(box.intersects(rect) for other,rect in node_obstacles if other is not n):continue
                if any(box.intersects(r) for r in labels) or any(box.intersects(r) for _,_,r in wires):continue
                if not (lo_x <= q[0] <= hi_x and lo_y <= q[1] <= hi_y):continue
                if any(r.contains(q) for r in obstacles):continue
                yield p,q,0 if dx else 1,abs(lane-preferred)*.09
    starts,ends=list(terminals(src)),list(terminals(dst))
    if not starts or not ends:fail()

    def axis_values(lo,hi,coord):
        # Regular gutters plus exact obstacle-clearance and port coordinates.
        vals={lo,hi}
        i=math.ceil(lo/STEP)
        while i*STEP<hi:
            vals.add(i*STEP); i+=1
        for r in obstacles:
            u,v=(r.x0,r.x1) if coord==0 else (r.y0,r.y1)
            vals.update(p for p in (u-1,v+1) if lo<=p<=hi)
        for a,b,_ in wires:
            if a[coord]==b[coord]:
                vals.update(v for v in (a[coord]-15.,a[coord]+15.) if lo<=v<=hi)
        vals.update(q[coord] for _,q,_,_ in starts+ends)
        return sorted(vals)
    xs,ys=axis_values(lo_x,hi_x,0),axis_values(lo_y,hi_y,1)
    if max(len(xs),len(ys))>MAX_AXIS:fail()

    # Each row/column stores the neighboring unobstructed grid vertices. A
    # single hop may cross one or more wires, but only with a witnessed gap.
    # Interior vertices in a crossing clearance zone cannot become corners.
    blocked=_blocked_grid(xs,ys,obstacles,wires)
    # Pre-filter the fixed transverse strip exactly as Rect.intersects
    # would for a horizontal or vertical padded segment. Each surviving
    # obstacle then needs only the strict along-axis interval test.
    row_obstacles={y:[(r.x0,r.x1) for r in obstacles if r.y0<y+1.25 and r.y1>y-1.25] for y in ys}
    row_wires={y:[w for w in wires if w[2].y0<y+1.25 and w[2].y1>y-1.25] for y in ys}
    col_obstacles={x:[(r.y0,r.y1) for r in obstacles if r.x0<x+1.25 and r.x1>x-1.25] for x in xs}
    col_wires={x:[w for w in wires if w[2].x0<x+1.25 and w[2].x1>x-1.25] for x in xs}
    adjacent={}
    for j,y in enumerate(ys):
        check_deadline(deadline)
        for i,x in enumerate(xs):
            if not blocked[j][i]:adjacent[x,y]=[]
    done_lines=set()
    def emit_line(axis,fixed):
        if (axis,fixed) in done_lines:return
        done_lines.add((axis,fixed))
        check_deadline(deadline)
        changing=xs if axis==0 else ys
        obs=(row_obstacles if axis==0 else col_obstacles)[fixed]
        ws=(row_wires if axis==0 else col_wires)[fixed]
        row=[p for v in changing if (p:=((v,fixed) if axis==0 else (fixed,v))) in adjacent]
        candidates=set(zip(row,row[1:]))
        coords=[p[axis] for p in row]
        # A perpendicular crossing is a complete hop between points at
        # least CROSS_MARGIN away; nearer valid grid vertices remain useful
        # for parallel lanes but must not split the crossing itself.
        for c,d,_ in ws:
            if _axis(c,d)==axis:continue
            left=bisect_right(coords,c[axis]-CROSS_MARGIN)-1
            right=bisect_left(coords,c[axis]+CROSS_MARGIN)
            if left>=0 and right<len(row):
                candidates.add((row[left],row[right]))
        for a,b in sorted(candidates):
            # Both endpoints came from the ordered row/column. min/max
            # in padded_span therefore reduce to these same endpoints.
            lo,hi=a[axis]-1.25,b[axis]+1.25
            obstructed=False
            for u,v in obs:
                if lo<v and u<hi:
                    obstructed=True
                    break
            if obstructed:continue
            gaps=[]
            for c,d,r in ws:
                u,v=(r.x0,r.x1) if axis==0 else (r.y0,r.y1)
                if not (lo<v and u<hi):continue
                p=_cross(a,b,c,d)
                if p is None or any(_near(p,q,2*CROSS_MARGIN) for q in old_gaps+gaps):break
                if any(r.contains(p) for r in crossing_clearance):break
                gaps.append(p)
            else:
                price=math.dist(a,b)+CROSS_COST*len(gaps)
                # All row candidates are ordered by the changing coordinate.
                # Store the exact direction in the immutable adjacency hop
                # once, rather than re-deriving it on every A* expansion.
                direction=2*axis+int(a[axis]<b[axis])
                adjacent[a].append((b,axis,price,direction)); adjacent[b].append((a,axis,price,direction^1))
    complete_vertices=set()
    def neighbors(q):
        if q not in complete_vertices:
            emit_line(0,q[1]);emit_line(1,q[0])
            complete_vertices.add(q)
        return adjacent[q]

    end_at={}
    for p,q,axis,cost in ends:
        if q in adjacent:end_at.setdefault(q,[]).append((p,axis,cost))
    if not end_at:fail()
    minx,maxx=min(p[0] for p in end_at),max(p[0] for p in end_at)
    miny,maxy=min(p[1] for p in end_at),max(p[1] for p in end_at)
    x_estimate={x:max(minx-x,0,x-maxx) for x in xs}
    y_estimate={y:max(miny-y,0,y-maxy) for y in ys}
    def estimate(q):
        return x_estimate[q[0]]+y_estimate[q[1]]

    def checked(path):
        """Recheck whole simplified path independently after graph search."""
        if not 2<=len(path)<=MAX_BENDS+2:return None
        seg=list(zip(path,path[1:])); boxes=[padded_span(a,b,1.25) for a,b in seg]
        if any(_axis(a,b) is None for a,b in seg):return None
        if any(box.intersects(rect) for box in boxes for n,rect in node_obstacles
               if n is not src and n is not dst):return None
        if any(box.intersects(src.outer.grow(4)) for box in boxes[1:]) or any(box.intersects(dst.outer.grow(4)) for box in boxes[:-1]):return None
        if any(box.intersects(r) for box in boxes for r in labels):return None
        # No self-crossing, folded paths, or collinear overlap with other edges.
        if any(box.intersects(other) for i,box in enumerate(boxes) for other in boxes[i+2:]):return None
        gaps=[]
        for (a,b),box in zip(seg,boxes):
            for c,d,r in wires:
                if not box.intersects(r):continue
                p=_cross(a,b,c,d)
                if p is None or any(_near(p,q,2*CROSS_MARGIN) for q in old_gaps+gaps):return None
                if any(r.contains(p) for r in crossing_clearance):return None
                gaps.append(p)
        accept=fit_predicate(nodes,placed,path,extent=extent)
        if not accept(None):return None
        label=_label_for(path,text,22,occupied,wire_boxes+boxes,width,accept=accept,allow_callout="caption" in edge)
        if text and label is None:return None
        if not accept(label):return None
        return Edge(path,label,edge['heads'],edge['color'],tuple(gaps))

    # Deterministic multi-source A* with an admissible Manhattan-distance
    # lower bound to the target-port bounding box. Direction stays in state;
    # lazily generated rows/columns are identical to the eager graph.
    # Multiple terminal lanes give bounded alternatives when shortest path has
    # no free label. Never mutate the placed routes when a candidate fails.
    for bend_cost in (BEND_COST, 48.):
        frontier=[]; serial=count(); scores={}; predecessor={}; origin={}
        for p,q,axis,penalty in starts:
            if q not in adjacent:continue
            state=q,_direction(p,q)
            cost=20+penalty
            if cost<scores.get(state,math.inf):
                scores[state]=cost; predecessor[state]=None; origin[state]=p
                heappush(frontier,(cost+estimate(q),next(serial),cost,state))
        visited=attempts=pops=0
        while frontier and visited<MAX_VISITS and attempts<MAX_CANDIDATES:
            pops+=1
            if pops%64==0:check_deadline(deadline)
            _,_,cost,state=heappop(frontier)
            if cost!=scores.get(state):continue
            visited+=1
            q,heading=state
            for p,last_axis,_ in end_at.get(q,()):
                if _direction(q,p)==heading^1:continue
                attempts+=1
                trace=[]; cursor=state
                while cursor is not None:
                    trace.append(cursor[0]); prev=predecessor[cursor]
                    if prev is None:trace.append(origin[cursor])
                    cursor=prev
                path=_simplify((*reversed(trace),p))
                candidate=checked(path)
                if candidate is not None:
                    check_deadline(deadline)
                    return candidate
            for nxt,n_axis,price,next_heading in neighbors(q):
                if next_heading==heading^1:continue
                nxt_state=nxt,next_heading
                total=cost+price+(bend_cost if heading//2!=n_axis else 0)
                if total<scores.get(nxt_state,math.inf):
                    scores[nxt_state]=total; predecessor[nxt_state]=state
                    heappush(frontier,(total+estimate(nxt),next(serial),total,nxt_state))
    fail()
