"""Geometry regressions use the same model as native and SVG, without a display."""
import unittest
from xml.etree import ElementTree as ET

from drawvoice.board import Board, Rejected
from drawvoice.geometry import build_geometry, span, visible_outlines, PAPER, FILL, INK, STROKE
from drawvoice.export import svg
from drawvoice.reveal import Reveal


def add(board, label, **kw):
    i='n'+str(len(board.nodes)+1)
    board.apply({'revision':board.revision,'ops':[dict(op='add',id=i,kind='box',label=label,**kw)]})
    return i


def link(board,a,b,label="",heads='end'):
    i='e'+str(len(board.edges)+1)
    board.apply({'revision':board.revision,'ops':[{'op':'connect','id':i,'from':a,'to':b,'label':label,'heads':heads}]})
    return i


class Layout(unittest.TestCase):
    def test_circle_grows_for_a_named_service(self):
        b=Board()
        b.apply({"revision":0, "ops":[{"op":"add","id":"round","kind":"circle","label":"Scheduler"}]})
        d=build_geometry(b); n=d.nodes["round"]; t=n.labels[0]
        self.assertEqual(t.value,"Scheduler")
        self.assertTrue(n.front.contains((t.x-t.width/2,t.y)))
        self.assertTrue(n.front.contains((t.x+t.width/2,t.y)))
        self.assertGreaterEqual(t.size*.625,12)

    def test_clear_vertical_memory_bus(self):
        b=Board(); a=add(b,'RAM'); c=add(b,'CPU',anchor=a,direction='up')
        e=link(b,a,c,'Memory bus','both')
        d=build_geometry(b); edge=d.edges[e]; self.assertEqual(len(edge.path),2)
        self.assertEqual(edge.path[0][0],edge.path[1][0])
        self.assertFalse(edge.label.box.intersects(span(*edge.path).grow(4)))
        self.assertGreater(edge.label.size*.625,12)
        for n in d.nodes.values():
            self.assertFalse(edge.label.box.grow(3).intersects(n.outer))

    def test_routes_do_not_reuse_opposed_arrow(self):
        b=Board(); a=add(b,'API'); g=add(b,'Gateway')
        fwd=link(b,a,g); p=build_geometry(b).edges[fwd].path
        rev=link(b,g,a); d=build_geometry(b); q=d.edges[rev].path
        self.assertEqual(d.edges[fwd].path,p)
        self.assertLess(p[0][0],p[-1][0]);self.assertGreater(q[0][0],q[-1][0])
        self.assertGreaterEqual(abs(p[0][1]-q[-1][1]),12)
        self.assertEqual((d.edges[rev].heads,d.edges[fwd].heads),('end','end'))

    def test_stack_port_hits_outer_outline_not_empty_space(self):
        b=Board(); a=add(b,'API'); w=add(b,'Workers',instances=12); d=add(b,'DB')
        e1=link(b,a,w); e2=link(b,w,d)
        layout=build_geometry(b); stack=layout.nodes[w]
        self.assertEqual(len(stack.outlines),3)
        self.assertEqual([l.value for l in stack.labels],['Workers','×12'])
        self.assertEqual(layout.edges[e1].path[-1][0], stack.front.x0)
        self.assertEqual(layout.edges[e2].path[0][0], stack.outer.x1)
        self.assertLess(stack.front.x1,stack.outer.x1)

    def test_exposed_stack_strokes_cannot_cross_front_face_or_badge(self):
        b=Board(); stack=add(b,'Workers',instances=3)
        n=build_geometry(b).nodes[stack]
        backs=[path for path,closed in visible_outlines(n) if not closed]
        self.assertTrue(backs)
        clean_front=n.front.grow(-2)
        for path in backs:
            for p,q in zip(path,path[1:]):
                self.assertFalse(span(p,q).grow(.5).intersects(clean_front))

    def test_gutter_routes_clear_stacked_obstruction(self):
        b=Board(); a=add(b,'start'); m=add(b,'middle',instances=3); c=add(b,'end')
        e=link(b,a,c,'flow')
        d=build_geometry(b); path=d.edges[e].path; obstacle=d.nodes[m].outer.grow(3)
        self.assertGreater(len(path),2)
        for p,q in zip(path,path[1:]):self.assertFalse(span(p,q).grow(1).intersects(obstacle))
        self.assertFalse(d.edges[e].label.box.intersects(obstacle))

    def test_portable_tips_match_direction_even_without_svg_marker_support(self):
        b=Board(); a=add(b,'RAM'); c=add(b,'CPU',anchor=a,direction='up')
        k=link(b,a,c,'Memory bus','both'); d=build_geometry(b)
        tree=ET.fromstring(svg(b))
        tips=[tuple(map(float,p.attrib["points"].split()[0].split(","))) for p in tree.iter() if p.get("data-tip")==k]
        self.assertEqual(tips,[d.edges[k].path[0], d.edges[k].path[-1]])

    def test_positions_stable_after_normal_add_and_edit(self):
        b=Board(); a=add(b,'RAM')
        initial=build_geometry(b); center=initial.pt(initial.nodes[a].center)
        add(b,'CPU',anchor=a,direction='up'); u=build_geometry(b)
        self.assertEqual(center,u.pt(u.nodes[a].center))
        self.assertEqual(u.nodes[a].outlines,initial.nodes[a].outlines)
        self.assertEqual(u.scale,1)
        self.assertEqual(u,build_geometry(b))

    def test_two_viewports_get_identical_route_and_text_positions(self):
        b=Board(); a=add(b,'RAM'); c=add(b,'CPU',anchor=a,direction='up'); link(b,a,c,'Memory bus','both')
        x=ET.fromstring(svg(b,1280,720));y=ET.fromstring(svg(b,800,450))
        self.assertEqual(x.attrib['viewBox'],y.attrib['viewBox'])
        self.assertEqual(x.attrib['width'],'1280'); self.assertEqual(y.attrib['height'],'450')
        self.assertEqual(ET.tostring(x[-1]),ET.tostring(y[-1]))

    def test_refuses_fit_below_readability_floor(self):
        b=Board(); a=add(b,'a')
        for i in range(5):a=add(b,'x',anchor=a,direction='up')
        with self.assertRaisesRegex(Rejected,'fit legibly'):build_geometry(b)

    def test_text_and_all_edge_ink_contrast(self):
        def l(hexstr):
            srgb=[int(hexstr[i:i+2],16)/255 for i in (1,3,5)]
            v=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in srgb]
            return sum(a*b for a,b in zip(v,(.2126,.7152,.0722)))
        def contrast(a,b):
            x,y=sorted((l(a),l(b)))
            return (y+.05)/(x+.05)
        for name in FILL:
            self.assertGreaterEqual(contrast(FILL[name],INK),4.5)
            self.assertGreaterEqual(contrast(PAPER,STROKE[name]),4.5)
            self.assertGreaterEqual(contrast(FILL[name],STROKE[name]),4.5)

    def test_reveal_is_optional_post_ack_and_expires(self):
        b=Board(); a=add(b,'RAM'); old=[a]; i=add(b,'CPU'); now=[5.]
        for enabled,reduced,expected in [(False,False,None),(True,True,None),(True,False,(i,))]:
            r=Reveal(enabled,clock=lambda:now[0],reduces_motion=lambda:reduced)
            r.arm(old,b);self.assertEqual(r.change(b),expected)
            self.assertIsNone(r.change(b))
            now[0]+=.141
            self.assertEqual(r.change(b), () if expected else None)
            self.assertIsNone(r.change(b))
