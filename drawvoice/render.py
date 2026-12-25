"""Deterministic grid geometry and orthogonal routes on the local canvas."""
import math
from collections import deque

W,H=2.0,0.8
DX,DY=2.55,1.48

def geometry(board):
    nodes=board.nodes
    if not nodes:return {},{},1.
    coords={k:(v["x"]*DX,v["y"]*DY) for k,v in nodes.items()}
    xs,ys=zip(*coords.values())
    cx,cy=(max(xs)+min(xs))/2,(max(ys)+min(ys))/2
    scale=min(1,12.8/(max(xs)-min(xs)+W+.7),5.1/(max(ys)-min(ys)+H+.6))
    pos={k:((x-cx)*scale,(y-cy)*scale+.32) for k,(x,y) in coords.items()}
    def route(a,b):
        # On the doubled logical grid, odd coordinates are clear gutters.
        start=(nodes[a]["x"]*2,nodes[a]["y"]*2)
        end=(nodes[b]["x"]*2,nodes[b]["y"]*2)
        blocked={(v["x"]*2,v["y"]*2) for k,v in nodes.items() if k not in (a,b)}
        bounds=(min(x for x,y in [start,end,*blocked])-2,max(x for x,y in [start,end,*blocked])+2,
                min(y for x,y in [start,end,*blocked])-2,max(y for x,y in [start,end,*blocked])+2)
        fringe=deque([start]); prev={start:None}
        while fringe:
            p=fringe.popleft()
            if p==end:break
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                q=(p[0]+dx,p[1]+dy)
                if q not in prev and q not in blocked and bounds[0]<=q[0]<=bounds[1] and bounds[2]<=q[1]<=bounds[3]:
                    prev[q]=p; fringe.append(q)
        p=end; path=[]
        while p is not None: path.append(p);p=prev[p]
        path.reverse()
        # Collapse straight runs; clip the ends to the actual shape boundaries.
        simple=[path[0]]
        for i in range(1,len(path)-1):
            p,q,r=path[i-1:i+2]
            if (q[0]-p[0],q[1]-p[1])!=(r[0]-q[0],r[1]-q[1]):simple.append(q)
        simple.append(path[-1])
        pts=[((x*DX/2-cx)*scale,(y*DY/2-cy)*scale+.32) for x,y in simple]
        for i,j,k in ((0,1,a),(-1,-2,b)):
            x,y=pts[i]; u,v=pts[j]; dx,dy=u-x,v-y
            radius=(.4 if nodes[k]["kind"]=="circle" else W/2 if dx else H/2)*scale
            mag=math.hypot(dx,dy)
            pts[i]=(x+dx/mag*radius,y+dy/mag*radius)
        return pts
    return pos,{k:route(v["from"],v["to"]) for k,v in board.edges.items()},scale

def scene_group(board):
    import numpy as np
    from manimlib import VGroup, RoundedRectangle, Circle, Text, Line, Arrow
    from .board import COLORS
    positions,routes,s=geometry(board)
    def pt(p): return np.array((*p,0.))
    def text(value, center, width, height, color="#EDEFF4"):
        t=Text(value,font="Arial",font_size=28,disable_ligatures=True).set_color(color)
        if t.get_width()>width:t.set_width(width)
        if t.get_height()>height:t.set_height(height)
        return t.move_to(pt(center))
    g=VGroup()
    for k,e in board.edges.items():
        path=routes[k]; c=COLORS[e["color"]]
        for i,(a,b) in enumerate(zip(path,path[1:])):
            if i==len(path)-2 and e["heads"] in ("end","both"):
                g.add(Arrow(pt(a),pt(b),buff=0,stroke_width=2,stroke_color=c,fill_color=c))
            elif i==0 and e["heads"]=="both":
                g.add(Arrow(pt(b),pt(a),buff=0,stroke_width=2,stroke_color=c,fill_color=c))
            else:g.add(Line(pt(a),pt(b),stroke_width=2,stroke_color=c))
        if len(path)==2 and e["heads"]=="both":
            a,b=path; g.add(Arrow(pt(b),pt(a),buff=0,stroke_width=2,stroke_color=c,fill_color=c))
        if e["label"]:
            a,b=max(zip(path,path[1:]),key=lambda ab:math.dist(*ab))
            g.add(text(e["label"],((a[0]+b[0])/2,(a[1]+b[1])/2+.19*s),1.7*s,.25*s,c))
    for k,n in board.nodes.items():
        pos=positions[k]; c=COLORS[n["color"]]
        if n["kind"]=="box":
            g.add(RoundedRectangle(width=W*s,height=H*s,corner_radius=.12*s,stroke_color=c,
                stroke_width=2,fill_color="#171E29",fill_opacity=1).move_to(pt(pos)))
        elif n["kind"]=="circle":
            g.add(Circle(radius=.4*s,stroke_color=c,stroke_width=2,fill_color="#171E29",fill_opacity=1).move_to(pt(pos)))
        g.add(text(n["label"],pos,(.7 if n["kind"]=="circle" else 1.8)*s,.58*s,c if n["kind"]=="text" else "#EDEFF4"))
    return g
