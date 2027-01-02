"""Pure geometry and SVG checks. No window, model or device is opened."""
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from drawvoice.board import Board, Rejected
from drawvoice import geometry as g
from drawvoice.export import svg
from drawvoice.orthogonal_routes import (GAP, _cross, fits_route, route_edge,
                                         visible_segments)


def node(key,x,y):
    return g._node(key,dict(label=key,kind='box',instances=1,color='blue',x=x,y=y))


def request(a,b,**extra):
    return dict({'from':a,'to':b,'label':'','heads':'end','color':'white'},**extra)


class OrthogonalRoutes(TestCase):
    def fixture(self):
        nodes={key:node(key,x,y) for key,x,y in (
            ('left',-2,0),('right',2,0),('upper',0,1.6),('lower',0,-1.6))}
        a,b=nodes['upper'],nodes['lower']
        vertical=g.Edge(((0,a.outer.y1),(0,b.outer.y0)),None,'end','white')
        return nodes,{'old':vertical}

    def test_old_direct_route_and_export_polyline_unchanged(self):
        b=Board()
        b.apply({'revision':0,'ops':[{'op':'add','id':'n1','kind':'box','label':'RAM'},
                                     {'op':'add','id':'n2','kind':'box','label':'CPU'},
                                     {'op':'connect','id':'e1','from':'n1','to':'n2'}]})
        d=g.build_geometry(b);e=d.edges['e1']
        self.assertEqual(e.path,((d.nodes['n1'].outer.x1,0), (d.nodes['n2'].outer.x0,0)))
        self.assertEqual(e.gaps,())
        self.assertEqual(visible_segments(e),(e.path,))
        root=ET.fromstring(svg(b))
        shaft,=root.findall('.//{*}polyline[@data-edge="e1"]')
        self.assertEqual(shaft.get('marker-end'),'url(#tip-white)')

    def test_crossing_is_an_actual_gap_not_junction_or_hidden_ink(self):
        nodes,prior=self.fixture()
        e=route_edge('new',request('left','right'),nodes,prior,0)
        self.assertEqual(e.gaps,((0,0),))
        self.assertEqual(e.path,((nodes['left'].outer.x1,0),(nodes['right'].outer.x0,0)))
        self.assertEqual(visible_segments(e),((e.path[0],(-GAP,0)),((GAP,0),e.path[1])))
        self.assertEqual(visible_segments(prior['old']),(prior['old'].path,))
        self.assertTrue(fits_route(nodes,prior,e.path,e.label))
        self.assertEqual(route_edge('new',request('left','right'),nodes,prior,0),e)
        self.assertEqual(set(prior),{'old'})
        drawing=g.Drawing(nodes,dict(prior,new=e),.87,500,310)
        with patch('drawvoice.export.build_geometry',return_value=drawing):
            for size in ((1280,720),(800,450)):
                root=ET.fromstring(svg(Board(),*size))
                shafts=root.findall('.//{*}polyline[@data-edge="new"]')
                self.assertEqual(len(shafts),2)
                self.assertTrue(shafts[0].get('points').endswith('-7.00,0.00'))
                self.assertTrue(shafts[1].get('points').startswith('7.00,0.00'))
                self.assertIsNone(shafts[0].get('marker-end'))
                self.assertEqual(shafts[1].get('marker-end'),'url(#tip-white)')
                self.assertEqual(len(root.findall('.//{*}polygon[@data-tip="new"]')),1)

    def test_crosses_only_perpendicular_shaft_interiors(self):
        a,b=(0,0),(100,0)
        self.assertEqual(_cross(a,b,(50,-40),(50,40)),(50,0))
        for c,d in (((0,0),(100,0)),((50,0),(50,40)),((50,-5),(50,40)),
                    ((5,-40),(5,40)),((50,2),(80,2)),((100,-40),(100,40)),
                    ((50,-40),(65,40))):
            self.assertIsNone(_cross(a,b,c,d))

    def test_multiple_gaps_do_not_create_arrowheads_at_holes(self):
        e=g.Edge(((100,0),(0,0),(0,100)),None,'both','white',((65,0),(30,0),(0,50)))
        pieces=visible_segments(e)
        self.assertEqual(pieces,(((100,0),(72,0)),((58,0),(37,0)),((23,0),(0,0),(0,43)),((0,57),(0,100))))
        d=g.Drawing({}, {'e1':e},1,0,0)
        with patch('drawvoice.export.build_geometry',return_value=d):
            root=ET.fromstring(svg(Board()))
        shafts=root.findall('.//{*}polyline[@data-edge="e1"]')
        self.assertEqual(len(shafts),4)
        for i,s in enumerate(shafts):
            self.assertEqual(s.get('marker-start') is not None,i==0)
            self.assertEqual(s.get('marker-end') is not None,i==3)
        self.assertEqual(len(root.findall('.//{*}polygon[@data-tip="e1"]')),2)

    def test_impossible_fit_fails_without_mutating_prior(self):
        nodes,prior=self.fixture(); nodes['remote']=node('remote',20,0)
        before=dict(prior)
        with self.assertRaises(Rejected):
            route_edge('new',request('left','right'),nodes,prior,0)
        self.assertEqual(prior,before)
        self.assertFalse(fits_route(nodes,prior,((-409.,0.),(409.,0.)),None))

    def test_caption_interval_finds_free_contiguous_space_between_samples(self):
        path=((0.,0.),(400.,0.))
        prior_centers={80.,140.,200.,260.,320.}
        occupied=[g.Rect(x-3,-45,x+3,45) for x in prior_centers]
        caption=g._label_for(path,'R',22,occupied,[g.span(*path).grow(1.25)])
        self.assertIsNotNone(caption)
        self.assertNotIn(caption.x,prior_centers)
        self.assertTrue(all(not caption.box.grow(3).intersects(r) for r in occupied))
        self.assertEqual(caption.size,22)

    def test_expired_shared_budget_fails_closed_before_search(self):
        from drawvoice.orthogonal_routes import RouteBudgetExceeded
        nodes,prior=self.fixture()
        before=dict(prior)
        with self.assertRaises(RouteBudgetExceeded):
            route_edge('new',request('left','right'),nodes,prior,0,deadline=0)
        self.assertEqual(prior,before)
        with self.assertRaises(RouteBudgetExceeded):
            g.build_geometry(Board(),deadline=0)

    def test_caption_tries_in_frame_side_instead_of_rejecting_entire_path(self):
        from drawvoice.orthogonal_routes import fit_predicate
        nodes={'remote':node('remote',0,-1.85)}
        path=((-200.,-250.),(200.,-250.))
        wires=[g.span(*path).grow(1.25)]
        plain=g._label_for(path,'Transfer',22,[],wires)
        self.assertLess(plain.y,-250.)
        accepts=fit_predicate(nodes,{},path)
        self.assertFalse(accepts(plain))
        retry=g._label_for(path,'Transfer',22,[],wires,accept=accepts)
        self.assertIsNotNone(retry)
        self.assertGreater(retry.y,-250.)
        self.assertEqual(retry.size,plain.size)
        self.assertEqual(retry.value,plain.value)
        self.assertTrue(accepts(retry))
        self.assertFalse(retry.box.grow(3).intersects(wires[0]))

    def test_grid_range_fills_match_reference_strict_barrier_predicate(self):
        from drawvoice.orthogonal_routes import _blocked_grid,WIRE_CLEAR
        import random
        rng=random.Random(87)
        xs=sorted({-30.,-10.,-9.25,-8.,0.,8.,9.25,10.,30.,*[rng.randrange(-100,100)/4 for _ in range(20)]})
        ys=sorted(set(xs))
        obstacles=[g.Rect(-10.,-8.,10.,8.),g.Rect(-27.,12.,-12.,22.)]
        wires=[((-30.,0.),(30.,0.),g.Rect(-38.,-8.,38.,8.)),
               ((0.,-30.),(0.,30.),g.Rect(-8.,-38.,8.,38.))]
        actual=_blocked_grid(xs,ys,obstacles,wires)
        for j,y in enumerate(ys):
            for i,x in enumerate(xs):
                p=x,y
                forbidden=any(r.contains(p) for r in obstacles)
                for a,b,_ in wires:
                    if a[0]==b[0]:
                        forbidden|=abs(x-a[0])<WIRE_CLEAR+1.25 and min(a[1],b[1])-WIRE_CLEAR<y<max(a[1],b[1])+WIRE_CLEAR
                    else:
                        forbidden|=abs(y-a[1])<WIRE_CLEAR+1.25 and min(a[0],b[0])-WIRE_CLEAR<x<max(a[0],b[0])+WIRE_CLEAR
                self.assertEqual(bool(actual[j][i]),forbidden,p)

    def test_explicit_caption_callout_reserves_leader_and_full_text(self):
        path=((-100.,0.),(100.,0.))
        value='contains: scheduler module'
        occupied=[g.Rect(-200,-35,-65,35),g.Rect(65,-35,200,35)]
        own=[g.span(*path).grow(1.25)]
        self.assertIsNone(g._label_for(path,value,22,occupied,own,360))
        item=g._label_for(path,value,22,occupied,own,360,allow_callout=True)
        self.assertIsNotNone(item)
        self.assertEqual(item.value,value)
        self.assertEqual(item.size,22)
        a,b=item.leader
        self.assertEqual(a[1],0.)
        self.assertEqual(a[0],b[0])
        self.assertGreaterEqual(min(a[0]-path[0][0],path[1][0]-a[0]),15.)
        leader=g.span(a,b).grow(1.5)
        self.assertTrue(all(not leader.intersects(o) and not item.text_box.grow(3).intersects(o) for o in occupied))
        self.assertTrue(item.box.contains(a))
        self.assertFalse(item.text_box.contains(a))
        self.assertFalse(item.text_box.grow(3).intersects(own[0]))
        self.assertEqual(g._label_for(path,value,22,occupied,own,360,allow_callout=True),item)
        self.assertIsNone(g._label_for(path,value,22,occupied,own,360,accept=lambda x:False,allow_callout=True))

    def test_callout_never_crosses_other_wire_or_uses_unwitnessed_host(self):
        path=((-100.,0.),(100.,0.));value='contains: scheduler module'
        occupied=[g.Rect(-200,-35,-65,35),g.Rect(65,-35,200,35)]
        own=[g.span(*path).grow(1.25)]
        # Separate parallel shafts occupy both sides. No perpendicular leader
        # can cross one just to acquire a convenient free text rectangle.
        prior=[g.span((-200.,-18.),(200.,-18.)).grow(3.1),
               g.span((-200.,18.),(200.,18.)).grow(3.1)]
        self.assertIsNone(g._label_for(path,value,22,occupied,prior+own,360,allow_callout=True))
        self.assertIsNone(g._label_for(path,value,22,occupied,own+prior,360,allow_callout=True))
        # The candidate host shaft cannot be inferred if the caller omitted it.
        self.assertIsNone(g._label_for(path,value,22,occupied,prior,360,allow_callout=True))

    def test_lazy_search_routes_around_a_real_node_without_intersections(self):
        nodes={k:node(k,x,y) for k,x,y in (('left',-2,0),('right',2,0),('blocker',0,0))}
        e=route_edge('new',request('left','right'),nodes,{},0)
        self.assertGreater(len(e.path),2)
        self.assertEqual(e.gaps,())
        for a,b in zip(e.path,e.path[1:]):
            self.assertTrue(a[0]==b[0] or a[1]==b[1])
            self.assertFalse(g.span(a,b).grow(1.25).intersects(nodes['blocker'].outer.grow(7)))
        self.assertTrue(fits_route(nodes,{},e.path,e.label))

    def test_failed_route_order_promotes_actual_blocker_without_changing_graph(self):
        from types import SimpleNamespace
        nodes={}
        edges={}
        for i in range(3):
            for j,x in enumerate((0,1)):
                key=f'n{i}{j}'
                nodes[key]=dict(x=x,y=i-1,kind='box',instances=1,color='blue',label=key)
            edges[f'e{i+1}']=request(f'n{i}0',f'n{i}1')
        b=SimpleNamespace(nodes=nodes,edges=edges)
        original=g._edge
        observed=[]
        def edge(k,e,nodes,placed,prior,**kwargs):
            if not placed:observed.append([])
            observed[-1].append(k)
            if (k=='e3' and tuple(placed)==('e1','e2')) or (k=='e2' and tuple(placed)==('e3','e1')):
                raise Rejected('Synthetic congestion')
            return original(k,e,nodes,placed,prior,**kwargs)
        import copy
        before=copy.deepcopy(b)
        with patch('drawvoice.geometry._edge',side_effect=edge):
            result=g.build_geometry(b)
        self.assertEqual(observed[:3],[['e1','e2','e3'],['e3','e1','e2'],['e2','e3','e1']])
        self.assertEqual(tuple(result.edges),tuple(edges))
        self.assertEqual(b,before)

    def test_callout_prefers_shorter_legal_leader_across_different_shafts(self):
        import math
        path=((0.,0.),(100.,0.),(100.,80.))
        own=[g.span(a,b).grow(1.25) for a,b in zip(path,path[1:])]
        value='caption';width=g.advance(value,22)
        # The longer horizontal shaft only has space for a remote caption;
        # a shorter vertical shaft has a legal compact callout. The selection
        # objective must consider both before reserving the remote footprint.
        def accept(label):
            a,b=label.leader
            return a[0]!=b[0] or math.dist(a,b)>=55
        item=g._callout_for(path,value,22,width,[],own,accept)
        self.assertIsNotNone(item)
        a,b=item.leader
        self.assertEqual(a[1],b[1])
        self.assertAlmostEqual(math.dist(a,b),20.)
        self.assertEqual(item.size,22)
        self.assertEqual(item.value,value)

    def test_dense_captioned_perimeter_bays_do_not_move_existing_nodes(self):
        from drawvoice.auto_layout import _positions, _RING
        from copy import deepcopy
        nodes={f'n{i}':dict(x=x,y=y,kind='box',instances=1,color='blue',label=f'Node {i}')
               for i,(x,y) in enumerate(_RING[:8])}
        before=deepcopy(nodes)
        normal=next(_positions(nodes,'n7'))
        dense=next(_positions(nodes,'n7',outer_bays=True))
        self.assertEqual(normal,(0,-1.25))
        self.assertEqual(dense,(-2,-2.5))
        self.assertEqual(nodes,before)
        self.assertNotIn(dense,{(n['x'],n['y']) for n in nodes.values()})
