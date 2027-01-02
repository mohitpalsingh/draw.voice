"""ManimGL adapter. All geometry, lettering and connector ports come from one layout."""
from .geometry import (build_geometry, arrow_tip, visible_outlines, leader_segments, CALLOUT_INK,
                       INK as GEOMETRY_INK, STROKE as GEOMETRY_STROKE)
from . import ui_theme as ui
from .orthogonal_routes import visible_segments

_LETTER_INK = {source: ui.OUTLINES[name] for name, source in GEOMETRY_STROKE.items()}
_LETTER_INK[GEOMETRY_INK] = ui.INK
from .viewport import WORLD, to_scene

W = 142/WORLD  # kept for consumers of the original geometry adapter


def _world(d,p):
    return to_scene(d.pt(p))[:2]


def geometry(board):
    """Back-compatible tuple with true clipped connector points in scene coordinates."""
    d=build_geometry(board)
    return ({k:_world(d,n.center) for k,n in d.nodes.items()},
            {k:[_world(d,p) for p in e.path] for k,e in d.edges.items()},d.scale)


def scene_group(board, *, layout=None):
    import numpy as np
    from manimlib import VGroup, VMobject, Text
    # The live presenter supplies the exact layout it will ACK. Do not run the
    # bounded router twice or risk painting a different result after a timeout.
    d=build_geometry(board) if layout is None else layout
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
        t=Text(label.value,font=ui.face("body"),font_size=32,disable_ligatures=True).set_color(_LETTER_INK.get(label.color, label.color))
        if t.get_width()>0:
            t.set_width(label.width*d.scale/WORLD)
        maxheight=label.size*1.04*d.scale/WORLD
        if t.get_height()>maxheight:t.set_height(maxheight)
        return t.move_to(pt((label.x,label.y)))

    for e in d.edges.values():
        stroke=ui.OUTLINES[e.color]
        for shaft in visible_segments(e):
            group.add(line(shaft,stroke,3))
        if e.heads in ("both","end"):
            group.add(line(arrow_tip(e.path[-1],e.path[-2]),stroke,.6,stroke))
        if e.heads=="both":
            group.add(line(arrow_tip(e.path[0],e.path[1]),stroke,.6,stroke))
        # Caption leaders are neutral, dashed annotations, never graph edges.
        if e.label:
            for segment in leader_segments(e.label.leader):
                group.add(line(segment,CALLOUT_INK,1.25))
    for n in d.nodes.values():
        for outline,front in visible_outlines(n):
            group.add(line(outline,ui.OUTLINES[n.color],2.6,ui.FILLS[n.color] if front else None))
        for label in n.labels:
            group.add(letter(label))
    for e in d.edges.values():
        if e.label:group.add(letter(e.label))
    return group


def apply_view(group,d,view):
    """Transform an unmodified canonical scene group; never transform the HUD."""
    import numpy as np
    s,x,y=view.transform(d)
    if (s,x,y)==(d.scale,d.tx,d.ty):
        return group
    rel=s/d.scale
    # Scale about scene-space origin, then map the canonical world (0,0) to its new position.
    group.scale(rel,about_point=np.zeros(3))
    group.shift(np.array(to_scene((x,y)))-rel*np.array(to_scene((d.tx,d.ty))))
    return group


