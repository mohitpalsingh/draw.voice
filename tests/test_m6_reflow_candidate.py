"""Headless host re-layout safety tests. No model, window, microphone or private data."""
from dataclasses import replace
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase
from unittest.mock import patch
import json
from drawvoice.board import Board,LayoutRejected,Rejected
from drawvoice.controller import Controller
from drawvoice.geometry import build_geometry
from drawvoice.persistence import load_board,save_board
from drawvoice.reflow import Move,propose_reflow,stage_reflow
from m6_support.scoring import score_snapshot


def seeded():
    board=Board()
    board.apply({"revision":0,"ops":[{"op":"add","id":"n1","kind":"box","label":"CPU"},
              {"op":"add","id":"n2","kind":"box","label":"RAM"},
              {"op":"add","id":"n3","kind":"box","label":"GPU","anchor":"n1","direction":"up"}]})
    return board


def link(board):
    return {"revision":board.revision,"ops":[{"op":"connect","id":"e1","from":"n1","to":"n2","label":"Arrow","heads":"end"}]}


class HostReflow(TestCase):
    def _review(self,lease=None,clock=lambda:0.):
        c=Controller(clock=clock);c.board=seeded()
        c.submit("Connect CPU to RAM.")
        r=c.route(c.advance(),worker_ready=True)
        if lease is not None:
            self.assertTrue(c.bind_worker_request(r,lease))
        with patch.object(Board,"validate_transaction",side_effect=LayoutRejected("synthetic failed original route")):
            c.model_result(r,json.dumps({"v":"plan","ops":["CONNECT CPU -> RAM"]}))
        p=c.reviewable_proposal()
        self.assertIsNotNone(p);self.assertIsNotNone(p.reflow)
        c.proposal_presented(p)
        return c,p

    def test_exact_reflow_stage_commitment_rejects_tampering_before_frame_or_ack(self):
        def manual(candidate):candidate.nodes["n3"]["x"]+=.125
        def allocator(candidate):candidate.next_ids["n"]+=1
        def labels(candidate):candidate.next_labels["Arrow"]+=1
        def auto(candidate):candidate.auto_nodes=candidate.auto_nodes-{"n1"}
        def history(candidate):candidate.history[0]["revision"]+=1
        def redo(candidate):
            candidate.redo_history.append(candidate.snapshot())
            candidate.position_redo.append(candidate.auto_nodes)
        def position_history(candidate):candidate.position_history[-1]=frozenset()
        def position_redo(candidate):candidate.position_redo.append(frozenset())
        def geometry(candidate):
            candidate._reviewed_reflow_geometry=replace(candidate._reviewed_reflow_geometry,scale=.5)
        def missing_geometry(candidate):del candidate._reviewed_reflow_geometry
        def reorder(candidate):candidate.nodes=dict(reversed(tuple(candidate.nodes.items())))
        for mutate in (manual,allocator,labels,auto,history,redo,position_history,position_redo,geometry,missing_geometry,reorder):
            for after_preflight in (False,True):
                with self.subTest(mutation=mutate.__name__,after_preflight=after_preflight):
                    c,p=self._review();before=c.board.snapshot();base_history=deepcopy(c.board.history)
                    self.assertTrue(c.approve_proposal(p))
                    token,candidate,_=c.staged
                    if after_preflight:self.assertTrue(c.preflight_frame(token))
                    mutate(candidate)
                    if after_preflight:self.assertFalse(c.ack(token))
                    else:self.assertFalse(c.preflight_frame(token))
                    self.assertFalse(c.ack(token))
                    self.assertEqual(c.board.snapshot(),before)
                    self.assertEqual(c.board.history,base_history)
                    self.assertIsNone(c.staged)

    def test_exact_reflow_stage_rejects_replaced_candidate_identity(self):
        c,p=self._review();before=c.board.snapshot()
        self.assertTrue(c.approve_proposal(p))
        token,candidate,message=c.staged
        clone=deepcopy(candidate);clone._staged_by=(c.board,c.board.revision)
        c.staged=(token,clone,message)
        self.assertFalse(c.preflight_frame(token))
        self.assertEqual(c.board.snapshot(),before)

    def test_reflow_base_ledger_stale_before_click_refuses_even_unchanged_graph(self):
        c,p=self._review();before=c.board.snapshot()
        c.board.history[0]["revision"]+=1
        self.assertFalse(c.approve_proposal(p))
        self.assertEqual(c.board.snapshot(),before)
        self.assertIsNone(c.staged)

    def test_final_worker_fenced_ack_rechecks_exact_target_inside_publish(self):
        class Lease:
            def worker_current(self):return True
            def publish(self,callback):
                c.staged[1].nodes["n3"]["x"]+=.125
                return callback()
        c,p=self._review(Lease());before=c.board.snapshot();base_history=deepcopy(c.board.history)
        self.assertTrue(c.approve_proposal(p));token=c.staged[0]
        self.assertTrue(c.preflight_frame(token))
        self.assertFalse(c.ack(token))
        self.assertEqual(c.board.snapshot(),before)
        self.assertEqual(c.board.history,base_history)
        self.assertIsNone(c.staged)

    def test_final_worker_publish_deadline_is_rechecked_without_reentry(self):
        for reflow in (False,True):
            for expired in (False,True):
                with self.subTest(reflow=reflow,expired=expired):
                    now=[0.];inside=[False];expiry=[None]
                    class Lease:
                        def worker_current(self):
                            # The actual planner/guard locks are non-reentrant.
                            if inside[0]:raise AssertionError("worker lease reentered final publish")
                            return True
                        def publish(self,callback):
                            now[0]=expiry[0] if expired else expiry[0]-.001
                            inside[0]=True
                            try:return callback()
                            finally:inside[0]=False
                    lease=Lease()
                    if reflow:
                        c,p=self._review(lease,lambda:now[0])
                        self.assertTrue(c.approve_proposal(p))
                        expiry[0]=p.expires
                    else:
                        c=Controller(clock=lambda:now[0])
                        c.submit("Draw a box named CPU.")
                        request=c.route(c.advance(),worker_ready=True)
                        self.assertTrue(c.bind_worker_request(request,lease))
                        self.assertTrue(c.model_result(request,json.dumps({"v":"plan","ops":["BOX CPU"]})))
                        expiry[0]=c._model_stage.turn_deadline
                    token=c.staged[0];before=c.board.snapshot();history=deepcopy(c.board.history)
                    self.assertTrue(c.preflight_frame(token))
                    self.assertEqual(c.ack(token),not expired)
                    if expired:
                        self.assertEqual(c.board.snapshot(),before)
                        self.assertEqual(c.board.history,history)
                        self.assertEqual(c.last_diagnostic.reason,"frame-expired")
                    else:
                        self.assertEqual(c.board.revision,before["revision"]+1)
                    self.assertIsNone(c.staged)

    def test_manual_anchor_provenance_persists_undo_redo_and_legacy_open(self):
        b=seeded();self.assertEqual(b.auto_nodes,frozenset({"n1","n2"}))
        before=b.snapshot(); candidate=b.stage_drag("n1",-1.5,0.)
        self.assertIsNotNone(candidate);b.ack(candidate)
        self.assertEqual(b.auto_nodes,frozenset({"n2"}))
        self.assertTrue(b.undo());self.assertEqual(b.auto_nodes,frozenset({"n1","n2"}))
        self.assertEqual(b.nodes,before["nodes"])
        self.assertTrue(b.redo());self.assertEqual(b.auto_nodes,frozenset({"n2"}))
        with TemporaryDirectory() as folder:
            path=Path(folder)/"test.drawvoice.json"
            save_board(path,b);doc=json.loads(path.read_text())
            self.assertEqual(doc["version"],4);self.assertEqual(doc["auto_nodes"],["n2"])
            opened=load_board(path);self.assertEqual(opened.auto_nodes,b.auto_nodes)
            self.assertEqual(opened.snapshot(),b.snapshot())
            with self.subTest("malformed provenance"):
                bad={**doc,"auto_nodes":["n2","n99"]}
                path.write_text(json.dumps(bad))
                with self.assertRaises(Rejected):load_board(path)
            doc.pop("auto_nodes");doc["version"]=3
            path.write_text(json.dumps(doc))
            legacy=load_board(path);self.assertEqual(legacy.auto_nodes,frozenset())
            opened_candidate=b.stage_open(legacy);b.ack(opened_candidate)
            self.assertEqual(b.auto_nodes,frozenset());self.assertEqual(b.position_history,[])

    def test_host_plan_is_atomic_anchored_and_exactly_visible(self):
        b=seeded();before=b.snapshot();prior_auto=b.auto_nodes;doc=link(b)
        plan=propose_reflow(b,doc,deadline=monotonic()+2.0)
        self.assertIsNotNone(plan);self.assertEqual(b.snapshot(),before)
        self.assertNotIn("n3",{m.ident for m in plan.moves})
        self.assertEqual(len(plan.rows),len(plan.moves))
        self.assertTrue(all(m.ident in prior_auto and m.label==b.nodes[m.ident]["label"]
                            and row.startswith(m.label+"  ") and not row.startswith(m.ident+"  ") and "→" in row
                            for m,row in zip(plan.moves,plan.rows)))
        after=stage_reflow(b,doc,plan,deadline=monotonic()+2.)
        self.assertEqual(after.nodes["n3"],before["nodes"]["n3"])
        self.assertEqual(after.revision,b.revision+1)
        self.assertEqual(after.history,b.history+[before])
        self.assertEqual(after.position_history,b.position_history+[prior_auto])
        self.assertEqual(after.auto_nodes,prior_auto)
        self.assertEqual(set(after.edges),{"e1"})
        self.assertEqual(plan.geometry.drawing(),build_geometry(after))
        self.assertEqual(b.snapshot(),before)
        b.ack(after);final=b.snapshot()
        self.assertTrue(b.undo());self.assertEqual(b.nodes,before["nodes"]);self.assertEqual(b.edges,before["edges"])
        self.assertEqual(b.auto_nodes,prior_auto)
        self.assertTrue(b.redo());self.assertEqual(b.nodes,final["nodes"]);self.assertEqual(b.edges,final["edges"])

    def test_plan_tamper_manual_target_and_stale_graph_refused(self):
        b=seeded();doc=link(b);before=b.snapshot()
        plan=propose_reflow(b,doc,deadline=monotonic()+2.)
        self.assertIsNotNone(plan)
        old=(b.nodes["n3"]["x"],b.nodes["n3"]["y"])
        for bad in (replace(plan,moves=plan.moves+(Move("n3","GPU",old,(-2.,2.)),)),
                    replace(plan,moves=(replace(plan.moves[0],label="Wrong"),)+plan.moves[1:]),
                    replace(plan,target_sha="0"*64),
                    replace(plan,document_sha="0"*64),
                    replace(plan,moves=plan.moves[:-1])):
            with self.assertRaises(Rejected):stage_reflow(b,doc,bad)
            self.assertEqual(b.snapshot(),before)
        candidate=b.stage_drag("n1",-1.5,0.);b.ack(candidate)
        with self.assertRaises(Rejected):stage_reflow(b,doc,plan)

    def test_duplicate_assigned_labels_can_never_appear_as_movable_ids(self):
        b=seeded()
        b.apply({"revision":b.revision,"ops":[{"op":"label","id":"n2","value":"CPU"}]})
        before=b.snapshot();doc=link(b)
        self.assertIsNone(propose_reflow(b,doc,deadline=monotonic()+2.))
        self.assertEqual(b.snapshot(),before)

    def test_canonically_equivalent_labels_are_ambiguous_not_rewritten(self):
        b=Board()
        labels=("CPU","RAM","Café","Cafe\u0301")
        b.apply({"revision":0,"ops":[{"op":"add","id":f"n{i}","kind":"box","label":name}
                                    for i,name in enumerate(labels,1)]})
        before=b.snapshot()
        self.assertIsNone(propose_reflow(b,link(b),deadline=monotonic()+2.))
        self.assertEqual(b.snapshot(),before)
        # Unique decomposed text stays exactly as assigned; the veto only
        # compares canonical-equivalent handles, it does not rename nodes.
        b.apply({"revision":b.revision,"ops":[{"op":"label","id":"n3","value":"Compiler"}]})
        plan=propose_reflow(b,link(b),deadline=monotonic()+2.)
        self.assertIsNotNone(plan)
        moved=next(m for m in plan.moves if m.ident=="n4")
        self.assertEqual(moved.label,"Cafe\u0301")
        self.assertTrue(moved.row().startswith("Cafe\u0301  "))

    def test_stale_controller_approval_and_time_budget_cannot_move_board(self):
        c=Controller(clock=monotonic); c.board=seeded()
        before=c.board.snapshot();auto=c.board.auto_nodes
        c.submit("Connect CPU to RAM.")
        r=c.route(c.advance(),worker_ready=True)
        with patch.object(Board,"validate_transaction",side_effect=LayoutRejected("synthetic failed original route")):
            c.model_result(r,json.dumps({"v":"plan","ops":["CONNECT CPU -> RAM"]}))
        p=c.reviewable_proposal()
        self.assertIsNotNone(p);self.assertIsNotNone(p.reflow)
        self.assertEqual(c.board.snapshot(),before)
        c.proposal_presented(p); c.description_draft_started()
        self.assertFalse(c.approve_proposal(p))
        self.assertEqual(c.board.snapshot(),before);self.assertEqual(c.board.auto_nodes,auto)
        self.assertIsNone(c.staged)
        self.assertIsNone(propose_reflow(c.board,link(c.board),deadline=monotonic()-.001))
        self.assertEqual(c.board.snapshot(),before)

    def test_model_deadline_remains_2s_and_first_host_paint_is_bounded_by_4s(self):
        for case in ("late-model","timely-host","late-first-paint","cancel-during-search","expired-search"):
            with self.subTest(case=case):
                now=[0.]
                c=Controller(clock=lambda:now[0]);c.board=seeded()
                before=c.board.snapshot();auto=c.board.auto_nodes
                c.submit("Connect CPU to RAM.")
                r=c.route(c.advance(),worker_ready=True)
                now[0]=2.001 if case=="late-model" else 1.5
                def failed_original(*args,**kwargs):
                    now[0]=2.4  # host-only routing, model reply already in time
                    raise LayoutRejected("inert original route failed")
                def solve(board,document,*,deadline):
                    p=propose_reflow(board,document,deadline=deadline)
                    self.assertIsNotNone(p)
                    now[0]=4.001 if case=="expired-search" else 3.2
                    if case=="cancel-during-search":c.cancel()
                    return p
                with patch.object(Board,"validate_transaction",side_effect=failed_original) as validate, \
                     patch("drawvoice.reflow.propose_reflow",side_effect=solve) as search:
                    c.model_result(r,json.dumps({"v":"plan","ops":["CONNECT CPU -> RAM"]}))
                if case=="late-model":
                    validate.assert_not_called();search.assert_not_called()
                p=c.reviewable_proposal()
                if case in ("late-model","cancel-during-search","expired-search"):
                    self.assertIsNone(p);self.assertIsNone(c.staged)
                    self.assertIsNone(c.take_model_retry())
                    self.assertEqual(c.board.snapshot(),before);self.assertEqual(c.board.auto_nodes,auto)
                    continue
                self.assertIsNotNone(p);self.assertIsNotNone(p.reflow)
                self.assertEqual(p.inference.deadline,2.)
                self.assertEqual(p.present_by,4.)
                now[0]=4.001 if case=="late-first-paint" else 3.8
                c.proposal_presented(p)
                if case=="late-first-paint":
                    self.assertFalse(c.approve_proposal(p))
                    self.assertEqual(c.board.snapshot(),before);continue
                now[0]=5.0  # human reading time after an in-budget actual paint
                self.assertTrue(c.approve_proposal(p));self.assertEqual(c.board.snapshot(),before)
                self.assertTrue(c.ack(c.staged[0]));self.assertEqual(c.board.revision,before["revision"]+1)
