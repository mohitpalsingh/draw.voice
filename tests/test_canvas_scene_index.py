"""Headless source-body ownership checks. No window, model or native renderer is started."""
from __future__ import annotations
import ast
import collections
import gc
from importlib.util import find_spec
import pathlib
import unittest
import weakref

from drawvoice.board import Board
from drawvoice.export import svg

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / 'drawvoice' / ('app' + '.py')


def load_ast(path):
    return ast.parse(path.read_bytes(), filename=str(path))


def select(parent, name):
    return next(item for item in parent.body if getattr(item, 'name', None) == name)


def source_unit(nodes, ns, name):
    tree = ast.Module(body=[ast.parse('from __future__ import annotations').body[0], *nodes], type_ignores=[])
    exec(compile(ast.fix_missing_locations(tree), str(name), 'exec'), ns)
    return ns

class EndSetup(Exception):
    pass


def no_native(*args):
    raise EndSetup


def setup_probe(scene, group_factory=no_native):
    # Execute real setup until a headless seam interrupts native construction.
    canvas = next(n for n in ast.walk(load_ast(APP))
                  if isinstance(n, ast.ClassDef) and n.name == 'Canvas')
    ns = source_unit(
        [select(canvas, 'setup')],
        {'ctl': object(), 'identity': object(), 'VGroup': group_factory,
         'WeakValueDictionary': weakref.WeakValueDictionary},
        'Canvas.setup',
    )
    try:
        ns['setup'](scene)
    except EndSetup:
        pass
    else:
        raise AssertionError('Headless seam failed to stop setup before native work')


def scene_fixture():
    spec = find_spec('manimlib')
    if spec is None or not spec.submodule_search_locations:
        raise unittest.SkipTest('ManimGL renderer is not installed')
    lib = pathlib.Path(next(iter(spec.submodule_search_locations)))
    utils = load_ast(lib / 'utils' / 'family_ops.py')
    scene_tree = load_ast(lib / 'scene' / 'scene.py')
    scene_cls = select(scene_tree, 'Scene')
    # Run installed add/remove/index, family traversal and recursive scene
    # removal. Ignore only the decorator that assembles OpenGL render groups.
    methods = ('add', 'remove', 'clear', 'id_to_mobject', 'i2m')
    helpers = ('extract_mobject_family_members', 'recursive_mobject_remove')
    ns = source_unit(
        [select(utils, name) for name in helpers]
        + [select(scene_cls, name) for name in methods]
        + [select(scene_tree, 'SceneState')],
        {'affects_mobject_list': lambda func: func, 'OrderedDict': collections.OrderedDict},
        'installed ManimGL Scene methods',
    )

    class Scene:
        def __init__(self, fixed=True):
            self.mobjects, self.undo_stack = [], []
            self.time = self.num_plays = 0
            self.id_to_mobject_map = {}
            if fixed:
                setup_probe(self)

    for name in methods:
        setattr(Scene, name, ns[name])
    return Scene, ns['SceneState']


class Geo:
    """GL-free family shape with ManimGL-style strong two-way parent links."""
    z_index = 0
    def __init__(self, *children):
        self.parents = []
        self.submobjects = list(children)
        for child in children:
            child.parents.append(self)

    def get_family(self):
        descendants = (item for child in self.submobjects for item in child.get_family())
        return list(dict.fromkeys([self, *descendants]))

    def copy(self):
        return Geo(*(c.copy() for c in self.submobjects))

    def become(self, other):
        return self


class CanvasSetup(unittest.TestCase):
    def test_setup_index_is_weak_and_scoped_to_canvas(self):
        existing = Geo(Geo())
        registry = {id(obj): obj for obj in existing.get_family()}
        scene = type('HeadlessCanvas', (), {})()
        scene.id_to_mobject_map = registry
        setup_probe(scene)
        self.assertIs(type(registry), dict)
        self.assertIsInstance(scene.id_to_mobject_map, weakref.WeakValueDictionary)
        for obj in existing.get_family():
            self.assertIs(scene.id_to_mobject_map[id(obj)], obj)


    def test_setup_starts_reclamation_before_first_visible_group(self):
        scene = type('HeadlessCanvas', (), {'id_to_mobject_map': {}})()
        calls = []

        def start():
            calls.append((scene.drawn, scene.chrome))
            raise EndSetup

        scene._start_render_resource_reclamation = start
        setup_probe(scene, group_factory=object)
        self.assertEqual(calls, [(scene.drawn, scene.chrome)])
        self.assertIsNot(scene.drawn, scene.chrome)


