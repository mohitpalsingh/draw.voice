"""Layout in design pixels, with one shared fit for both SVG and the native viewport.

Nodes retain their logical grid positions. The camera only pans if content actually
reaches its margin, then shrinks only if translation alone cannot fit the drawing.
We reject an unreadable drawing rather than publish an invisible edit.
"""
from dataclasses import dataclass
import hashlib
import math
import random

from .board import Rejected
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
    return bounds([a, b])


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

    @property
    def box(self):
        return around(self.x, self.y, self.width+4, self.size*1.17)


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
            a,b=clean[-2:]
            if (a[0]==b[0]==p[0] or a[1]==b[1]==p[1]):
                if (b[0]-a[0])*(p[0]-b[0])+(b[1]-a[1])*(p[1]-b[1]) < 0:
                    return ()  # doubling back could traverse its own node
                clean.pop()
        clean.append(p)
    return tuple(clean)


def _label_for(path, value, size, occupied, wires):
    if not value:
        return None
    width=advance(value,size)
    if width>255:
        return None
    segments=list(zip(path,path[1:]))
    segments.sort(key=lambda pair:-math.dist(*pair))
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
                if not any(rect.intersects(o) for o in occupied+wires):
                    return item
    return None


def _edge(k,e,nodes,placed,prior):
    a,b=(nodes[e[key]] for key in ("from","to"))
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
    def facing(d,x,y):
        return -(d[0]*x+d[1]*y)
    pairs=sorted(((s,t) for s in DIRS for t in DIRS),
                 key=lambda pair:facing(pair[0],bx-ax,by-ay)+facing(pair[1],ax-bx,ay-by))
    # Try direct and orthogonal paths first, then bounded obstacle gutters.
    # The second pass above/below/beside the entire footprint handles a blocked row.
    best=None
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
                    xx={(ux+vx)/2}; yy={(uy+vy)/2}
                    for r in occupied+wire_boxes:
                        xx.update((r.x0-16, r.x1+16)); yy.update((r.y0-16, r.y1+16))
                    elbows=[((x,uy),(x,vy)) for x in sorted(xx)]
                    elbows += [((ux,y),(vx,y)) for y in sorted(yy)]
                for bends in elbows:
                    path=_simplify((start,u,*bends,v,end))
                    if len(path)<2:
                        continue
                    seg=list(zip(path,path[1:]))
                    cost=sum(math.dist(p,q) for p,q in seg)+18*(len(seg)-1)+abs(lane-preferred)*.09
                    if best and cost>=best[0]:continue
                    # Keep independent paths independent, including reverse arrows.
                    boxes=[span(p,q).grow(1.25) for p,q in seg]
                    if any(z.intersects(o) for z in boxes for o in others+wire_boxes):continue
                    # Stub locations must actually have exited the originating node;
                    # all nonterminal segments must remain outside these endpoints.
                    if any(z.intersects(src) for z in boxes[1:]) or any(z.intersects(dst) for z in boxes[:-1]):continue
                    label=_label_for(path,e["label"],22,occupied,wire_boxes+boxes)
                    if e["label"] and label is None:continue
                    best=(cost,Edge(path,label,e["heads"],e["color"]))
        if best:return best[1]
    raise Rejected("No clear connector or label route. Move an object and try again.")


def build_geometry(board):
    nodes={k:_node(k,n) for k,n in board.nodes.items()}
    if not nodes:return Drawing({}, {}, 1., W/2, (FRAME[1]+FRAME[3])/2)
    node_values=list(nodes.values())
    if any(a.outer.grow(4).intersects(b.outer.grow(4)) for i,a in enumerate(node_values) for b in node_values[i+1:]):
        raise Rejected(TIGHT)
    prior,edges={},{}
    for k,e in board.edges.items():
        edges[k]=_edge(k,e,nodes,edges,prior)
    ext=union([n.outer for n in nodes.values()]+[bounds(e.path).grow(7) for e in edges.values()]
              +[e.label.box for e in edges.values() if e.label]).grow(4)
    left,top,right,bottom=FRAME
    scale=min(1.,(right-left)/max(1.,ext.x1-ext.x0),(bottom-top)/max(1.,ext.y1-ext.y0))
    if scale < .87:
        raise Rejected(TIGHT)
    def clamp(v,lo,hi):return min(hi,max(lo,v))
    tx=clamp(W/2,left-scale*ext.x0,right-scale*ext.x1)
    ty=clamp((top+bottom)/2,top-scale*ext.y0,bottom-scale*ext.y1)
    return Drawing(nodes,edges,scale,tx,ty)
