import unittest
from drawvoice.board import Board
from drawvoice.baseline import propose
class BaselineTests(unittest.TestCase):
    def test_spoken_chain(self):
        b=Board()
        for command in ("Create a box with the title as RAM","Create a box titled CPU above RAM",
                        "Connect RAM to CPU with a double-headed arrow labeled Memory bus",
                        "Rename CPU to Processor"):
            assert b.apply(propose(command,b.context()))=="Drawn."
        self.assertEqual(b.nodes["n1"]["label"],"RAM")
        self.assertEqual(b.nodes["n2"]["label"],"Processor")
        self.assertEqual(b.edges["e1"]["heads"],"both")
        self.assertEqual(b.edges["e1"]["label"],"Memory bus")
    def test_other_request(self):
        b=Board()
        self.assertEqual(propose("Explain RabbitMQ",b.context())["status"],"clarify")
        self.assertEqual(b.revision,0)
