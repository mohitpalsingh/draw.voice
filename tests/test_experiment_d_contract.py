"""Experiment D controls independent of hardware; fixture answers are not model scores."""
import json
import unittest
from unittest.mock import patch

from drawvoice.board import Board, Rejected
from drawvoice import experiment_d as d
from drawvoice.planner_contract import Binding, make_gemma_request, messages, resolve_response


class DBase(unittest.TestCase):
    def setUp(self):
        self.board=Board()
        self.turn=0

    def request(self,text):
        self.turn+=1
        binding=Binding("drawing",1,self.turn,self.board.revision,0)
        return make_gemma_request(text,self.board,binding)

    def run_turn(self,text,command):
        r=self.request(text)
        return resolve_response(r,json.dumps({"command":command}),self.board,r.binding)

    def add(self,name):
        self.board.apply(self.run_turn("Draw a box labeled "+name,"BOX "+name).document)

class DContract(DBase):
    def test_verbatim_model_first_wire(self):
        for text in ["  draw  a box labeled CPU ", "eh, I need some drawing with CPU on it",
                     "no edits, just talking", "Draw a stack of four boxes named DB"]:
            with self.subTest(text=text), patch("drawvoice.experiment_d.classify",side_effect=AssertionError):
                r=self.request(text)
                self.assertEqual((d.SYSTEM,r.wire),messages(r))
                self.assertEqual(json.loads(r.wire),{"transcript":text,"visible_labels":[]})
                self.assertEqual((r.kind,r.transcript),(d.KIND,text))

    def test_equivalent_natural_wordings(self):
        cases=["draw a labeled box CPU","make a draw, draw a labeled box CPU","draw a CPU labeled box","create a CPU labeled box",
               "draw a box named CPU","create box with label CPU","draw a CPU-labeled box",
               "I'd love a little rectangle that says CPU on it, please", "can we give CPU its own box?",
               "Can you put a neat CPU rectangle on the canvas?", "draw a box labeled CPU please"]
        for text in cases:
            with self.subTest(text=text):
                r=self.run_turn(text,"BOX CPU")
                self.assertEqual('Draw a box labeled "CPU"',r.canonical_text)
                self.assertEqual(r.document["ops"],[{"op":"add","id":"n1","kind":"box","instances":1,"label":"CPU"}])
                self.assertEqual(self.board.revision,0)

    def test_no_shortened_punctuated_label(self):
        cases=[
            ("Create an API-Gateway-labeled box","API-Gateway",("API","Gateway")),
            ("Create an API-Gateway-labelled box","API-Gateway",("API","Gateway")),
            ("Give L1-Cache its own box","L1-Cache",("L1","Cache")),
            ("Give NVMe.0 a box","NVMe.0",("NVMe","0")),
            ("Draw a box labeled C++","C++",("C","C+")),
            ("Draw a box labeled R&D","R&D",("R","D")),
            ("Draw a box labeled O'Reilly","O'Reilly",("O","Reilly")),
            ("Create a CPU-labeled box","CPU",()),
            ("Create a box labeled CPU.","CPU",()),
        ]
        for text,label,shortened in cases:
            with self.subTest(text=text):
                self.assertEqual(self.run_turn(text,"BOX "+label).document["ops"][0]["label"],label)
                for partial in shortened:
                    with self.subTest(partial=partial), self.assertRaises(Rejected):
                        self.run_turn(text,"BOX "+partial)
        self.assertEqual(self.board.revision,0)

    def test_connection_cannot_shorten_an_endpoint(self):
        self.add("CPU");self.add("Gateway");self.add("API-Gateway")
        text="From CPU, send an arrow to API-Gateway"
        with self.assertRaises(Rejected): self.run_turn(text,"CONNECT CPU -> Gateway")
        self.assertEqual(self.run_turn(text,"CONNECT CPU -> API-Gateway").document["ops"][0]["to"],"n3")

    def test_stacks_fixed_three_and_source_casing(self):
        for text in ["draw a stacked box with name Db","Please give Db three layers","give me a trio for Db",
                     "Can I have Db as a stack of replicas", "Give Db a pile of boxes"] :
            with self.subTest(text=text):
                result=self.run_turn(text,"STACK DB")
                self.assertEqual(result.canonical_text,'Draw a stack of 3 boxes labeled "Db"')
                self.assertEqual(result.document["ops"][0]["instances"],3)

    def test_directed_endpoints_are_existing_unambiguous_and_grounded(self):
        self.add("CPU");self.add("RAM")
        for text in ["Connect CPU to RAM","make a connection from CPU to RAM",
                     "RAM gets a feed from CPU","wire CPU up to RAM"]:
            with self.subTest(text=text):
                result=self.run_turn(text,"CONNECT CPU -> RAM")
                self.assertEqual('Connect "CPU" to "RAM"',result.canonical_text)
                self.assertEqual({"op":"connect","id":"e1","from":"n1","to":"n2","heads":"end","label":""},
                                 result.document["ops"][0])
                with self.assertRaises(Rejected):self.run_turn(text,"CONNECT RAM -> CPU")
        for text,command in [("connect CPU and RAM","CONNECT CPU -> RAM"),
                             ("make a link from CPU to GPU","CONNECT CPU -> GPU"),
                             ("wire CPU to RAM","CONNECT CPU -> GPU"),
                             ("draw an undirected link between CPU and RAM","CONNECT CPU -> RAM")]:
            with self.subTest(text=text,command=command), self.assertRaises(Rejected):
                self.run_turn(text,command)
        self.add("CPU")
        with self.assertRaises(Rejected):self.run_turn("wire CPU to RAM","CONNECT CPU -> RAM")
        self.assertEqual(len(self.board.edges),0)

    def test_no_extra_omitted_invented_actions_or_label_data(self):
        for text,command in [("draw a stack labeled DB","BOX DB"),("draw a plain box labeled DB","STACK DB"),
                             ("draw a box labeled DB and delete it","BOX DB"),
                             ("draw a stack of four boxes labeled DB","STACK DB"),
                             ("draw a box labeled Read Cache","BOX Cache"),
                             ("draw a box labeled Read Cache","BOX Read"),
                             ('draw a box for "Read Cache"','BOX Read'),
                             ("add two boxes labeled DB","BOX DB"),("draw arrows from CPU into RAM","BOX CPU"),
                             ("draw both CPU and RAM in boxes","BOX RAM"),("draw a red box for DB","BOX DB"),("do not draw a box labeled DB","BOX DB"),
                             ("draw a triangle for DB","BOX DB"),
                             ("draw a box for DB and then draw one for GPU","BOX DB"),
                             ("draw a box for DB","BOX NEW"),("draw a box for DB","SAVE DB"),
                             ("draw a box for DB","BOX DB\nBOX GPU"),("draw a box for DB","BOX __import__('os')")]:
            with self.subTest(text=text,command=command), self.assertRaises(Rejected):
                self.run_turn(text,command)
        self.assertEqual(self.board.revision,0)

    def test_wrong_model_cannot_flatten_unsupported_shape_or_partially_apply(self):
        # Public independent software canaries, not either held-out fixture.
        for text in ("Sketch a Transit trapezoid",
                     "Sketch an ellipse entitled Transit",
                     "Draw the Transit icon",
                     "Draw a Transit hexagram",
                     "Draw the Transit hierarchy as boxes",
                     "Draw a Transit box, then wipe this board",
                     "Draw a Transit box plus a note saying Benchmark",
                     "Draw a Transit box and also duplicate the Alert icon",
                     "Add a Transit box in purple",
                     "Put a Transit box exactly underneath the Queue",
                     "Make a Transit box only after the Queue is ready",
                     "Add a Transit box provided the Queue is ready",
                     "Make a Transit box once Retry appears",
                     "Draw a Transit box after the Retry job finishes",
                     "Put a Transit box in the upper right corner"):
            with self.subTest(text=text), self.assertRaises(Rejected):
                self.run_turn(text,"BOX Transit")
        self.assertEqual(self.board.revision,0)
        self.assertFalse(self.board.nodes)

    def test_plain_shape_witness_does_not_turn_quoted_names_into_actions(self):
        for text,value in (
            ('Draw a box labeled "Then Transit"',"Then Transit"),
            ("Draw a box labeled 'Purple Transit'","Purple Transit"),
            ('Sketch a rectangle called “TLS Terminator”',"TLS Terminator"),
            ("Can I get an API Gateway box on the canvas?","API Gateway"),
            ("Put a box named Metric Stream here","Metric Stream"),
            ("Draw a Transit box once, please","Transit"),
        ):
            with self.subTest(text=text):
                d=self.run_turn(text,"BOX "+value)
                self.assertEqual(d.document["ops"][0]["label"],value)
        self.assertEqual(self.board.revision,0)

    def test_data_flow_relation_needs_correct_explicit_direction(self):
        self.add("Producer");self.add("Stream")
        for text in ("Producer feeds Stream", "Have Producer call Stream",
                     "Stream receives updates from Producer", "Stream gets events emitted by Producer"):
            with self.subTest(text=text):
                d=self.run_turn(text,"CONNECT Producer -> Stream")
                self.assertEqual(d.document["ops"][0]["to"],"n2")
                with self.assertRaises(Rejected):
                    self.run_turn(text,"CONNECT Stream -> Producer")
        for text in ("Producer and Stream", "Producer to and from Stream", "Producer next to Stream"):
            with self.subTest(text=text),self.assertRaises(Rejected):
                self.run_turn(text,"CONNECT Producer -> Stream")

    def test_whole_label_no_partial_connection_and_no_stale_result(self):
        self.add("CPU");self.add("RAM");self.add("RAM Cache")
        with self.assertRaises(Rejected):self.run_turn("CPU sends to RAM Cache","CONNECT CPU -> RAM")
        self.assertEqual(self.run_turn("CPU sends to RAM Cache","CONNECT CPU -> RAM Cache").document["ops"][0]["to"],"n3")
        r=self.request("draw a box named NVMe")
        self.add("other")
        with self.assertRaises(Rejected):resolve_response(r,'{"command":"BOX NVMe"}',self.board,r.binding)

    def test_malformed_reply_and_abstention_do_not_mutate(self):
        r=self.request("please do the thing")
        for raw in ['{}','{"command":"NONE","ops":[]}','{"command":null}',
                    '{"command":"BOX CPU","command":"NONE"}','{"command":"NONE"} extra',
                    '[]','{"command":"box CPU"}','{"command":"BOX CPU -> RAM"}']:
            with self.subTest(raw=raw), self.assertRaises(Rejected):resolve_response(r,raw,self.board,r.binding)
        self.assertEqual(self.run_turn("please do the thing","NONE").status,"abstain")
        self.assertEqual(self.board.revision,0)


