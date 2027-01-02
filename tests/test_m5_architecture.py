"""Headless app-entry tests: model replies and foreground/native receipts injected."""
import copy
import json
import unittest
from unittest.mock import patch
from drawvoice.app import _runtime_controller, options
from drawvoice.board import Board
from drawvoice.planner_contract import messages
from drawvoice.voice import VoiceEvent

TEXT = "The system includes API Gateway and Inventory Service. API Gateway sends requests to Inventory Service."
OPS = ("BOX Inventory Service", "CONNECT API Gateway -> $1")
def reply(*ops):
    return json.dumps({"v":"plan","ops":list(ops)})
def snap(b):
    return copy.deepcopy((b.snapshot(),b.next_ids,b.next_labels,b.revision,b.history,b.redo_history))
def env(speech=False):
    c=_runtime_controller(options([]))
    c.board.apply({"revision":0,"ops":[{"op":"add","kind":"box","label":"API Gateway","id":"n1"}]})
    c.set_architecture(True)
    c.clock=lambda:1.
    if speech:
        c.begin(8)
        c.receive(VoiceEvent(8,"ready"))
    return c
def send(c, text=TEXT, seq=1):
    if c.session is not None:
        c.receive(VoiceEvent(c.session,"final",seq,text))
    else:
        assert c.submit(text)
    return c.route(c.advance(),worker_ready=True)
def propose(c, text=TEXT, ops=OPS, seq=1):
    r=send(c,text,seq)
    assert r is not None
    c.model_result(r,reply(*ops))
    return c.reviewable_proposal()
def painted(c):
    p=propose(c)
    assert p is not None
    c.proposal_presented(p)
    return p


APPROVE_POINT=(1.,0.,0.)


def approval_canvas(c, dispatch=None, *, sequence=1):
    """Run the actual stock mouse/paint callbacks with synthetic frame observations."""
    import ast
    import inspect
    from types import SimpleNamespace as NS
    from endpoint_entry import Frame
    from drawvoice.app import run_app
    from drawvoice.endpoint_canvas import FrontendChoices
    run=ast.parse(inspect.getsource(run_app)).body[0]
    native=next(n for n in run.body if isinstance(n,ast.ClassDef) and n.name=="Canvas")
    callbacks={"draw_idle_frame","_approval_at","_clear_approval","_same_approval","approve_description","on_mouse_press",
               "on_mouse_release","stop","on_deactivate","on_activate","toggle_present"}
    cls=ast.ClassDef(name="HeadlessCanvas",bases=[],keywords=[],decorator_list=[],
                     body=[n for n in native.body if getattr(n,"name",None) in callbacks],
                     type_params=[])
    def observe(view):
        return (Frame(11,view.focus_generation,view.sequence,True,(11,12))
                if view.focused and view.native_focus else None)
    env_={"ctl":c,"observe_frame":observe,"voice":NS(stop=lambda:None),
          "mouse":NS(LEFT=1,RIGHT=4,MIDDLE=2),"key":NS(MOD_ALT=1<<5),
          "from_scene":lambda point:point}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),
                 "<Canvas approval callbacks>","exec"),env_)
    canvas=env_["HeadlessCanvas"]()
    canvas.shown_proposal=c.reviewable_proposal()
    canvas.shown_endpoint_panel=None
    canvas.endpoint_dispatch=dispatch
    canvas.endpoint_front=FrontendChoices(dispatch) if dispatch is not None else None
    canvas.focused=canvas.native_focus=True
    canvas.focus_generation=1
    canvas.sequence=sequence
    canvas.draft,canvas.presenting,canvas.input_rejected="",False,False
    canvas.buttons={"approve":(0.,2.,-1.,1.)}
    canvas.gesture=None
    canvas._clear_approval()
    canvas.owned_export_panel=False
    canvas.in_drawing=lambda _:False
    canvas.enqueue_endpoint=lambda _:None
    def swap(*a,**k):
        canvas.sequence+=1
    canvas.update_frame=swap
    return canvas