def selection_group(d, view, selected=None, choices=(), *, hovered=None, dragging=False):
    """UI only: Excalidraw-grade selection frame, hover halo, wire indicator, and badges.

    Markers are in screen space, never board edges or SVG content. Badge numbers
    retain the interpreter's order even if a candidate is outside the viewport.
    """
    import numpy as np
    from manimlib import VGroup, VMobject, Circle, RoundedRectangle, Text
    from .viewport import BADGE_RADIUS
    group = VGroup()

    def P(p):
        return np.array(to_scene(p))

    def line(points, width=3, color=ui.SLATE, opacity=1.0):
        path = VMobject().set_points_as_corners([P(p) for p in points])
        return path.set_stroke(color, width=width, opacity=opacity).set_fill(opacity=0)

    def frame_box(b, pad, color, width, opacity=1.0, radius=0.07):
        x0, y0 = view.to_design(d, (b.x0, b.y0))
        x1, y1 = view.to_design(d, (b.x1, b.y1))
        w = (x1 - x0 + 2 * pad) / WORLD
        h = (y1 - y0 + 2 * pad) / WORLD
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        box = RoundedRectangle(
            width=max(w, 0.05),
            height=max(h, 0.05),
            corner_radius=min(radius, max(w, 0.05) / 3, max(h, 0.05) / 3),
            stroke_color=color,
            stroke_width=width,
            stroke_opacity=opacity,
            fill_opacity=0,
        ).move_to(P((cx, cy)))
        return box, (x0 - pad, y0 - pad, x1 + pad, y1 + pad)

    def edge_ticks(edge, color, width, opacity=1.0):
        for shaft in visible_segments(edge):
            for a, b in zip(shaft, shaft[1:]):
                x, y = view.to_design(d, a)
                u, v = view.to_design(d, b)
                length = ((u - x) ** 2 + (v - y) ** 2) ** 0.5
                if length < 12:
                    continue
                dx, dy = (u - x) / length, (v - y) / length
                # Short, parallel indicator rather than a second apparent connection.
                mx, my = (x + u) / 2 - dy * 6, (y + v) / 2 + dx * 6
                half = min(14.0, length / 4)
                group.add(line(((mx - half * dx, my - half * dy), (mx + half * dx, my + half * dy)),
                               width=width, color=color, opacity=opacity))

    # Subtle hover affordance on unselected canvas entities.
    if hovered is not None and hovered != selected:
        if hovered in d.nodes:
            halo, _ = frame_box(d.nodes[hovered].outer, 4.0, ui.SELECTION_HOVER, 1.6, opacity=0.72, radius=0.08)
            group.add(halo)
        elif hovered in d.edges:
            edge_ticks(d.edges[hovered], ui.SELECTION_HOVER, 2.2, opacity=0.65)

    # Crisp Excalidraw-style bounding box + warm vellum corner handles for selection.
    if selected in d.nodes:
        sel_color = ui.FOREST if dragging else ui.SLATE
        sel_opacity = 0.85 if dragging else 1.0
        box, (lx, ty, rx, by) = frame_box(d.nodes[selected].outer, 6.0, sel_color, 1.65, opacity=sel_opacity, radius=0.06)
        group.add(box)
        handle_side = 8.0 / WORLD
        for hx in (lx, rx):
            for hy in (ty, by):
                handle = RoundedRectangle(
                    width=handle_side,
                    height=handle_side,
                    corner_radius=0.02,
                    fill_color=ui.CONTROL_FILL,
                    fill_opacity=sel_opacity,
                    stroke_color=sel_color,
                    stroke_width=1.8,
                    stroke_opacity=sel_opacity,
                ).move_to(P((hx, hy)))
                group.add(handle)
    elif selected in d.edges:
        edge = d.edges[selected]
        edge_ticks(edge, ui.SLATE, 3.2, opacity=1.0)
        for endpoint in (edge.path[0], edge.path[-1]):
            ep = view.to_design(d, endpoint)
            marker = Circle(
                radius=4.5 / WORLD,
                fill_color=ui.CONTROL_FILL,
                fill_opacity=1,
                stroke_color=ui.SLATE,
                stroke_width=1.8,
            ).move_to(P(ep))
            group.add(marker)

    numbers = {ident: i for i, ident in enumerate(choices, 1)}
    for ident, pos in view.badges(d, choices):
        badge = Circle(radius=BADGE_RADIUS / WORLD).set_fill(ui.SLATE, opacity=1).set_stroke(ui.PAPER, width=2)
        badge.move_to(P(pos))
        digit = Text(str(numbers[ident]), font=ui.face("body"), font_size=32, disable_ligatures=True).set_color(ui.PAPER)
        digit.set_height(19 / WORLD)
        if digit.get_width() > 25 / WORLD:
            digit.set_width(25 / WORLD)
        group.add(badge, digit.move_to(P(pos)))
    return group
