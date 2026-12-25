"""Portable SVG export from checked board state. No script or remote assets."""
from html import escape
from .render import geometry,W,H
from .board import COLORS

def svg(board):
    positions,routes,s=geometry(board)
    def pt(p):return (600+p[0]*84,300-p[1]*84)
    def text(value,x,y,size=16):
        safe=escape(value,quote=True)
        return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" dominant-baseline="middle" fill="#edeff4" font-family="Arial,sans-serif" font-size="{size:.1f}">{safe}</text>'
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 600" role="img" aria-label="draw.voice diagram">','<rect width="1200" height="600" fill="#10141c"/>','<defs>']
    for name,c in COLORS.items():
        parts.append(f'<marker id="tip-{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="{c}"/></marker>')
    parts.append('</defs>')
    for k,e in board.edges.items():
        coords=[pt(p) for p in routes[k]]
        points=" ".join(f"{x:.2f},{y:.2f}" for x,y in coords)
        end=f' marker-end="url(#tip-{e["color"]})"' if e["heads"] in ("end","both") else ""
        start=f' marker-start="url(#tip-{e["color"]})"' if e["heads"]=="both" else ""
        parts.append(f'<polyline points="{points}" fill="none" stroke="{COLORS[e["color"]]}" stroke-width="2" stroke-linejoin="round"{start}{end}/>')
        if e["label"]:
            a,b=max(zip(coords,coords[1:]),key=lambda ab:(ab[0][0]-ab[1][0])**2+(ab[0][1]-ab[1][1])**2)
            parts.append(text(e["label"],(a[0]+b[0])/2,(a[1]+b[1])/2-12, max(8,14*s)))
    for k,n in board.nodes.items():
        x,y=pt(positions[k]);w,h=W*s*84,H*s*84;c=COLORS[n["color"]]
        if n["kind"]=="box":parts.append(f'<rect x="{x-w/2:.2f}" y="{y-h/2:.2f}" width="{w:.2f}" height="{h:.2f}" rx="8" fill="#171e29" stroke="{c}" stroke-width="2"/>')
        elif n["kind"]=="circle":parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{.4*s*84:.2f}" fill="#171e29" stroke="{c}" stroke-width="2"/>')
        maxw=(.7 if n["kind"]=="circle" else 1.8)*s*84
        parts.append(text(n["label"],x,y,min(20*s,maxw/max(1,len(n["label"]))*1.6)))
    parts.append('</svg>')
    return "\n".join(parts)