class Architecture(unittest.TestCase):
    def test_m4_default_exact_seed_and_inactive_adverse_plan(self):
        c=env(); c.set_architecture(False); b=snap(c.board)
        r=send(c); self.assertFalse(r.architecture); self.assertFalse(c.model_result(r,reply(*OPS)))
        self.assertIsNone(c.staged); self.assertEqual(snap(c.board),b)
        r=send(c,'Draw a box labeled Cache');self.assertTrue(c.model_result(r,reply("BOX Cache")))
        self.assertTrue(c.ack(c.staged[0]));self.assertEqual(c.board.nodes['n2']['label'],'Cache')
    def test_verbatim_review_then_one_exact_transaction_and_undo(self):
        for speech in (False,True):
            with self.subTest(speech=speech):
                c=env(speech);before=snap(c.board); original='  '+TEXT+' '
                with patch.object(Board,'stage',autospec=True,side_effect=Board.stage) as stage:
                    r=send(c,original);self.assertEqual(messages(r)[1],original);self.assertTrue(r.architecture)
                    self.assertFalse(c.model_result(r,reply(*OPS)));p=c.reviewable_proposal()
                    self.assertEqual(p.rows,('Existing box: API Gateway','New box: Inventory Service',
                                             'Arrow: API Gateway → Inventory Service'))
                    self.assertFalse(c.approve_proposal(p))  # unseen review
                    self.assertEqual(stage.call_count,0);self.assertEqual(snap(c.board),before)
                    c.proposal_presented(p)
                    c.clock=lambda:9.  # past inference cutoff but within review interval
                    self.assertTrue(c.approve_proposal(p));t=c.staged[0]
                    self.assertEqual(stage.call_count,1);self.assertEqual(snap(c.board),before)
                    self.assertFalse(c.approve_proposal(p));self.assertFalse(c.ack((-1,-1)))
                    self.assertTrue(c.preflight_frame(t));self.assertTrue(c.ack(t));self.assertFalse(c.ack(t))
                    self.assertEqual(len(c.board.history),len(before[4])+1)
                    self.assertEqual((c.board.edges['e1']['from'],c.board.edges['e1']['to']),('n1','n2'))
                    self.assertTrue(c.undo_from_ui());self.assertTrue(c.ack(c.staged[0]))
                    self.assertEqual(c.board.snapshot(),dict(before[0], revision=before[3]+2));self.assertGreater(c.board.next_ids['n'],2)
    def test_no_model_no_fallback(self):
        c=env(); c.submit(TEXT);self.assertIsNone(c.route(c.advance(),worker_ready=False))
        self.assertIsNone(c.proposal);self.assertIsNone(c.staged)
    def test_distinct_semantic_misses_vetoed_after_inference(self):
        for text,ops in [(TEXT,("BOX Inventory Service","CONNECT $1 -> API Gateway")),
                         (TEXT,("BOX Redis","CONNECT API Gateway -> $1")),
                         (TEXT,("BOX Redis",*OPS)),(TEXT,("BOX Inventory Service",)),
                         (TEXT,("BOX Inventory Service","CONNECT API Gateway -> $1 : writes")),
                         (TEXT+' Then delete the cache.',OPS),('Maybe '+TEXT,OPS),('Undo.',OPS),
                         ('yes',OPS),('apply',OPS)]:
            with self.subTest(text=text,ops=ops):
                c=env();before=snap(c.board);self.assertIsNone(propose(c,text,ops))
                self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
    def test_pre_approval_invalidation(self):
        for action in ('stop','optout','selection','revision','document','time','new','draft','partial'):
            with self.subTest(action=action):
                c=env(action=='partial');p=painted(c)
                if action=='stop':c.cancel()
                if action=='optout':c.set_architecture(False)
                if action=='selection':c.select('n1')
                if action=='revision':c.board.apply({"revision":1,"ops":[{"op":"add","id":"n2","kind":"box","label":"CPU"}]})
                if action=='document':c.board=copy.deepcopy(c.board)
                if action=='time':c.clock=lambda:31.
                if action=='new':send(c,'API Gateway sends requests to Queue.',seq=2)
                if action=='draft':c.description_draft_started()
                if action=='partial':c.receive(VoiceEvent(8,'partial',2,'Actually'))
                b=snap(c.board);self.assertFalse(c.approve_proposal(p));self.assertIsNone(c.staged)
                self.assertEqual(snap(c.board),b)
    def test_stale_accept_cannot_touch_newer_review(self):
        c=env();p=painted(c);q=propose(c,'API Gateway sends requests to Redis.',('BOX Redis','CONNECT API Gateway -> $1'))
        c.proposal_presented(q);self.assertFalse(c.approve_proposal(p));self.assertIs(c.proposal,q)
        self.assertTrue(c.approve_proposal(q))
    def test_stop_late_result_and_postapprove_failures(self):
        c=env();r=send(c);c.cancel();self.assertFalse(c.model_result(r,reply(*OPS)));self.assertIsNone(c.proposal)
        for why in ('error','stop','new','document','expiry'):
            with self.subTest(why=why):
                c=env(True);before=snap(c.board);p=painted(c);self.assertTrue(c.approve_proposal(p));tok=c.staged[0]
                if why=='stop':c.cancel()
                if why=='new':c.receive(VoiceEvent(8,'final',2,'Actually no.'))
                if why=='document':c.board=copy.deepcopy(c.board)
                if why=='expiry':c.clock=lambda:31.
                self.assertFalse(c.ack(tok,error='render failed' if why=='error' else None))
                self.assertEqual(snap(c.board),before);self.assertFalse(c.ack(tok))
    def test_no_duplicates_and_counters_unchanged_while_previewing(self):
        c=env();p=propose(c,'API Gateway sends requests to Inventory Service. API Gateway sends requests to Inventory Service.')
        self.assertEqual(p.rows[1],'New box: Inventory Service');c.proposal_presented(p);self.assertTrue(c.approve_proposal(p))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertIsNone(propose(c, TEXT, ('CONNECT API Gateway -> Inventory Service',)))
        self.assertIsNone(c.staged)

    def test_directed_paraphrase_keeps_source_target_and_exact_spelling(self):
        for text in (
            "api gateway forwards requests to OpenGL.",
            "API Gateway routes requests to OpenGL.",
            "OpenGL receives requests from API Gateway.",
            "The system includes OpenGL and api gateway. OpenGL receives requests from API Gateway. API Gateway sends requests to OpenGL.",
        ):
            with self.subTest(text=text):
                c=env();self.assertIsNone(propose(c,text,("BOX Opengl","CONNECT API Gateway -> $1")))
                self.assertIsNone(propose(c,text,("BOX OpenGL","CONNECT $1 -> API Gateway")))
                p=propose(c,text,("BOX OpenGL","CONNECT API Gateway -> $1"))
                self.assertIsNotNone(p)
                self.assertEqual(p.rows,("Existing box: API Gateway","New box: OpenGL","Arrow: API Gateway → OpenGL"))
                self.assertIsNone(c.staged)
        c=env()
        self.assertIsNone(propose(c,"API Gateway sends requests to OpenGL. API Gateway forwards requests to OPENGL.",
                                  ("BOX OpenGL","CONNECT API Gateway -> $1")))

    def test_unsupported_bindings_not_advertised_or_minted(self):
        for text,target in (
            ("API Gateway receives requests from It.", "It"),
            ("API Gateway sends requests to This.", "This"),
            ("API Gateway sends requests to the next one.", "the next one"),
            ("Maybe API Gateway forwards requests to Queue.", "Queue"),
            ("API Gateway sends requests to Existing Cache. API Gateway sends requests to Queue.", "Queue"),
            ("API Gateway sends requests to Queue. Queue receives requests from Router.", "Queue"),
        ):
            with self.subTest(text=text):
                c=env(); before=snap(c.board)
                self.assertIsNone(propose(c,text,(f"BOX {target}","CONNECT API Gateway -> $1")))
                self.assertEqual(snap(c.board),before)
        for kind, instances in (("circle",1),("text",1),("box",3),("box",8)):
            with self.subTest(kind=kind,instances=instances):
                c=env(); c.board.nodes['n1'].update(kind=kind,instances=instances)
                self.assertIsNone(propose(c))
                self.assertIsNone(c.staged)
        c=env(); c.board.nodes['n9']=dict(c.board.nodes['n1'],x=9)
        self.assertIsNone(propose(c))
        self.assertEqual(c.status,"Please repeat that. I didn’t recognize the last request.")
        self.assertEqual(c.last_model_diagnostic.reason,"reference-conflict")
        self.assertIsNone(c.staged)

    def test_commands_uses_exact_witness_for_veto_not_blanket_preface(self):
        c=env(); c.set_architecture(False);before=snap(c.board)
        for text in (TEXT, "Inventory Service receives requests from API Gateway."):
            r=send(c,text); self.assertEqual(messages(r)[1],text)
            self.assertFalse(c.model_result(r,reply(*OPS)))
            self.assertEqual(snap(c.board),before)
            self.assertIsNone(c.staged)
        r=send(c,"The system includes API Gateway. Draw a box labeled Cache.")
        self.assertFalse(r.architecture)
        self.assertTrue(c.model_result(r,reply("BOX Cache")))
        self.assertTrue(c.ack(c.staged[0]))

    def test_background_prose_cannot_mint_automatic_stage_or_review_in_trial(self):
        text="The API layer handles traffic for consumers."
        c=env()
        self.assertIsNone(propose(c,text))
        c.set_architecture(False)
        r=send(c,text)
        self.assertFalse(c.model_result(r,reply(*OPS)))
        self.assertIsNone(c.staged)
        self.assertIsNone(c.proposal)
        c.cancel()
        self.assertEqual(tuple(c.board.nodes), ('n1',))

    def test_canvas_callbacks_require_one_current_focused_review_frame(self):
        c=env(); p=propose(c);canvas=approval_canvas(c)
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertIsNone(c.staged)  # laid out is not yet presented
        swap=canvas.update_frame
        def focus_changed_during_swap(*a,**k):
            swap(*a,**k)
            canvas.focus_generation+=1
        canvas.update_frame=focus_changed_during_swap
        canvas.draw_idle_frame()
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertIsNone(c.staged)
        canvas.update_frame=swap
        canvas.draw_idle_frame()
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        self.assertIsNone(c.staged)  # mouse-down alone is never authority
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertIsNotNone(c.staged)

    def test_approval_press_cannot_be_retargeted_to_replacement(self):
        c=env();old=propose(c);before=snap(c.board);canvas=approval_canvas(c)
        canvas.draw_idle_frame()
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        self.assertIs(canvas.approval_press[0],old)
        # The replacement can have identical rows and bytes; its identity is new.
        c.description_draft_started(); new=propose(c)
        self.assertIsNot(new,old); self.assertEqual(new.rows,old.rows)
        canvas.shown_proposal=new
        canvas.draw_idle_frame()
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
        self.assertIs(c.reviewable_proposal(),new)
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        canvas.draw_idle_frame()  # a stable repaint does not cancel a normal press
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        token=c.staged[0]
        self.assertTrue(c.ack(token))
        revision=c.board.revision
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertEqual(c.board.revision,revision)

    def test_approval_press_cancelled_on_stop_focus_loss_hit_or_replaced_route(self):
        for change in ("stop","focus","native-focus","outside","button","bounds","present"):
            with self.subTest(change=change):
                c=env();p=propose(c);before=snap(c.board);canvas=approval_canvas(c)
                canvas.draw_idle_frame();canvas.on_mouse_press(APPROVE_POINT,1,0)
                self.assertIs(canvas.approval_press[0],p)
                release=APPROVE_POINT;button=1
                if change=="stop": canvas.stop()
                elif change=="focus":
                    # Keep proposal alive (e.g. an owned modal) to isolate
                    # the focus-epoch veto from the controller's Stop veto.
                    canvas.owned_export_panel=True
                    canvas.on_deactivate();canvas.on_activate();canvas.draw_idle_frame()
                elif change=="native-focus": canvas.native_focus=False
                elif change=="outside": release=(4.,0.,0.)
                elif change=="button": button=4
                elif change=="bounds":
                    canvas.buttons["approve"]=(.25,2.,-1.,1.)
                    canvas.draw_idle_frame()
                elif change=="present":
                    canvas.toggle_present();canvas.toggle_present();canvas.draw_idle_frame()
                canvas.on_mouse_release(release,button,0)
                self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
                self.assertIsNone(canvas.approval_press)

    def test_approval_release_uses_dedicated_exact_existing_owner(self):
        from test_single_runtime import setup,frame
        from drawvoice.gemma_wire import exact_existing_literals
        for displaced in (False,True):
            with self.subTest(displaced=displaced):
                c,w,d=setup("Vector Buffer","Particle Tracker")
                text="Particle Tracker receives requests from Vector Buffer."
                w.reply=list(exact_existing_literals(text));before=snap(c.board)
                job=d.voice(VoiceEvent(42,"final",1,text),frame(1))
                proposal=d.deliver(d.execute(job),frame(2))
                self.assertIsNotNone(proposal)
                canvas=approval_canvas(c,d,sequence=2)
                canvas.draw_idle_frame();canvas.on_mouse_press(APPROVE_POINT,1,0)
                self.assertIs(canvas.approval_press[3],d.entry)
                self.assertIsNone(c.staged)
                if displaced:
                    d.entry.arrow=None
                else:
                    canvas.draw_idle_frame()
                canvas.on_mouse_release(APPROVE_POINT,1,0)
                if displaced:
                    self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
                else:
                    self.assertTrue(c.ack(c.staged[0]))
                    edge=next(iter(c.board.edges.values()))
                    self.assertEqual((edge["from"],edge["to"]),("n1","n2"))
                self.assertEqual(len(w.calls),1)

    def test_bare_name_glossary_consumes_all_clauses_before_review(self):
        for source, dest in (
            ("API Gateway sends requests to Queue then delete Redis.", "Queue then delete Redis"),
            ("API Gateway sends requests to Queue via Redis.", "Queue via Redis"),
            ("API Gateway sends requests to quote Redis end quote.", "quote Redis end quote"),
            ("Possibly API Gateway sends requests to Queue.", "Queue"),
            ("Tentatively API Gateway sends requests to Queue.", "Queue"),
            ("API Gateway sends requests to Queue perhaps.", "Queue perhaps"),
            ("API Gateway sends requests to Queue. API Gateway sends requests to Redis.", "Queue"),
            ("API Gateway sends requests to Queue during peak traffic.", "Queue during peak traffic"),
            ('API Gateway sends requests to "Redis".', "Redis"),
        ):
            for speech in (False, True):
                with self.subTest(source=source,speech=speech):
                    c=env(speech)
                    reference="Tentatively API Gateway" if source.startswith("Tentatively") else "API Gateway"
                    if reference.startswith("Tentatively"):
                        c.board.nodes["n1"]["label"]=reference  # even exact existing name outside pilot
                    before=snap(c.board)
                    r=send(c,source)
                    self.assertEqual(messages(r)[1],source)
                    self.assertIn("Pilot endpoint glossary",messages(r)[0])
                    with patch.object(Board,"stage",autospec=True,side_effect=Board.stage) as stage:
                        self.assertFalse(c.model_result(r,reply(f"BOX {dest}",f"CONNECT {reference} -> $1")))
                        self.assertIsNone(c.proposal); self.assertIsNone(c.staged)
                        self.assertFalse(c.approve_proposal(c.proposal))
                        self.assertEqual(stage.call_count,0)
                    self.assertEqual(snap(c.board),before)

    def test_declared_technical_endpoints_need_one_stable_existing_box(self):
        c=_runtime_controller(options([])); c.set_architecture(True)
        self.assertIsNone(propose(c, TEXT,
                                   ('BOX API Gateway','BOX Inventory Service','CONNECT $1 -> $2')))
        self.assertEqual(c.board.revision,0)
        c=env()
        c.board.apply({"revision":1,"ops":[{"op":"add","id":"n2","kind":"box","label":"Inventory Service"}]})
        before=snap(c.board)
        p=propose(c,TEXT,('CONNECT API Gateway -> Inventory Service',))
        self.assertIsNotNone(p); self.assertEqual(
            p.rows,('Existing box: API Gateway','Existing box: Inventory Service',
                    'Arrow: API Gateway → Inventory Service'))
        self.assertEqual(snap(c.board),before)
        c.proposal_presented(p); self.assertTrue(c.approve_proposal(p)); self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(tuple(c.board.nodes),('n1','n2'))
        self.assertEqual((c.board.edges["e1"]["from"],c.board.edges["e1"]["to"]),("n1","n2"))

    def test_arbitrary_saved_label_unchanged_and_recoverable_with_clear_command(self):
        c=env()
        c.board.nodes["n1"]["label"]="My Lab Appliance"
        before=snap(c.board)
        self.assertIsNone(propose(c,'My Lab Appliance sends requests to Redis.',
                                  ('BOX Redis','CONNECT My Lab Appliance -> $1')))
        self.assertEqual(snap(c.board),before)
        c.set_architecture(False)
        r=send(c,'Draw a box named API Gateway.')
        self.assertTrue(c.model_result(r,reply('BOX API Gateway')))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(c.board.nodes['n1']['label'],'My Lab Appliance')
        c.set_architecture(True)
        p=propose(c)
        self.assertIsNotNone(p)
        self.assertIsNone(c.staged)

    def test_qualified_label_not_recovered_or_repaired_without_new_turn(self):
        c=env()
        r=send(c,'API Gateway sends requests to Redis via Queue.')
        self.assertFalse(c.model_result(r,reply('BOX Redis','CONNECT API Gateway -> $1')))
        self.assertIsNone(c.take_model_retry())
        self.assertIsNone(c.model_request)
        self.assertIsNone(c.proposal)
        self.assertFalse(c.model_result(r,reply('BOX Redis via Queue','CONNECT API Gateway -> $1')))
        p=propose(c,'API Gateway sends requests to Redis.',('BOX Redis','CONNECT API Gateway -> $1'))
        self.assertIsNotNone(p)
        self.assertIsNone(c.staged)