class SceneIndexOwnership(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.Scene, cls.SceneState = scene_fixture()

    def test_temporary_removal_shared_subtree_and_gc(self):
        scene=self.Scene()
        child=Geo()
        shown, pending = Geo(child),Geo(child)
        scene.add(shown,pending)
        scene.remove(pending)
        gc.collect()
        self.assertIs(scene.i2m(id(pending)), pending)
        self.assertIs(scene.i2m(id(child)), child)
        # A correctly shared child can stay live through another owner, not just the index.
        scene.add(shown,pending)
        self.assertIs(scene.i2m(id(shown)), shown)
        self.assertIs(scene.i2m(id(child)), child)
        refs=[weakref.ref(x) for x in (shown, pending, child)]
        scene.clear()
        del shown,pending,child
        gc.collect()
        self.assertTrue(all(ref() is None for ref in refs))
        self.assertEqual(len(scene.id_to_mobject_map),0)

    def test_snapshot_owns_removed_objects_until_its_own_release(self):
        scene=self.Scene()
        geometry=Geo(Geo()); scene.add(geometry)
        key=id(geometry); ref=weakref.ref(geometry)
        snapshot=self.SceneState(scene)
        scene.clear()
        del geometry
        gc.collect()
        self.assertIs(ref(),scene.i2m(key))
        snapshot.restore_scene(scene)
        self.assertIs(scene.mobjects[0],scene.i2m(key))
        scene.clear()
        del snapshot
        gc.collect()
        self.assertIsNone(ref())
        with self.assertRaises(KeyError):
            scene.i2m(key)

    def test_rollback_and_ack_export_undo_keep_semantics(self):
        scene=self.Scene()
        board=Board()
        previous=Geo(Geo()); scene.add(previous)
        empty_svg=svg(board)
        txn=board.stage({'revision':0,'ops':[{'op':'add','id':'n1','kind':'box','label':'CPU'}]})
        # Failed native paint: hold previous by local strong ref, do not ACK,
        # restore the actual previous group's identity, then release the rejected group.
        proposed=Geo(Geo()); refs=[weakref.ref(x) for x in proposed.get_family()]
        scene.remove(previous); scene.add(proposed); scene.remove(proposed)
        gc.collect()
        self.assertIs(scene.i2m(id(previous)),previous)
        scene.add(previous); del proposed
        gc.collect()
        self.assertTrue(all(r() is None for r in refs))
        self.assertEqual(svg(board),empty_svg)
        self.assertEqual(board.history,[])
        # Successful render then ACK, semantic object/label not tied to Python id.
        replacement=Geo(Geo()); scene.remove(previous); scene.add(replacement)
        board.ack(txn)
        self.assertEqual(board.nodes['n1']['label'],'CPU')
        self.assertIn('data-node="n1"',svg(board)); self.assertIn('CPU',svg(board))
        self.assertIs(scene.i2m(id(replacement)),replacement)
        board.ack(board.stage_undo()); scene.remove(replacement); scene.add(previous)
        self.assertEqual(svg(board),empty_svg)

    def test_fixed_content_create_remove_cycles_vs_strong_index_control(self):
        for use_fix in (False,True):
            scene=self.Scene(use_fix)
            fixed=Geo(Geo()); scene.add(fixed)
            counts=[]
            for n in range(120):
                old=Geo(Geo(Geo()),Geo())
                scene.add(old); scene.remove(old)
                del old
                if (n+1) % 30 == 0:
                    gc.collect()
                    counts.append(len(scene.id_to_mobject_map))
            self.assertEqual(counts,([2]*4 if use_fix else [122,242,362,482]))
            for item in fixed.get_family():
                self.assertIs(scene.i2m(id(item)),item)

    def test_closed_scene_releases_objects_even_if_index_outlives_it(self):
        scene=self.Scene(); obj=Geo(Geo()); scene.add(obj)
        index=scene.id_to_mobject_map
        refs=[weakref.ref(x) for x in obj.get_family()]
        del obj,scene
        gc.collect()
        self.assertEqual(len(index),0)
        self.assertTrue(all(r() is None for r in refs))
