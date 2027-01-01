"""Owned native Canvas glue. No window or inference starts on import."""
import ctypes
from dataclasses import dataclass
import os

from endpoint_entry import Frame, hit_at

PUBLIC_PROFILE = "native-endpoint-public-v1"
SYMBOLIC_PROFILE = "native-symbolic-edge-public-v1"
SYMBOLIC_CONFIRMED_V2_PROFILE = "native-symbolic-confirmed-v2-public-v1"
AUTHORED_SYMBOLIC_PROFILE = "native-authored-symbolic-connect-public-v1"
EXACT_EXISTING_PROFILE = "native-exact-existing-connect-public-v1"
# Dedicated left footer slot, ending before the unchanged Fit/Undo/Stop rail.
LEFT, RIGHT, Y, HEIGHT, GAP = -6.70, 2.05, -3.25, .52, .14


def require_public_profile(profile, *, voice, observer, hidden, fixture):
    if profile is None:
        return
    if profile not in (PUBLIC_PROFILE,SYMBOLIC_PROFILE,SYMBOLIC_CONFIRMED_V2_PROFILE,AUTHORED_SYMBOLIC_PROFILE,EXACT_EXISTING_PROFILE) or not callable(observer) or hidden or fixture is not None:
        raise ValueError("Endpoint profile requires a visible authorized public observer.")
    from native_draw_fixtures import SyntheticMic
    if type(voice) is not SyntheticMic:
        raise ValueError("Endpoint profile requires the pinned synthetic microphone adapter.")


def _ptr(obj):
    p=getattr(obj,"ptr",obj)
    p=p.value if isinstance(p,ctypes.c_void_p) else p
    if type(p) is not int or p<=0:
        raise ValueError("Missing drawable handle.")
    return p


def observe_frame(canvas):
    """Observe only the owned active native drawable and completed swap count."""
    try:
        from AppKit import NSWorkspace
        from pyglet.libs.darwin import cocoapy
        w=canvas.window._window
        ns=w._nswindow
        context=w.context._nscontext
        view=context.view()
        app=NSWorkspace.sharedWorkspace().frontmostApplication()
        if not (canvas.focused and app is not None and int(app.processIdentifier())==os.getpid()
                and ns.isKeyWindow() and ns.isVisible() and not ns.isMiniaturized()
                and ns.screen() and ns.occlusionState()&2):
            return None
        view_id=_ptr(view)
        ctx_id=_ptr(context)
        window_id=_ptr(ns)
        current=cocoapy.send_message("NSOpenGLContext","currentContext",restype=ctypes.c_void_p)
        if (ctx_id!=_ptr(current) or view_id!=_ptr(w._nsview)
                or view_id!=_ptr(ns.contentView()) or _ptr(view.window())!=window_id):
            return None
        size=tuple(w.get_framebuffer_size())
        native=view.convertRectToBacking_(view.bounds()).size
        if (size!=(round(native.width),round(native.height))
                or not all(type(v) is int and 0<v<=4096 for v in size)
                or canvas.camera.ctx is not canvas.window.ctx
                or canvas.camera.fbo is not canvas.camera.window_fbo
                or canvas.camera.window_fbo.glo!=0
                or tuple(canvas.window.viewport)!=(0,0,*size)
                or tuple(canvas.camera.window_fbo.viewport)!=(0,0,*size)):
            return None
        num=int(ns.windowNumber())
        seq=canvas.window._frames
        if num<=0 or type(seq) is not int or seq<=0:
            return None
        return Frame(window_id,canvas.focus_generation,seq,True,(num,ctx_id,view_id,*size))
    except (ImportError,AttributeError,OSError,RuntimeError,TypeError,ValueError,OverflowError):
        return None


