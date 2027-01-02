"""Exact prefix memo controls. No native/model/GL."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

from drawvoice import geometry as g
from drawvoice.board import Board, Rejected
from drawvoice.orthogonal_routes import RouteBudgetExceeded


def fixture():
    board=Board()
    board.apply({"revision":0,"ops":[
        {"op":"add","id":"cpu","kind":"box","label":"CPU"},
        {"op":"add","id":"ram","kind":"box","label":"RAM"},
        {"op":"add","id":"disk","kind":"box","label":"Disk","anchor":"cpu","direction":"down"},
        {"op":"connect","id":"e1","from":"cpu","to":"ram","label":"Arrow","caption":"data: read"},
        {"op":"connect","id":"e2","from":"cpu","to":"disk","label":"Arrow 1","caption":"write: page"}
    ]})
    return board


class ExactPrefix(TestCase):
    def setUp(self):
        g._clear_route_cache()

    def test_identical_prefix_reuse_and_detached_drawing(self):
        b=fixture(); g._clear_route_cache()
        before=deepcopy(b)
        prefix=deepcopy(b); del prefix.edges["e2"]
        p=g.build_geometry(prefix)
        self.assertEqual(g._route_cache_stats()["entries"],1)
        d=g.build_geometry(b)
        self.assertGreater(g._route_cache_stats()["hits"],0)
        self.assertEqual(d.edges["e1"],p.edges["e1"])
        d2=g.build_geometry(b); self.assertEqual(d,d2)
        d2.edges.clear(); d2.nodes.clear()
        self.assertEqual(g.build_geometry(b),d)
        self.assertEqual(b,before)

    def test_order_node_caption_and_width_changes_not_credited_to_cache(self):
        b=fixture(); g._clear_route_cache()
        g.build_geometry(b)
        for modify in (
            lambda b: b.nodes["ram"].update(label="RAM Pool"),
            lambda b: b.edges["e2"].update(caption="write: block"),
            lambda b: setattr(b,"edges",dict(reversed(list(b.edges.items())))),
            lambda b: setattr(b,"nodes",dict(reversed(list(b.nodes.items())))),
        ):
            changed=deepcopy(b); modify(changed)
            misses=g._route_cache_stats()["misses"]
            warm=g.build_geometry(changed)
            self.assertGreater(g._route_cache_stats()["misses"],misses)
            g._clear_route_cache()
            self.assertEqual(g.build_geometry(changed),warm)
            g.build_geometry(b)
        orig=g.advance
        with patch("drawvoice.geometry.advance",side_effect=lambda text,size:orig(text,size)+5 if text=="data: read" else orig(text,size)):
            misses=g._route_cache_stats()["misses"]
            adjusted=g.build_geometry(b)
            self.assertGreater(g._route_cache_stats()["misses"],misses)
        g._clear_route_cache(); natural=g.build_geometry(b)
        self.assertNotEqual(adjusted.edges["e1"].label.width,natural.edges["e1"].label.width)

    def test_deadline_expires_even_during_successful_cache_lookup(self):
        b=fixture(); g.build_geometry(b)
        with self.assertRaises(RouteBudgetExceeded): g.build_geometry(b,deadline=monotonic()-1)
        get=g._prefix_get
        def delayed(key):
            result=get(key); sleep(.03); return result
        with patch("drawvoice.geometry._prefix_get",side_effect=delayed):
            with self.assertRaises(RouteBudgetExceeded):
                g.build_geometry(b,deadline=monotonic()+.01)

    def test_failed_edge_not_cached_or_credited_and_retry_order_observed(self):
        b=fixture(); g._clear_route_cache()
        orig=g._edge
        calls=[]; deny=True
        def edge(k,e,nodes,placed,prior,**kw):
            calls.append((k,tuple(placed)))
            if deny and k=="e2":
                raise Rejected("inert blocked")
            return orig(k,e,nodes,placed,prior,**kw)
        # A failed prefix must not turn into a cached result. Good e1 prefix may be reused;
        # changing the injected failure into success for e2 must execute e2.
        with patch("drawvoice.geometry._edge",side_effect=edge):
            with self.assertRaises(Rejected): g.build_geometry(b)
            before=len(calls); deny=False
            d=g.build_geometry(b)
            self.assertTrue(any(k=="e2" for k,_ in calls[before:]))
            self.assertEqual(set(d.edges),set(b.edges))

    def test_cache_bound_and_concurrent_drawings_agree(self):
        b=fixture(); g._clear_route_cache()
        expected=g.build_geometry(b)
        other=deepcopy(b); other.edges["e2"]["caption"]="write: leaf"
        expected_other=g.build_geometry(other)
        def task(i):
            return g.build_geometry(b if i%2 else other)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for i,drawing in enumerate(pool.map(task,range(40))):
                self.assertEqual(drawing,expected if i%2 else expected_other)
        for i in range(g._ROUTE_PREFIX_LIMIT+8):
            different=deepcopy(b);different.edges["e2"]["caption"]="write: item "+str(i)
            self.assertEqual(set(g.build_geometry(different).edges),set(b.edges))
        self.assertEqual(g._route_cache_stats()["entries"],g._ROUTE_PREFIX_LIMIT)
