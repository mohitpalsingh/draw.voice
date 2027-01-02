"""Session-only camera and picking. No board mutations, Manim or window required.

Board coordinates are logical grid units (y up). The renderer lays those out in
design pixels (y down). The pointer and camera share the same last transformation;
neither a window resize nor a zoom rewrites a node or a connector.
"""
from dataclasses import dataclass
import math

from .geometry import DX, DY, FRAME, H, W, Rect, arrow_tip, bounds, union
from .orthogonal_routes import GAP, visible_segments

WORLD = 90.
MIN_ZOOM, MAX_ZOOM = .4, 4.
ACCENT, BADGE_TEXT = "#135966", "#FFFFFF"
BADGE_RADIUS = 16.


def from_scene(point):
    return (W/2 + WORLD*point[0], H/2 - WORLD*point[1])


def to_scene(point):
    return ((point[0]-W/2)/WORLD, (H/2-point[1])/WORLD, 0.)


def _finite(point):
    return len(point) >= 2 and all(math.isfinite(v) for v in point[:2])


def on_canvas(p):
    l,t,r,b = FRAME
    return _finite(p) and l <= p[0] <= r and t <= p[1] <= b


def _bound(value, low, high):
    return min(high, max(low, value))


def _extents(d):
    rects = [n.outer for n in d.nodes.values()]
    rects += [bounds(e.path).grow(7) for e in d.edges.values()]
    rects += [e.label.box for e in d.edges.values() if e.label]
    return union(rects) if rects else Rect(0, 0, 0, 0)