class DWire(unittest.TestCase):
    """Subprocess test of actual host transport; no NPU or microphone."""
    def test_correlated_single_round_trip_no_fallback(self):
        from contextlib import ExitStack
        from pathlib import Path
        import sys
        import tempfile
        from drawvoice.planner import LocalPlanner
        transcript="Box sh- uh- create box with label CPU"
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            root=Path(tmp)
            fake=root/"worker.py"
            fake.write_text('''import json,sys
from pathlib import Path
print('{"ready":true}',flush=True)
for line in sys.stdin:
    req=json.loads(line)
    path=Path(sys.argv[1])
    user=json.loads(req["user"])
    ok=(set(req)=={"system","user","request_id","kind","schema"} and
        req["kind"]=="gemma_command" and req["schema"]["required"]==["command"] and
        user=={"transcript":"Box sh- uh- create box with label CPU","visible_labels":[]})
    print(json.dumps({"text":json.dumps({"command":"BOX CPU"}),"metrics":{"d_wire_ok":ok},
          "request_id":"wrong" if path.read_text()=="stale" else req["request_id"]}),flush=True)
''')
            mode=root/"model";mode.write_text("ok")
            for target,value in [("drawvoice.planner._WORKER",fake),
                                 ("drawvoice.planner.platform.system",lambda:"Darwin"),
                                 ("drawvoice.planner.platform.machine",lambda:"arm64"),
                                 ("drawvoice.planner.require_admission",lambda _: {})]:
                stack.enter_context(patch(target,value))
            b=Board();binding=Binding("d","s",1,0,0)
            worker=LocalPlanner(sys.executable,mode,root)
            self.addCleanup(worker.close)
            worker.start()
            try:
                r=make_gemma_request(transcript,b,binding)
                r2=make_gemma_request(transcript,b,binding)
                self.assertNotEqual(r.request_id,r2.request_id)
                first=resolve_response(r,worker.infer(r,timeout=2),b,binding)
                self.assertTrue(worker.last_metrics["d_wire_ok"])
                self.assertEqual(first.canonical_text,'Draw a box labeled "CPU"')
                mode.write_text("stale")
                with self.assertRaisesRegex(Rejected,"match this drawing request"):worker.infer(r2,timeout=2)
                self.assertFalse(worker.ready)
                self.assertEqual(b.revision,0)
            finally:
                worker.close()