@dataclass(frozen=True)
class Panel:
    choice:object
    rows:tuple
    hits:tuple

    @property
    def title(self):
        return f"Choose the {self.rows[0][0]} box"

    def render(self, button, title):
        """Use exact same rect/projected label for displayed control and hit."""
        title(self.title)
        for j,(_,_,name,(l,r,b,t)) in enumerate(self.hits):
            bounds=button(f"endpoint_{j}",(l+r)/2,(b+t)/2,name,r-l)
            # The renderer reports its actual bounds. Keep the layout equality
            # exact to normal arithmetic tolerance before issuing click authority.
            if len(bounds)!=4 or any(abs(x-y)>1e-9 for x,y in zip(bounds,(l,r,b,t))):
                raise ValueError("Endpoint panel render disagrees with hit map.")


    def check_controls(self, controls):
        """Compare all actual actionable rectangles, including the stock rails."""
        for j,(_,_,_,bound) in enumerate(self.hits):
            name=f"endpoint_{j}"
            value=controls.get(name)
            if type(value) is not tuple or len(value)!=4 or any(abs(x-y)>1e-9 for x,y in zip(value,bound)):
                return False
        values=tuple(controls.values())
        return all(max(a[0],b[0])>min(a[1],b[1]) or max(a[2],b[2])>min(a[3],b[3])
                   for i,a in enumerate(values) for b in values[i+1:])



def panel_for(entry,frame):
    choice=entry.choice
    if frame is None or choice is None or not entry._owned(frame,waiting=True):
        return None
    rows=choice.rows()
    if len(rows)!=1 or not 2<=len(rows[0][1])<=3:
        return None
    role,names=rows[0]
    slot=next((s for s in choice.slots if s.role==role and s.unresolved),None)
    if slot is None or tuple(n for _,n in slot.candidates)!=names:
        return None
    span=(RIGHT-LEFT-GAP*(len(names)-1))/len(names)
    hits=tuple((role,i,n,(LEFT+j*(span+GAP),LEFT+j*(span+GAP)+span,Y-HEIGHT/2,Y+HEIGHT/2))
               for j,(i,n) in enumerate(slot.candidates))
    return Panel(choice,rows,hits)


class FrontendChoices:
    def __init__(self, dispatch):
        self.dispatch=dispatch
        self.paint=None

    def invalidate_owned(self):
        """Discard only this focused lane, never a newer ordinary proposal."""
        self.paint=None
        e=self.dispatch.entry
        c=e.c
        item=e.item
        owns_inference=item is not None and item is c._inference
        owns_choice=(item is not None and e.choice is not None and c._inference is None
                     and item.serial==c._serial and item.generation==c._generation
                     and c.proposal is None and e._scope()==e.choice.scope)
        owns_arrow=e.arrow is not None and c.proposal is e.arrow
        if owns_inference or owns_choice or owns_arrow:
            c.description_draft_started()
            e._refuse()

    def paint_after_swap(self, before, after, drawn_panel, drawn_arrow):
        """Only a newly completed foreground swap can paint either ticket."""
        self.paint=None
        e=self.dispatch.entry
        if (before is None or after is None or not before.same_owned_focus(after)
                or after.sequence<=before.sequence):
            self.invalidate_owned()
            return
        if drawn_panel is not None and drawn_panel==panel_for(e,after):
            self.paint=e.present(after,drawn_panel.rows,drawn_panel.hits)
        if drawn_arrow is not None and drawn_arrow is e.arrow:
            e.present_arrow(drawn_arrow,after)

    def choice_click(self,panel,frame,point):
        if panel is None:
            return False,None
        hits=[h for h in panel.hits if hit_at(h[3],point)]
        if len(hits)!=1:
            return False,None
        role,i,n,_=hits[0]
        # Consume a stale visible control hit rather than falling through to
        # a board drag or another button. No new inference on a stale frame.
        if self.paint is None or frame is None or panel!=panel_for(self.dispatch.entry,frame):
            return True,None
        return True,self.dispatch.choose(self.paint,frame,role,i,n,point=point)
