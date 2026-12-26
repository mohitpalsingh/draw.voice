"""ManimGL adapter. All geometry, lettering and connector ports come from one layout."""
from .geometry import build_geometry, H, W as DESIGN_W, arrow_tip, visible_outlines, FILL, STROKE
from .metrics import FONT

WORLD = 90.0  # 1280 x 720 occupies 14.222... x 8 scene units
W = 142/WORLD  # kept for consumers of the original geometry adapter


def _world(d,p):
    x,y=d.pt(p)
    return ((x-DESIGN_W/2)/WORLD,(H/2-y)/WORLD)


def geometry(board):
    """Back-compatible tuple with true clipped connector points in scene coordinates."""
    d=build_geometry(board)
    return ({k:_world(d,n.center) for k,n in d.nodes.items()},
            {k:[_world(d,p) for p in e.path] for k,e in d.edges.items()},d.scale)


def scene_group(board):
    import numpy as np
    from manimlib import VGroup, VMobject, Text
    d=build_geometry(board)
    group=VGroup()

    def pt(p): return np.array((*_world(d,p),0.))

    def line(points,stroke,width,fill=None):
        pts=[pt(p) for p in points]
        if fill: pts.append(pts[0])
        path=VMobject()
        path.set_points_as_corners(pts)
        path.set_stroke(stroke,width=width,opacity=1)
        path.set_fill(fill or stroke,opacity=1 if fill else 0)
        return path

    def letter(label):
        t=Text(label.value,font=FONT,font_size=32,disable_ligatures=True).set_color(label.color)
        if t.get_width()>0:
            t.set_width(label.width*d.scale/WORLD)
        maxheight=label.size*1.04*d.scale/WORLD
        if t.get_height()>maxheight:t.set_height(maxheight)
        return t.move_to(pt((label.x,label.y)))

    for e in d.edges.values():
        stroke=STROKE[e.color]
        group.add(line(e.path,stroke,3))
        if e.heads in ("both","end"):
            group.add(line(arrow_tip(e.path[-1],e.path[-2]),stroke,.6,stroke))
        if e.heads=="both":
            group.add(line(arrow_tip(e.path[0],e.path[1]),stroke,.6,stroke))
    for n in d.nodes.values():
        for outline,front in visible_outlines(n):
            group.add(line(outline,STROKE[n.color],3.0,FILL[n.color] if front else None))
        for label in n.labels:
            group.add(letter(label))
    for e in d.edges.values():
        if e.label:group.add(letter(e.label))
    return group
