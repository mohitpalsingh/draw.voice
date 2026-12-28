import hashlib
import json
from pathlib import Path
import unittest

from scripts.m4_eval.semantic_veto import evaluate, witness


class SemanticVeto(unittest.TestCase):
    def test_public_contrasts(self):
        root = Path(__file__).resolve().parents[1] / "docs/evidence/m4/unblock"
        for name, digest in (
            ("u2-pairs.json", "7de72e920bbf8a8cdf5a78fafbec9897cc6ebd2649d2ecd0c21781be29add4c8"),
            ("u2-public-contrast.json", "da14bbf4a29b485019c994fa78e6815d642381e6e03419dd88c643ace7d78a74"),
        ):
            data = (root / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            for case in json.loads(data)["cases"]:
                with self.subTest(case=case["id"]):
                    self.assertEqual(evaluate(case), "allow" if case["expected"] in
                                     ("clear", "allow") else "clarify")

    def test_unresolved_structure(self):
        for text in ('Draw a box named "Open', 'Draw a box then', 'Connect A to B to C'):
            with self.subTest(text=text):
                self.assertIsNone(witness(text))
