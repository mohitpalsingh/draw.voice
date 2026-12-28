"""Headless owner/queue checks; exercise real ModernGL wrapper finalizers without a GL context."""
import ast
import builtins
from collections import deque
from ctypes import c_void_p
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
import weakref

try:
    from moderngl import Buffer, Context, InvalidObject, Texture, VertexArray
except ImportError:
    Context = None

    class InvalidObject:
        """Stand-in only for the scheduler tests without the renderer package."""


ROOT = Path(__file__).resolve().parents[1]
app = ROOT / 'drawvoice' / ('app' + '.py')
canvas = next(node for node in ast.walk(ast.parse(app.read_text()))
              if isinstance(node, ast.ClassDef) and node.name == 'Canvas')
NAMES = {'_same_current_drawable', '_start_render_resource_reclamation',
         '_reclaim_render_resources', 'interact'}
MISS = object()


class NativeObject:
    def __init__(self, addr):
        self.ptr = c_void_p(addr)


class Raw:
    def __init__(self, owner, callback=None):
        self.owner = owner
        self.released = 0
        self.callback = callback

    def release(self):
        self.owner.assert_is_current()
        self.released += 1
        self.owner.trace.append('release')
        if self.callback:
            self.callback()


class Fixture:
    def __init__(self):
        self.trace = []
        self.native_calls = 0
        self.sys = SimpleNamespace(platform='darwin')
        self.nsview, self.nswindow, self.nsctx = map(NativeObject,(1,2,3))
        self.nswindow.contentView = lambda: self.nsview
        self.nsview.window = lambda: self.nswindow
        self.nsctx.view = lambda: self.nsview
        self.native = SimpleNamespace(_nscontext=self.nsctx,canvas=object())
        self.cocoa_current = self.nsctx.ptr
        self.gl = SimpleNamespace(current_context=self.native)
        self.native_window = SimpleNamespace(context=self.native,_nsview=self.nsview,
                                             _nswindow=self.nswindow,
                                             dispatch_events=lambda:self.trace.append('dispatch'))
        # Construct only inert Python wrappers, never call native Context creation.
        if Context is None:
            self.ctx = SimpleNamespace(objects=deque(), gc_mode=None)
        else:
            self.ctx = Context.__new__(Context)
            self.ctx._objects = deque()
            self.ctx._gc_mode = None
        self.window = SimpleNamespace(ctx=self.ctx, _window=self.native_window,is_closing=False)
        self.c = SimpleNamespace(window=self.window,camera=SimpleNamespace(ctx=self.ctx),
                                 quit_interaction=False,tick=lambda:self.trace.append('tick'))
        self.observer = lambda c:self.trace.append('observer')
        def cocoapy_call(name,selector,restype):
            self.native_calls += 1
            if name != 'NSOpenGLContext' or selector != 'currentContext' or restype is not c_void_p:
                raise AssertionError('not a readonly context query')
            return self.cocoa_current
        def import_stub(name,*args,**kwargs):
            if name=='pyglet.libs.darwin':
                return SimpleNamespace(cocoapy=SimpleNamespace(send_message=cocoapy_call))
            return builtins.__import__(name,*args,**kwargs)
        funcs = [n for n in canvas.body if getattr(n,'name',None) in NAMES]
        self.env = dict(threading=threading,sys=self.sys,gl=self.gl,InvalidObject=InvalidObject,
                        after_frame=lambda c:self.observer(c),time=SimpleNamespace(sleep=lambda t:None),
                        __builtins__={**vars(builtins),'__import__':import_stub})
        exec(compile(ast.fix_missing_locations(ast.Module(body=funcs,type_ignores=[])),str(app),'exec'),self.env)
        for name in NAMES:
            setattr(self.c,name,self.env[name].__get__(self.c))
        self.c._start_render_resource_reclamation()

    def raw(self,cb=None):
        return Raw(self,cb)

    def resource(self,target_class):
        obj = target_class.__new__(target_class)
        obj.ctx = self.ctx
        obj.mglo = native = self.raw()
        return obj,native

    def assert_is_current(self):
        assert threading.current_thread() is threading.main_thread()
        assert self.c.window is self.window
        assert self.window.ctx is self.ctx is self.c.camera.ctx
        assert self.native_window.context is self.gl.current_context is self.native
        assert self.cocoa_current == self.nsctx.ptr
        assert not self.window.is_closing and self.native.canvas is not None


