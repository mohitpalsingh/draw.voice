"""U1 public regressions. Test the compiler, candidate, ACK, and saved document."""
import json
import tempfile
import unittest
from pathlib import Path

from drawvoice.board import Board
from drawvoice.controller import Controller
from drawvoice.model_authority import compile_plan, PlanError
from drawvoice.persistence import save_board, load_board


def plan(board, *ops):
    return compile_plan(json.dumps({"v":"plan","ops":ops}), board).document


def publish(board, *ops):
    candidate = board.stage(plan(board, *ops))
    board.ack(candidate)


class RegistryTests(unittest.TestCase):
    def test_default_names_aliases_and_single_undo(self):
        b = Board()
        staged = b.stage(plan(b, "BOX @", "BOX @", "CONNECT $1 -> $2", "CONNECT $2 -> $1", "STACK @"))
        self.assertEqual([x["label"] for x in staged.nodes.values()], ["Box","Box 1","Stack"])
        self.assertEqual([x["label"] for x in staged.edges.values()], ["Arrow","Arrow 1"])
        self.assertFalse(b.nodes)
        self.assertEqual(b.next_labels["Box"], 0)
        b.ack(staged)
        b.ack(b.stage_undo())
        self.assertFalse(b.nodes)
        publish(b, "BOX @", "STACK @")
        self.assertEqual([x["label"] for x in b.nodes.values()], ["Box 2","Stack 1"])

    def test_future_named_default_and_unacknowledged_stage(self):
        b = Board()
        c = b.stage(plan(b, "BOX @", "BOX Box", "CONNECT $1 -> $2 : Arrow"))
        self.assertEqual([n["label"] for n in c.nodes.values()], ["Box 1","Box"])
        self.assertEqual(b.next_labels["Box"], 0)
        publish(b, "BOX @")
        self.assertEqual(b.nodes["n1"]["label"], "Box")

    def test_cross_type_collision_and_normalized_lookup(self):
        b = Board()
        publish(b, "BOX API  Gateway", "STACK Workers", "CONNECT api gateway -> workers : Jobs")
        self.assertEqual((b.edges["e1"]["label"], b.edges["e1"]["caption"]), ("Arrow", "Jobs"))
        # Captions no longer participate in the object namespace; only the
        # generated handle does. Still reject handle collisions and duplicate flow.
        for ops in [("BOX Arrow",), ("STACK API Gateway",), ("CONNECT api gateway -> workers : JOBS",),
                    ("RENAME Workers : Arrow",), ("CONNECT Jobs -> Workers",)]:
            with self.subTest(ops=ops), self.assertRaises(PlanError):
                plan(b, *ops)
        self.assertEqual(b.nodes["n1"]["label"], "API  Gateway")

    def test_rename_node_arrow_then_reference_preserves_identity(self):
        b = Board()
        publish(b, "BOX RAM", "BOX CPU", "CONNECT RAM -> CPU")
        original = dict(b.edges["e1"])
        publish(b, "RENAME Arrow : Data Flow", "RENAME CPU : Processor", "CONNECT Processor -> RAM")
        self.assertEqual(b.edges["e1"], {**original, "label":"Data Flow"})
        self.assertEqual(b.edges["e2"]["label"], "Arrow 1")
        self.assertEqual(b.nodes["n2"]["label"], "Processor")
        self.assertEqual(b.edges["e2"]["from"], "n2")
        with self.assertRaises(PlanError): plan(b, "RELABEL RAM -> Processor : Old grammar")

    def test_persistence_highwater_undo_delete_open(self):
        b = Board()
        publish(b, "BOX @", "BOX @", "CONNECT $1 -> $2")
        b.ack(b.stage_undo())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"board.json"
            save_board(path,b)
            loaded=load_board(path);self.assertEqual(loaded.auto_nodes,frozenset())
            self.assertEqual(loaded.next_labels,b.next_labels)
            dest=Board();dest.ack(dest.stage_open(loaded))
            publish(dest,"BOX @","BOX @","CONNECT $1 -> $2")
            self.assertEqual([x["label"] for x in dest.nodes.values()],["Box 2","Box 3"])
            self.assertEqual(next(iter(dest.edges.values()))["label"],"Arrow 1")

    def legacy(self):
        b=Board()
        b.apply({"revision":0,"ops":[
            {"op":"add","id":"n1","kind":"box","label":"API"},
            {"op":"add","id":"n2","kind":"box","label":"api"},
            {"op":"connect","id":"e1","from":"n1","to":"n2","label":""}]})
        return b

    def test_v1_read_preserves_legacy_graph_and_explicit_normalization(self):
        b=self.legacy()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"legacy.json"
            save_board(path,b)
            doc=json.loads(path.read_text());doc["version"]=1;doc.pop("next_labels");doc.pop("auto_nodes")
            path.write_text(json.dumps(doc));before=path.read_bytes()
            loaded=load_board(path)
            self.assertEqual(loaded.snapshot(),b.snapshot())
            self.assertEqual(path.read_bytes(),before)
            with self.assertRaises(PlanError):plan(loaded,"RENAME API : Gateway")
            candidate,changes=loaded.stage_label_normalization()
            self.assertEqual(len(changes),2)
            self.assertEqual(loaded.snapshot(),b.snapshot())
            loaded.ack(candidate)
            self.assertEqual(loaded.nodes["n2"]["label"],"Box")
            self.assertEqual(loaded.edges["e1"]["label"],"Arrow")
            self.assertEqual(loaded.edges["e1"]["from"],"n1")
            loaded.ack(loaded.stage_undo())
            self.assertEqual(loaded.nodes,b.nodes)
            self.assertEqual(loaded.edges,b.edges)

    def test_typed_migration_requires_confirmation_and_new_command_revokes(self):
        c=Controller(self.legacy())
        def propose(text="normalize labels"):
            self.assertTrue(c.submit(text))
            req=c.route(c.advance(),worker_ready=True)
            self.assertIsNone(c.staged)
            self.assertFalse(c.model_result(req,json.dumps({"v":"plan","ops":["CONTROL NORMALIZE"]})))
            self.assertIsNone(c.staged)
            return c.reviewable_proposal()

        initial=c.board.snapshot()
        self.assertIsNone(propose())  # duplicate node names cannot be safely reviewed
        self.assertEqual(c.board.snapshot(),initial)
        b=self.legacy()
        b.apply({"revision":b.revision,"ops":[{"op":"label","id":"n2","value":"Cache"}]})
        c=Controller(b)
        initial=b.snapshot()
        shown=propose()
        self.assertIsNotNone(shown)
        self.assertFalse(c.approve_proposal(shown))
        c.proposal_presented(shown)
        self.assertIsNone(propose("confirm normalize labels"))
        self.assertFalse(c.approve_proposal(shown))
        self.assertEqual(b.snapshot(),initial)
        shown=propose()
        c.proposal_presented(shown)
        self.assertTrue(c.approve_proposal(shown))
        self.assertFalse(c.approve_proposal(shown))
        self.assertEqual(b.snapshot(),initial)
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(b.edges["e1"]["label"],"Arrow")
        self.assertTrue(c.undo_from_ui())
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(b.edges,initial["edges"])
        shown=propose()
        c.proposal_presented(shown)
        self.assertTrue(c.submit("undo"))
        c.advance()
        self.assertFalse(c.approve_proposal(shown))
        self.assertIsNone(c.staged)

    def test_legacy_duplicates_do_not_block_unrelated_unique_labels(self):
        b=self.legacy()
        publish(b,"BOX Cache")
        self.assertIn("Cache",[x["label"] for x in b.nodes.values()])
        with self.assertRaises(PlanError):plan(b,"CONNECT API -> Cache")

if __name__=="__main__": unittest.main()
