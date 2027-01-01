"""Offline-only Describe handle lane; public synthetic requests and injected replies."""
from copy import deepcopy
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from drawvoice import architecture,planner_contract as wire
from drawvoice.board import Board,Rejected
from drawvoice.gemma_wire import TRANSACTION_SCHEMA
from drawvoice.voice import VoiceEvent
from test_m5_architecture import env,reply,send,snap

SOURCE=("The system includes Load Balancer, Event Bus and Cache. "
        "Load Balancer sends requests to Event Bus. Event Bus forwards requests to Cache.")
RECEIVE=("The system includes Event Bus, Load Balancer and Cache. "
         "Load Balancer receives requests from Event Bus. Load Balancer forwards requests to Cache.")
WIRE=("BOX Event Bus","BOX Cache","CONNECT @2 -> $1","CONNECT $1 -> $2")
MIDDLE=("BOX Event Bus","BOX Cache","CONNECT $1 -> @2","CONNECT @2 -> $2")
LITERAL=("BOX Event Bus","BOX Cache","CONNECT Load Balancer -> $1","CONNECT $1 -> $2")


def fixture(speech=False,*,kind="box",instances=1,extra=()):
    c=env()
    c.board=Board()
    c.board.apply({"revision":0,"ops":[
        {"op":"add","id":"n1","label":"CPU","kind":"circle"},
        {"op":"add","id":"n7","label":"Load Balancer","kind":kind,"instances":instances},
        *extra,
    ]})
    if speech:
        c.begin(79);c.receive(VoiceEvent(79,"ready"))
    return c


