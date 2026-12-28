"""Public, model-free regressions for whole answers to an already bound name slot."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.experiment_d import compile_reply


class KnownSlotValuesTests(unittest.TestCase):
    def setUp(self):
        self.board = Board()

    def compile(self, text, proposed, kind):
        return compile_reply(text, json.dumps({"command": proposed}),
                             self.board, missing_label_kind=kind)

    def test_known_entity_is_one_source_preserving_literal_only_in_the_waiting_kind(self):
        for kind, introducer, label in (
            ("box", "Name it", "api GATEWAY"),
            ("stack", "Call it,", "Reverse Proxy"),
            ("box", "Label:", "dead letter queue"),
            ("stack", "Label it", "availability zone"),
        ):
            with self.subTest(kind=kind, label=label):
                _, command = self.compile(f"{introducer} {label}.",
                                          f"{kind.upper()} {label.lower()}", kind)
                self.assertEqual(len(command["ops"]), 1)
                self.assertEqual(command["ops"][0]["label"], label)
                self.assertEqual(command["ops"][0]["instances"], 3 if kind == "stack" else 1)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_every_reviewed_entity_in_each_kind_and_only_as_a_whole_value(self):
        # Independent literal list catches accidental changes to which terms
        # the scoped product path supports; don't use the runtime set here.
        for kind in ("box", "stack"):
            for name in (
                "web client", "mobile client", "API client", "load balancer",
                "API gateway", "reverse proxy", "API service", "backend service",
                "worker pool", "primary database", "read replica", "object storage",
                "consumer group", "consumer worker", "dead letter queue",
                "availability zone",
            ):
                with self.subTest(kind=kind, name=name):
                    command=f"{kind.upper()} {name.upper()}"
                    _, doc=self.compile(f"Call it {name}.",command,kind)
                    self.assertEqual(len(doc["ops"]),1)
                    self.assertEqual(doc["ops"][0]["label"],name)
                    self.assertEqual(doc["ops"][0]["instances"],3 if kind=="stack" else 1)
                    for proposal in (command,command+" then clear"):
                        with self.assertRaises(Rejected):
                            self.compile(f"Call it {name} then clear.",proposal,kind)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_unbound_altered_or_ambiguous_answers_cannot_stage(self):
        for kind, phrase, proposed in (
            (None, "Call it load balancer", "BOX load balancer"),
            ("box", "Call it reverse proxy", "STACK reverse proxy"),
            ("stack", "Label it dead letter queue", "STACK queue"),
            ("box", "Name it A P I gateway", "BOX API gateway"),
            ("box", "Call it API Gateway or reverse proxy", "BOX API Gateway"),
            ("box", "Name it load balancer create four boxes", "BOX load balancer"),
            ("box", "Name it load balancer create four boxes", "BOX load balancer create four boxes"),
            ("box", "Name it reverse proxy?", "BOX reverse proxy"),
            ("box", "Label it worker pool exactly underneath Client", "BOX worker pool"),
            ("box", "Call it consumes from", "BOX consumes from"),
            ("box", "Name it queue gateway", "BOX queue gateway"),
            ("box", "Name it API ſervice", "BOX API ſervice"),
            ("box", "Name it API ſervice", "BOX API service"),
            ("box", "Name it API service", "BOX API ſervice"),
            ("stack", "Call it worker pool", "STACK worKer pool"),
            ("stack", "Call it worKer pool", "STACK worker pool"),
            ("box", "Name it lοad balancer", "BOX load balancer"),
            ("box", "Name it load balancer", "BOX lοad balancer"),
            ("box", "Name it load", "BOX load"),
        ):
            with self.subTest(phrase=phrase, proposed=proposed), self.assertRaises(Rejected):
                self.compile(phrase, proposed, kind)
        self.assertFalse(self.board.nodes)
        self.assertFalse(self.board.history)

    def test_membership_on_board_does_not_extend_unquoted_values(self):
        _, action = self.compile('Draw a box named "Harbor View"', "BOX Harbor View", None)
        self.board.apply(action)
        before = self.board.snapshot()
        with self.assertRaises(Rejected):
            self.compile("Name it Harbor View", "STACK Harbor View", "stack")
        _, action = self.compile('Name it "Harbor View"', "STACK Harbor View", "stack")
        self.assertEqual(action["ops"][0]["label"], "Harbor View")
        self.assertEqual(self.board.snapshot(), before)
