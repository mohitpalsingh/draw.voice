"""Read native B captures from check-m2-rehearsals.py; no window/microphone needed.

Usage: .venv/bin/python scripts/check-m2-viewport-frames.py RESULTS [RESULTS/large]
Deliberately checks visible pixels independently of scene_group and Viewport.hit.
The run manifest and semantic assertions in the rehearsal script are still required.
"""
from collections import deque
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalized(path):
    with Image.open(path) as im:
        width,height=im.size
        require(width*9==height*16, f"{path.name}: unexpected frame dimensions")
        # Coordinates below are in common design units, independent of Retina scale.
        return np.asarray(im.convert("RGB").resize((1280,720),Image.Resampling.BILINEAR),
                          dtype=np.int16),[width,height]


def near(im,rgb,tolerance):
    return np.max(np.abs(im-np.array(rgb)),axis=-1)<=tolerance


def blobs(mask,min_pixels=4):
    """Sparse flood fill; only called for the rare accent ink, not all the paper."""
    todo=set(zip(*np.where(mask)))
    result=[]
    while todo:
        first=todo.pop()
        boundary=deque([first])
        y0,x0=y1,x1=first
        count=0
        while boundary:
            y,x=boundary.popleft()
            x0=min(x,x0);y0=min(y,y0);x1=max(x,x1);y1=max(y,y1);count+=1
            for nbr in ((y-1,x),(y+1,x),(y,x-1),(y,x+1)):
                if nbr in todo:
                    todo.remove(nbr);boundary.append(nbr)
        if count>=min_pixels: result.append((int(x0),int(y0),int(x1),int(y1),count))
    return sorted(result)


def inspect(folder):
    choices,dims=normalized(folder/"B-choices.png")
    zoom,_=normalized(folder/"B-zoom-selected.png")
    live,_=normalized(folder/"B-presentation-listening.png")
    fit,_=normalized(folder/"B-stack-fit.png")
    selected=(19,89,102)
    # Distinguish the selector accent from blue node borders or label ink.
    badge_boxes=[b for b in blobs(near(choices,selected,13)) if b[4]>190]
    require(len(badge_boxes)==2, f"Expected two filled numbered badges, got {badge_boxes}")
    digits=[]
    for x0,y0,x1,y1,_ in badge_boxes:
        w,h=x1-x0+1,y1-y0+1
        require(23<=w<=36 and abs(w-h)<=4, "Choice badge clipped or elongated")
        # Interior only: neither the paper nor the white perimeter can pass for a numeral.
        cy,cx=(y0+y1)//2,(x0+x1)//2
        cy0,cy1=cy-10,cy+11
        white=np.min(choices[cy0:cy1,cx-8:cx+9],axis=2)>220
        ys,xs=np.where(white)
        require(len(xs)>10 and int(ys.max()-ys.min())>=9,"Badge has no legible numeral")
        digits.append(int(xs.max()-xs.min()+1))
        # In this rehearsal the badges mark the two Ingress faces. Check each is
        # adjacent to a filled blue card, not centered over its sibling or its label.
        require(np.sum(near(choices[cy+20:cy+47,cx:cx+35],(219,234,245),12))>400,
                "Badge detached from its card")
    require(badge_boxes[1][0]-badge_boxes[0][0]>200,"Duplicate badges are not on distinct objects")
    # The first numeral is a narrow one; two is wider in the bundled system font.
    require(digits[1]>digits[0],f"Expected two different numbered glyphs: {digits}")
    # Selected stack has four distinct corner brackets, not colour alone.
    corners=[p for p in blobs(near(zoom[80:590],selected,17)) if 5<=p[2]-p[0]<=22 and
             5<=p[3]-p[1]<=22]
    require(len(corners)==4, f"Expected four visible selection corners, got {corners}")
    # When this scene is zoomed, the rightmost object crosses the drawing edge.
    # Chrome must never leak a diagram outline or become white where fills overlap.
    for label,rect in (("right",zoom[85:585,1256:1279]),("left",zoom[85:585,1:24])):
        dark=(np.min(rect,axis=2)<170)
        require(int(dark.sum())==0,f"{label} margin leaked {int(dark.sum())} diagram pixels after zoom")
        require(int(np.sum(np.min(rect,axis=2)>254))<10,f"{label} mask is not opaque to underlying fills")
    # Presentation HUD has an active, green mic capsule with light lettering; the
    # otherwise similar editing state cannot pass this test. Lower-left draft hidden.
    mic=live[8:65,1078:1250]
    active=(mic[:,:,1]>mic[:,:,0]+35)&(mic[:,:,1]>mic[:,:,2]+9)&(mic[:,:,0]<100)
    require(int(active.sum())>3500,"Active mic badge is not conspicuous in presentation")
    require(int(np.sum(np.min(mic[14:43,42:139],axis=2)>225))>45, "Missing active mic badge text")
    off=near(fit[15:60,1100:1230],(49,103,86),18)
    require(int(off.sum())<8,"Editing snapshot kept listening indicator after stop")
    require(int(np.sum(np.min(live[522:560,:25],axis=2)<170))==0,"Presentation obstructed outer gutter")
    return {"window_buffer":dims,"badge_count":len(badge_boxes),"digit_widths_design_px":digits,
            "selection_corners":len(corners),"opaque_side_margins":True,"synthetic_listening_badge":True}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders",nargs="+",type=Path)
    args=parser.parse_args()
    print(json.dumps([inspect(p) for p in args.folders],indent=2))
