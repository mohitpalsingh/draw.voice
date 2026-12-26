#!/usr/bin/env python3
"""Compare fixed synthetic M1 native captures with Apple's actual SVG rasterizer.

Usage: .venv/bin/python scripts/check-m1-visual.py .local/m1-native-checks/RUN [...]
Reads only turn-NN.png/.svg inside each explicitly supplied test output directory.
No app launch, microphone, screen read, human transcript, or dependency download.
"""
import argparse
from io import BytesIO
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from AppKit import NSImage, NSData, NSBitmapImageRep, NSBitmapImageFileTypePNG
from PIL import Image
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drawvoice.metrics import advance

NS='{http://www.w3.org/2000/svg}'
NUM=r'[-+]?(?:\d*\.)?\d+'
TAG=re.compile(r'turn-\d\d\.png\Z')


def raster(data):
    image=NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(data,len(data)))
    if not image:raise ValueError("CoreSVG could not render SVG.")
    rep=NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
    image=rep.representationUsingType_properties_(NSBitmapImageFileTypePNG,{})
    return np.asarray(Image.open(BytesIO(bytes(image))).convert("RGB"),dtype=float)


def box(image):
    y,x=np.nonzero(image)
    if not len(x):return None
    return (float(x.min()),float(y.min()),float(x.max()+1),float(y.max()+1))


def compare(path):
    raw=path.with_suffix('.svg').read_bytes()
    root=ET.fromstring(raw); graph=root[-1]
    sx,sy,scale=map(float,re.findall(NUM,graph.attrib['transform']))
    native=np.asarray(Image.open(path).convert('RGB'),dtype=float)
    exported=raster(raw)
    if native.shape!=exported.shape:raise ValueError(f"Frame size mismatch {native.shape} and {exported.shape}")
    height,width=native.shape[:2]; k=width/1280; assert height/720==k
    def pt(x,y):return ((sx+scale*x)*k,(sy+scale*y)*k)
    issues=[]; summary={'labels':0,'tips':0,'cards':0}
    for t in graph.iter(NS+'text'):
        value=t.text or ''
        x,y=pt(float(t.get('x')),float(t.get('data-center-y',t.get('y')))); size=float(t.get('font-size'))
        actual=np.array(list(bytes.fromhex(t.get('fill')[1:])),dtype=float)
        # Include the font descent; fitted strings must remain comparable even on
        # narrow frames where a few anti-aliased edge pixels can move a bound.
        halfw=advance(value,size)*k*scale/2+3; halfh=size*k*scale*.70
        x0,x1=max(0,int(x-halfw)),min(width,math.ceil(x+halfw))
        y0,y1=max(0,int(y-halfh)),min(height,math.ceil(y+halfh))
        masks=[np.max(np.abs(arr[y0:y1,x0:x1]-actual),axis=2)<70 for arr in (native,exported)]
        boxes=[box(m) for m in masks]
        if all(b is not None for b in boxes):
            a,b=boxes
            aw,ah=a[2]-a[0],a[3]-a[1];bw,bh=b[2]-b[0],b[3]-b[1]
            # Lower bound catches the W/y outlines causing an unintended 40%
            # text shrink. Native/SVG font engines need not agree pixel for pixel.
            if not (.74*bw-1<=aw<=1.30*bw+1 and .68*bh-1<=ah<=1.42*bh+1):
                issues.append(f"label {value!r}: native {aw:g}x{ah:g}, SVG {bw:g}x{bh:g}")
        else:issues.append(f"label {value!r} missing")
        summary['labels']+=1
    for edge in graph.findall(NS+'polyline'):
        k_edge=edge.get('data-edge')
        if not k_edge: continue
        expected=int(bool(edge.get('marker-end')))+int(bool(edge.get('marker-start')))
        count=sum(t.get('data-tip')==k_edge for t in graph.findall(NS+'polygon'))
        if count!=expected:issues.append(f"Portable tip geometry {count}/{expected} for {k_edge}")
    for t in graph.findall(NS+'polygon'):
        if not t.get('data-tip'):continue
        tip,a,b=[np.array(pt(*map(float,p.split(',')))) for p in t.get('points').split()]
        base=(a+b)/2; vec=tip-base; length=np.linalg.norm(vec); unit=vec/length
        normal=np.array([-unit[1],unit[0]]); half=np.linalg.norm(a-b)/2
        # Inspect the wings, not the stem: a line without a head must fail.
        rad=math.ceil(length+1); ix,iy=np.rint(tip).astype(int)
        yy,xx=np.mgrid[iy-rad:iy+rad+1,ix-rad:ix+rad+1]
        coords=np.stack((xx+.5,yy+.5),axis=-1)-base
        along=coords@unit; across=np.abs(coords@normal)
        mask=(along>=-.08)&(along<.72*length)&(across>=max(1.05,.14*half))&(across<=half*(1-along/length)+.2)
        color=np.array(list(bytes.fromhex(t.get('fill')[1:])),dtype=float)
        for name,arr in [('native',native),('SVG',exported)]:
            area=arr[iy-rad:iy+rad+1,ix-rad:ix+rad+1]
            if area.shape[:2]!=mask.shape:
                issues.append("Off-board arrowhead");continue
            ink=np.max(np.abs(area-color),axis=2)<80
            if not np.any(mask) or np.mean(ink[mask]) < .35:
                issues.append(f"{name} lacks arrowhead wings on {t.get('data-tip')}")
        summary['tips']+=1
    # Rows of ink inside the front card, but outside centered glyphs: gauge a
    # stroke from a rear card leaking through the preceding front card fill.
    for g in graph.findall(NS+'g'):
        if not g.findall(NS+'polyline'):continue
        face=g.find(NS+'polygon')
        if face is None: continue
        vv=[pt(*map(float,p.split(','))) for p in face.get('points').split()]
        X,Y=zip(*vv); l,r=min(X),max(X); u,d=min(Y),max(Y)
        for side in (l+.07*(r-l),r-.18*(r-l)):
            x0=math.ceil(side);x1=math.floor(side+.11*(r-l))
            y0=math.ceil(u+.08*(d-u));y1=math.floor(d-.08*(d-u))
            for name,arr in [('native',native),('SVG',exported)]:
                region=arr[y0:y1,x0:x1]
                if region.size and np.any((np.max(region,axis=2)<180).mean(axis=1)>.8):
                    issues.append(f"{name} shows rear ink inside stack {g.get('data-node')}")
        summary['cards']+=1
    return summary, issues


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',nargs='+',type=Path); ns=p.parse_args()
    result={'frames':0,'labels':0,'tips':0,'cards':0,'failures':[]}
    for run in ns.runs:
        files=sorted(p for p in run.iterdir() if TAG.fullmatch(p.name))
        if not files:result['failures'].append(f"No frames in {run.name}")
        for f in files:
            counts,issues=compare(f);result['frames']+=1
            for key,n in counts.items():result[key]+=n
            result['failures'] += [f"{run.name}/{f.name}: {i}" for i in issues]
    print(json.dumps(result,indent=2))
    return bool(result['failures'])


if __name__=='__main__':
    raise SystemExit(main())