def _dist_sq(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = dx*dx + dy*dy
    u = _bound(((p[0]-a[0])*dx + (p[1]-a[1])*dy)/length, 0., 1.) if length else 0.
    return (p[0]-a[0]-u*dx)**2 + (p[1]-a[1]-u*dy)**2


def _edge_pairs(edge):
    return [(a,b) for polyline in visible_segments(edge)
            for a,b in zip(polyline,polyline[1:])]


def _gap_projection(edge, q, tolerance):
    # Hit slop on one shaft's visible end must not claim the absent segment
    # inside a crossing. The uninterrupted crossing shaft remains selectable.
    for x,y in edge.gaps:
        for a,b in zip(edge.path,edge.path[1:]):
            if a[1] == b[1] == y and min(a[0],b[0]) < x < max(a[0],b[0]):
                if abs(q[0]-x) < GAP and abs(q[1]-y) <= tolerance:
                    return True
            elif a[0] == b[0] == x and min(a[1],b[1]) < y < max(a[1],b[1]):
                if abs(q[1]-y) < GAP and abs(q[0]-x) <= tolerance:
                    return True
    return False


def _inside(p, polygon):
    """Parity test, including the outline itself; in the shape's own coordinates."""
    x,y = p
    inside = False
    for a,b in zip(polygon, polygon[1:]+polygon[:1]):
        if _dist_sq(p,a,b) <= 1e-8:
            return True
        if (a[1] > y) != (b[1] > y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
            inside = not inside
    return inside


@dataclass(frozen=True)
class Viewport:
    """Default follows M1's stable layout; fit centers ink; pan/zoom freeze world space."""
    manual: tuple | None = None  # (world-to-screen scale, tx, ty), independent of Drawing
    centered: bool = False

    def transform(self,d):
        if self.manual is not None:
            return self.manual
        if not self.centered or not d.nodes:
            return (d.scale, d.tx, d.ty)
        box = _extents(d)
        left,top,right,bottom = FRAME
        return (d.scale, (left+right - d.scale*(box.x0+box.x1))/2,
                (top+bottom - d.scale*(box.y0+box.y1))/2)

    def to_design(self,d,p):
        s,x,y = self.transform(d)
        return (s*p[0]+x, s*p[1]+y)

    def to_world(self,d,p):
        s,x,y = self.transform(d)
        return ((p[0]-x)/s, (p[1]-y)/s)

    def to_logical(self,d,p):
        x,y = self.to_world(d,p)
        return (x/DX, -y/DY)

    def from_logical(self,d,p):
        return self.to_design(d,(p[0]*DX, -p[1]*DY))

    def _manual(self,d,s,x,y):
        # Retain a recoverable strip of the document on each axis after a large
        # pan/trackpad impulse. Explicit Fit also works on an entirely empty board.
        box = _extents(d)
        l,t,r,b = FRAME
        x = _bound(x, l+30-s*box.x1, r-30-s*box.x0)
        y = _bound(y, t+30-s*box.y1, b-30-s*box.y0)
        return Viewport((s,x,y))

    def pan(self,d,dx,dy,*,allow_empty=False):
        if not (d.nodes or allow_empty) or not _finite((dx,dy)) or (dx==0 and dy==0):
            return self
        s,x,y = self.transform(d)
        return self._manual(d,s,x+dx,y+dy)

    def zoom_at(self,d,factor,p,*,allow_empty=False):
        if not (d.nodes or allow_empty) or not on_canvas(p) or not math.isfinite(factor) or factor<=0:
            return self
        s,x,y = self.transform(d)
        new = _bound(s*factor, MIN_ZOOM, MAX_ZOOM)
        if new == s:
            return self
        return self._manual(d,new,p[0]+(x-p[0])*new/s,p[1]+(y-p[1])*new/s)

    def fit(self):
        return Viewport(centered=True)

    def hit(self,d,p,choices=()):
        """Prefer visible badges, solid nodes, edge labels and finally nearest wire.

        Reject an exact tie between crossed connectors. A blank circle corner
        and the empty centre of an elbow are not objects.
        """
        if not on_canvas(p):
            return None
        for ident,pos in self.badges(d,choices):
            if math.dist(p,pos) <= BADGE_RADIUS:
                return ident
        q = self.to_world(d,p)
        for ident,n in reversed(d.nodes.items()):
            if n.kind=="text" and any(label.box.contains(q) for label in n.labels):
                return ident
            if any(_inside(q,poly) for poly in n.outlines):
                return ident
        for ident,e in reversed(d.edges.items()):
            if e.label and e.label.text_box.contains(q):
                return ident
        hits = []
        s = self.transform(d)[0]
        for ident,e in d.edges.items():
            dist = (float("inf") if _gap_projection(e,q,9/s) else
                    min(_dist_sq(q,a,b) for a,b in _edge_pairs(e)))
            if e.label and e.label.leader:
                dist=min(dist,_dist_sq(q,*e.label.leader))
            tips = []
            if e.heads in ("end","both"):
                tips.append(arrow_tip(e.path[-1],e.path[-2]))
            if e.heads=="both":
                tips.append(arrow_tip(e.path[0],e.path[1]))
            if any(_inside(q,tip) for tip in tips):
                dist = 0
            if dist*s*s <= 9**2:
                hits.append((dist,ident))
        hits.sort()
        if len(hits)>1 and math.isclose(hits[0][0],hits[1][0],abs_tol=1e-6):
            return None
        return hits[0][1] if hits else None

    def badges(self,d,choices):
        """Return numbered badge positions; use the same function for drawing and picking."""
        if not choices:
            return ()
        result = []
        l,t,r,b = FRAME
        margin = BADGE_RADIUS+2
        occupied=[]
        for n in d.nodes.values():
            a=self.to_design(d,(n.outer.x0,n.outer.y0))
            z=self.to_design(d,(n.outer.x1,n.outer.y1))
            occupied.append(Rect(*a,*z))
        for edge in d.edges.values():
            if edge.label:
                bb=edge.label.box
                occupied.append(Rect(*self.to_design(d,(bb.x0,bb.y0)),*self.to_design(d,(bb.x1,bb.y1))))
        for ident in choices:
            if ident in d.nodes:
                n = d.nodes[ident].outer
                a,c = self.to_design(d,(n.x0,n.y0)), self.to_design(d,(n.x1,n.y1))
            elif ident in d.edges:
                e = d.edges[ident]
                if e.label:
                    box = e.label.text_box
                    a,c = self.to_design(d,(box.x0,box.y0)),self.to_design(d,(box.x1,box.y1))
                else:
                    u,v = max(_edge_pairs(e),key=lambda ab: math.dist(*ab))
                    a=c=self.to_design(d,((u[0]+v[0])/2,(u[1]+v[1])/2))
            else:
                continue
            if c[0]<l or c[1]<t or a[0]>r or a[1]>b: # do not float a badge for an offscreen item
                continue
            candidates=[(a[0],a[1]-margin),(c[0],a[1]-margin),(a[0],c[1]+margin),
                        (c[0],c[1]+margin),(a[0]-margin,(a[1]+c[1])/2),
                        (c[0]+margin,(a[1]+c[1])/2)]
            for x,y in candidates:
                p=(_bound(x,l+margin,r-margin),_bound(y,t+margin,b-margin))
                rect=Rect(p[0]-BADGE_RADIUS,p[1]-BADGE_RADIUS,p[0]+BADGE_RADIUS,p[1]+BADGE_RADIUS)
                if not any(rect.intersects(o) for o in occupied):
                    result.append((ident,p))
                    occupied.append(rect.grow(2))
                    break
        return tuple(result)
