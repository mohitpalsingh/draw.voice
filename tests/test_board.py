import unittest
from drawvoice.board import Board, Rejected, decode
from drawvoice.render import geometry
class BoardTests(unittest.TestCase):
    def setUp(self): self.b=Board()
    def apply(self,*ops):
        return self.b.apply({"revision":self.b.revision,"ops":list(ops)})
    def add(self,k,label=None,**kw):
        return dict(op="add",id=k,kind="box",label=label or k,**kw)
    def test_chain(self):
        self.apply(self.add("ram","RAM"))
        self.apply(self.add("cpu","CPU",anchor="ram",direction="up"),{"op":"connect","id":"a","from":"ram","to":"cpu","heads":"both","label":"bus","direction":"up"})
        self.assertGreater(self.b.nodes["cpu"]["y"],self.b.nodes["ram"]["y"])
        self.assertEqual(self.b.edges["a"]["heads"],"both")
        self.apply({"op":"label","id":"a","value":"Memory bus"})
        self.assertEqual(self.b.edges["a"]["label"],"Memory bus")
        self.apply({"op":"delete","id":"cpu"})
        self.assertFalse(self.b.edges)
        self.assertTrue(self.b.undo()); self.assertIn("a",self.b.edges)
    def test_atomic_failure(self):
        self.apply(self.add("ram"))
        before=self.b.snapshot()
        with self.assertRaises(Rejected): self.apply(self.add("cpu"),{"op":"connect","id":"a","from":"ram","to":"missing"})
        self.assertEqual(before,self.b.snapshot())
    def test_stale_revision(self):
        self.apply(self.add("ram"))
        with self.assertRaises(Rejected):self.b.apply({"revision":0,"ops":[{"op":"clear"}]})
        self.assertIn("ram",self.b.nodes)
    def test_routes(self):
        self.apply(self.add("a"),self.add("b"),self.add("c"),
                   {"op":"connect","id":"ac","from":"a","to":"c"})
        pos,routes,s=geometry(self.b)
        self.assertGreater(len(routes["ac"]),2)
        self.assertEqual(geometry(self.b),(pos,routes,s))
    def test_direction_conflict(self):
        self.apply(self.add("ram"),self.add("cpu"))
        with self.assertRaises(Rejected):self.apply(dict(op="connect",id="a",**{"from":"ram","to":"cpu"},direction="left"))
    def test_malformed(self):
        for raw in ('{"x":1,"x":2}', 'python()', '[]'):
            with self.assertRaises(Rejected): decode(raw)
        with self.assertRaises(Rejected):self.apply({"op":"run","code":"anything"})
    def test_clarify(self):
        self.assertEqual(self.b.apply({"status":"clarify","message":"Which box?"}),"Which box?")
        self.assertEqual(self.b.revision,0)
    def test_duplicate(self):
        self.apply(self.add("same"))
        with self.assertRaises(Rejected):self.apply(self.add("same"))
    def test_bounds(self):
        # Explicit rightward placement is still bounded; only ordinary
        # unanchored additions may wrap into another row.
        with self.assertRaises(Rejected):self.apply(self.add("n0"), *(self.add("n"+str(i),
                        anchor="n"+str(i-1),direction="right") for i in range(1,8)))
        self.assertFalse(self.b.nodes)
    def test_move_reconnect(self):
        self.apply(self.add("a"),self.add("b"),{"op":"connect","id":"link","from":"a","to":"b"})
        self.apply({"op":"move","id":"b","anchor":"a","direction":"up"})
        self.assertEqual(self.b.edges["link"]["to"],"b")
        self.assertGreater(self.b.nodes["b"]["y"],self.b.nodes["a"]["y"])
if __name__=="__main__": unittest.main()
