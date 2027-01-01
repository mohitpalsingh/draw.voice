"""Independent invariants at the parser/state/presentation boundary."""
from pathlib import Path
import subprocess
import sys
import unittest
from drawvoice.baseline import propose
from drawvoice.board import Board, Rejected

ROOT=Path(__file__).resolve().parents[1]


class Contract(unittest.TestCase):
    def setUp(self):
        self.b=Board()
    def doc(self,cmd):
        return propose(cmd,self.b.context())
    def submit(self,cmd):
        self.b.apply(self.doc(cmd))

    def test_present_before_commit_and_origin(self):
        a=self.b.stage(self.doc("Draw a box labeled RAM."))
        c=self.b.stage(self.doc("Draw a box called CPU."))
        self.assertFalse(self.b.nodes); self.assertFalse(self.b.history)
        foreign=Board()
        with self.assertRaises(Rejected): foreign.ack(a)
        self.b.ack(a)
        with self.assertRaises(Rejected): self.b.ack(a)
        with self.assertRaises(Rejected): self.b.ack(c)
        self.assertEqual([n["label"] for n in self.b.nodes.values()],["RAM"])
        undone=self.b.stage_undo()
        self.assertIn("n1",self.b.nodes); self.assertFalse(undone.nodes)
        self.b.ack(undone)
        self.assertFalse(self.b.nodes); self.assertFalse(self.b.history)
        self.assertIsNone(self.b.stage_undo())
        self.assertEqual(self.b.revision,2)
        self.submit("Draw a box called SSD.")
        self.assertIn("n2",self.b.nodes)

    def test_withheld_candidates_do_not_consume_id_or_undo(self):
        self.b.stage(self.doc("Draw a box labeled Abandoned."))
        self.b.ack(self.b.stage(self.doc("Draw a box labeled Visible.")))
        self.assertEqual(self.b.nodes["n1"]["label"],"Visible")
        self.assertEqual(len(self.b.history),1)

    def test_invalid_stack_transaction(self):
        for val in (0, 13, "3", True, 1.5):
            with self.subTest(val=val):
                op=dict(op="add",kind="box",id="n1",label="Workers",instances=val)
                with self.assertRaises(Rejected):
                    self.b.apply(dict(revision=0,ops=[op]))
                self.assertFalse(self.b.nodes)
        with self.assertRaises(Rejected):
            self.b.stage(dict(revision=0,ops=[dict(op="add",kind="circle",id="n1",label="Circle",instances=3)]))

    def test_leftover_modifiers_are_not_labels(self):
        self.submit("Draw a box labeled CPU.")
        for suffix in ("if one is not already there", "next to CPU", "followed by a purple arrow",
                       "then delete Missing", "without connecting it", "and rotate it"):
            with self.subTest(suffix=suffix):
                command=f"Draw a box labeled RAM {suffix}."
                doc=self.doc(command)
                self.assertEqual(doc.get("status"),"clarify",command)
        literal="RAM followed by a purple arrow"
        self.submit('Draw a box labeled "'+literal+'".')
        self.assertEqual(self.b.nodes[self.b.last]["label"],literal)

    def test_move_rejects_conflicting_explicit_edge_constraint(self):
        self.submit("Draw a box called RAM.")
        self.submit("Draw an upward arrow to a box labeled CPU.")
        before=self.b.snapshot()
        with self.assertRaisesRegex(Rejected,"conflicts"):
            self.b.stage(self.doc("Move CPU below RAM."))
        self.assertEqual(self.b.snapshot(),before)
        self.assertEqual(len(self.b.history),2)

    def test_compound_fails_as_unit_and_limits_eight_ops(self):
        cmd=" then ".join(f"draw a box labeled X{i}" for i in range(9))
        self.assertEqual(self.doc(cmd)["status"],"clarify")
        self.assertFalse(self.b.history)
        for cmd in ('Draw a box labeled A, then undo that.', 'Draw a box labeled A; clear the canvas.',
                    'Clear, then draw a box labeled X.', 'Draw a box labeled "x" trailing.'):
            self.assertEqual(self.doc(cmd)["status"],"clarify")

    def test_matching_normalizes_spacing_but_keeps_original_spelling(self):
        self.submit("Draw   a box   labeled L2   Cache.")
        self.submit("Draw a box called Sink.")
        self.submit("Connect l2 cache to SINK with a one-way arrow labeled Cache   Reads.")
        self.assertEqual(self.b.nodes["n1"]["label"],"L2   Cache")
        self.assertEqual(self.b.edges["e1"]["label"],"Cache   Reads")

    def test_qualified_id_disambiguates_a_name_that_itself_shadows_an_id(self):
        self.submit("Draw a box called RAM, then add a box called RAM, then add a box called n1.")
        self.assertEqual(self.doc("Color RAM green.")["status"],"clarify")
        self.submit("Color ID n1 green.")
        self.submit('Color "n1" red.')
        self.assertEqual(self.b.nodes["n1"]["color"],"green")
        self.assertEqual(self.b.nodes["n3"]["color"],"red")

    def test_spoken_qualified_id_matches_kind_and_preserves_literal(self):
        self.submit("Draw a box labeled X, then a forward arrow to a box labeled Y.")
        self.submit("Color node ID N one green.")
        self.submit("Rename edge ID E 1 to Read.")
        self.assertEqual(self.b.nodes["n1"]["color"],"green")
        self.assertEqual(self.b.edges["e1"]["label"],"Read")
        self.assertEqual(self.doc("Delete edge ID N one.")["status"],"clarify")
        self.assertEqual(self.doc("Connect edge ID e1 to Y.")["status"],"clarify")

    def test_named_and_sibling_edge_selection(self):
        self.submit("Draw a box labeled RAM, then an upward arrow to a box labeled CPU.")
        self.submit("Rename the arrow from RAM to CPU to Memory bus.")
        self.assertEqual(self.b.edges["e1"]["label"],"Memory bus")
        self.submit("Connect RAM to CPU with a one-way arrow labeled Async.")
        self.assertEqual(self.doc("Label the edge between RAM and CPU as Other.")["status"],"clarify")
        self.submit("Color Memory bus to green.")
        self.assertEqual(self.b.edges["e1"]["color"],"green")
        self.assertEqual(self.b.edges["e2"]["label"],"Async")

    def test_cli_synthetic_trace_never_reads_private_stdin(self):
        proc=subprocess.run([sys.executable,str(ROOT/"scripts/draw-cli.py"),"--trace-synthetic"],
                            text=True,input="Private meeting text: do not include.",capture_output=True,timeout=10)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(proc.stdout,"")
        self.assertNotIn("Private meeting",proc.stdout+proc.stderr)
        # Replay public examples through the offline parser only.
        rows=[]
        for command in ("Draw a box labeled RAM.", "Draw an upward arrow to a box labeled CPU.",
                        "Draw a box labeled RAM.", "Connect RAM to CPU.", "Undo that."):
            before=self.b.snapshot()
            try:
                if command=="Undo that.":
                    ops=[{"op":"undo"}]
                    candidate=self.b.stage_undo()
                else:
                    doc=self.doc(command)
                    if doc.get("status")=="clarify":
                        raise Rejected(self.b.apply(doc))
                    ops=doc["ops"]
                    candidate=self.b.stage(doc)
                self.b.ack(candidate)
            except Rejected as exc:
                self.assertEqual(self.b.snapshot(),before)
                rows.append(dict(intent=[],resolved_ids=[],outcome="rejected",reason=str(exc)))
            else:
                rows.append(dict(intent=[op["op"] for op in ops],outcome="accepted",
                                 resolved_ids=[{k:op[k] for k in ("id","anchor","from","to") if k in op}
                                               for op in ops]))
        self.assertEqual(rows[0]["resolved_ids"],[{"id":"n1"}])
        self.assertEqual(rows[1]["resolved_ids"][-1],{"id":"e1","from":"n1","to":"n2"})
        self.assertEqual(rows[-1]["intent"],["undo"])
        self.assertEqual([row["outcome"] for row in rows],["accepted"]*3+["rejected","accepted"])
        self.assertTrue(all("resolved_ids" in row and "intent" in row for row in rows))
        self.assertTrue(any(row["outcome"]=="rejected" and row.get("reason") for row in rows))
