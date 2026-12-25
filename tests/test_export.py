import unittest
from xml.etree import ElementTree
from drawvoice.board import Board
from drawvoice.export import svg
class ExportTests(unittest.TestCase):
    def test_labels_escaped(self):
        b=Board()
        b.apply({"revision":0,"ops":[{"op":"add","id":"one","kind":"box","label":"RAM < CPU & GPU"},
          {"op":"add","id":"two","kind":"circle","label":"CPU"},
          {"op":"connect","id":"bus","from":"one","to":"two","heads":"both","label":"Bus"}]})
        xml=svg(b)
        root=ElementTree.fromstring(xml)
        self.assertIn("RAM < CPU & GPU",[e.text for e in root.iter() if e.tag.endswith("text")])
        self.assertIn('marker-start="url(#tip-white)"',xml)
        self.assertIn('marker-end="url(#tip-white)"',xml)
        self.assertNotIn("<script",xml)
