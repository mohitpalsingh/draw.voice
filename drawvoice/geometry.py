"""Layout in design pixels, with one shared fit for both SVG and the native viewport.

Nodes retain their logical grid positions. The camera only pans if content actually
reaches its margin, then shrinks only if translation alone cannot fit the drawing.
We reject an unreadable drawing rather than publish an invisible edit.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import math
import random
from threading import Lock
from time import monotonic

from .board import Rejected, LIMIT
from .metrics import advance

W, H = 1280., 720.
FRAME = (26., 80., 1254., 590.)  # stable chrome-safe drawing area
DX, DY = 240., 145.
PAPER, INK = "#FAF8F2", "#282B31"
FILL = {"blue":"#DBEAF5", "green":"#DEECD8", "white":"#FFFDF8", "red":"#F8DBD6",
        "gold":"#F7E6BB", "teal":"#D5EDE6", "gray":"#E7E8E5"}
STROKE = {"blue":"#375B76", "green":"#446542", "white":INK, "red":"#8F443E",
          "gold":"#805926", "teal":"#34685E", "gray":"#535960"}
HEAD_LENGTH, HEAD_HALF = 12., 4.8
TIGHT = "This drawing will not fit legibly. Move an object or use a smaller diagram."
CALLOUT_INK = "#69645E"


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    def grow(self, d):
        return Rect(self.x0-d, self.y0-d, self.x1+d, self.y1+d)

    def intersects(self, r):
        return self.x0 < r.x1 and r.x0 < self.x1 and self.y0 < r.y1 and r.y0 < self.y1

    def contains(self, p):
        return self.x0 < p[0] < self.x1 and self.y0 < p[1] < self.y1


def bounds(points):
    xs, ys = zip(*points)
    return Rect(min(xs), min(ys), max(xs), max(ys))


def span(a, b):
    # Two endpoints do not need the generic point-cloud transpose. Preserve
    # the exact same min/max operation and tie order on each coordinate.
    return Rect(min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1]))


def padded_span(a,b,d):
    # Equivalent to span(a,b).grow(d), without the intermediate rectangle.
    return Rect(min(a[0],b[0])-d,min(a[1],b[1])-d,max(a[0],b[0])+d,max(a[1],b[1])+d)


def around(x, y, w, h):
    return Rect(x-w/2, y-h/2, x+w/2, y+h/2)


def union(rectangles):
    return Rect(min(r.x0 for r in rectangles), min(r.y0 for r in rectangles),
                max(r.x1 for r in rectangles), max(r.y1 for r in rectangles))


@dataclass(frozen=True)
class Lettering:
    value: str
    x: float
    y: float
    size: float
    width: float
    color: str = INK
    leader: tuple = ()  # optional annotation only; never a semantic edge or arrowhead

    @property
    def text_box(self):
        return around(self.x, self.y, self.width+4, self.size*1.17)

    @property
    def box(self):
        # Reserve the caption and its entire non-semantic leader for collision
        # checks against later connectors and for camera fitting.
        return union([self.text_box,span(*self.leader).grow(2)]) if self.leader else self.text_box


@dataclass(frozen=True)
class Node:
    center: tuple
    kind: str
    front: Rect
    outer: Rect
    outlines: tuple
    labels: tuple
    color: str


@dataclass(frozen=True)
class Edge:
    path: tuple
    label: Lettering | None
    heads: str
    color: str
    gaps: tuple = ()  # crossing centers; never infer a graph junction


@dataclass(frozen=True)
class Drawing:
    nodes: dict
    edges: dict
    scale: float
    tx: float
    ty: float

    def pt(self, p):
        return (self.tx+self.scale*p[0], self.ty+self.scale*p[1])


def arrow_tip(tip,inside):
    dx,dy=inside[0]-tip[0],inside[1]-tip[1]
    mag=math.hypot(dx,dy); dx,dy=dx/mag,dy/mag
    x,y=tip[0]+dx*HEAD_LENGTH,tip[1]+dy*HEAD_LENGTH
    return (tip,(x-dy*HEAD_HALF,y+dx*HEAD_HALF),(x+dy*HEAD_HALF,y-dx*HEAD_HALF))


def leader_segments(leader):
    """Paint a dashed annotation without giving it an arrowhead or graph identity."""
    if not leader:
        return ()
    a,b=leader
    length=math.dist(a,b)
    if not length:
        return ()
    def at(d):
        return tuple(x+(y-x)*d/length for x,y in zip(a,b))
    return tuple((at(d),at(min(d+4,length))) for d in range(0,math.ceil(length),8))


def _letter(value, x, y, size, color=INK):
    return Lettering(value, x, y, size, advance(value, size), color)


def _wrap(value, maxwidth, maxlines):
    # Keep words and whitespace intact, including punctuation inside quoted names.
    # First try a single line. Only split between whitespace-delimited words.
    for size in (27, 25, 23, 21, 20):
        if advance(value, size) <= maxwidth:
            return [value], size
    if maxlines == 1:
        raise Rejected(TIGHT)
    import re
    words = re.findall(r'\S+\s*|\s+', value)
    for size in (23, 22, 21, 20):
        lines, current = [], ''
        for word in words:
            if advance((current+word).rstrip(), size) > maxwidth and current:
                lines.append(current.rstrip())
                current = ''
            current += word
        if current:
            lines.append(current.rstrip())
        if len(lines) <= maxlines and all(advance(s, size) <= maxwidth for s in lines):
            return lines, size
    raise Rejected(TIGHT)


def _outline(rect, kind, key):
    """Jitter the midpoint of each edge, not the tip docking ports or text."""
    rng = random.Random(int.from_bytes(hashlib.blake2s(key.encode(),digest_size=4).digest(),'big'))
    x0,y0,x1,y1 = rect.x0,rect.y0,rect.x1,rect.y1
    w,h=x1-x0,y1-y0
    if kind=="circle":
        cx,cy=x0+w/2,y0+h/2
        pts=[]
        for i in range(48):
            a=2*math.pi*i/48
            jitter = 0 if i%12==0 else rng.uniform(-.7,.7)
            pts.append((cx+(w/2+jitter)*math.cos(a),cy+(h/2+jitter)*math.sin(a)))
        return tuple(pts)
    points=[(x0+8,y0),(x0+w*.30,y0+rng.uniform(-1.3,1.3)),(x0+w*.52,y0),(x1-8,y0),
            (x1-2,y0+2),(x1,y0+7),(x1+rng.uniform(-.9,.9),y0+h*.34),(x1,y0+h*.50),
            (x1,y1-8),(x1-2,y1-3),(x1-8,y1),(x0+w*.63,y1+rng.uniform(-1.3,1.3)),
            (x0+w*.5,y1),(x0+8,y1),(x0+2,y1-2),(x0,y1-8),(x0,y0+h*.5),
            (x0+rng.uniform(-.9,.9),y0+h*.31),(x0,y0+8),(x0+2,y0+2)]
    return tuple(points)


def visible_outlines(node):
    """Yield (path, closed face). Only the exposed parts of the stack backs
    are stroked. A GPU that batches fills before strokes cannot see through
    the front card and put a horizontal line across the count.
    """
    for i, outline in enumerate(node.outlines):
        if i == len(node.outlines)-1:
            yield outline, True
            continue
        # Stacks are translated up/right, so every concealed point of the
        # adjacent back card is hidden by the next card's aligned front edge.
        mask=bounds(node.outlines[i+1]).grow(1)
        for a,b in zip(outline,outline[1:]+outline[:1]):
            dx,dy=b[0]-a[0],b[1]-a[1]
            lo,hi=0.,1.
            for v,delta,mn,mx in ((a[0],dx,mask.x0,mask.x1),(a[1],dy,mask.y0,mask.y1)):
                if not delta:
                    if v<mn or v>mx:
                        lo,hi=1,0
                        break
                else:
                    t1,t2=sorted(((mn-v)/delta,(mx-v)/delta))
                    lo,hi=max(lo,t1),min(hi,t2)
            intervals=((0.,1.),) if lo>=hi else ((0.,lo),(hi,1.))
            for t,u in intervals:
                if u>t+1.e-7:
                    yield ((a[0]+t*dx,a[1]+t*dy),(a[0]+u*dx,a[1]+u*dy)),False


def _node(k,n):
    x, y = n["x"]*DX, -n["y"]*DY
    kind, count = n["kind"], n.get("instances",1)
    maxwidth = 130 if kind=="circle" else 182
    lines, size = _wrap(n["label"], maxwidth, 2)
    maxtext = max(advance(v,size) for v in lines)
    if kind=="circle":
        w=h=max(96, math.hypot(maxtext+12,len(lines)*size*1.13)+10)
    elif kind=="text":
        w,h=maxtext+8,len(lines)*size*1.12+8
    else:
        w,h=max(142,maxtext+24),max(84 if count>1 else 70,len(lines)*size*1.15+(36 if count>1 else 15))
    front = around(x,y,w,h)
    rects = [around(x+i*5.5,y-i*5.5,w,h) for i in range(min(count,3))] if kind!="text" else [front]
    outlines = tuple(_outline(r,kind,k+":"+str(i)) for i,r in reversed(list(enumerate(rects)))) if kind!="text" else ()
    labels = tuple(_letter(v,x,y+(i-(len(lines)-1)/2)*size*1.1-(10 if count>1 else 0),size,
                           STROKE[n["color"]] if kind=="text" else INK)
                   for i,v in enumerate(lines))
    if count>1:
        labels+=(_letter(f"×{count}",x,y+h/2-15,20,STROKE[n["color"]]),)
    return Node((x,y),kind,front,union(rects),outlines,labels,n["color"])


DIRS=((1,0),(-1,0),(0,1),(0,-1))


def _port(n,d,lane):
    x,y=n.center; dx,dy=d; b=n.outer
    if n.kind=="circle":
        r=(n.front.x1-n.front.x0)/2
        depth=math.sqrt(max(0, r*r-lane*lane))
        return (x+dx*depth+abs(dy)*lane, y+dy*depth+abs(dx)*lane)
    if dx:
        return (b.x1 if dx>0 else b.x0, y+lane)
    return (x+lane, b.y1 if dy>0 else b.y0)


def _simplify(points):
    clean=[]
    for p in points:
        if clean and p==clean[-1]:
            continue
        if len(clean)>1:
            ax,ay=clean[-2]; bx,by=clean[-1]; px,py=p
            if ax==bx==px or ay==by==py:
                if (bx-ax)*(px-bx)+(by-ay)*(py-by) < 0:
                    return ()  # doubling back could traverse its own node
                clean[-1]=p
                continue
        clean.append(p)
    return tuple(clean)


def _label_for(path, value, size, occupied, wires, max_width=255, *, accept=None, allow_callout=False):
    if not value:
        return None
    width=advance(value,size)
    if width>max_width:
        return None
    segments=list(zip(path,path[1:]))
    segments.sort(key=lambda pair:-math.dist(*pair))
    blockers=occupied+wires
    for a,b in segments:
        for t in (.5,.35,.65,.2,.8):
            X,Y=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
            for side in (-1,1):
                if a[1]==b[1]:
                    x,y=X,Y+side*(8+size*.6)
                else:
                    x,y=X-side*(10+width/2),Y
                item=Lettering(value,x,y,size,width)
                rect=item.box.grow(3)
                if not any(rect.intersects(o) for o in blockers) and (accept is None or accept(item)):
                    return item
    # The legacy five fractions are enough for most small sketches. For a
    # busy wire, derive the actual free intervals on each side rather than
    # missing a narrow legal caption position between those samples. Font,
    # clearance, and association with the same shaft are all unchanged.
    half_w,half_h=(width+4)/2+3,size*1.17/2+3
    for a,b in segments:
        horizontal=a[1]==b[1]
        axis=0 if horizontal else 1
        lo,hi=sorted((a[axis],b[axis]))
        trim=(hi-lo)*.1
        lo,hi=lo+trim,hi-trim
        along_half=half_w if horizontal else half_h
        across_half=half_h if horizontal else half_w
        for side in (-1,1):
            across=(a[1]+side*(8+size*.6) if horizontal else
                    a[0]-side*(10+width/2))
            intervals=[]
            for r in blockers:
                u,v=(r.y0,r.y1) if horizontal else (r.x0,r.x1)
                if u>=across+across_half or v<=across-across_half:continue
                u,v=(r.x0,r.x1) if horizontal else (r.y0,r.y1)
                intervals.append((u-along_half,v+along_half))
            cursor=lo; free=[]
            for u,v in sorted(intervals):
                if v<=cursor:continue
                if u>=hi:break
                if u>cursor:free.append((cursor,min(u,hi)))
                cursor=max(cursor,v)
                if cursor>=hi:break
            if cursor<hi:free.append((cursor,hi))
            # Prefer the space nearest the shaft midpoint; validate the exact
            # label rectangle even at floating-point interval boundaries.
            middle=(lo+hi)/2
            for u,v in sorted(free,key=lambda interval:abs((interval[0]+interval[1])/2-middle)):
                center=(u+v)/2
                x,y=(center,across) if horizontal else (across,center)
                item=Lettering(value,x,y,size,width)
                rect=item.box.grow(3)
                if not any(rect.intersects(r) for r in blockers) and (accept is None or accept(item)):return item
    if allow_callout:
        return _callout_for(path,value,size,width,occupied,wires,accept)
    return None


def _callout_for(path,value,size,width,occupied,wires,accept):
    """Search bounded caption locations connected by a non-semantic leader.

    A leader attaches only inside one straight shaft, away from its ends and
    all earlier wiring. Neither the text nor the leader may touch another
    diagram object. The union rectangle is reserved for all later routes.
    """
    segs=list(zip(path,path[1:]))
    own=[span(a,b).grow(1.25) for a,b in segs]
    # Callers supply previous wires followed by this exact candidate's shafts.
    # Refuse unknown or reordered geometry rather than treating a foreign
    # obstructing wire as the host shaft.
    if not segs or len(wires)<len(own) or list(wires[-len(own):])!=own:return None
    prior=wires[:-len(segs)]
    blockers=occupied+wires
    anchors=[]
    for n,(a,b) in sorted(enumerate(segs),key=lambda z:-math.dist(*z[1])):
        horizontal=a[1]==b[1]
        length=math.dist(a,b)
        if length<35 or (not horizontal and a[0]!=b[0]):continue
        others=occupied+prior+[box for j,box in enumerate(own) if j!=n]
        for t in (.5,.35,.65,.2,.8,.1,.9):
            if min(t,1-t)*length<15:continue
            anchor=(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t)
            anchor_box=around(*anchor,30,30)
            if any(anchor_box.intersects(r) for r in prior):continue
            anchors.append((anchor,horizontal,others))
    # Minimize leader length across all witnessed shafts before considering a
    # more distant caption. This frees gutters without shrinking any text.
    blocked_sides=set()
    for gap in (20,35,55,80,110,145):
        for i,(anchor,horizontal,others) in enumerate(anchors):
            for side in (-1,1):
                if (i,side) in blocked_sides:continue
                if horizontal:
                    x,y=anchor[0],anchor[1]+side*(gap+size*1.17/2)
                    tip=(x,y-side*size*1.17/2)
                else:
                    x,y=anchor[0]+side*(gap+(width+4)/2),anchor[1]
                    tip=(x-side*(width+4)/2,y)
                leader=span(anchor,tip).grow(1.5)
                if any(leader.intersects(r) for r in others):
                    blocked_sides.add((i,side));continue
                item=Lettering(value,x,y,size,width,leader=(anchor,tip))
                if accept is not None and not accept(item):continue
                rect=item.text_box.grow(3)
                if any(rect.intersects(r) for r in blockers):continue
                return item
    return None


def _edge(k,e,nodes,placed,prior,*,deadline=None):
    from .orthogonal_routes import fit_predicate, route_extent, route_edge, check_deadline, ROUTING_SECONDS
    if deadline is None:deadline=monotonic()+ROUTING_SECONDS
    check_deadline(deadline)
    a,b=(nodes[e[key]] for key in ("from","to"))
    extent=route_extent(nodes,placed)
    text = e.get("caption", e["label"])
    # Legacy labels keep the original bounds. Longer explicit captions are
    # still collision-tested against every node, wire, label and camera margin.
    text_width = 360 if "caption" in e else 255
    node_rects=[n.outer.grow(5) for n in nodes.values()]
    labels=[j.label.box.grow(4) for j in placed.values() if j.label]
    wire_boxes=[span(p,q).grow(3.1) for j in placed.values() for p,q in zip(j.path,j.path[1:])]
    ax,ay=a.center; bx,by=b.center
    key=frozenset((e["from"],e["to"]))
    rank=prior.get(key,0); prior[key]=rank+1
    # Independent return lanes without shifting the first connection.
    preferred=(0,-15,15,-25,25)[min(rank,4)]
    occupied=node_rects+labels
    others=[n.outer.grow(7) for n in nodes.values() if n is not a and n is not b]+labels
    src=a.outer.grow(4); dst=b.outer.grow(4)
    # Alternatives share many exact shaft segments. Cache only this edge's
    # immutable geometric collision predicates; never reuse across layouts.
    blockers=others+wire_boxes;segment_cache={}
    # The rectangles are fixed for this edge. A horizontal segment can
    # intersect only blockers whose y intervals strictly overlap its strip,
    # and vice versa. Keep the same precise Rect.intersects boundaries while
    # eliminating repeated transverse tests for equivalent gutters.
    strip_cache={}
    def strip_blocked(box,horizontal):
        key=(horizontal,box.y0,box.y1) if horizontal else (horizontal,box.x0,box.x1)
        intervals=strip_cache.get(key)
        if intervals is None:
            if horizontal:
                intervals=tuple((r.x0,r.x1) for r in blockers if box.y0<r.y1 and r.y0<box.y1)
            else:
                intervals=tuple((r.y0,r.y1) for r in blockers if box.x0<r.x1 and r.x0<box.x1)
            if len(strip_cache)<512:strip_cache[key]=intervals
        lo,hi=(box.x0,box.x1) if horizontal else (box.y0,box.y1)
        for a,b in intervals:
            if lo<b and a<hi:return True
        return False
    def info(p,q):
        key=(p,q) if p<=q else (q,p)
        if key not in segment_cache:
            box=padded_span(p,q,1.25)
            result=(box,strip_blocked(box,p[1]==q[1]) if p[1]==q[1] or p[0]==q[0] else any(box.intersects(r) for r in blockers),
                    box.intersects(src),box.intersects(dst))
            if len(segment_cache)<8192:segment_cache[key]=result
            return result
        return segment_cache[key]
    x_gutters={x for r in occupied+wire_boxes for x in (r.x0-16,r.x1+16)}
    y_gutters={y for r in occupied+wire_boxes for y in (r.y0-16,r.y1+16)}
    def facing(d,x,y):
        return -(d[0]*x+d[1]*y)
    pairs=sorted(((s,t) for s in DIRS for t in DIRS),
                 key=lambda pair:facing(pair[0],bx-ax,by-ay)+facing(pair[1],ax-bx,ay-by))
    # Try direct and orthogonal paths first, then bounded obstacle gutters.
    # The second pass above/below/beside the entire footprint handles a blocked row.
    best=None
    attempts=0
    for detour in (False,True):
        for s,t in pairs:
            for lane in dict.fromkeys((preferred, -15, 15)):
                if abs(lane) > min(a.front.y1-a.front.y0, b.front.y1-b.front.y0)/2-6:
                    continue
                start,end=_port(a,s,lane),_port(b,t,lane)
                stub=15.
                u=(start[0]+s[0]*stub,start[1]+s[1]*stub)
                v=(end[0]+t[0]*stub,end[1]+t[1]*stub)
                ux,uy=u; vx,vy=v
                elbows=[((ux,vy),),((vx,uy),)]
                if detour:
                    xx=x_gutters|{(ux+vx)/2}; yy=y_gutters|{(uy+vy)/2}
                    # An axial gutter behind either outward terminal stub
                    # necessarily doubles back on that stub. The simplified
                    # path would be empty; omit only these provably invalid
                    # bends, retaining the original sorted order of all others.
                    elbows=[((x,uy),(x,vy)) for x in sorted(xx)
                            if s[0]*(x-ux)>=0 and t[0]*(x-vx)>=0]
                    elbows += [((ux,y),(vx,y)) for y in sorted(yy)
                               if s[1]*(y-uy)>=0 and t[1]*(y-vy)>=0]
                for bends in elbows:
                    attempts+=1
                    if attempts%32==0:check_deadline(deadline)
                    path=_simplify((start,u,*bends,v,end))
                    if len(path)<2:
                        continue
                    seg=list(zip(path,path[1:]))
                    cost=sum(math.dist(p,q) for p,q in seg)+18*(len(seg)-1)+abs(lane-preferred)*.09
                    if best and cost>=best[0]:continue
                    # Keep independent paths independent, including reverse arrows.
                    boxes=[]
                    for i,(p,q) in enumerate(seg):
                        box,blocked,near_src,near_dst=info(p,q)
                        if blocked or (i and near_src) or (i<len(seg)-1 and near_dst):break
                        boxes.append(box)
                    if len(boxes)!=len(seg):continue
                    accept=fit_predicate(nodes,placed,path,extent=extent)
                    if not accept(None):continue
                    label=_label_for(path,text,22,occupied,wire_boxes+boxes,text_width,accept=accept,allow_callout="caption" in e)
                    if text and label is None:continue
                    if not accept(label):continue
                    # A long leader reserves otherwise usable routing space.
                    # Prefer an equally clear compact annotation over a shorter
                    # bare shaft with a large detached caption footprint.
                    score=cost+(25+math.dist(*label.leader) if label and label.leader else 0)
                    if best and score>=best[0]:continue
                    best=(score,Edge(path,label,e["heads"],e["color"]))
        if best:
            check_deadline(deadline)
            return best[1]
    return route_edge(k,e,nodes,placed,rank,deadline=deadline)


# Immutable exact route prefixes, shared only inside this process. A prefix
# is independently successful against the *entire* ordered node geometry
# and earlier ordered edges; failed/partial edges never enter the memo.
_ROUTE_PREFIX_LIMIT = 96
_route_cache = OrderedDict()
_route_cache_lock = Lock()
_route_cache_hits = _route_cache_misses = 0


def _route_cache_stats():
    with _route_cache_lock:
        return {"entries":len(_route_cache), "hits":_route_cache_hits, "misses":_route_cache_misses}


def _clear_route_cache():
    global _route_cache_hits, _route_cache_misses
    with _route_cache_lock:
        _route_cache.clear()
        _route_cache_hits = _route_cache_misses = 0


def _prefix_get(key):
    global _route_cache_hits, _route_cache_misses
    with _route_cache_lock:
        value = _route_cache.get(key)
        if value is None:
            _route_cache_misses += 1
        else:
            _route_cache_hits += 1
            _route_cache.move_to_end(key)
        return value


def _prefix_put(key, edges, prior):
    # Both Edge/Node and their constituent geometry are frozen/tuples.
    # Mutable working dictionaries are reconstructed on every cache hit.
    value = tuple(edges.items()), tuple(prior.items())
    with _route_cache_lock:
        _route_cache[key] = value
        _route_cache.move_to_end(key)
        while len(_route_cache) > _ROUTE_PREFIX_LIMIT:
            _route_cache.popitem(last=False)


def build_geometry(board,*,deadline=None):
    from .orthogonal_routes import check_deadline, ROUTING_SECONDS, RouteBudgetExceeded
    deadline=min(monotonic()+ROUTING_SECONDS,deadline) if deadline is not None else monotonic()+ROUTING_SECONDS
    check_deadline(deadline)
    nodes={k:_node(k,n) for k,n in board.nodes.items()}
    if not nodes:return Drawing({}, {}, 1., W/2, (FRAME[1]+FRAME[3])/2)
    node_values=list(nodes.values())
    if any(a.outer.grow(4).intersects(b.outer.grow(4)) for i,a in enumerate(node_values) for b in node_values[i+1:]):
        raise Rejected(TIGHT)
    entries=list(board.edges.items())
    # Include actual measured caption width, not just its text, so a font
    # metric cache eviction/change cannot replay a differently sized label.
    # Preserve node/edge iteration order; _edge uses earlier route order.
    # Function identity also isolates any injected route implementation.
    # The live Board bounds nodes/edges/labels. If a caller supplies a
    # larger or nonstandard scratch object, route it normally but do not
    # retain it in the process-wide cache.
    memo=(len(nodes)<=LIMIT and len(entries)<=48
          and all(type(k) is str and len(k)<=32 and len(n.outlines)<=12
                  and all(len(t.value)<=80 for t in n.labels) for k,n in nodes.items())
          and all(type(k) is str and len(k)<=32 and type(e) is dict and len(e)<=7
                  and all(type(a) is str and len(a)<=16 and type(v) is str and len(v)<=80
                          for a,v in e.items()) for k,e in entries))
    node_key=(_edge,tuple(nodes.items())) if memo else None
    source_keys=({k:(k,tuple(sorted(e.items())),advance(text,22) if text else None)
                  for k,e in entries for text in (e.get("caption",e["label"]),)}
                 if memo else {})
    check_deadline(deadline)
    def routes(items):
        prior,edges={},{}
        ordered_keys=tuple(source_keys[k] for k,_ in items) if memo else ()
        prefix=0
        for n in range(len(ordered_keys),0,-1):
            check_deadline(deadline)
            cached=_prefix_get((node_key,ordered_keys[:n]))
            check_deadline(deadline)
            if cached is not None:
                edges,prior=map(dict,cached)
                prefix=n
                break
        for index,(k,e) in enumerate(items[prefix:],prefix+1):
            try:
                edges[k]=_edge(k,e,nodes,edges,prior,deadline=deadline)
                check_deadline(deadline)
                if memo:
                    _prefix_put((node_key,ordered_keys[:index]),edges,prior)
                    check_deadline(deadline)
            except RouteBudgetExceeded:
                raise
            except Rejected as exc:
                return None,k,exc
        return {k:edges[k] for k,_ in entries},None,None
    edges,blocked,failure=routes(entries)
    if edges is None and len(entries)>1:
        # A greedy early route can consume the only safe port or label gutter
        # of a later connection. Reattempt at most six deterministic orders, sharing one deadline;
        # existing graph, node positions and insertion order stay untouched.
        def distance(item):
            _,e=item
            return math.dist(nodes[e["from"]].center,nodes[e["to"]].center)
        degree={key:0 for key in nodes}
        for _,e in entries:
            degree[e['from']]+=1;degree[e['to']]+=1
        def port_pressure(item):
            _,e=item
            ds=degree[e['from']],degree[e['to']]
            return max(ds),min(ds),advance(e.get('caption',e['label']),22),distance(item)
        def caption_pressure(item):
            _,e=item
            return advance(e.get('caption',e['label']),22),distance(item)
        alternatives=[sorted(entries,key=distance,reverse=True),
                      sorted(entries,key=port_pressure,reverse=True),
                      sorted(entries,key=caption_pressure,reverse=True)]
        seen={tuple(k for k,_ in entries)}
        blocked_set=[]
        # Promote the most recently actually blocked connector before trying
        # static orders. No source or identifier knowledge, no relaxed checks.
        for _ in range(3):
            if blocked is None or blocked in blocked_set:break
            blocked_set.insert(0,blocked)
            order=sorted(entries,key=lambda item:blocked_set.index(item[0]) if item[0] in blocked_set else len(blocked_set))
            fingerprint=tuple(k for k,_ in order)
            if fingerprint in seen:break
            seen.add(fingerprint)
            edges,blocked,_=routes(order)
            if edges is not None:break
        if edges is None:
            for order in alternatives:
                fingerprint=tuple(k for k,_ in order)
                if fingerprint in seen:continue
                seen.add(fingerprint)
                edges,_,_=routes(order)
                if edges is not None:break
    if edges is None:raise failure
    ext=union([n.outer for n in nodes.values()]+[bounds(e.path).grow(7) for e in edges.values()]
              +[e.label.box for e in edges.values() if e.label]).grow(4)
    left,top,right,bottom=FRAME
    scale=min(1.,(right-left)/max(1.,ext.x1-ext.x0),(bottom-top)/max(1.,ext.y1-ext.y0))
    if scale < .87:
        raise Rejected(TIGHT)
    def clamp(v,lo,hi):return min(hi,max(lo,v))
    tx=clamp(W/2,left-scale*ext.x0,right-scale*ext.x1)
    ty=clamp((top+bottom)/2,top-scale*ext.y0,bottom-scale*ext.y1)
    check_deadline(deadline)
    return Drawing(nodes,edges,scale,tx,ty)