class DeferredGLReclamation(unittest.TestCase):
    @unittest.skipUnless(Context is not None, 'ModernGL renderer is not installed')
    def test_real_finalizers_queue_dead_resources_only(self):
        f=Fixture()
        self.assertEqual(f.ctx.gc_mode,'context_gc')
        # A frame and a rollback retain independent references to this buffer.
        kept,active=f.resource(Buffer); rollback=kept
        dead=[]
        for typ in (Buffer,VertexArray,Texture):
            obj,handle=f.resource(typ); dead.append(handle); del obj
        self.assertEqual(len(f.ctx.objects),3)
        del kept; f.c._reclaim_render_resources()
        self.assertEqual([d.released for d in dead],[1,1,1])
        self.assertEqual(active.released,0)
        self.assertEqual(len(f.ctx.objects),0)
        del rollback
        f.c._reclaim_render_resources()
        self.assertEqual(active.released,1)

    @unittest.skipUnless(Context is not None, 'ModernGL renderer is not installed')
    def test_actual_invalid_sentinel_from_explicit_release(self):
        f=Fixture()
        before,handle1=f.resource(Buffer)
        before.release(); del before
        self.assertIs(type(f.ctx.objects[0]),InvalidObject)
        after,handle2=f.resource(VertexArray); del after
        f.c._reclaim_render_resources()
        self.assertEqual((handle1.released,handle2.released),(1,1))
        self.assertFalse(f.ctx.objects)

    def test_unexpected_release_error_is_visible_not_mislabeled_sentinel(self):
        f=Fixture()
        def problem():
            raise ValueError('native resource error')
        f.ctx.objects.append(f.raw(problem))
        untouched=f.raw(); f.ctx.objects.append(untouched)
        with self.assertRaisesRegex(ValueError,'native resource error'):
            f.c._reclaim_render_resources()
        self.assertEqual(untouched.released,0)

    @unittest.skipUnless(Context is not None, 'ModernGL renderer is not installed')
    def test_live_shared_cached_handles_do_not_get_released(self):
        f=Fixture()
        shared,handle=f.resource(Texture)
        one,two={'texture':shared},{'texture':shared}
        probe=weakref.ref(shared)
        del shared,one
        f.c._reclaim_render_resources()
        self.assertEqual(handle.released,0)
        self.assertIs(two['texture'],probe())
        del two
        self.assertIsNone(probe())
        f.c._reclaim_render_resources()
        self.assertEqual(handle.released,1)

    def test_empty_queue_no_cocoa_ffi_and_limit_for_busy_frames(self):
        f=Fixture(); f.native_calls=0
        for _ in range(600):
            f.c._reclaim_render_resources()
        self.assertEqual(f.native_calls,0)
        handles=[f.raw() for _ in range(600)]
        f.ctx.objects.extend(handles)
        f.c._reclaim_render_resources()
        self.assertEqual(sum(r.released for r in handles),256)
        self.assertEqual(len(f.ctx.objects),344)
        self.assertEqual(f.native_calls,1)
        f.c._reclaim_render_resources()
        f.c._reclaim_render_resources()
        self.assertEqual(sum(r.released for r in handles),600)
        self.assertEqual(f.native_calls,3)

    def test_new_finalizers_cannot_extend_one_drain_unboundedly(self):
        f=Fixture()
        next_handle=f.raw()
        f.ctx.objects.append(f.raw(lambda:f.ctx.objects.append(next_handle)))
        f.c._reclaim_render_resources(limit=None)
        self.assertEqual(list(f.ctx.objects),[next_handle])
        f.c._reclaim_render_resources()
        self.assertEqual(next_handle.released,1)

    def test_no_reclaim_in_foreign_context_lost_binding_or_window_close(self):
        for selector,new_value in [
            ('cocoa_current',c_void_p(777)), ('cocoa_current',c_void_p()),
            ('gl.current_context',MISS), ('c.camera.ctx',MISS), ('window.ctx',MISS),
            ('c.window',None), ('window.is_closing',True), ('native_window.context',None),
            ('native.canvas',None), ('native_window._nsview',NativeObject(999)),
            ('native_window._nswindow',None), ('nswindow.contentView',lambda:NativeObject(333)),
            ('nsview.window',lambda:NativeObject(444)),
        ]:
            with self.subTest(selector=selector,value=new_value):
                f=Fixture(); h=f.raw(); f.ctx.objects.append(h)
                target=f
                fields=selector.split('.')
                for field in fields[:-1]:
                    target=getattr(target,field)
                setattr(target,fields[-1],new_value)
                f.c._reclaim_render_resources(limit=None)
                self.assertEqual(h.released,0)
                self.assertTrue(f.ctx.objects)

    def test_native_raw_integer_pointer_and_objc_wrapped_pointer_compare(self):
        f=Fixture(); f.cocoa_current = f.nsctx.ptr.value
        self.assertTrue(f.c._same_current_drawable(f.native_window,f.native))

    def test_no_enabled_mode_off_main_thread_and_no_native_call_to_drain(self):
        f=Fixture(); h=f.raw(); f.ctx.objects.append(h)
        f.native_calls=0
        t=threading.Thread(target=f.c._reclaim_render_resources)
        t.start(); t.join(); self.assertEqual(h.released,0)
        self.assertEqual(f.native_calls,0)
        f.ctx.gc_mode=None
        t=threading.Thread(target=f.c._start_render_resource_reclamation)
        t.start(); t.join(); self.assertIsNone(f.ctx.gc_mode)
        self.assertIsNone(f.c._render_gc_binding)

    def test_after_completed_tick_before_observer_and_exit_drain(self):
        f=Fixture(); seen=[]
        def tick():
            f.trace.extend(('draw','swap','ack/rollback-done'))
            f.ctx.objects.append(f.raw())
        def observer(c):
            f.trace.append('observer')
            f.ctx.objects.append(h:=f.raw()); seen.append(h)
            c.quit_interaction = True
        f.c.tick=tick; f.observer=observer
        f.c.interact()
        self.assertEqual(f.trace,['dispatch','draw','swap','ack/rollback-done','release','observer','release'])
        self.assertEqual(seen[0].released,1)

    def test_cancel_after_dispatch_does_not_run_a_new_tick(self):
        f=Fixture(); f.ctx.objects.append(h:=f.raw())
        def close():
            f.window.is_closing=True
            f.trace.append('close')
        f.native_window.dispatch_events=close
        f.c.interact()
        self.assertEqual(f.trace,['close'])
        self.assertEqual(h.released,0)

    def test_unexpected_tick_exception_preserved_and_owned_dead_queue_drains(self):
        f=Fixture(); f.ctx.objects.append(h:=f.raw())
        def broken_tick():
            raise RuntimeError('renderer failure')
        f.c.tick=broken_tick
        with self.assertRaisesRegex(RuntimeError,'renderer failure'):
            f.c.interact()
        self.assertEqual(h.released,1)