class SymbolicChain(unittest.TestCase):
    def test_exact_four_rows_bind_real_nonordinal_id_both_channels_and_directions(self):
        for speech in (False,True):
            for src,ops,path in (
                (SOURCE,WIRE,(("n7","n8"),("n8","n9"))),
                (RECEIVE,MIDDLE,(("n8","n7"),("n7","n9"))),
            ):
                with self.subTest(speech=speech,src=src):
                    c=fixture(speech);before=snap(c.board)
                    text="  "+src+"  "
                    with patch.object(architecture,"_chain_witness",side_effect=AssertionError("pre-model interpretation")):
                        req=send(c,text)
                        system,user=wire.messages(req)
                        self.assertEqual(user,text)
                        self.assertEqual(json.loads(req.frozen_context)["visible_labels"],["CPU","Load Balancer"])
                        self.assertEqual(wire.response_schema(req),TRANSACTION_SCHEMA)
                        self.assertIn("@N (visible_labels position, 1-based)",system)
                    with patch.object(Board,"stage",autospec=True,side_effect=Board.stage) as stage:
                        self.assertFalse(c.model_result(req,reply(*ops)))
                        p=c.reviewable_proposal()
                        self.assertIsNotNone(p)
                        self.assertEqual(c.board.nodes["n7"]["label"],"Load Balancer")
                        self.assertNotIn("@2",str(p.rows))
                        self.assertEqual(stage.call_count,0)
                        self.assertFalse(c.approve_proposal(p))  # not yet seen
                        c.proposal_presented(p)
                        self.assertTrue(c.approve_proposal(p));self.assertEqual(stage.call_count,1)
                        self.assertEqual(snap(c.board),before)
                        token=c.staged[0]
                        self.assertFalse(c.ack((-1,-1)))
                        self.assertTrue(c.ack(token));self.assertFalse(c.ack(token))
                        self.assertEqual(tuple((e["from"],e["to"]) for e in c.board.edges.values()),path)
                        self.assertEqual(len(c.board.history),len(before[4])+1)
                    self.assertTrue(c.undo_from_ui());self.assertTrue(c.ack(c.staged[0]))
                    self.assertEqual(c.board.snapshot(),dict(before[0],revision=before[3]+2))

    def test_wrong_kind_ambiguous_slot_and_stale_identity_fail_closed(self):
        dup=({"op":"add","id":"n8","label":"load  balancer","kind":"box"},)
        edge=({"op":"connect","id":"e1","from":"n1","to":"n7","label":"LOAD BALANCER"},)
        for kw in ({"kind":"circle"},{"instances":3},{"extra":dup},{"extra":edge}):
            with self.subTest(kw=kw):
                c=fixture(**kw);before=snap(c.board);r=send(c,SOURCE)
                self.assertFalse(c.model_result(r,reply(*WIRE)))
                self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
                self.assertEqual(snap(c.board),before)
        for field,value in (("document","different"),("revision",19),("session",5),
                            ("turn",28),("selection_generation",2)):
            c=fixture();r=send(c,SOURCE)
            with self.assertRaises(Rejected):
                wire.resolve_response(r,reply(*WIRE),c.board,replace(r.binding,**{field:value}))
        for action in ("document","selection","draft","stop","new-final","expiry"):
            with self.subTest(action=action):
                c=fixture(action=="new-final");r=send(c,SOURCE);before=snap(c.board)
                if action=="document":c.board=deepcopy(c.board)
                if action=="selection":self.assertTrue(c.select("n7"))
                if action=="draft":c.description_draft_started()
                if action=="stop":c.cancel()
                if action=="new-final":c.receive(VoiceEvent(c.session,"final",2,"A new turn."))
                if action=="expiry":c.clock=lambda:5.
                self.assertFalse(c.model_result(r,reply(*WIRE)))
                self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
                self.assertEqual(snap(c.board),before)

    def test_valid_but_wrong_handle_and_mutated_frozen_order_are_rejected(self):
        c=fixture(extra=({"op":"add","id":"n8","label":"RAM","kind":"box"},))
        r=send(c,SOURCE);before=snap(c.board)
        # The wrong handle has a valid unique eligible box and canonical route.
        wrong=reply("BOX Event Bus","BOX Cache","CONNECT @3 -> $1","CONNECT $1 -> $2")
        candidate=wire.resolve_response(r,wrong,c.board,r.binding)
        self.assertEqual(candidate.document["ops"][2]["from"],"n8")
        self.assertFalse(c.model_result(r,wrong))
        self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
        self.assertEqual(snap(c.board),before)
        c=fixture();r=send(c,SOURCE)
        altered=replace(r,frozen_context='{"visible_labels":["Load Balancer","CPU"]}')
        with self.assertRaises(Rejected):
            wire.resolve_response(altered,reply(*WIRE),c.board,r.binding)

    def test_no_literal_or_partial_chain_fallback_and_no_invented_operations(self):
        negatives=(
            (SOURCE,LITERAL),
            (SOURCE,("BOX Event Bus","BOX Cache","CONNECT Load Balancer -> $1","CONNECT $1 -> $2")),
            (SOURCE,WIRE[:3]),
            (SOURCE,("BOX Event Bus","CONNECT Load Balancer -> $1")),
            (SOURCE,("CONNECT Load Balancer -> @2","CONNECT @2 -> $2")),
            (SOURCE,(*WIRE[:2],"CONNECT @0 -> $1",WIRE[3])),
            (SOURCE,(*WIRE[:2],"CONNECT @02 -> $1",WIRE[3])),
            (SOURCE,(*WIRE[:2],"CONNECT @3 -> $1",WIRE[3])),
            (SOURCE,(*WIRE[:2],"CONNECT @1 -> $1",WIRE[3])),
            (SOURCE,(*WIRE[:2],"CONNECT @2 -> $2","CONNECT $2 -> $1")),
            (SOURCE,(*WIRE[:2],"CONNECT @2 -> $1","CONNECT $1 -> @2")),
            (SOURCE,(*WIRE[:2],"CONNECT @2 -> $1 : caption",WIRE[3])),
            (SOURCE,("BOX @",*WIRE[1:])),
            (SOURCE,("BOX event bus",*WIRE[1:])),
            (SOURCE,("BOX Inventory Service",*WIRE[1:])),
            (SOURCE,("BOX Cache","BOX Event Bus","CONNECT $1 -> $2","CONNECT $2 -> @2")),
            (SOURCE,("STACK Event Bus",*WIRE[1:])),
            (SOURCE,(*WIRE,"BOX RAM")),
            (SOURCE+" Delete the board.",WIRE),
            (SOURCE.replace("forwards requests","might forward requests"),WIRE),
            ("Someone said "+SOURCE,WIRE),
        )
        for text,ops in negatives:
            with self.subTest(text=text,ops=ops):
                c=fixture();before=snap(c.board);r=send(c,text)
                with patch.object(Board,"stage",autospec=True,side_effect=Board.stage) as stage:
                    self.assertFalse(c.model_result(r,reply(*ops)))
                    self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
                    self.assertEqual(stage.call_count,0)
                self.assertEqual(snap(c.board),before)

    def test_single_link_literal_path_unchanged_and_passive_commands_have_no_stage_or_preview(self):
        c=fixture()
        one=send(c,"Load Balancer sends requests to Cache.")
        self.assertFalse(c.model_result(one,reply("BOX Cache","CONNECT Load Balancer -> $1")))
        p=c.reviewable_proposal()
        self.assertIsNotNone(p)
        self.assertEqual(p.rows[-1],"Arrow: Load Balancer → Cache")
        self.assertIsNone(c.staged)
        c=fixture();one=send(c,"Load Balancer sends requests to Cache.")
        self.assertFalse(c.model_result(one,reply("BOX Cache","CONNECT @2 -> $1")))
        self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
        for packet in (WIRE,LITERAL):
            c=fixture();c.set_architecture(False);before=snap(c.board)
            r=send(c,SOURCE)
            self.assertFalse(c.model_result(r,reply(*packet)))
            self.assertIsNone(c.reviewable_proposal());self.assertIsNone(c.staged)
            self.assertEqual(snap(c.board),before)

    def test_repair_is_bound_data_new_gemma_only_and_never_past_old_cap(self):
        c=fixture();clock=[1.];c.clock=lambda:clock[0];before=snap(c.board)
        r=send(c,SOURCE)
        clock[0]=2.7; self.assertFalse(c.model_result(r,reply(*LITERAL)));q=c.take_model_retry()
        self.assertIsNotNone(q);self.assertEqual(q.binding,r.binding);self.assertEqual(q.board_key,r.board_key)
        system,data=wire.messages(q)
        self.assertIn("Repair chain-handle",system);self.assertNotIn(reply(*LITERAL),system)
        self.assertEqual(json.loads(data),{"transcript":SOURCE,"repair":{
            "attempt":2,"error":{"code":"chain-handle","operation":3},"previous_response":reply(*LITERAL)}})
        clock[0]=4.4;self.assertFalse(c.model_result(q,reply(*LITERAL)));third=c.take_model_retry()
        self.assertEqual(third.attempt,3);clock[0]=5.
        self.assertFalse(c.model_result(third,reply(*WIRE)))
        self.assertIsNone(c.take_model_retry());self.assertIsNone(c.reviewable_proposal())
        self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
        self.assertLessEqual(len(architecture.SYSTEM.encode()),1234)
        self.assertLessEqual(len(wire._DESCRIBE_CHAIN_HANDLE_REPAIR.encode()),131)
