"""Renames preserve graph identities and captions; no model or window is used."""
import json
from unittest import TestCase
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent
from drawvoice.persistence import save_board, load_board
from tempfile import TemporaryDirectory
from pathlib import Path


class IdentityWorkflow(TestCase):
    def turn(self, c, text, plan):
        if c.session is None:
            c.submit(text)
        else:
            c.receive(VoiceEvent(c.session, "final", c.last_final + 1, text))
        req = c.route(c.advance(), worker_ready=True)
        self.assertIsNotNone(req)
        c.model_result(req, json.dumps({"v":"plan","ops":[plan]}))

    def approve(self, c):
        p=c.reviewable_proposal()
        self.assertIsNotNone(p, (c.status, c.last_diagnostic))
        self.assertFalse(c.approve_proposal(p))
        c.proposal_presented(p)
        self.assertTrue(c.approve_proposal(p))
        self.assertTrue(c.ack(c.staged[0]))
        return p

    def test_captioned_node_stack_and_arrow_rename_by_handle(self):
        for voice in (False, True):
            c=Controller(clock=lambda:0.)
            if voice:
                c.begin(5); c.receive(VoiceEvent(5,"ready"))
            self.turn(c,'Draw a box named CPU.','BOX CPU'); self.assertTrue(c.ack(c.staged[0]))
            self.turn(c,'Draw a stacked box named DB.','STACK DB'); self.assertTrue(c.ack(c.staged[0]))
            self.turn(c,'Connect CPU to DB with the caption "data: rows".',
                      'CONNECT CPU -> DB : data: rows')
            self.approve(c)
            initial=c.board.snapshot()
            for text, plan, first_row in (
                ('Rename CPU to Cache.','RENAME CPU : Cache','Rename box: CPU → Cache'),
                ('Rename DB to Database.','RENAME DB : Database','Rename stack: DB → Database'),
                ('Rename Arrow to Bus.','RENAME Arrow : Bus','Rename arrow handle: Arrow → Bus')):
                self.turn(c,text,plan)
                p=self.approve(c)
                self.assertEqual(p.rows[0],first_row)
            e=c.board.edges['e1']
            self.assertEqual((e['from'],e['to'],e['label'],e['caption']),('n1','n2','Bus','data: rows'))
            self.assertEqual(c.board.nodes['n2']['instances'],3)
            with TemporaryDirectory() as d:
                path=Path(d)/'board.json';save_board(path,c.board)
                self.assertEqual(load_board(path).edges,c.board.edges)
            self.assertTrue(c.undo_from_ui());self.assertTrue(c.ack(c.staged[0]))
            self.assertEqual(c.board.edges['e1']['label'],'Arrow')
            self.assertEqual(c.board.edges['e1']['caption'],initial['edges']['e1']['caption'])

    def test_exact_existing_numeric_handle_and_reject_ambiguous_rename(self):
        c=Controller(clock=lambda:0.)
        self.turn(c,'Draw a box named "Redis 2".','BOX Redis 2');self.assertTrue(c.ack(c.staged[0]))
        self.turn(c,'Draw a box named CPU.','BOX CPU');self.assertTrue(c.ack(c.staged[0]))
        self.turn(c,'Connect CPU to Redis 2.','CONNECT CPU -> Redis 2');self.approve(c)
        before=c.board.snapshot()
        self.turn(c,'Rename Redis 2 to CPU.','RENAME Redis 2 : CPU')
        self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
        self.assertEqual(c.board.snapshot(),before)

    def test_terminal_diagnostic_survives_stop_but_not_next_request(self):
        c=Controller(clock=lambda:0.)
        c.submit('draw a box labelled ram')
        req=c.route(c.advance(),worker_ready=True)
        while req is not None:
            c.model_result(req,json.dumps({"v":"plan","ops":["BOX RAM"]}))
            req=c.take_model_retry()
        self.assertEqual(c.last_diagnostic.reason,'copy-literal-label-case')
        c.cancel()
        self.assertEqual(c.last_diagnostic.reason,'copy-literal-label-case')
        c.submit('Draw a box named CPU.')
        self.assertIsNone(c.last_diagnostic)

    def test_legacy_shapes_are_not_misrepresented_as_boxes(self):
        from drawvoice.board import Board
        for kind, count in (("circle",1),("text",1),("box",4)):
            board=Board()
            board.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":kind,
                        "label":"Legacy","instances":count}]})
            c=Controller(board=board,clock=lambda:0.)
            self.turn(c,"Rename Legacy to Modern.","RENAME Legacy : Modern")
            self.assertIsNone(c.reviewable_proposal())
            self.assertIsNone(c.staged)
            self.assertEqual(c.board.nodes["n1"]["label"],"Legacy")

    def test_rename_cannot_create_a_handle_the_object_cannot_use(self):
        c=Controller(clock=lambda:0.)
        self.turn(c,"Draw a box named CPU.","BOX CPU"); self.assertTrue(c.ack(c.staged[0]))
        self.turn(c,"Rename CPU to Model Replicas.","RENAME CPU : Model Replicas")
        self.assertIsNone(c.reviewable_proposal())
        self.assertIsNone(c.staged)
        self.assertEqual(c.board.nodes["n1"]["label"],"CPU")

    def test_explicitly_named_existing_replica_box_is_linkable(self):
        c=Controller(clock=lambda:0.)
        self.turn(c,'Draw a box named "Model Replicas".','BOX Model Replicas')
        self.assertTrue(c.ack(c.staged[0]))
        self.turn(c,'Draw a box named Cache.','BOX Cache'); self.assertTrue(c.ack(c.staged[0]))
        self.turn(c,'Connect Model Replicas to Cache.','CONNECT Model Replicas -> Cache')
        self.approve(c)
        self.assertEqual((c.board.edges["e1"]["from"],c.board.edges["e1"]["to"]),("n1","n2"))

    def test_stop_records_cancelled_frame_without_claiming_ack(self):
        c=Controller(clock=lambda:0.)
        self.turn(c,"Draw a box named CPU.","BOX CPU")
        token=c.staged[0]
        c.cancel()
        self.assertEqual((c.last_diagnostic.stage,c.last_diagnostic.reason),("presentation","frame-cancelled"))
        self.assertFalse(c.ack(token))
        self.assertFalse(c.board.nodes)

    def test_legacy_arrow_rename_describes_its_single_visible_label(self):
        from drawvoice.board import Board
        board=Board()
        board.apply({"revision":0,"ops":[
            {"op":"add","id":"n1","kind":"box","label":"CPU"},
            {"op":"add","id":"n2","kind":"box","label":"DB"},
            {"op":"connect","id":"e1","from":"n1","to":"n2","label":"writes"}]})
        c=Controller(board=board,clock=lambda:0.)
        self.turn(c,"Rename writes to Bus.","RENAME writes : Bus")
        p=self.approve(c)
        self.assertEqual(p.rows[0],"Rename visible arrow label: writes → Bus")
        self.assertEqual(c.board.edges["e1"]["label"],"Bus")
