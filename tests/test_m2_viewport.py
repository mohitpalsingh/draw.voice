"""Public camera and picking contracts shared by full-size and narrow native windows."""
import copy
import math
import unittest

from drawvoice.board import Board
from drawvoice.export import svg
from drawvoice.geometry import build_geometry, FRAME, PAPER, FILL, Rect
from drawvoice.viewport import (Viewport, MIN_ZOOM, MAX_ZOOM, ACCENT, BADGE_TEXT,
                                BADGE_RADIUS, from_scene, to_scene, on_canvas)


def sample():
    board=Board()
    board.apply({"revision":0,"ops":[
        {"op":"add","id":"api","kind":"box","label":"API"},
        {"op":"add","id":"workers","kind":"box","label":"Workers","instances":3},
        {"op":"add","id":"cache","kind":"circle","label":"Cache","anchor":"workers","direction":"up"},
        {"op":"connect","id":"jobs","from":"api","to":"workers","label":"Jobs"},
        {"op":"add","id":"title","kind":"text","label":"Replayable","anchor":"api","direction":"down"}]})
    return board


class ViewportTest(unittest.TestCase):
    def setUp(self):
        self.b=sample(); self.d=build_geometry(self.b); self.view=Viewport()
        self.aim=self.view.to_design(self.d,self.d.nodes["workers"].center)

    def assertPointClose(self,a,b):
        for x,y in zip(a,b): self.assertAlmostEqual(x,y,places=8)

    def test_default_matches_native_and_export_exactly(self):
        for n in self.d.nodes.values():
            self.assertEqual(self.view.to_design(self.d,n.center),self.d.pt(n.center))
        old=svg(self.b); snap=copy.deepcopy(self.b)
        self.view.pan(self.d,22,-13).zoom_at(self.d,2,self.aim).fit()
        self.assertEqual(self.b,snap)
        self.assertEqual(svg(self.b),old)

    def test_cursor_zoom_and_roundtrip_at_both_dpi(self):
        for width,height in [(1280,720),(800,450)]:
            for factor in (.7,1.,1.7,3.):
                view=self.view.pan(self.d,-22,10)
                anchor=view.from_logical(self.d,(.4,.25))
                in_world=view.to_logical(self.d,anchor)
                zoom=view.zoom_at(self.d,factor,anchor)
                self.assertPointClose(zoom.to_logical(self.d,anchor),in_world)
                for logical in [(0.,0.),(.5,.25),(-.83,-1.3)]:
                    screen=zoom.from_logical(self.d,logical)
                    pixel=(width*screen[0]/1280,height*screen[1]/720)
                    normalized=(pixel[0]*1280/width,pixel[1]*720/height)
                    scene=to_scene(normalized)
                    self.assertPointClose(zoom.to_logical(self.d,from_scene(scene)),logical)

    def test_pan_is_screen_distance_and_manual_coordinates_stay_put_after_edit(self):
        pan=self.view.zoom_at(self.d,1.3,self.aim)
        before=pan.to_design(self.d,(0,0)); pan=pan.pan(self.d,35,-45)
        self.assertPointClose(pan.to_design(self.d,(0,0)),(before[0]+35,before[1]-45))
        self.b.apply({"revision":1,"ops":[{"op":"add","id":"bus","kind":"box","label":"Bus",
                                           "anchor":"workers","direction":"right"}]})
        changed=build_geometry(self.b)
        for ident,n in self.d.nodes.items():
            self.assertEqual(pan.to_design(self.d,n.center),pan.to_design(changed,changed.nodes[ident].center))

    def test_zoom_bounds_pan_guard_and_recovery(self):
        self.assertEqual(self.view.zoom_at(self.d,1e53,self.aim).transform(self.d)[0],MAX_ZOOM)
        self.assertEqual(self.view.zoom_at(self.d,1e-55,self.aim).transform(self.d)[0],MIN_ZOOM)
        for factor in [0,-1,float("nan"),float("inf")]:
            self.assertIs(self.view.zoom_at(self.d,factor,self.aim),self.view)
        self.assertIs(self.view.pan(self.d,math.inf,10),self.view)
        self.assertIs(self.view.zoom_at(self.d,2,(-1,-1)),self.view)
        v=self.view.pan(self.d,1e9,-1e9)
        self.assertTrue(all(abs(x)<5000 for x in v.transform(self.d)))
        fit=v.fit()
        for n in self.d.nodes.values():
            self.assertTrue(on_canvas(fit.to_design(self.d,(n.outer.x0,n.outer.y0))))
            self.assertTrue(on_canvas(fit.to_design(self.d,(n.outer.x1,n.outer.y1))))
        # Compare projected center of all ink to the drawing area's center.
        bb=[n.outer for n in self.d.nodes.values()]
        a=fit.to_design(self.d,(min(x.x0 for x in bb),min(x.y0 for x in bb)))
        b=fit.to_design(self.d,(max(x.x1 for x in bb),max(x.y1 for x in bb)))
        self.assertPointClose(((a[0]+b[0])/2,(a[1]+b[1])/2),((FRAME[0]+FRAME[2])/2,(FRAME[1]+FRAME[3])/2))
        empty=build_geometry(Board())
        self.assertIs(self.view.pan(empty,100,100),self.view)
        self.assertIs(self.view.zoom_at(empty,2,self.aim),self.view)

    def test_true_hit_geometry_after_pan_and_zoom_not_bounding_boxes(self):
        view=self.view.pan(self.d,-50,10).zoom_at(self.d,.85,self.aim)
        for ident,n in self.d.nodes.items():
            self.assertEqual(view.hit(self.d,view.to_design(self.d,n.center)),ident)
        n=self.d.nodes["workers"]
        # Visible overhang of the third stacked card is selectable.
        self.assertEqual(view.hit(self.d,view.to_design(self.d,((n.front.x1+n.outer.x1)/2,n.center[1]))),"workers")
        n=self.d.nodes["cache"]
        self.assertIsNone(view.hit(self.d,view.to_design(self.d,(n.outer.x0+1,n.outer.y0+1))))
        e=self.d.edges["jobs"]; p,q=e.path[:2]
        self.assertEqual(view.hit(self.d,view.to_design(self.d,((p[0]+q[0])/2,(p[1]+q[1])/2))),"jobs")
        self.assertEqual(view.hit(self.d,view.to_design(self.d,(e.label.x,e.label.y))),"jobs")
        for off in [(0,0),(640,680),(-1,350),(math.nan,360)]:
            self.assertIsNone(view.hit(self.d,off))

    def test_numbered_markers_clear_nodes_and_labels_and_pick_as_same_id(self):
        ids=("workers","cache","jobs","api")
        for view in [self.view,self.view.fit(),self.view.pan(self.d,-30,0).zoom_at(self.d,.85,self.aim)]:
            badges=view.badges(self.d,ids)
            self.assertEqual([i for i,_ in badges],list(ids))
            for ident,p in badges:
                self.assertEqual(view.hit(self.d,p,ids),ident)
                self.assertTrue(on_canvas((p[0]-BADGE_RADIUS,p[1]-BADGE_RADIUS)))
                self.assertTrue(on_canvas((p[0]+BADGE_RADIUS,p[1]+BADGE_RADIUS)))
                for n in self.d.nodes.values():
                    bounds=Rect(*view.to_design(self.d,(n.outer.x0,n.outer.y0)),
                                *view.to_design(self.d,(n.outer.x1,n.outer.y1)))
                    marker=Rect(p[0]-BADGE_RADIUS,p[1]-BADGE_RADIUS,p[0]+BADGE_RADIUS,p[1]+BADGE_RADIUS)
                    self.assertFalse(marker.intersects(bounds))
            self.assertTrue(all(math.dist(p,q)>2*BADGE_RADIUS for i,(_,p) in enumerate(badges) for _,q in badges[i+1:]))

    def test_feedback_and_numeric_badges_meet_contrast_over_all_fill_colors(self):
        def luminance(color):
            def lin(v): return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
            return sum(w*lin(int(color[k:k+2],16)/255) for k,w in [(1,.2126),(3,.7152),(5,.0722)])
        for background in (PAPER,BADGE_TEXT,*FILL.values()):
            lo,hi=sorted((luminance(ACCENT),luminance(background)))
            self.assertGreaterEqual((hi+.05)/(lo+.05),4.5)


if __name__=="__main__":
    unittest.main()
