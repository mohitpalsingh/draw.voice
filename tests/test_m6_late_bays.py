"""Generic mirrored dense bay order. No Gemma, model, native or source labels."""
from copy import deepcopy
import unittest
from drawvoice.auto_layout import _RING, _positions


def dense(ox,oy,x,y):
    points=[(ox+u,oy+v) for u,v in _RING[:8]]+[(ox+x,oy+y)]
    return {f'n{i+1}':dict(x=a,y=b) for i,(a,b) in enumerate(points)}


class LateBays(unittest.TestCase):
    def test_perimeter_bay_preserves_middle_corridor_and_mirrors(self):
        for ox,oy in ((0.,0.),(.13,-.29)):
            for x,y in ((-2.,0.),(-2.,-2.5),(5.,0.),(5.,-2.5)):
                with self.subTest(origin=(ox,oy),bay=(x,y)):
                    nodes=dense(ox,oy,x,y)
                    before=deepcopy(nodes)
                    want=(ox-1.5 if x<0 else ox+4.5,oy-2.5 if y==0 else oy)
                    slots=list(_positions(nodes,'n9',outer_bays=True))
                    self.assertEqual(slots[0],want)
                    self.assertEqual(nodes,before)
                    self.assertNotEqual(next(_positions(nodes,'n9')),want)

    def test_manual_position_outside_bay_pattern_never_forces_the_rule(self):
        nodes=dense(0,0,-2,-2.5)
        nodes['n2'].update(x=1.1,y=.1)
        before=deepcopy(nodes)
        self.assertNotEqual(next(_positions(nodes,'n9',outer_bays=True)),(-1.5,0))
        self.assertEqual(nodes,before)
