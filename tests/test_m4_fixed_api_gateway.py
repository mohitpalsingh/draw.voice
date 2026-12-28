"""Constrained addition of one documented two-word component role."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.experiment_d import compile_reply


class FixedApiGatewayTests(unittest.TestCase):
    def setUp(self):
        self.board = Board()

    def compose(self, request, result):
        return compile_reply(request, json.dumps({"command": result}), self.board)

    def test_only_complete_component_requests_preserve_the_source_label(self):
        for phrase, proposal, label in (
            ("Can I get an API Gateway box on the canvas?", "BOX API Gateway", "API Gateway"),
            ("Draw an api gateway rectangle.", "BOX API Gateway", "api gateway"),
            ("I'd like an Api GateWay box.", "BOX api gateway", "Api GateWay"),
            ("Please create an API gateway rectangular box, please.", "BOX api gateway", "API gateway"),
        ):
            with self.subTest(phrase=phrase):
                _, result = self.compose(phrase, proposal)
                self.assertEqual(len(result["ops"]), 1)
                self.assertEqual(result["ops"][0]["kind"], "box")
                self.assertEqual(result["ops"][0]["instances"], 1)
                self.assertEqual(result["ops"][0]["label"], label)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_altered_command_or_frame_cannot_use_the_exact_literal_approval(self):
        for phrase, proposed in (
            ("Draw an API Gateway box.", "BOX API"),
            ("Draw an API Gateway box.", "BOX Gateway"),
            ("Draw an API Gateway box.", "BOX API Gateway box"),
            ("Draw an API Gateway box.", "BOX APİ Gateway"),
            ("Draw an APİ Gateway box.", "BOX API Gateway"),
            ("Draw an API  Gateway box.", "BOX API Gateway"),
            ("Draw an API  Gateway box.", "BOX API  Gateway"),
            ("Draw an API-Gateway box.", "BOX API-Gateway"),
            ("Draw a Gateway-2 box.", "BOX Gateway-2"),
            ("Draw a Gateway box.", "BOX Gateway"),
            ("Draw a reverse proxy box.", "BOX reverse proxy"),
            ("Draw a load balancer box.", "BOX load balancer"),
            ("Draw a neat API Gateway box.", "BOX API Gateway"),
            ("Draw an API Gateway rectangle here.", "BOX API Gateway"),
            ("Draw its own API Gateway box.", "BOX API Gateway"),
            ("Draw an API Gateway stack.", "STACK API Gateway"),
            ("Draw four API Gateway boxes.", "BOX API Gateway"),
            ("Draw an API Gateway box add five boxes.", "BOX API Gateway"),
            ("Show me the existing API Gateway box.", "BOX API Gateway"),
            ("Draw an API Gateway box and draw a RAM box.", "BOX API Gateway"),
        ):
            with self.subTest(phrase=phrase, proposed=proposed), self.assertRaises(Rejected):
                self.compose(phrase, proposed)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_marked_labels_have_their_own_authority(self):
        for phrase, label in (
            ("Draw a box named Gateway-2.", "Gateway-2"),
            ("Draw an API-Gateway-labeled box.", "API-Gateway"),
            ('Draw a box named "load balancer".', "load balancer"),
            ("Draw a box named reverse proxy.", "reverse proxy"),
        ):
            with self.subTest(phrase=phrase):
                _, result = self.compose(phrase, f"BOX {label}")
                self.assertEqual(result["ops"][0]["label"], label)
