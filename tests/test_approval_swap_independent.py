import unittest
from test_m5_architecture import env,propose,approval_canvas,APPROVE_POINT,snap
from endpoint_entry import Frame


class SwapOrdering(unittest.TestCase):
    def test_legitimate_release_inside_owned_completed_swap(self):
        c=env();p=propose(c);canvas=approval_canvas(c)
        canvas.draw_idle_frame()
        canvas.on_mouse_press(APPROVE_POINT,1,0)
        self.assertIs(canvas.approval_press[0],p)
        swap=canvas.update_frame
        def flip_then_events(*a,**kw):
            swap(*a,**kw)  # pinned window flips and increments sequence
            canvas.on_mouse_release(APPROVE_POINT,1,0)
            self.assertIsNone(c.staged)  # commit only after owning completed frame
        canvas.update_frame=flip_then_events
        canvas.draw_idle_frame()
        self.assertIsNotNone(c.staged)

    def test_legitimate_press_and_release_dispatched_inside_same_swap(self):
        c=env();propose(c);canvas=approval_canvas(c)
        canvas.draw_idle_frame()  # exact previously presented stable repaint
        swap=canvas.update_frame
        def flip_then_events(*a,**kw):
            swap(*a,**kw)
            canvas.on_mouse_press(APPROVE_POINT,1,0)
            canvas.on_mouse_release(APPROVE_POINT,1,0)
            self.assertIsNone(c.staged)
        canvas.update_frame=flip_then_events
        canvas.draw_idle_frame()
        self.assertIsNotNone(c.staged)

    def test_press_in_swap_release_later_and_one_shot(self):
        c=env();p=propose(c);canvas=approval_canvas(c)
        canvas.draw_idle_frame()
        swap=canvas.update_frame
        def flip_then_press(*a,**kw):
            swap(*a,**kw);canvas.on_mouse_press(APPROVE_POINT,1,0)
        canvas.update_frame=flip_then_press;canvas.draw_idle_frame()
        self.assertIs(canvas.approval_press[0],p);self.assertIsNone(c.staged)
        canvas.update_frame=swap;canvas.draw_idle_frame()
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertTrue(c.ack(c.staged[0]));rev=c.board.revision
        canvas.on_mouse_release(APPROVE_POINT,1,0)
        self.assertEqual(c.board.revision,rev)

    def test_in_swap_receipts_cancel_on_every_stale_condition(self):
        for change in ("focus","native-focus","stop","replacement","draft","frame-advanced",
                       "drawable-changed","outside-release","wrong-button","overlap","second-press"):
            with self.subTest(change=change):
                c=env();p=propose(c);before=snap(c.board);canvas=approval_canvas(c)
                canvas.draw_idle_frame()
                canvas.on_mouse_press(APPROVE_POINT,1,0)
                swap=canvas.update_frame
                def flip_then_events(*a,**kw):
                    swap(*a,**kw)
                    canvas.on_mouse_release((4.,0.,0.) if change=="outside-release" else APPROVE_POINT,
                                            4 if change=="wrong-button" else 1,0)
                    self.assertIsNone(c.staged)
                    if change=="focus":
                        canvas.owned_export_panel=True
                        canvas.on_deactivate();canvas.on_activate()
                    elif change=="native-focus":canvas.native_focus=False
                    elif change=="stop":canvas.stop()
                    elif change=="replacement":
                        c.description_draft_started()
                        q=propose(c);self.assertIsNot(q,p);self.assertEqual(q.rows,p.rows)
                        canvas.shown_proposal=q
                    elif change=="draft":c.description_draft_started();canvas.draft=""
                    elif change=="frame-advanced":canvas.sequence+=1
                    elif change=="drawable-changed":
                        gl=canvas.draw_idle_frame.__func__.__globals__
                        gl['observe_frame']=lambda v:Frame(11,v.focus_generation,v.sequence,True,(88,99))
                    elif change=="overlap":canvas.buttons["unrelated"]=(.5,1.5,-.5,.5)
                    elif change=="second-press":canvas.on_mouse_press((4.,0.,0.),1,0)
                canvas.update_frame=flip_then_events;canvas.draw_idle_frame()
                self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
                self.assertIsNone(canvas.approval_press)

    def test_unflipped_events_never_get_receipt(self):
        c=env();propose(c);before=snap(c.board);canvas=approval_canvas(c)
        canvas.draw_idle_frame()
        swap=canvas.update_frame
        def events_then_flip(*a,**kw):
            canvas.on_mouse_press(APPROVE_POINT,1,0)
            canvas.on_mouse_release(APPROVE_POINT,1,0)
            swap(*a,**kw)
        canvas.update_frame=events_then_flip;canvas.draw_idle_frame()
        self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
        self.assertIsNone(canvas.approval_press)

    def test_dedicated_endpoint_approval_inside_swap_requires_retained_owner(self):
        from test_single_runtime import setup,frame
        from drawvoice.gemma_wire import exact_existing_literals
        from drawvoice.voice import VoiceEvent
        for displaced in (False,True):
            with self.subTest(displaced=displaced):
                c,w,d=setup("Vector Buffer","Particle Tracker")
                text="Particle Tracker receives requests from Vector Buffer."
                w.reply=list(exact_existing_literals(text));before=snap(c.board)
                job=d.voice(VoiceEvent(42,"final",1,text),frame(1))
                p=d.deliver(d.execute(job),frame(2));self.assertIsNotNone(p)
                canvas=approval_canvas(c,d,sequence=2)
                canvas.draw_idle_frame()
                swap=canvas.update_frame
                def flip_then_events(*a,**kw):
                    swap(*a,**kw)
                    canvas.on_mouse_press(APPROVE_POINT,1,0)
                    canvas.on_mouse_release(APPROVE_POINT,1,0)
                    self.assertIsNone(c.staged)
                    if displaced:d.entry.arrow=None
                canvas.update_frame=flip_then_events;canvas.draw_idle_frame()
                if displaced:
                    self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
                else:
                    self.assertTrue(c.ack(c.staged[0]))
                    e=next(iter(c.board.edges.values()))
                    self.assertEqual((e["from"],e["to"]),("n1","n2"))
                self.assertEqual(len(w.calls),1)

    def test_no_in_swap_click_authority_on_first_or_replacement_paint(self):
        for invalidation in ("first", "replacement", "equal-replacement",
                             "old-frame", "new-bounds", "strip-redrawn"):
            with self.subTest(invalidation=invalidation):
                c=env();p=propose(c);before=snap(c.board);canvas=approval_canvas(c)
                if invalidation!="first":
                    canvas.draw_idle_frame()
                if invalidation in {"replacement","equal-replacement"}:
                    c.description_draft_started()
                    if invalidation=="replacement":
                        q=propose(c,"API Gateway sends requests to Cache.",
                                  ("BOX Cache","CONNECT API Gateway -> $1"))
                    else:
                        q=propose(c)
                        self.assertEqual(q.rows,p.rows)
                    self.assertIsNot(q,p);canvas.shown_proposal=q
                elif invalidation=="old-frame":canvas.sequence+=1
                elif invalidation=="new-bounds":canvas.buttons["approve"]=(0.,2.5,-1.,1.)
                elif invalidation=="strip-redrawn":canvas.approval_paint=None
                swap=canvas.update_frame
                def flip_then_events(*a,**kw):
                    swap(*a,**kw)
                    canvas.on_mouse_press(APPROVE_POINT,1,0)
                    canvas.on_mouse_release(APPROVE_POINT,1,0)
                    self.assertIsNone(c.staged)
                canvas.update_frame=flip_then_events;canvas.draw_idle_frame()
                self.assertIsNone(c.staged);self.assertEqual(snap(c.board),before)
                self.assertIsNone(canvas.approval_press)
                # The replacement is now actually shown. A fresh gesture on
                # it works; rejecting stale events doesn't strand approval.
                canvas.update_frame=swap
                canvas.on_mouse_press(APPROVE_POINT,1,0)
                canvas.on_mouse_release(APPROVE_POINT,1,0)
                self.assertTrue(c.ack(c.staged[0]))

    def test_proposal_presentation_requires_completed_owned_swap(self):
        # Reflow's present_by deadline is checked by the controller upon
        # proposal_presented. No soft-focus-only mark may consume that fence.
        for failure in ("before","after","unchanged-frame","focus-epoch","bounds","draft"):
            with self.subTest(failure=failure):
                c=env();p=propose(c);canvas=approval_canvas(c);swap=canvas.update_frame
                if failure=="before":canvas.native_focus=False
                def interrupted(*a,**kw):
                    if failure!="unchanged-frame":swap(*a,**kw)
                    if failure=="before":canvas.native_focus=True
                    elif failure=="after":canvas.native_focus=False
                    elif failure=="focus-epoch":canvas.focus_generation+=1
                    elif failure=="bounds":canvas.buttons["approve"]=(.1,2.,-1.,1.)
                    elif failure=="draft":canvas.draft="later"
                canvas.update_frame=interrupted;canvas.draw_idle_frame()
                self.assertIsNone(c._presented_proposal)
                self.assertIsNone(canvas.approval_paint)
                self.assertIsNone(c.staged)
                canvas.native_focus=True;canvas.draft=""
                canvas.update_frame=swap;canvas.draw_idle_frame()
                self.assertIs(c._presented_proposal,p)
