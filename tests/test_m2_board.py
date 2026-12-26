"""Interaction transactions, independent of keyboard bindings and native presentation."""
import unittest
from copy import deepcopy

from drawvoice.baseline import propose
from drawvoice.board import Board, HISTORY_LIMIT, Rejected
from drawvoice.export import svg
from drawvoice.geometry import DX, DY, build_geometry


def command(board, text):
    return board.stage(propose(text, board.context()))


def graph(board):
    return deepcopy((board.nodes, board.edges, board.last))


def full_state(board):
    return deepcopy((graph(board), board.revision, board.next_ids, board.history, board.redo_history))


def pair():
    board = Board()
    board.ack(command(board, "Draw a box labeled API, then a forward arrow to a box labeled DB."))
    return board


class DragHistory(unittest.TestCase):
    def test_drop_persists_after_non_layout_edits_and_relative_placement(self):
        board = pair()
        links = deepcopy(board.edges)
        before = full_state(board)
        origin = board.nodes["n1"].copy()
        dest = board.stage_drag("n2", 1.25, 0.875)
        self.assertEqual(full_state(board), before)
        self.assertEqual(list(dest.edges), list(links))
        layout = build_geometry(dest)
        self.assertEqual(layout.nodes["n2"].center, (1.25*DX, -0.875*DY))
        old_route = build_geometry(board).edges["e1"].path
        self.assertNotEqual(old_route[-1], layout.edges["e1"].path[-1])
        self.assertIn("DB", svg(dest))
        board.ack(dest)
        self.assertEqual(board.edges, links)
        self.assertEqual(board.nodes["n1"], origin)
        board.ack(command(board, "Rename DB to Cache."))
        board.ack(command(board, "Draw a circle called Users."))
        self.assertEqual((board.nodes["n2"]["x"], board.nodes["n2"]["y"]), (1.25, 0.875))
        self.assertEqual((board.nodes["n3"]["x"], board.nodes["n3"]["y"]), (2.25, 0.875))
        self.assertEqual(build_geometry(board).nodes["n2"].center, layout.nodes["n2"].center)
        self.assertEqual(board.edges, links)

    def test_stale_or_duplicate_drop_cannot_apply(self):
        board = pair()
        drop = board.stage_drag("n2", 1.5, 0.5)
        other = board.stage_drag("n2", 1.5, -0.5)
        with self.assertRaises(Rejected):
            Board().ack(drop)
        board.ack(drop)
        expected = full_state(board)
        for rejected in (other, drop):
            with self.assertRaises(Rejected):
                board.ack(rejected)
        self.assertEqual(full_state(board), expected)
        # The renderer may retain its candidate from the previous paint.
        drop.nodes["n2"]["label"] = "stale renderer object"
        drop.history.clear()
        self.assertEqual(full_state(board), expected)

    def test_drag_noop_overlap_invalid_values_and_constraints_are_atomic(self):
        board = pair()
        old = full_state(board)
        self.assertIsNone(board.stage_drag("n2", 1., 0.))
        for name,x,y in (("n2", False, 1), ("n2", "1", 1), ("n2", float("nan"), 1),
                         ("n2", float("inf"), 1), ("n2", 10**1000, 1), ("e1", 0, 0),
                         ("missing", 0, 0), ("n2", 0.18, 0.12), ("n2", -1, 0),
                         ("n2", 8, 0)):
            with self.subTest(name=name, x=x), self.assertRaises(Rejected):
                board.stage_drag(name,x,y)
        self.assertEqual(full_state(board), old)

    def test_cancelled_or_rejected_edit_preserves_redo_and_highwaters(self):
        board = pair()
        board.ack(command(board, "Draw a box labeled Third."))
        max_ids = board.next_ids.copy()
        board.ack(board.stage_undo())
        expected = full_state(board)
        board.stage_drag("n2", 1.25, 0.75)  # Presenter failed; no ACK.
        self.assertIsNone(board.stage_drag("n2", 1, 0))
        with self.assertRaises(Rejected):
            board.stage_drag("n2", 0., 0.)
        self.assertEqual(full_state(board), expected)
        redo = board.stage_redo()
        board.ack(redo)
        self.assertEqual(board.nodes["n3"]["label"], "Third")
        self.assertEqual(board.next_ids, max_ids)
        board.ack(board.stage_undo())
        board.ack(board.stage_drag("n2", 1.125, -0.75))
        self.assertIsNone(board.stage_redo())
        board.ack(command(board, "Draw a box labeled Next."))
        self.assertNotIn("n3", board.nodes)
        self.assertEqual(board.nodes["n4"]["label"], "Next")

    def test_delete_clear_and_drag_undo_redo_restore_exact_graph_curve_and_order(self):
        board = pair()
        states = [graph(board)]
        board.ack(board.stage_drag("n2", 1.75, -.625))
        states.append(graph(board))
        board.ack(command(board, "Delete DB."))
        states.append(graph(board))
        board.ack(board.stage({"revision": board.revision, "ops": [{"op": "clear"}]}))
        states.append(graph(board))
        rev = board.revision
        for state in reversed(states[:-1]):
            board.ack(board.stage_undo())
            rev += 1
            self.assertEqual((graph(board), board.revision), (state, rev))
        for state in states[1:]:
            board.ack(board.stage_redo())
            rev += 1
            self.assertEqual((graph(board), board.revision), (state, rev))
        self.assertIsNone(board.stage_redo())

    def test_coordinate_operations_are_not_accepted_from_command_documents(self):
        board = pair()
        before = full_state(board)
        for op in ({"op": "drag", "id": "n1", "x": 1., "y": 1.},
                   {"op":"add", "id":"n3", "kind":"box", "label":"New", "x":2, "y":0}):
            with self.assertRaises(Rejected):
                board.stage({"revision":board.revision, "ops":[op]})
        self.assertEqual(full_state(board), before)

    def test_open_replaces_history_only_after_visible_ack(self):
        board = pair()
        board.ack(command(board, "Draw a circle labeled User."))
        board.ack(board.stage_undo())
        before = full_state(board)
        stale = board.stage_redo()
        loaded = Board()
        loaded.ack(command(loaded, "Draw a box labeled New."))
        loaded.ack(loaded.stage_drag("n1", -.375, .75))
        candidate = board.stage_open(loaded)
        self.assertEqual(full_state(board), before)
        board.ack(candidate)
        self.assertEqual(graph(board), graph(loaded))
        self.assertEqual(board.revision, before[1]+1)
        self.assertEqual(board.next_ids, loaded.next_ids)
        self.assertIsNone(board.stage_undo())
        self.assertIsNone(board.stage_redo())
        with self.assertRaises(Rejected):
            board.ack(stale)

    def test_histories_are_bounded_and_restore_positions_not_revisions(self):
        board = Board()
        board.ack(command(board,"Draw a box labeled RAM."))
        for n in range(HISTORY_LIMIT+5):
            board.ack(board.stage_drag("n1", (n+1)*.125, .5))
        final = graph(board)
        for _ in range(HISTORY_LIMIT):
            board.ack(board.stage_undo())
        self.assertIsNone(board.stage_undo())
        self.assertEqual(len(board.redo_history), HISTORY_LIMIT)
        for _ in range(HISTORY_LIMIT):
            board.ack(board.stage_redo())
        self.assertEqual(graph(board), final)
        self.assertEqual(len(board.history), HISTORY_LIMIT)
        self.assertIsNone(board.stage_redo())
