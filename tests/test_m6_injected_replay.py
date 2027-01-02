"""These probes inject public answers. They are NOT live Gemma/native acceptance."""
import os
import unittest
from m6_support.scoring import load_corpus, public_matrix, youtube_slice
from m6_support.replay import injected_replay


class PublicReplay(unittest.TestCase):
    def test_youtube_slice_with_exact_injected_plans(self):
        d = youtube_slice()
        for channel in ("typed", "injected_final"):
            for size in ((800,450), (1280,720)):
                with self.subTest(channel=channel, size=size):
                    r = injected_replay(d, channel=channel, size=size, files=True)
                    self.assertIsNone(r["failure"], r["failure"])
                    self.assertTrue(r["score"]["public_graph_exact"])
                    self.assertTrue(all(r["recovery"].values()), r["recovery"])

    def test_preview_rows_and_unauthorized_mutation_are_not_masked(self):
        import json
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        from drawvoice.controller import Controller
        from m6_support.replay import _offered_link_matches
        d=youtube_slice(); c=Controller(clock=lambda:0.)
        for text,plan in (("Draw a box labelled Upload Coordinator.","BOX Upload Coordinator"),
                          ("Draw a box called Job Queue.","BOX Job Queue")):
            c.submit(text);q=c.route(c.advance(),worker_ready=True)
            c.model_result(q,json.dumps({"v":"plan","ops":[plan]}));c.ack(c.staged[0])
        turn=d["scripts"]["forward"][3]
        c.submit(turn["text"]);q=c.route(c.advance(),worker_ready=True)
        c.model_result(q,json.dumps({"v":"plan","ops":["CONNECT Upload Coordinator -> Job Queue"]}))
        p=c.reviewable_proposal();self.assertTrue(_offered_link_matches(c,p,d,turn))
        fake=NS(document=p.document,rows=("Existing box: Job Queue","Existing box: Upload Coordinator",
                                          "Arrow: Job Queue → Upload Coordinator"))
        self.assertFalse(_offered_link_matches(c,fake,d,turn))

        class Premature(Controller):
            def model_result(self,*a,**kw):
                result=super().model_result(*a,**kw)
                if self.staged: self.ack(self.staged[0])
                return result
        with patch("m6_support.replay.Controller",Premature):
            result=injected_replay(d)
        self.assertFalse(result["score"]["public_graph_exact"])
        self.assertEqual(result["failure"]["phase"],"premature-mutation")
        self.assertEqual(result["score"]["turns"][0]["nodes"]["drawn"],1)
        self.assertIn("n1",result["failure"]["after"]["nodes"])

    @unittest.skipUnless(os.environ.get("DRAWVOICE_TEST_M6_PUBLIC_MATRIX") == "1",
                         "opt-in: full public injected geometry matrix, not live acceptance")
    def test_all_public_injected_journeys(self):
        corpus = load_corpus()
        failures = []
        for key, variant, channel, size in public_matrix(corpus):
            r = injected_replay(corpus[key], variant, channel, size, files=True)
            if r["failure"] or not r["score"]["public_graph_exact"] or not all(r["recovery"].values()):
                failures.append((key, variant, channel, size, r["failure"],
                                 r["score"]["first_nonpass"], r["recovery"]))
        self.assertFalse(failures, failures)
