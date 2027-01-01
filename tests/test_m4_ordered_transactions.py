"""Normal controller path with synthetic finalized input and injected local Gemma replies."""
import ast
import copy
import io
import json
from pathlib import Path
import queue
import threading
from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from drawvoice import npu_worker
from drawvoice.app import ExactLabelEditor, _AttemptAdmission, _runtime_controller, options
from drawvoice.board import Board, Rejected
from drawvoice.model_authority import compile_plan, PlanError
from drawvoice.controller import GEMMA_TIMEOUT_SECONDS, GEMMA_TRANSACTION_SECONDS, UNRECOGNIZED_REQUEST
from drawvoice.gemma_wire import SCHEMA, TRANSACTION_SCHEMA
from drawvoice.planner_contract import messages, response_schema
from drawvoice.voice import VoiceEvent


def answer(*ops, verdict="plan"):
    return json.dumps({"v": verdict, "ops": list(ops)}, ensure_ascii=False)


def state(board):
    return copy.deepcopy((board.snapshot(), board.next_ids, board.next_labels, board.history, board.redo_history))


def open_runtime(names=(), *, speech=False):
    clock = [0.]
    c = _runtime_controller(options([]))
    c.clock = lambda: clock[0]
    if names:
        c.board.apply({"revision":0, "ops":[{"op":"add", "id":f"n{i}",
                  "kind":"box", "label":label} for i,label in enumerate(names,1)]})
    if speech:
        c.begin(73)
        c.receive(VoiceEvent(73,"ready"))
    return c, clock


def request(c,text,seq=1):
    if c.session is not None:
        c.receive(VoiceEvent(c.session,"final",seq,text))
    else:
        assert c.submit(text)
    result=c.route(c.advance(),worker_ready=True)
    assert result is not None
    return result


