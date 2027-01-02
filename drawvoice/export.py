"""Standalone accessible SVG. No scripts, remote fonts or external assets."""
from html import escape
from .geometry import (build_geometry, PAPER, FILL, STROKE, HEAD_LENGTH, HEAD_HALF,
                       arrow_tip, visible_outlines, CALLOUT_INK)
from .metrics import SVG_FONTS, ink_baseline
from .orthogonal_routes import visible_segments


def svg(board, width=1280, height=720):
    if type(width) is not int or type(height) is not int or not (0<width<=8192 and 0<height<=8192):
        raise ValueError("Invalid SVG viewport size.")
    drawing=build_geometry(board)
    def points(pts):
        return " ".join(f"{x:.2f},{y:.2f}" for x,y in pts)
    def text(t):
        return (f'<text x="{t.x:.2f}" y="{t.y+ink_baseline(t.value,t.size):.2f}" data-center-y="{t.y:.2f}" text-anchor="middle" '
                f'font-family="{SVG_FONTS}" font-size="{t.size}" '
                f'fill="{t.color}" xml:space="preserve">{escape(t.value,quote=True)}</text>')
    parts=[f'<svg width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" role="img" aria-label="draw.voice diagram">',
           f'<rect width="1280" height="720" fill="{PAPER}"/>','<defs>']
    l,h=HEAD_LENGTH,HEAD_HALF
    for name,stroke in STROKE.items():
        parts.append(f'<marker id="tip-{name}" viewBox="0 0 {l} {h*2}" refX="{l}" refY="{h}" '
                     f'markerWidth="{l}" markerHeight="{h*2}" markerUnits="userSpaceOnUse" '
                     f'orient="auto-start-reverse"><path d="M0 0 L{l} {h} L0 {h*2} Z" fill="{stroke}"/></marker>')
    parts.extend(['</defs>',f'<g transform="translate({drawing.tx:.6f} {drawing.ty:.6f}) scale({drawing.scale:.8f})">'])
    for k,e in drawing.edges.items():
        start=f' marker-start="url(#tip-{e.color})"' if e.heads=="both" else ""
        end=f' marker-end="url(#tip-{e.color})"' if e.heads in ("both","end") else ""
        shafts=visible_segments(e)
        for i,shaft in enumerate(shafts):
            markers=(start if i==0 else "")+(end if i==len(shafts)-1 else "")
            parts.append(f'<polyline data-edge="{escape(k,quote=True)}" points="{points(shaft)}" '
                         f'fill="none" stroke="{STROKE[e.color]}" stroke-width="2.6" stroke-linecap="round" '
                         f'stroke-linejoin="round"{markers}/>')
        # Apple CoreSVG (including macOS Quick Look) can omit SVG markers.
        # Identical explicit geometry keeps direction visible there, in browsers
        # with markers, and in the ManimGL scene without a duplicate offset.
        tips=[]
        if e.heads=="both":tips.append(arrow_tip(e.path[0],e.path[1]))
        if e.heads in ("end","both"):tips.append(arrow_tip(e.path[-1],e.path[-2]))
        for tip in tips:
            parts.append(f'<polygon data-tip="{escape(k,quote=True)}" points="{points(tip)}" fill="{STROKE[e.color]}"/>')
        if e.label and e.label.leader:
            parts.append(f'<polyline data-callout="{escape(k,quote=True)}" points="{points(e.label.leader)}" '
                         f'fill="none" stroke="{CALLOUT_INK}" stroke-width="1.25" '
                         'stroke-dasharray="4 4" stroke-linecap="round"/>')
    for k,n in drawing.nodes.items():
        parts.append(f'<g data-node="{escape(k,quote=True)}">')
        for outline,front in visible_outlines(n):
            tag,fill=("polygon",FILL[n.color]) if front else ("polyline","none")
            parts.append(f'<{tag} points="{points(outline)}" fill="{fill}" '
                         f'stroke="{STROKE[n.color]}" stroke-width="2.6" stroke-linejoin="round"/>')
        parts.extend(text(t) for t in n.labels)
        parts.append('</g>')
    parts.extend(text(e.label) for e in drawing.edges.values() if e.label)
    parts+=['</g>','</svg>']
    return "\n".join(parts)
