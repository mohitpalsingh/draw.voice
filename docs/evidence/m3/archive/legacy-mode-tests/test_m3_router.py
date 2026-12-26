"""Public per-feature integration checks. Synthetic finals only, no private input/model."""
import unittest
from copy import deepcopy
from drawvoice.board import Board
from drawvoice.baseline import classify, RuleReason
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


LINK = "Please link RAM to CPU"
RAW = '{"v":1,"status":"proposal","ops":[{"op":"connect","from":"n1","to":"n2"}]}'
REV = '{"v":1,"status":"proposal","ops":[{"op":"connect","from":"n2","to":"n1"}]}'


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.now = 1.
        self.c = Controller(clock=lambda: self.now)
        self.request("Draw a box labeled RAM")
        self.request("Draw a box labeled CPU")
        self.c.select("n1")

    def request(self, text, *, ready=True, mode="preview", ack=True):
        self.c.submit(text)
        req = self.c.route(self.c.advance(), mode=mode, worker_ready=ready)
        if req is None and ack and self.c.staged:
            self.assertTrue(self.c.ack(self.c.staged[0]))
        return req

    def final(self, session, turn, text):
        self.c.receive(VoiceEvent(session, "final", turn, text))
        return self.c.route(self.c.advance(), mode="preview", worker_ready=True)

    def fingerprint(self):
        b = self.c.board
        return deepcopy((b.snapshot(), b.next_ids, b.history, b.redo_history, self.c.selected))

    def test_retractions_hedges_and_quoted_positives(self):
        before = self.fingerprint()
        for suffix in ("actually no","maybe later","I changed my mind","take that back",
                       "on second thought","only joking","don't add it"):
            with self.subTest(suffix=suffix):
                self.assertIsNone(self.request("Draw a box labeled Cache "+suffix))
                self.assertEqual(self.c.route_reason, RuleReason.SAFETY.value)
                self.assertEqual(self.fingerprint(), before)
        self.assertIsNone(self.request('Draw a box labeled "maybe later, actually no"'))
        self.assertEqual(self.c.board.nodes["n3"]["label"],"maybe later, actually no")

    def test_polite_preface_must_not_turn_placement_into_a_label(self):
        self.request("Draw a box labeled Gateway")
        before = self.fingerprint()
        cases = (
            "Could you draw a box labeled Store directly above Gateway?",
            "Please draw a box labeled Archive west of Gateway",
            "Can you add a box called Relay at the far right of Gateway?",
            "Please draw an arrow to a box labeled Store directly above Gateway",
            "Can you draw a box labeled Rabbit MQ write of Gateway?",
            'Could you draw a box labeled "Store" west of Gateway?',
            "Could you put three requests to the right of Gateway and connect them to CPU?",
        )
        for command in cases:
            with self.subTest(command=command):
                self.assertIsNone(self.request(command))
                self.assertEqual(self.fingerprint(), before)
        self.request('Could you draw a box labeled "Store directly" above Gateway?')
        b = self.c.board
        self.assertEqual(b.nodes["n4"]["label"], "Store directly")
        self.assertGreater(b.nodes["n4"]["y"], b.nodes["n3"]["y"])
        self.request("Draw a box labeled L2 Cache")
        self.assertEqual(b.nodes["n5"]["label"], "L2 Cache")

    def test_unqualified_spatial_words_do_not_become_labels_in_legacy_imperatives(self):
        self.request("Draw a box labeled Gateway")
        before = self.fingerprint()
        cases = (
            "Draw a circle called Relay northeast of Gateway",
            "Draw a box named Audit across from Gateway",
            "Draw a box labeled Intake two cells east of Gateway",
            "Draw a box labeled Bridge to the south west of Gateway",
            "Draw a box labeled Ledger directly above Gateway",
            "Draw a box labeled Ingest two grid squares below Gateway",
            "Draw a box labeled Writer on the far right of Gateway",
            "Draw an arrow to a box labeled Cache immediately above Gateway",
            "Draw a box labeled Relay then draw a circle called Audit diagonally from Gateway",
        )
        for command in cases:
            with self.subTest(command=command):
                self.assertIsNone(self.request(command))
                self.assertEqual(self.c.route_reason, RuleReason.UNCERTAIN.value)
                self.assertEqual(self.fingerprint(), before)
        self.request("Draw a box labeled North Gate")
        self.request("Draw a circle called West Coast")
        self.request('Draw a box labeled "West of Gateway"')
        self.request('Draw a box labeled "Store directly" above Gateway')
        self.request('Draw a box labeled Build Queue below CPU')
        nodes=self.c.board.nodes
        self.assertEqual([nodes[i]["label"] for i in ("n4","n5","n6","n7","n8")],
                         ["North Gate","West Coast","West of Gateway","Store directly","Build Queue"])
        self.assertGreater(nodes["n7"]["y"],nodes["n3"]["y"])
        self.assertLess(nodes["n8"]["y"],nodes["n2"]["y"])

    def test_qualified_text_type_is_not_part_of_the_label(self):
        self.request("Create a text node named Intake.")
        self.assertEqual((self.c.board.nodes["n3"]["kind"], self.c.board.nodes["n3"]["label"]),
                         ("text", "Intake"))
        self.request('Create a text labeled "node named Intake".')
        self.assertEqual(self.c.board.nodes["n4"]["label"],"node named Intake")

    def test_direct_compound_ref_scope_atomic_undo_and_return_edges(self):
        self.assertIsNone(self.request("Draw a box labeled Kafka then connect it to CPU", ack=False))
        self.assertFalse(self.c.board.edges)
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual(self.c.board.edges["e1"]["from"],"n3")
        self.assertEqual(self.c.board.edges["e1"]["to"],"n2")
        self.assertEqual(self.c.board.revision,3)
        self.request("undo"); self.assertEqual(set(self.c.board.nodes),{"n1","n2"})
        self.assertFalse(self.c.board.edges)
        self.request("Can you connect RAM to CPU?")
        self.request("Connect CPU back to RAM")
        self.assertEqual([(e["from"],e["to"]) for e in self.c.board.edges.values()],
                         [("n1","n2"),("n2","n1")])

    def test_ambiguous_replies_stay_local_and_bind_exact_choice(self):
        self.request("Add a box labeled RAM")
        self.assertIsNone(self.request("connect RAM to CPU"))
        self.assertEqual(self.c.choice_ids,("n1","n3"))
        self.assertIsNone(self.request("the second one"))
        self.assertEqual(self.c.board.edges["e1"]["from"],"n3")
        before=self.fingerprint()
        self.assertIsNone(self.request("the second one"))
        self.assertEqual(self.fingerprint(),before)

    def test_partial_never_routes_and_ptt_choice_resume_does_not_need_magic_phrase(self):
        self.request("Add a box labeled RAM")
        self.c.begin(9)
        self.c.receive(VoiceEvent(9,"partial",1,LINK))
        self.assertIsNone(self.c.route(self.c.advance(), mode="preview", worker_ready=True))
        self.final(9,1,"connect RAM to CPU")
        self.c.end_capture(9)
        self.assertTrue(self.c.can_continue_choice)
        self.c.begin(10,continue_choice=True)
        self.assertEqual(self.c.choice_ids,("n1","n3"))
        self.final(10,1,"the second one")
        self.assertTrue(self.c.ack(self.c.staged[0]))
        self.assertEqual(self.c.board.edges["e1"]["from"],"n3")
        self.final(10,2,"delete RAM")
        self.c.end_capture(10)
        self.assertFalse(self.c.can_continue_choice)

    def test_typed_negative_categories_are_not_model_invocations(self):
        expected={"connect RAM and CPU":RuleReason.UNCERTAIN,
                  "Please place a circle right of Missing":RuleReason.MISSING_TARGET,
                  "Please place a circle right of RAM and rotate it":RuleReason.SAFETY,
                  "Please put a circle and connect RAM and CPU":RuleReason.UNCERTAIN,
                  "Please link Missing to CPU":RuleReason.MISSING_TARGET,
                  "Let's discuss shapes":RuleReason.UNCERTAIN,
                  "please clear the canvas":RuleReason.SAFETY,
                  "put a box here then export it":RuleReason.INVALID,
                  "draw an arrow between RAM and CPU":RuleReason.UNCERTAIN,
                  "draw 99 stacked boxes labeled Cache":RuleReason.INVALID}
        before=self.fingerprint()
        for txt, reason in expected.items():
            with self.subTest(txt=txt):
                self.assertIsNone(self.request(txt))
                self.assertEqual(self.c.route_reason,reason.value)
                self.assertEqual(self.fingerprint(),before)

    def test_public_goal_exact_ops_and_missing_or_duplicate_target(self):
        cmd="Could you put three workers to the right of Gateway and connect them to Redis?"
        self.assertIsNone(self.request(cmd)); self.assertEqual(self.c.route_reason,"missing_target")
        self.request("Draw a box labeled Gateway"); self.request("Draw a box labeled Redis")
        self.request("Draw a box labeled Redis")
        before=self.fingerprint()
        self.request(cmd)
        self.assertEqual(self.c.choice_ids,("n4","n5")); self.assertEqual(self.fingerprint(),before)
        self.request("the second one")
        b=self.c.board
        self.assertEqual((b.nodes["n6"]["label"],b.nodes["n6"]["instances"]),("Workers",3))
        self.assertGreater(b.nodes["n6"]["x"],b.nodes["n3"]["x"])
        self.assertEqual([(e["from"],e["to"]) for e in b.edges.values()],[("n6","n5")])
        self.assertEqual(b.revision,6)
        self.request("undo"); self.assertNotIn("n6",b.nodes); self.assertFalse(b.edges)

    def test_status_loading_disabled_crashed_busy_never_delays_directs(self):
        self.assertIsNone(self.request(LINK, mode="rules"))
        self.assertIsNone(self.request(LINK, ready=False))
        req=self.request(LINK); self.assertIsNotNone(req); self.assertIsNone(self.c.active)
        self.assertFalse(self.c.model_result(req,error="test worker crashed"))
        req=self.request(LINK)
        self.assertIsNone(self.request("connect RAM to CPU",ready=False))
        self.assertEqual(len(self.c.board.edges),1)
        self.assertFalse(self.c.model_result(req,RAW))
        self.assertFalse(self.c.proposal)
        req=self.request(LINK)
        self.now+=1.
        self.assertTrue(self.c.expire_model())
        self.assertFalse(self.c.model_result(req,RAW))
        self.request("color RAM green"); self.assertEqual(self.c.board.nodes["n1"]["color"],"green")

    def test_shadow_does_not_offer_or_publish(self):
        before=self.fingerprint()
        r=self.request(LINK,mode="shadow"); self.assertIsNotNone(r)
        self.assertFalse(self.c.model_result(r,RAW))
        self.assertEqual(self.c.shadow_status,"proposal")
        self.assertFalse(self.c.proposal)
        self.assertFalse(self.c.apply_proposal())
        self.assertEqual(self.fingerprint(),before)

    def test_preview_waits_for_apply_and_one_ack_and_undo(self):
        before=self.fingerprint()
        r=self.request(LINK)
        self.assertTrue(self.c.model_result(r,RAW))
        self.assertTrue(self.c.proposal_summary)
        self.assertEqual(self.fingerprint(),before)
        self.assertTrue(self.c.apply_proposal()); t=self.c.staged[0]
        self.assertFalse(self.c.apply_proposal()); self.assertEqual(self.fingerprint(),before)
        self.assertTrue(self.c.ack(t)); self.assertFalse(self.c.ack(t))
        self.assertEqual(len(self.c.board.edges),1); self.assertEqual(len(self.c.board.history),3)
        self.request("undo"); self.assertFalse(self.c.board.edges)
        self.request("redo"); self.assertEqual(self.c.board.edges["e1"]["from"],"n1")

    def test_text_or_voice_cannot_preauthorize_or_bypass_the_proposal_button(self):
        r=self.request(LINK)
        self.assertFalse(self.c.submit("apply"))
        self.assertTrue(self.c.model_result(r,RAW))
        self.assertIsNone(self.c.advance()); self.assertFalse(self.c.staged)
        old=self.c.proposal
        self.assertFalse(self.c.submit("apply",source="voice",turn=7))
        self.assertIsNone(self.c.advance()); self.assertFalse(self.c.staged)
        self.c.cancel_proposal()
        r=self.request(LINK)
        self.assertTrue(self.c.model_result(r,RAW))
        self.assertFalse(self.c.apply_proposal(old))
        self.assertIsNot(self.c.proposal,old)
        self.assertTrue(self.c.apply_proposal(self.c.proposal))

    def test_stale_selection_aba_document_identity_and_newer_text(self):
        for invalidate in ("selection", "document", "newer", "stop", "replace"):
            with self.subTest(invalidate=invalidate):
                r=self.request(LINK)
                if invalidate=="selection": self.c.select("n2"); self.c.select("n1")
                elif invalidate=="document": self.c.board=deepcopy(self.c.board)
                elif invalidate=="newer": self.request("I see")
                elif invalidate=="stop": self.c.cancel()
                else:
                    candidate=self.c.board.stage_drag("n1",0,2)
                    self.assertTrue(self.c.stage_host(candidate,replacing=True))
                    self.assertTrue(self.c.ack(self.c.staged[0]))
                self.assertFalse(self.c.model_result(r,RAW)); self.assertFalse(self.c.proposal)

    def test_rejected_or_cancelled_preview_and_frame_failures_are_harmless(self):
        before=self.fingerprint()
        r=self.request(LINK); self.assertFalse(self.c.model_result(r, REV))
        for action in ("cancel","select","frame failure","newer-before-ack"):
            with self.subTest(action=action):
                r=self.request(LINK); self.assertTrue(self.c.model_result(r, RAW))
                if action=="cancel": self.request("cancel")
                elif action=="select": self.c.select("n2"); self.c.select("n1")
                else:
                    self.c.apply_proposal(); t=self.c.staged[0]
                    if action=="frame failure": self.assertFalse(self.c.ack(t,error="fixture frame failed"))
                    else: self.request("I see"); self.assertFalse(self.c.ack(t))
                self.assertIsNone(self.c.proposal); self.assertEqual(self.fingerprint(),before)

    def test_direct_frame_validation_failure_cannot_fall_back(self):
        before=self.fingerprint()
        self.request("connect RAM to RAM")
        self.assertEqual(self.c.route_reason,"direct")
        self.assertIsNone(self.c.staged); self.assertEqual(self.fingerprint(),before)


if __name__=="__main__":
    unittest.main()
