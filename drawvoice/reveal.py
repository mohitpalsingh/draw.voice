"""Optional post-acknowledgment emphasis, independent of rendering/commit timing."""
import time
from .geometry import build_geometry


def system_reduces_motion():
    try:
        from AppKit import NSWorkspace
        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
    except Exception:
        # If the preference is unavailable, choose the motion-free presentation.
        return True


class Reveal:
    duration = .14

    def __init__(self, enabled=False, *, clock=time.monotonic, reduces_motion=system_reduces_motion):
        self.enabled, self.clock, self.reduces_motion = enabled, clock, reduces_motion
        self.expiry = 0.
        self.revision = -1
        self.ids = ()
        self.shown = ()

    def arm(self, previous_node_ids, board):
        previous = set(previous_node_ids)
        self.ids = tuple(k for k in board.nodes if k not in previous) if self.enabled and not self.reduces_motion() else ()
        self.revision = board.revision
        self.expiry = self.clock() + self.duration

    def change(self, board):
        ids = self.ids if self.revision == board.revision and self.clock()<self.expiry else ()
        state = (self.revision,ids) if ids else ()
        if state==self.shown:
            return None
        self.shown = state
        return ids

    def group_if_changed(self, board):
        ids=self.change(board)
        if ids is None:
            return None
        import numpy as np
        from manimlib import VGroup, VMobject
        from .render import _world
        group=VGroup()
        if not ids: return group
        draw=build_geometry(board)
        for k in ids:
            b=draw.nodes[k].outer.grow(6)
            # Brief corner ticks outside the glyphs. Never hide, shift or tween
            # the actual drawing, even when another turn starts immediately.
            for x,y,dx,dy in ((b.x0,b.y0,1,1), (b.x1,b.y1,-1,-1)):
                pts=[(x+dx*9,y),(x,y),(x,y+dy*9)]
                m=VMobject().set_points_as_corners([np.array((*_world(draw,p),0.)) for p in pts])
                m.set_stroke("#477B71",width=2.4); group.add(m)
        return group
