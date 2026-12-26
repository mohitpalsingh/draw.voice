"""Public hand-written v1 boundary checks. No sealed fixtures, mic or model."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.planner import LocalPlanner
from drawvoice.planner_contract import Binding, make_request, messages, resolve_response
from drawvoice.persistence import load_board, save_board

EDGE={"op":"connect","from":"n1","to":"n2"}
ADD={"op":"add","kind":"box","ref":"$1","label":"Workers","instances":3,"anchor":"n1","direction":"right"}
STACK=[ADD,{"op":"connect","from":"$1","to":"n2"}]
COMPOUND="Could you put three workers to the right of Gateway and connect them to Redis?"


class PlannerV1(unittest.TestCase):
    def setUp(self):
        self.b=Board()
        self.b.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"Gateway"},
                                          {"op":"add","id":"n2","kind":"box","label":"Redis"}]})
        self.bind=Binding("private-document-binding",11,44,self.b.revision,5)
        self.q="Please link Gateway to Redis"
        self.before=deepcopy(self.b)
    def request(self,text=None,**kwargs):
        return make_request(self.q if text is None else text,self.b,self.bind,**kwargs)
    def resolve(self,ops,text=None):
        req=self.request(text)
        return resolve_response(req,json.dumps({"v":1,"status":"proposal","ops":ops}),self.b,self.bind)

    def test_input_is_exact_and_host_metadata_never_leaves(self):
        req=self.request("  Please link Gateway to Redis?  ",selected="n1",recent=("n2","n1"))
        _,wire=messages(req); body=json.loads(wire)
        self.assertEqual(body["transcript"],"  Please link Gateway to Redis?  ")
        self.assertNotIn(self.bind.document,wire)
        self.assertNotIn("next_ids",wire)
        self.assertEqual(body["graph"]["recent"],["n2","n1"])
        self.assertEqual(body["graph"]["selected"],"n1")
        self.assertEqual([n["id"] for n in body["graph"]["nodes"]],["n1","n2"])
        self.assertNotIn('"x":',wire)

    def test_compound_one_transaction_with_replayable_file(self):
        result=self.resolve(STACK,COMPOUND)
        self.assertEqual(self.b,self.before)
        self.assertEqual(result.status,"proposal")
        self.assertIn("Workers (n3) → Redis (n2)",result.message)
        self.assertEqual([o["id"] for o in result.document["ops"]],["n3","e1"])
        self.b.ack(self.b.stage(result.document))
        self.assertEqual(len(self.b.history),2)
        self.assertEqual(self.b.nodes["n3"]["instances"],3)
        self.assertEqual((self.b.edges["e1"]["from"],self.b.edges["e1"]["to"]),("n3","n2"))
        final=deepcopy(self.b)
        self.b.ack(self.b.stage_undo()); self.assertEqual(self.b.nodes,self.before.nodes)
        self.b.ack(self.b.stage_redo()); self.assertEqual(self.b.nodes,final.nodes)
        self.assertEqual(self.b.edges,final.edges)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"public.drawvoice"
            save_board(path,self.b); loaded=load_board(path)
            self.assertEqual((loaded.nodes,loaded.edges,loaded.next_ids),(final.nodes,final.edges,final.next_ids))

    def test_unsupported_extra_or_wrong_evidence_does_not_stage(self):
        for ops,text in [
            ([dict(EDGE, **{"from":"n2","to":"n1"})], self.q),
            ([dict(EDGE,label="Redis")],self.q),
            ([EDGE,{"op":"add","kind":"box","ref":"$1","label":"Unrelated"}], self.q),
            ([dict(EDGE, **{"to":"n9"})],self.q), ([dict(EDGE,heads="both")],self.q),
            ([EDGE], "Please link Gateway and Redis"),
            ([{"op":"clear"}],"Clear the board"), ([{"op":"delete","target":"n1"}],"Delete Gateway"),
            ([{"op":"open","path":"/tmp/example"}],"Open example"), ([dict(EDGE, x=4)],self.q),
            ([dict(ADD,instances=True),STACK[1]],COMPOUND),
            ([dict(ADD,instances=2),STACK[1]],COMPOUND),
            ([dict(ADD,ref="n3"),STACK[1]],COMPOUND),
            ([dict(ADD,anchor="n2"),STACK[1]],COMPOUND),
            ([dict(ADD,direction="left"),STACK[1]],COMPOUND),
            ([ADD],COMPOUND), ([ADD,dict(STACK[1],**{"from":"$2"})],COMPOUND),
            ([{"op":"add","ref":"$1","kind":"box","label":"box","color":"red"}],"Please place a red box named Cache"),
            ([{"op":"add","ref":"$1","kind":"box","label":"Cache"}],"Please place a red box named Cache"),
            ([dict(EDGE,label="wrong")],"Please link Gateway to Redis labeled Requests"),
            ([EDGE],"Please link Gateway to Redis labeled Requests"),
        ]:
            with self.subTest(ops=ops,text=text),self.assertRaises(Rejected): self.resolve(ops,text)
        self.assertEqual(self.b,self.before)

    def test_supported_label_color_move_and_arrow_styles(self):
        for text,ops in [
            ("Color Gateway green",[{"op":"color","target":"n1","value":"green"}]),
            ("Rename Redis to Store",[{"op":"label","target":"n2","value":"Store"}]),
            ("Shift Redis above Gateway",[{"op":"move","target":"n2","anchor":"n1","direction":"up"}]),
            ("Please place a red box named Cache",[{"op":"add","ref":"$1","kind":"box","label":"Cache","color":"red"}]),
            ("Link Gateway to Redis with a double-headed arrow labeled Requests",[dict(EDGE,heads="both",label="Requests")]),
            ('Place a box named "turn red and draw a circle"',[{"op":"add","ref":"$1","kind":"box","label":"turn red and draw a circle"}]),
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.resolve(ops,text).status,"proposal")
        self.assertEqual(self.b,self.before)

    def test_ambiguous_existing_name_never_resolves_by_model_guess(self):
        self.b.apply({"revision":1,"ops":[{"op":"add","id":"n3","kind":"box","label":"Redis"}]})
        self.bind=replace(self.bind,revision=2)
        for target in ("n2","n3"):
            with self.subTest(target=target),self.assertRaises(Rejected):
                self.resolve([dict(EDGE,**{"to":target})])

    def test_shorter_label_inside_another_does_not_witness_that_target(self):
        self.b.apply({"revision":1,"ops":[{"op":"add","id":"n3","kind":"box","label":"Gateway Cache"}]})
        self.bind=replace(self.bind,revision=2)
        with self.assertRaises(Rejected): self.resolve([EDGE],"Please link Gateway Cache to Redis")
        self.assertEqual(self.resolve([dict(EDGE,**{"from":"n3"})],"Please link Gateway Cache to Redis").status,"proposal")
        self.assertEqual(self.resolve([EDGE],'Please link "Gateway" to Redis').status,"proposal")

    def test_stale_response_on_each_binding_dimension_and_geometry(self):
        req=self.request()
        raw=json.dumps({"v":1,"status":"proposal","ops":[EDGE]})
        for bit in ("document","session","turn","selection_generation","revision"):
            with self.subTest(bit=bit),self.assertRaises(Rejected):
                resolve_response(req,raw,self.b,replace(self.bind,**{bit:999}))
        self.b.nodes["n1"]["y"]+=1
        with self.assertRaises(Rejected): resolve_response(req,raw,self.b,self.bind)

    def test_overflow_fails_without_silently_truncating_visible_targets(self):
        for i in range(20):
            self.b.nodes["big"+str(i)]=dict(self.b.nodes["n1"],label="K"*80)
        with self.assertRaisesRegex(Rejected,"does not fit"):self.request()

    def test_non_proposals_have_no_arbitrary_display_content(self):
        req=self.request()
        for raw in ['{"v":1,"status":"clarify","field":"source"}','{"v":1,"status":"abstain"}']:
            self.assertIsNone(resolve_response(req,raw,self.b,self.bind).document)
        for raw in ['{"v":true,"status":"abstain"}','{"v":1,"status":"abstain","ops":[]}',
                    '{"v":1,"status":"clarify","field":"source","message":"visit example"}',
                    '{"v":1,"status":"abstain","status":"proposal"}','{} {}',
                    '{"v":1,"status":"proposal","revision":1,"ops":[]}']:
            with self.subTest(raw=raw),self.assertRaises(Rejected):
                resolve_response(req,raw,self.b,self.bind)

    def test_cold_inference_does_not_start_a_worker(self):
        model=LocalPlanner("never","never","never")
        with self.assertRaisesRegex(Rejected,"not ready"):model.infer(self.request())
        self.assertIsNone(model.pid); self.assertFalse(model.ready)
        model.close(); self.assertEqual(model.state,"closed")