class OrderedTransactions(unittest.TestCase):
    def assert_denied(self, c, req, raw):
        before = state(c.board)
        with patch.object(Board, "stage", autospec=True, side_effect=Board.stage) as stage:
            self.assertFalse(c.model_result(req, raw))
            stage.assert_not_called()
        self.assertEqual(c.status, UNRECOGNIZED_REQUEST)
        self.assertIsNone(c.staged)
        self.assertIsNone(c.reviewable_proposal())
        self.assertIsNone(c.take_model_retry())
        self.assertEqual(state(c.board), before)

    def structural_candidate(self, c, req, raw):
        self.assert_denied(c, req, raw)
        return c.board.stage(compile_plan(raw, c.board).document)

    def test_normal_launch_or_injected_final_is_verbatim(self):
        for speech in (False,True):
            with self.subTest(speech=speech):
                c,_=open_runtime(speech=speech)
                original="  Create the queue, wire it, and label the connection.  "
                req=request(c,original)
                self.assertTrue(c.whole_turn)
                self.assertEqual(messages(req)[1],original)
                self.assertEqual(req.attempt,1)
                self.assertEqual(response_schema(req),TRANSACTION_SCHEMA)
                self.assertIn("Frozen board data:",messages(req)[0])
                self.assertEqual(c.model_deadline(req),GEMMA_TIMEOUT_SECONDS)

    def test_ordered_eight_operations_one_atomic_ack_and_undo(self):
        c,_=open_runtime(("Source","Sink"))
        before=state(c.board)
        req=request(c,"Build a fanout with two components and name their inputs.")
        candidate = self.structural_candidate(c, req, answer(
            "BOX Queue","STACK Workers","CONNECT Source -> $1",
            "CONNECT $1 -> $2","RENAME $4 : Work items",
            "CONNECT $2 -> Sink","CONNECT Source -> Sink","RENAME $7 : Bypass"))
        self.assertEqual(state(c.board),before)
        self.assertEqual(candidate.nodes["n4"]["instances"],3)
        self.assertEqual(candidate.edges["e2"]["label"],"Work items")
        with self.assertRaises(Rejected):
            Board().ack(candidate)
        self.assertFalse(c.ack((98,98)))
        self.assertEqual(state(c.board),before)
        c.board.ack(candidate)
        with self.assertRaises(Rejected):
            c.board.ack(candidate)
        self.assertEqual(len(c.board.history),len(before[3])+1)
        self.assertTrue(c.undo_from_ui())
        self.assertIsNone(c.advance())
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(dict(c.board.nodes),before[0]["nodes"])
        self.assertEqual(dict(c.board.edges),before[0]["edges"])

    def test_repair_keeps_frozen_board_and_verbatim_draft_but_not_aliases(self):
        c,clock=open_runtime()
        before=state(c.board)
        req=request(c,"  draw Queue and connect it to Worker  ")
        raw=answer("BOX Queue","CONNECT $1 -> $3")
        with patch.object(Board,"stage",autospec=True,side_effect=Board.stage) as staged:
            clock[0]=1.3
            self.assertFalse(c.model_result(req,raw))
            two=c.take_model_retry()
            self.assertFalse(c.take_model_retry())
            self.assertEqual(two.binding,req.binding)
            self.assertEqual(two.board_key,req.board_key)
            self.assertEqual(messages(two)[0],messages(req)[0])
            self.assertNotIn(raw,messages(two)[0])
            self.assertNotEqual(req.request_id,two.request_id)
            d=json.loads(messages(two)[1])
            self.assertEqual(d["transcript"],messages(req)[1])
            self.assertEqual(d["repair"],{"attempt":2,"error":{"code":"forward-alias","operation":2},
                                           "previous_response":raw})
            self.assertEqual(staged.call_count,0)
            self.assertFalse(c.model_result(req,answer("BOX Ghost")))
            clock[0]=2.4
            raw2=answer("CONNECT $1 -> $2")
            self.assertFalse(c.model_result(two,raw2))
            three=c.take_model_retry()
            self.assertEqual(three.attempt,3)
            self.assertEqual(three.frozen_context,req.frozen_context)
            self.assertEqual(c.model_deadline(three), GEMMA_TRANSACTION_SECONDS)
            self.assertEqual(staged.call_count,0)
            self.assertEqual(state(c.board),before)
        candidate = self.structural_candidate(c,three,answer("BOX Queue","BOX Worker","CONNECT $1 -> $2"))
        self.assertEqual(candidate.edges["e1"]["to"], "n2")
        self.assertEqual(state(c.board),before)

    def test_three_total_even_if_each_failure_is_immediate(self):
        c,_=open_runtime()
        initial=state(c.board)
        r=request(c,"Draw an intentional ordered transaction.")
        for i,raw in enumerate((answer(),answer(*["BOX A"]*9),"{malformed"),1):
            self.assertEqual(r.attempt,i)
            self.assertFalse(c.model_result(r,raw))
            self.assertEqual(state(c.board),initial)
            if i<3:
                r=c.take_model_retry()
                self.assertIsNotNone(r)
        self.assertIsNone(c.take_model_retry())
        self.assertIsNone(c.staged)
        self.assertIsNone(c.model_request)
        self.assertEqual(c.status,UNRECOGNIZED_REQUEST)

    def test_p03_observed_named_earlier_nodes_and_aliases_stage_same_ordered_batch(self):
        known_raw = ('{"v":"plan","ops":[\n  "BOX Vapor Intake",\n  "BOX Reply Beacon",'
                     '\n  "CONNECT Vapor Intake -> Reply Beacon : dispatch queue"\n]}')
        alias_raw = answer("BOX Vapor Intake", "BOX Reply Beacon", "CONNECT $1 -> $2 : dispatch queue")
        proposals = []
        for raw in (known_raw, alias_raw):
            c,_ = open_runtime(("Shore Queue", "Margin Exit", "Amber Feed", "Hollow Relay"), speech=True)
            c.board.apply({"revision":1,"ops":[
                {"op":"connect","id":"e1","from":"n2","to":"n1","heads":"end","label":"Original return"},
                {"op":"connect","id":"e2","from":"n3","to":"n4","heads":"end","label":"Original intake"},
            ]})
            before = state(c.board)
            r = request(c,"Draw a box named Vapor Intake and another named Reply Beacon, then connect Vapor Intake to Reply Beacon with an arrow labeled dispatch queue.")
            self.assert_denied(c,r,raw)
            with patch.object(Board,"stage",autospec=True,side_effect=Board.stage) as staged:
                c.board.stage(compile_plan(raw,c.board).document)
                self.assertEqual(staged.call_count,1)
                proposals.append(staged.call_args.args[1]["ops"])
            self.assertIsNone(c.take_model_retry())
            self.assertEqual(state(c.board),before)
            c.cancel()
        self.assertEqual(proposals[0], proposals[1])
        self.assertEqual(proposals[0],[
            {"op":"add","id":"n5","kind":"box","label":"Vapor Intake","instances":1},
            {"op":"add","id":"n6","kind":"box","label":"Reply Beacon","instances":1},
            {"op":"connect","id":"e3","from":"n5","to":"n6","heads":"end","label":"dispatch queue"},
        ])

    def test_earlier_names_use_existing_casefold_lookup_not_fuzzy_or_future_guesses(self):
        c,_ = open_runtime(("Existing Sink",))
        before = state(c.board)
        r = request(c,"Draw a queue and stack, and link your named queue and stack.")
        candidate = self.structural_candidate(c,r,answer("BOX Vapor Intake","STACK Reply Beacon",
            "CONNECT vapor intake -> REPLY BEACON : DiSpAtCh"))
        self.assertEqual(candidate.nodes["n2"]["label"],"Vapor Intake")
        self.assertEqual(candidate.nodes["n3"]["label"],"Reply Beacon")
        self.assertEqual(candidate.edges["e1"]["label"],"DiSpAtCh")
        self.assertEqual(state(c.board),before)
        c.cancel()
        for ops,code,op_index in [
            (("CONNECT New Intake -> Existing Sink","BOX New Intake"),"unknown-reference",1),
            (("BOX New Intake","CONNECT Intake -> Existing Sink"),"unknown-reference",2),
            (("BOX New Intake","CONNECT New Intake -> New Intake"),"self-connection",2),
        ]:
            with self.subTest(ops=ops):
                r=request(c,"Draw the requested transaction.")
                self.assertFalse(c.model_result(r,answer(*ops)))
                t=c.take_model_retry()
                self.assertEqual(json.loads(t.repair_data)["error"],{"code":code,"operation":op_index})
                self.assertIsNone(c.staged)
                self.assertEqual(state(c.board),before)
                c.cancel()

    def test_duplicate_names_rejected_even_when_alias_is_unambiguous(self):
        for ops, at in [
            (("BOX existing sink", "CONNECT $1 -> Shore Queue"), 1),
            (("BOX New Port", "STACK new port", "CONNECT $1 -> $2"), 2),
        ]:
            with self.subTest(ops=ops):
                c,_=open_runtime(("Existing Sink","Shore Queue"))
                before=state(c.board)
                r=request(c,"Draw and connect the exact boxes.")
                self.assertFalse(c.model_result(r,answer(*ops)))
                self.assertIsNone(c.take_model_retry())
                self.assertEqual(c.status,UNRECOGNIZED_REQUEST+" Use a unique visible label.")
                with self.assertRaises(PlanError) as err:
                    compile_plan(answer(*ops),c.board)
                self.assertEqual(err.exception.payload(), {"code":"duplicate-label","operation":at})
                self.assertEqual(state(c.board),before)
                self.assertIsNone(c.staged)
                c.cancel()

    def test_prior_failed_attempt_name_never_survives_into_replacement(self):
        c,_=open_runtime(("Stable Sink",))
        before=state(c.board)
        first=request(c,"Create and connect a box.")
        self.assertFalse(c.model_result(first,answer("BOX Abandoned Name","CONNECT Abandoned Name -> Missing")))
        second=c.take_model_retry()
        self.assertFalse(c.model_result(second,answer("CONNECT Abandoned Name -> Stable Sink")))
        third=c.take_model_retry()
        self.assertEqual(json.loads(third.repair_data)["error"],{"code":"unknown-reference","operation":1})
        candidate = self.structural_candidate(c,third,answer("BOX Fresh Name","CONNECT Fresh Name -> Stable Sink"))
        self.assertEqual(state(c.board),before)
        self.assertEqual(candidate.nodes["n2"]["label"],"Fresh Name")
        c.cancel()

    def test_reversed_returned_direction_is_valid_structure_but_wrong_semantics(self):
        c,_=open_runtime()
        before=state(c.board)
        r=request(c,"Draw Vapor Intake, then Reply Beacon, then connect Vapor Intake to Reply Beacon.")
        candidate = self.structural_candidate(c,r,answer("BOX Vapor Intake","BOX Reply Beacon",
                               "CONNECT Reply Beacon -> Vapor Intake"))
        # Structural validation must not reverse/reinterpret a valid model plan.
        self.assertEqual((candidate.edges["e1"]["from"],candidate.edges["e1"]["to"]),("n2","n1"))
        self.assertNotEqual((candidate.edges["e1"]["from"],candidate.edges["e1"]["to"]),("n1","n2"))
        self.assertEqual(state(c.board),before)
        c.cancel()  # No presenter ACK for this intentionally wrong plan.

    def test_board_constraint_on_isolated_stage_allows_repair(self):
        c,_=open_runtime(("Source",))
        before=state(c.board)
        r=request(c,"Draw components and connect them.")
        raw = answer(*[f"BOX Node{i}" for i in range(1,9)])
        self.assert_denied(c, r, raw)
        with self.assertRaises(Rejected):
            c.board.stage(compile_plan(raw,c.board).document)
        candidate = c.board.stage(compile_plan(answer("BOX Queue","CONNECT Source -> $1"),c.board).document)
        self.assertEqual(candidate.edges["e1"]["to"], "n2")
        self.assertEqual(state(c.board),before)

        # A witnessed single addition reaches the real placement constraint.
        c,_=open_runtime(tuple(f"Node{i}" for i in range(1,8)))
        before=state(c.board)
        r=request(c,"Draw a box named CPU.")
        self.assertFalse(c.model_result(r,answer("BOX CPU")))
        retry=c.take_model_retry()
        self.assertEqual(json.loads(retry.repair_data)["error"],{"code":"board-constraint","operation":None})
        self.assertEqual(state(c.board),before)
        self.assertFalse(c.model_result(retry,answer("BOX CPU")))
        third=c.take_model_retry()
        self.assertEqual(third.attempt,3)
        self.assertFalse(c.model_result(third,answer("BOX CPU")))
        self.assertEqual(c.status,UNRECOGNIZED_REQUEST)
        self.assertIsNone(c.take_model_retry())
        self.assertIsNone(c.staged)
        self.assertEqual(state(c.board),before)

    def test_compact_spelling_is_not_automatic_commands_authority(self):
        for text,label in (("Draw an Event Archive box","Event Archive"),
                           ("Draw a Transit box once, please","Transit"),
                           ("Draw a box named Fresh.","Fresh"),
                           ("Draw and connect.","RAM")):
            with self.subTest(text=text):
                c,_=open_runtime()
                self.assert_denied(c,request(c,text),answer("BOX "+label))
                req=request(c,"Draw a box named RAM.")
                self.assertTrue(c.model_result(req,answer("BOX RAM")))
                self.assertTrue(c.ack(c.staged[0]))
                self.assertEqual(c.board.nodes["n1"]["label"],"RAM")

    def test_new_final_stop_open_and_late_result_revocation(self):
        for transition in ("new-final","stop-inflight","open-reused"):
            with self.subTest(transition=transition):
                c,_=open_runtime(("Source",),speech=True)
                r=request(c,"Draw a box and link it.",1)
                self.assertFalse(c.model_result(r,answer("CONNECT Source -> $8")))
                retry=c.take_model_retry()
                if transition=="new-final":
                    newer=request(c,"Draw a box named CPU.",2)
                elif transition=="stop-inflight":
                    c.cancel()
                else:
                    # Identical visible IDs/revision in a different board object.
                    c.board=copy.deepcopy(c.board)
                self.assertFalse(c.model_result(retry,answer("BOX Old")))
                self.assertIsNone(c.staged)
                self.assertIsNone(c.take_model_retry())
                self.assertEqual([v["label"] for v in c.board.nodes.values()],["Source"])
                if transition=="new-final":
                    self.assertTrue(c.model_result(newer,answer("BOX CPU")))

    def test_expiry_no_auto_retry_or_late_ack(self):
        c,now=open_runtime()
        r=request(c,"Draw a box named RAM.")
        now[0]=1.9
        self.assertFalse(c.model_result(r,answer("bad")))
        two=c.take_model_retry()
        now[0]=3.7
        self.assertFalse(c.model_result(two,answer("bad")))
        three=c.take_model_retry()
        self.assertEqual(c.model_deadline(three),4.)
        now[0]=3.9
        self.assertTrue(c.model_result(three,answer("BOX RAM")))
        tok=c.staged[0]
        now[0]=4.
        self.assertFalse(c.ack(tok))
        self.assertEqual(c.board.nodes,{})
        self.assertEqual(c.board.history,[])
        self.assertIsNone(c.take_model_retry())

    def test_no_retry_for_transport_none_or_clarify_and_exact_text_not_a_host_delete(self):
        for plan,err in ((answer(verdict="clarify"),None),(answer(verdict="none"),None),(None,"timeout")):
            c,_=open_runtime(("Source",))
            before=state(c.board)
            r=request(c,"Delete Source.")
            self.assertEqual(messages(r)[1],"Delete Source.")
            self.assertFalse(c.model_result(r,plan,err))
            self.assertIsNone(c.take_model_retry())
            self.assertIsNone(c.exact_label_prompt)
            self.assertEqual(state(c.board),before)

    def test_known_false_plan_risk_is_structurally_possible_no_ack(self):
        c,_=open_runtime()
        r=request(c,"Draw a box named Kestrel swap four rectangles.")
        candidate = self.structural_candidate(c,r,answer("BOX Kestrel swap four rectangles"))
        self.assertEqual(candidate.nodes["n1"]["label"],"Kestrel swap four rectangles")
        self.assertEqual(c.board.nodes,{})
        c.cancel()  # This test records the unsafe semantic possibility; never present it.

    def test_fake_worker_uses_only_declared_schema_and_keeps_existing_decode_cap(self):
        seen=[]
        class FakeEngine:
            def create_conversation(self,**opts):
                self.opts=opts
                return nullcontext(self)
            def send_message(self,user,*,response_format):
                seen.append((user,response_format))
                return answer("BOX One","BOX Two")
        lm=SimpleNamespace(ConstrainedDecodingConfig=lambda **kw:kw,
                           LiteRtLmConstraintProviderType=SimpleNamespace(LL_GUIDANCE="same"),
                           SamplerConfig=lambda **kw:kw,
                           ResponseFormat=SimpleNamespace(json=lambda schema:schema))
        fake=FakeEngine()
        msg={"kind":"gemma_command","request_id":"a"*32,"system":"schema test","user":"  verbatim  "}
        inbox=io.BytesIO("".join(json.dumps(dict(msg,schema=s))+"\n"
                        for s in (TRANSACTION_SCHEMA,SCHEMA,{})).encode())
        replies=[]
        npu_worker.serve(fake,lm,inbox,lambda **r: replies.append(r))
        self.assertEqual(seen,[("  verbatim  ",TRANSACTION_SCHEMA),("  verbatim  ",SCHEMA)])
        self.assertEqual(fake.opts["max_output_tokens"],64)
        self.assertEqual(replies[-1],{"error":"ValueError"})


