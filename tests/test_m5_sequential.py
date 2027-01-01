"""Replay frozen M5 final turns with injected model replies and frame ACKs."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import xml.etree.ElementTree as ET

from drawvoice.app import _runtime_controller, options
from drawvoice.export import svg
from drawvoice.geometry import build_geometry
from drawvoice.persistence import export_svg, load_board, save_board
from drawvoice.voice import VoiceEvent


FIXTURE = Path(__file__).parent / "fixtures" / "public-sequential-m5-v1.json"
FIXTURE_SHA256 = "67f0870af9f5789f1782899129e40a4dfb8bcb4d31670cb944ec474e2960879e"
SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


def board_state(board):
    return board.snapshot(), deepcopy((board.history, board.redo_history,
                                       board.next_ids, board.next_labels))


class SequentialFinals(TestCase):
    def setUp(self):
        raw = FIXTURE.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), FIXTURE_SHA256)
        self.fixture = json.loads(raw)
        self.turns = self.fixture["turns"]

    def controller(self):
        ctl = _runtime_controller(options([]))
        ctl.clock = lambda: 0.0
        self.assertFalse(ctl.architecture)
        return ctl

    def begin_speech(self, ctl, session):
        ctl.begin(session)
        ctl.receive(VoiceEvent(session, "ready"))

    def final(self, ctl, turn, channel):
        before = board_state(ctl.board)
        if channel == "typed":
            self.assertTrue(ctl.submit(turn["input"]))
        else:
            self.assertEqual(channel, "injected finalized English speech")
            self.assertIsNotNone(ctl.session)
            ctl.receive(VoiceEvent(ctl.session, "final", ctl.last_final + 1, turn["input"]))
        request = ctl.route(ctl.advance(), worker_ready=True)
        self.assertIsNotNone(request)
        self.assertEqual(request.transcript, turn["input"])
        self.assertEqual(request.architecture, turn["mode"] == "Describe")
        self.assertIsNone(ctl.staged)
        self.assertEqual(board_state(ctl.board), before)
        return request

    def reply(self, ctl, request, turn):
        return ctl.model_result(request, json.dumps({"v": "plan", "ops": turn["expected_operation"]}))

    def preview(self, ctl, turn):
        proposal = ctl.reviewable_proposal()
        self.assertIsNotNone(proposal)
        edge = turn["edges_after"][-1]
        self.assertIn(f"{edge['label']}: {edge['from']} → {edge['to']}", proposal.rows)
        self.assertFalse(ctl.approve_proposal(proposal))
        self.assertIsNone(ctl.staged)
        ctl.proposal_presented(proposal)
        self.assertIsNone(ctl.staged)
        return proposal

    def publish(self, ctl, before, stale_token):
        self.assertIsNotNone(ctl.staged)
        token, _, _ = ctl.staged
        self.assertFalse(ctl.ack(stale_token))
        self.assertTrue(ctl.preflight_frame(token))
        self.assertEqual(board_state(ctl.board), before)
        self.assertTrue(ctl.ack(token))
        committed = board_state(ctl.board)
        self.assertFalse(ctl.ack(token))
        self.assertEqual(board_state(ctl.board), committed)
        return token

    def assert_graph(self, ctl, turn, node_ids):
        self.assertEqual([node["kind"] for node in ctl.board.nodes.values()],
                         ["box"] * len(turn["boxes_after"]))
        self.assertEqual({node["label"]: key for key, node in ctl.board.nodes.items()}, node_ids)
        self.assertEqual(len(ctl.board.nodes), len(node_ids))
        # The board stores either the generated arrow name or a custom caption in label.
        actual = [(edge["label"], edge["from"], edge["to"], edge["heads"])
                  for edge in ctl.board.edges.values()]
        expected = [(edge["label"], node_ids[edge["from"]], node_ids[edge["to"]],
                     "end") for edge in turn["edges_after"]]
        self.assertEqual(actual, expected)

    def assert_svg_direction(self, board, root, size):
        self.assertEqual((root.get("width"), root.get("height")), tuple(map(str, size)))
        layout = build_geometry(board)
        wires = root.findall(".//svg:polyline[@data-edge]", SVG_NS)
        tips = root.findall(".//svg:polygon[@data-tip]", SVG_NS)
        self.assertEqual([wire.get("data-edge") for wire in wires], list(board.edges))
        self.assertEqual([tip.get("data-tip") for tip in tips], list(board.edges))
        for wire, tip in zip(wires, tips):
            edge = board.edges[wire.get("data-edge")]
            self.assertIsNone(wire.get("marker-start"))
            self.assertIsNotNone(wire.get("marker-end"))
            points = wire.get("points").split()
            self.assertEqual(tip.get("points").split()[0], points[-1])
            start, end = (tuple(map(float, point.split(","))) for point in (points[0], points[-1]))
            self.assertTrue(layout.nodes[edge["from"]].outer.grow(1).contains(start))
            self.assertTrue(layout.nodes[edge["to"]].outer.grow(1).contains(end))

    def test_five_independent_finals_undo_save_reopen_and_svg(self):
        for channel in self.fixture["channels"]:
            with self.subTest(channel=channel):
                ctl = self.controller()
                speech = channel != "typed"
                if speech:
                    self.begin_speech(ctl, 1)
                token = None
                for index, turn in enumerate(self.turns, 1):
                    if turn["mode"] == "Describe" and not ctl.architecture:
                        self.assertTrue(ctl.set_architecture(True))
                        self.assertIsNone(ctl.session)
                        if speech:
                            ctl.receive(VoiceEvent(1, "final", 99, turn["input"]))
                            self.assertIsNone(ctl.advance())
                            self.begin_speech(ctl, 2)
                    before = board_state(ctl.board)
                    request = self.final(ctl, turn, channel)
                    if ctl.architecture:
                        self.assertFalse(self.reply(ctl, request, turn))
                        self.assertEqual(board_state(ctl.board), before)
                        proposal = self.preview(ctl, turn)
                        self.assertEqual(board_state(ctl.board), before)
                        self.assertTrue(ctl.approve_proposal(proposal))
                        self.assertFalse(ctl.approve_proposal(proposal))
                    else:
                        self.assertTrue(self.reply(ctl, request, turn))
                        self.assertIsNone(ctl.reviewable_proposal())
                    self.assertIsNone(ctl.take_model_retry())
                    token = self.publish(ctl, before, token)
                    self.assertEqual(ctl.board.revision, index)
                    self.assertEqual(len(ctl.board.history), index)
                    node_ids = {label: f"n{i}" for i, label in enumerate(turn["boxes_after"], 1)}
                    self.assert_graph(ctl, turn, node_ids)
                    if turn["id"] == "T4":
                        t4 = ctl.board.snapshot()

                self.assertEqual(ctl.board.nodes, t4["nodes"])
                self.assertEqual(list(ctl.board.edges), ["e1", "e2"])
                self.assertEqual(ctl.board.edges["e1"], t4["edges"]["e1"])
                for size in self.fixture["native_sizes"]:
                    self.assert_svg_direction(ctl.board, ET.fromstring(svg(ctl.board, *size)), size)

                with TemporaryDirectory() as directory:
                    path = Path(directory) / "complete.drawvoice.json"
                    save_board(path, ctl.board)
                    reopened = self.controller()
                    candidate = reopened.board.stage_open(load_board(path))
                    empty = board_state(reopened.board)
                    self.assertTrue(reopened.stage_host(candidate, replacing=True))
                    self.publish(reopened, empty, None)
                    self.assert_graph(reopened, self.turns[-1], node_ids)
                    for field in ("nodes", "edges", "last", "next_ids", "next_labels"):
                        self.assertEqual(getattr(reopened.board, field), getattr(ctl.board, field))
                    export = path.with_suffix(".svg")
                    export_svg(export, reopened.board)
                    self.assert_svg_direction(reopened.board, ET.parse(export).getroot(), (1280, 720))

                before = board_state(ctl.board)
                self.assertTrue(ctl.undo_from_ui())
                self.assertIsNone(ctl.model_request)
                self.assertIsNone(ctl.advance())
                self.publish(ctl, before, token)
                self.assertEqual(ctl.board.nodes, t4["nodes"])
                self.assertEqual(ctl.board.edges, t4["edges"])
                self.assertEqual(ctl.board.next_ids, before[1][2])
                self.assertEqual(ctl.board.next_labels, before[1][3])

                with TemporaryDirectory() as directory:
                    path = Path(directory) / "board.drawvoice.json"
                    export = path.with_suffix(".svg")
                    save_board(path, ctl.board)
                    reopened = self.controller()
                    candidate = reopened.board.stage_open(load_board(path))
                    empty = board_state(reopened.board)
                    self.assertTrue(reopened.stage_host(candidate, replacing=True))
                    self.publish(reopened, empty, None)
                    self.assertEqual(reopened.board.nodes, t4["nodes"])
                    self.assertEqual(reopened.board.edges, t4["edges"])
                    self.assertEqual(reopened.board.next_ids, ctl.board.next_ids)
                    self.assertEqual(reopened.board.next_labels, ctl.board.next_labels)
                    export_svg(export, reopened.board)
                    self.assert_svg_direction(reopened.board, ET.parse(export).getroot(), (1280, 720))

    def test_correction_replaces_preview_and_rejects_stale_approval_and_ack(self):
        for channel in self.fixture["channels"]:
            with self.subTest(channel=channel):
                ctl = self.controller()
                speech = channel != "typed"
                if speech:
                    self.begin_speech(ctl, 1)
                token = None
                for turn in self.turns[:3]:
                    before = board_state(ctl.board)
                    self.assertTrue(self.reply(ctl, self.final(ctl, turn, channel), turn))
                    token = self.publish(ctl, before, token)
                self.assertTrue(ctl.set_architecture(True))
                if speech:
                    self.begin_speech(ctl, 2)
                original, correction = self.turns[3:]
                replacement_turn = dict(correction, edges_after=[
                    dict(correction["edges_after"][-1], label="Arrow")
                ])
                before = board_state(ctl.board)
                self.assertFalse(self.reply(ctl, self.final(ctl, original, channel), original))
                obsolete = self.preview(ctl, original)

                if speech:
                    ctl.receive(VoiceEvent(ctl.session, "partial", ctl.last_final + 1,
                                           correction["input"]))
                else:
                    ctl.description_draft_started()
                self.assertFalse(ctl.approve_proposal(obsolete))
                self.assertIsNone(ctl.reviewable_proposal())
                self.assertIsNone(ctl.advance())

                self.assertFalse(self.reply(ctl, self.final(ctl, original, channel), original))
                approved = self.preview(ctl, original)
                self.assertTrue(ctl.approve_proposal(approved))
                obsolete_token = ctl.staged[0]

                self.assertFalse(self.reply(ctl, self.final(ctl, correction, channel), correction))
                replacement = self.preview(ctl, replacement_turn)
                self.assertFalse(ctl.approve_proposal(approved))
                self.assertIs(ctl.reviewable_proposal(), replacement)
                self.assertTrue(ctl.approve_proposal(replacement))
                self.publish(ctl, before, obsolete_token)
                node_ids = {label: f"n{i}" for i, label in enumerate(correction["boxes_after"], 1)}
                self.assert_graph(ctl, replacement_turn, node_ids)
                self.assertEqual(list(ctl.board.edges), ["e1"])
                self.assertEqual(len(ctl.board.history), 4)