class DEdgeLabels(DBase):
    """Focused cases from the public contract, independent of real model outputs."""

    def setUp(self):
        super().setUp()
        self.add("CPU")
        self.add("RAM")

    def test_label_new_arrow_and_render_geometry(self):
        from drawvoice.geometry import build_geometry
        from drawvoice.export import svg

        for text in ("Connect CPU to RAM labeled memory bus",
                     "Draw an arrow labeled memory bus from CPU to RAM",
                     'Draw a "memory bus" arrow from CPU to RAM',
                     "Connect CPU to RAM and make the arrow say memory bus"):
            with self.subTest(text=text):
                d=self.run_turn(text,"CONNECT CPU -> RAM : memory bus")
                self.assertEqual(d.canonical_text,'Connect "CPU" to "RAM" labeled "memory bus"')
                self.assertEqual(d.document["ops"],[{"op":"connect","id":"e1","from":"n1","to":"n2","heads":"end","label":"memory bus"}])
                self.assertFalse(self.board.edges)
        self.board.apply(d.document)
        self.assertEqual(build_geometry(self.board).edges["e1"].label.value,"memory bus")
        self.assertIn(">memory bus</text>", svg(self.board))

    def test_relabel_updates_one_exact_directed_id_not_geometry_or_reverse(self):
        from copy import deepcopy
        created=self.run_turn("Connect CPU to RAM labeled old text","CONNECT CPU -> RAM : old text")
        self.board.apply(created.document)
        reverse=self.run_turn("Connect RAM to CPU labeled replies","CONNECT RAM -> CPU : replies")
        self.board.apply(reverse.document)
        before=deepcopy(self.board.edges)
        for text in ("Label the arrow from CPU to RAM as request traffic",
                     'Rename the arrow from CPU to RAM to "request traffic"',
                     "Make the link from CPU to RAM say request traffic",
                     "Set the caption on the existing link from CPU to RAM to request traffic",
                     "Give the arrow from CPU to RAM a caption that reads request traffic",
                     "The existing link from CPU to RAM should say request traffic",
                     "Put the caption request traffic on the arrow from CPU to RAM"):
            with self.subTest(text=text):
                d=self.run_turn(text,"RELABEL CPU -> RAM : request traffic")
                self.assertEqual(d.canonical_text,'Label edge id e1 as "request traffic"')
                self.assertEqual(d.document["ops"],[{"op":"label","id":"e1","value":"request traffic"}])
        self.assertEqual(self.board.edges,before)
        self.board.apply(d.document)
        self.assertEqual(self.board.edges, dict(before,e1=dict(before["e1"],label="request traffic")))

    def test_refuse_drop_guess_label_and_unsupported_style(self):
        for text,command in (
            ("Connect CPU to RAM labeled memory bus","CONNECT CPU -> RAM"),
            ("CPU passes requests to RAM","CONNECT CPU -> RAM : requests"),
            ("CPU publishes events to RAM","CONNECT CPU -> RAM : events"),
            ("Connect CPU to RAM labeled memory bus","CONNECT CPU -> RAM : memory"),
            ("Connect CPU to RAM","CONNECT CPU -> RAM : Connect"),
            ("Connect CPU to RAM labeled memory bus","CONNECT CPU -> RAM : invented"),
            ("Draw a gRPC arrow from CPU to RAM","CONNECT CPU -> RAM"),
            ("Connect CPU to RAM, make it bidirectional and label it data","CONNECT CPU -> RAM : data"),
            ("Label the arrow from CPU to RAM as request traffic","CONNECT CPU -> RAM : request traffic"),
            ("Label the arrow from CPU to RAM as request traffic","RELABEL CPU -> RAM : request traffic"),
            ("Do not connect CPU to RAM labeled memory bus","CONNECT CPU -> RAM : memory bus"),
            ("Connect CPU to RAM labeled old text and make the arrow say new text","CONNECT CPU -> RAM : new text"),
        ):
            with self.subTest(text=text,command=command),self.assertRaises(Rejected):
                self.run_turn(text,command)
        self.assertFalse(self.board.edges)
        self.assertIsNotNone(self.run_turn("CPU reads from RAM","CONNECT RAM -> CPU").document)
        for text in ("CPU passes requests to RAM","CPU publishes events to RAM"):
            with self.subTest(text=text):
                self.assertEqual(self.run_turn(text,"CONNECT CPU -> RAM").document["ops"][0]["label"],"")

    def test_refuse_edit_of_parallel_opposite_or_undirected_edge(self):
        # Seed a previously stored parallel-edge board without relying on
        # the current user-facing command to create another duplicate.
        for edge_id, source, target in (("e1","n2","n1"),("e2","n1","n2"),("e3","n1","n2")):
            self.board.apply({"revision":self.board.revision,"ops":[
                {"op":"connect","id":edge_id,"from":source,"to":target,"heads":"end","label":""}
            ]})
        for text,command in [
            ("Label the link from CPU to RAM as new text","RELABEL CPU -> RAM : new text"),
            ("Label the link from RAM to CPU as new text","RELABEL CPU -> RAM : new text"),
            ("Label the link between CPU and RAM as new text","RELABEL RAM -> CPU : new text"),
            ("Draw an arrow labeled new text from RAM to CPU","RELABEL RAM -> CPU : new text"),
            ("Rename CPU to new text","RELABEL RAM -> CPU : new text"),
            ("She said label the arrow from RAM to CPU as new text","RELABEL RAM -> CPU : new text"),
            ("How would you label the arrow from RAM to CPU as new text","RELABEL RAM -> CPU : new text"),
            ("Show me an arrow labeled new text from RAM to CPU","RELABEL RAM -> CPU : new text"),
            ('The diagram description says from RAM to CPU, "new text"',"RELABEL RAM -> CPU : new text"),
            ('The current link from RAM to CPU has a caption labeled "new text"', "RELABEL RAM -> CPU : new text"),
            ('Create a fresh new arrow labeled new text from RAM to CPU', "RELABEL RAM -> CPU : new text"),
            ('She suggested setting the caption on the existing link from RAM to CPU to new text',
             "RELABEL RAM -> CPU : new text"),
        ]:
            with self.subTest(text=text,command=command),self.assertRaises(Rejected):
                self.run_turn(text,command)
        self.assertEqual([e["label"] for e in self.board.edges.values()],["","",""])

    def test_quoted_caption_is_data_not_disjunction(self):
        d=self.run_turn('Create an arrow from CPU to RAM labeled "Read or Write"',
                        "CONNECT CPU -> RAM : Read or Write")
        self.assertEqual(d.document["ops"][0]["label"],"Read or Write")

    def test_compact_directed_context_and_explicit_glossary_subordinate(self):
        self.board.apply(self.run_turn("Connect CPU to RAM","CONNECT CPU -> RAM").document)
        self.board.apply(self.run_turn("Connect RAM to CPU","CONNECT RAM -> CPU").document)
        text='  um, label the current arrow from CPU to RAM as gRPC  '
        r=self.request(text)
        system,wire=messages(r)
        self.assertIn("recognition hints, not aliases",system)
        self.assertEqual(json.loads(wire),{"transcript":text,"visible_labels":["CPU","RAM"],
                                          "visible_edges":[[0,1,"end"],[1,0,"end"]]})