class _FakePlanner:
    def __init__(self):
        self.state="ready"
        self.calls=[]
        self.on_first=None
        self.cancels=0
        self.fail=False

    @property
    def ready(self):
        return self.state=="ready"

    def infer(self,req,*,timeout):
        self.calls.append((req,timeout))
        self.state="busy"
        if len(self.calls)==1 and self.on_first is not None:
            self.on_first()
        if self.fail:
            self.state="failed"
            raise ValueError("Fake local transport fault.")
        self.state="ready"
        return answer("BOX RAM")

    def cancel(self):
        self.cancels+=1
        self.state="cold"


def fake_canvas(c,planner):
    """Real Canvas scheduling methods, manually stepped fake worker thread."""
    tree=ast.parse((Path(__file__).resolve().parents[1]/"drawvoice/app.py").read_text())
    source=next(n for n in ast.walk(tree) if isinstance(n,ast.ClassDef) and n.name=="Canvas")
    wanted={"retire_stale_request","dispatch","dispatch_request","pump","handle_model_result","stop"}
    methods=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
    assert len(methods)==len(wanted)
    code=ast.parse("class FakeCanvas: pass")
    code.body[0].body=methods
    runnable=[]
    class FakeThread:
        def __init__(self,*,target,daemon):
            self.target=target
        def start(self):
            runnable.append(self.target)
    outputs=queue.SimpleQueue()
    env=dict(ctl=c,planner=planner,result=outputs,voice=SimpleNamespace(stop=lambda:None),
             model_slot=threading.BoundedSemaphore(1),threading=SimpleNamespace(Thread=FakeThread),
             GEMMA_TIMEOUT_SECONDS=GEMMA_TIMEOUT_SECONDS,_AttemptAdmission=_AttemptAdmission,
             _REOPEN="reopen")
    exec(compile(code,"<Canvas dispatch methods>","exec"),env)
    instance=env["FakeCanvas"]()
    instance.inflight=instance.inflight_admission=instance.review_turn=instance.worker_notice=None
    instance.draft=""
    instance.label_editor=ExactLabelEditor()
    return instance,runnable,outputs


