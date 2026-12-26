"""Static vocabulary and deterministic contract checks; no ASR or real model."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.design_vocabulary import (ARROW_CUES, DESIGN_HINT_MAX_BYTES, DESIGN_PROMPT_HINT,
                                         ENTITY_CUES, SPOKEN_VARIANTS)
from drawvoice.planner_contract import Binding, make_d_request, resolve_response


class DesignVocabularyTests(unittest.TestCase):
    def test_glossary_has_core_role_and_edge_families_without_duplicates(self):
        entities, edges = ({term.casefold() for cue in cues for term in cue.terms}
                           for cues in (ENTITY_CUES, ARROW_CUES))
        self.assertLessEqual({"client", "load balancer", "api gateway", "reverse proxy", "cache",
                              "database", "read replica", "kafka", "topic", "consumer worker"}, entities)
        self.assertLessEqual({"http", "grpc", "reads from", "writes to", "publishes to",
                              "subscribes to", "replicates to"}, edges)
        for cues in (ENTITY_CUES, ARROW_CUES):
            groups = [cue.group.casefold() for cue in cues]
            terms = [term.casefold() for cue in cues for term in cue.terms]
            self.assertEqual(len(groups), len(set(groups)))
            self.assertEqual(len(terms), len(set(terms)))
        # These are hint pairs, not a lookup table for interpreting identifiers.
        terms = [term for term, _ in SPOKEN_VARIANTS]
        self.assertEqual(len(terms), len(set(terms)))
        self.assertTrue(all(variants and term.casefold() not in {v.casefold() for v in variants}
                            for term, variants in SPOKEN_VARIANTS))

    def test_fixed_hint_remains_under_budget_and_describes_its_own_limits(self):
        self.assertLessEqual(len(DESIGN_PROMPT_HINT.encode("utf-8")), DESIGN_HINT_MAX_BYTES)
        self.assertIn("not aliases", DESIGN_PROMPT_HINT)
        self.assertIn("Copy names verbatim", DESIGN_PROMPT_HINT)
        self.assertIn("arrow direction", DESIGN_PROMPT_HINT)

    def translate(self, board, utterance, reply):
        request = make_d_request(utterance, board, Binding("vocab", 1, board.revision + 1, board.revision, 0))
        self.assertEqual(json.loads(request.wire)["transcript"], utterance)
        return resolve_response(request, json.dumps({"command": reply}), board, request.binding)

    def test_role_names_and_non_catalog_names_are_plain_verbatim_labels(self):
        board = Board()
        for name in ("API Gateway", "Read Replica", "Kafka Topic", "Rabbit M Q", "Gateway-2", "Lucky Fern"):
            with self.subTest(name=name):
                result = self.translate(board, f"Draw a box labeled {name}", f"BOX {name}")
                op, = result.document["ops"]
                self.assertEqual((op["kind"], op["label"], op["instances"]), ("box", name, 1))
        self.assertEqual(board.revision, 0)  # validation did not publish anything

    def test_recognition_hints_are_not_authority_to_rename_or_choose_endpoint(self):
        board = Board()
        for name in ("API Gateway", "Kafka Topic"):
            board.apply(self.translate(board, f"Draw a box labeled {name}", f"BOX {name}").document)
        for utterance, reply in (("Make a connection from Gateway to Kafka Topic",
                                  "CONNECT Gateway -> Kafka Topic"),
                                 ("Draw a box called Rabbit M Q", "BOX RabbitMQ"),
                                 ("Connect API Gateway to Kafka Topic", "CONNECT Kafka Topic -> API Gateway")):
            with self.subTest(utterance=utterance), self.assertRaises(Rejected):
                self.translate(board, utterance, reply)
        self.assertEqual(board.revision, 2)
        self.assertFalse(board.edges)

    def test_stack_and_directed_edge_use_the_same_small_command_contract(self):
        board = Board()
        board.apply(self.translate(board, "Draw a box labeled Orders Service", "BOX Orders Service").document)
        stack = self.translate(board, "Draw a worker stack called Kafka Consumers", "STACK Kafka Consumers")
        op, = stack.document["ops"]
        self.assertEqual((op["label"], op["instances"]), ("Kafka Consumers", 3))
        board.apply(stack.document)
        arrow = self.translate(board, "Connect Orders Service to Kafka Consumers",
                               "CONNECT Orders Service -> Kafka Consumers")
        op, = arrow.document["ops"]
        self.assertEqual((op["from"], op["to"], op["label"], op["heads"]), ("n1", "n2", "", "end"))


if __name__ == "__main__":
    unittest.main()