class DispatchHandoff(unittest.TestCase):
    def test_stop_before_thread_admission_does_not_call_model(self):
        c,_=open_runtime()
        planner=_FakePlanner()
        app,runnable,outputs=fake_canvas(c,planner)
        self.assertTrue(c.submit("Draw a box named Before Stop."))
        app.pump()
        self.assertEqual(len(runnable),1)
        app.stop()
        runnable.pop()()  # delayed start at the exact dispatch/admission barrier
        self.assertEqual(planner.calls,[])
        app.handle_model_result(*outputs.get_nowait())
        self.assertIsNone(c.staged)
        self.assertIsNone(app.inflight)
        self.assertIsNone(c.take_model_retry())

    def test_busy_drains_and_only_newest_runs_with_old_queue_time(self):
        for faults in (False,True):
            with self.subTest(faults=faults):
                c,clock=open_runtime()
                planner=_FakePlanner()
                app,runnable,outputs=fake_canvas(c,planner)
                self.assertTrue(c.submit("Old utterance."))
                app.pump()
                def submit_while_busy():
                    clock[0]=.25
                    c.submit("Queued A.")
                    app.pump()
                    clock[0]=.50
                    c.submit("Draw a box named RAM.")
                    app.pump()
                    self.assertEqual([t.text for t in c.pending],["Draw a box named RAM."])
                    self.assertIsNone(c.model_request)
                    self.assertEqual(planner.cancels,0)
                    self.assertFalse(runnable)
                    clock[0]=.90
                    planner.fail=faults
                planner.on_first=submit_while_busy
                runnable.pop()()
                app.handle_model_result(*outputs.get_nowait())
                self.assertIsNone(c.staged)
                # Choose a deliberately slow but still admissible drain-to-
                # dispatch interval to distinguish the original acceptance cap.
                clock[0]=3.80
                app.pump()
                if faults:
                    self.assertEqual(len(planner.calls),1)
                    self.assertFalse(runnable)
                    self.assertFalse(c.pending)
                    self.assertIsNone(c.staged)
                else:
                    r=c.model_request
                    self.assertEqual(r.transcript,"Draw a box named RAM.")
                    self.assertEqual(c.model_deadline(r),4.50)
                    runnable.pop()()
                    app.handle_model_result(*outputs.get_nowait())
                    self.assertEqual(len(planner.calls),2)
                    self.assertAlmostEqual(planner.calls[1][1],.70)
                    self.assertIsNotNone(c.staged)

    def test_final_time_not_route_time_limits_third_attempt(self):
        for speech in (False,True):
            c,clock=open_runtime(speech=speech)
            if speech:
                c.receive(VoiceEvent(73,"final",1,"Draw a target."))
            else:
                c.submit("Draw a target.")
            clock[0]=.25
            one=c.route(c.advance(),worker_ready=True)
            clock[0]=1.80
            self.assertFalse(c.model_result(one,"bad JSON"))
            two=c.take_model_retry()
            clock[0]=3.55
            self.assertFalse(c.model_result(two,"bad JSON"))
            three=c.take_model_retry()
            self.assertEqual(three.attempt,3)
            self.assertAlmostEqual(c.model_deadline(three)-clock[0],.45)

    def test_deliberate_voice_review_starts_clock_at_confirmation(self):
        c=_runtime_controller(options(["--review-voice"]))
        clock=[0.]
        c.clock=lambda:clock[0]
        c.begin(73)
        c.receive(VoiceEvent(73,"final",1,"Temporary draft."))
        self.assertIsNone(c.advance())
        self.assertIsNotNone(c.review)
        self.assertIsNone(c.model_request)
        clock[0]=5.
        final="  Draw a box named Reviewed.  "
        req=c.route(c.confirm_review(final),worker_ready=True)
        self.assertIsNotNone(req)
        self.assertEqual(messages(req)[1],final)
        self.assertEqual(c.model_deadline(req),7.)
        clock[0]=6.7
        self.assertFalse(c.model_result(req,"bad"))
        retry=c.take_model_retry()
        self.assertIsNotNone(retry)
        clock[0]=8.4
        self.assertFalse(c.model_result(retry,"bad"))
        third=c.take_model_retry()
        self.assertIsNotNone(third)
        self.assertEqual(c.model_deadline(third),9.)

    def test_queued_turn_after_four_seconds_cannot_enter_model(self):
        c,clock=open_runtime()
        c.submit("Draw a later box.")
        clock[0]=4.00
        self.assertIsNone(c.route(c.advance(),worker_ready=True))
        self.assertIsNone(c.model_request)
        self.assertIsNone(c.staged)


if __name__=="__main__":
    unittest.main()
