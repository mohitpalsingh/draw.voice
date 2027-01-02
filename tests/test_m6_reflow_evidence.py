"""Adverse receipts and inert state-machine controls; no native launch or model."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from unittest.mock import patch

from PIL import Image,ImageDraw
from drawvoice.board import Board,decode
from drawvoice.geometry import build_geometry
from drawvoice.reflow import Move,ReflowPlan,FrozenGeometry,stage_state_sha
from drawvoice.viewport import from_scene
from m6_support import reflow_evidence as r
from m6_support import native_matrix as nm
from m6_support.replay import injected_replay
from m6_support.scoring import load_corpus
import test_m6_native_matrix as base


def model_plan(board,doc,ident,point):
    """Synthetic observed host plan; not a model answer or production optimizer."""
    cand=board.stage(doc)
    node=board.nodes[ident];old=(node['x'],node['y'])
    cand.nodes[ident].update(x=point[0],y=point[1])
    layout=build_geometry(cand)
    return ReflowPlan(r._board_key(board),r.fingerprint(doc),r._board_key(cand),
                      (Move(ident,node["label"],old,point),),FrozenGeometry.capture(layout))


def specimen():
    b=Board();b.apply({'revision':0,'ops':[dict(op='add',id='n1',kind='box',label='Client'),
             dict(op='add',id='n2',kind='box',label='Database',anchor='n1',direction='right')]})
    doc={'revision':b.revision,'ops':[dict(op='connect',id='e1',**{'from':'n1','to':'n2'},heads='end',label='Arrow',caption='read: record')]}
    return b,doc,model_plan(b,doc,'n1',(0,1))


class Group:
    def __init__(self,children,x,y,w,h):
        self.submobjects=children;self.x=x;self.y=y;self.w=w;self.h=h
    def get_left(self):return (self.x-self.w/2,self.y,0)
    def get_right(self):return (self.x+self.w/2,self.y,0)
    def get_top(self):return (self.x,self.y+self.h/2,0)
    def get_bottom(self):return (self.x,self.y-self.h/2,0)
    def get_center(self):return (self.x,self.y,0)


class ReflowCanvas(base.FakeCanvas):
    """Deliberate synthetic metadata + raster to exercise verification logic."""
    def paint(self):
        p=self.controller.reviewable_proposal()
        if p is not None and p.reflow is None and getattr(self,"fabricate",False):
            # Negative control ONLY: fabricate a valid alternate despite an
            # observed successful direct layout. V6 must refuse it.
            board=self.controller.board
            p=replace(p,reflow=model_plan(board,decode(p.document),'n2',(2,1)),reflow_base_state_sha=stage_state_sha(board))
            self.controller.proposal=self.shown_proposal=p
            self.controller.proposal_presented(p)
        super().paint()
        if p is None or p.reflow is None:return
        receipt,_,layout=r.observe_reflow(self.controller.board,decode(p.document),p.reflow)
        rows=[]
        for text,x,y in nm._sheet_rows(receipt):
            w=min(6.4,max(.15,len(text)*.08));rows.append(base.Text(text,x+w/2,y,w))
        letters=nm._thumb_letters(layout);scale=.35
        points=[p for _,_,p in letters]
        cx=(min(p[0] for p in points)+max(p[0] for p in points))/2
        cy=(min(p[1] for p in points)+max(p[1] for p in points))/2
        labels=[]
        for _,letter,(x,y) in letters:
            labels.append(base.Text(letter.value,3.5+(x-cx)*scale,.1+(y-cy)*scale,
                                    max(.06,letter.width*layout.scale/90*scale),max(.06,letter.size*layout.scale/90*scale)))
        mask=Group([],0,.28,13.66,5.66)
        graphic=Group(labels,3.5,.1,6.3,3.9)
        sheet=Group([mask,*rows,graphic],0,.28,13.66,5.66)
        self.chrome.submobjects.append(sheet)
    def image(self):
        image=Image.new('RGB',self.backing,'white');draw=ImageDraw.Draw(image)
        def label(item):
            l,t=from_scene((item.get_left()[0],item.get_top()[1]));r,b=from_scene((item.get_right()[0],item.get_bottom()[1]))
            coords=(round(l*image.width/1280),round(t*image.height/720),round(r*image.width/1280),round(b*image.height/720))
            draw.line((coords[0]+1,coords[1]+1,coords[2]-1,coords[3]-1),fill='black')
        for item in self.drawn.submobjects:label(item)
        for idx,_ in enumerate(self.controller.board.edges):draw.line((20,200+idx*3,40,200+idx*3),fill='black')
        for item in self.chrome.submobjects:
            if isinstance(getattr(item,'text',None),str):label(item)
            else:
                draw.rectangle(nm._pixel_box(item,image.size),fill='white')
                for obj in item.submobjects:
                    if isinstance(getattr(obj,'text',None),str):label(obj)
                    else:
                        for sub in obj.submobjects:label(sub)
        return image


class ReflowEvidence(TestCase):
    def setup_driver(self,folder,channel='typed'):
        with patch.object(base,'FakeCanvas',ReflowCanvas):
            canvas,driver=base.NativeMatrixTests.setup_driver(self,folder,base.tiny_captioned(),channel)
        return canvas,driver

    def run_fake(self,canvas,driver,**kw):
        if getattr(canvas,"fabricate",False):
            return base.NativeMatrixTests.run_fake(self,canvas,driver,**kw)
        # Explicitly synthetic geometry fault, not a claim about real routes.
        # The actual original Board.validate_transaction converts this one
        # direct-path geometry rejection to LayoutRejected; its passive
        # observer must see that exception before the stock optimizer runs.
        from drawvoice.board import Rejected
        injected=False
        def geometry_probe(board,*args,**kwargs):
            nonlocal injected
            if driver._layout_scope is not None and not injected and board.edges:
                injected=True
                raise Rejected("Synthetic direct geometry refusal for observer test")
            return build_geometry(board,*args,**kwargs)
        with patch("drawvoice.geometry.build_geometry",side_effect=geometry_probe):
            return base.NativeMatrixTests.run_fake(self,canvas,driver,**kw)

    def test_auto_only_exact_move_target_undo_and_reopen(self):
        board,doc,plan=specimen();before=board.snapshot();old=nm._ledger(board)
        self.assertEqual(board.auto_nodes,frozenset({'n1'}))
        receipt,target,layout=r.observe_reflow(board,doc,plan)
        self.assertEqual(board.snapshot(),before)
        self.assertEqual(nm._ledger(board),old)
        self.assertEqual(target.nodes['n2'],before['nodes']['n2'])
        self.assertEqual(receipt['rows'],['Client  (0,0) → (0,1)'])
        self.assertTrue(r.old_graph_exact(before,target.snapshot(),receipt))
        self.assertFalse(r.old_graph_exact(before,target.snapshot()))
        board.ack(target)
        self.assertTrue(nm._reflow_undo_exact(board,before,old))
        self.assertEqual(len(board.history),2)
        from drawvoice.persistence import save_board,load_board
        with TemporaryDirectory() as folder:
            path=Path(folder)/'board.json';save_board(path,board)
            document=json.loads(path.read_text());self.assertEqual(document['version'],4)
            self.assertEqual(document['auto_nodes'],['n1'])
            self.assertTrue(r.exact_reopen(load_board(path),board.snapshot(),nm._ledger(board)))
        board.ack(board.stage_undo())
        self.assertEqual(board.nodes,before['nodes']);self.assertEqual(board.edges,before['edges'])
        self.assertEqual(board.auto_nodes,frozenset({'n1'}));self.assertEqual(len(board.history),1)

    def test_stale_manual_duplicate_hidden_wrong_shape_and_forged_geometry(self):
        board,doc,plan=specimen();receipt,_,_=r.observe_reflow(board,doc,plan)
        cases=[lambda q:q.update(base_sha='a'*64),lambda q:q.update(document_sha='b'*64),
               lambda q:q['moves'][0].update(old=[0,0.0]),lambda q:q['moves'][0].update(new=[0,True]),lambda q:q['moves'][0].update(label="Database"),
               lambda q:q['moves'][0].update(new=[0,1.0000001]),lambda q:q['moves'].append(deepcopy(q['moves'][0])),
               lambda q:q.update(rows=[]),lambda q:q.update(target_sha='c'*64),lambda q:q.update(geometry_sha256='d'*64)]
        for change in cases:
            bogus=deepcopy(receipt);change(bogus)
            with self.assertRaises(ValueError):r.target_from_receipt(board,doc,bogus)
        # Recompute ALL hashes for an anchored-node move. Still rejected.
        forged=model_plan(board,doc,'n2',(2,1))
        with self.assertRaises(ValueError):r.observe_reflow(board,doc,forged)
        bad_board=deepcopy(board);bad_board.auto_nodes=frozenset({'n2'})
        with self.assertRaises(ValueError):r.target_from_receipt(bad_board,doc,receipt)
        with self.assertRaises(ValueError):r.target_from_receipt(board,{'revision':board.revision,'ops':doc['ops']*2},receipt)
        p=replace(plan,geometry=FrozenGeometry.capture(build_geometry(board)))
        with self.assertRaises(ValueError):r.observe_reflow(board,doc,p)

    def test_complete_synthetic_reflow_both_channels_and_adverse_receipts(self):
        for channel in ('typed','injected_final'):
            with self.subTest(channel=channel),TemporaryDirectory() as folder:
                canvas,driver=self.setup_driver(folder,channel)
                self.run_fake(canvas,driver)
                self.assertIsNone(driver.failure,driver.failure)
                self.assertTrue(driver.confirm_cleanup());report=json.loads((Path(folder)/'report.json').read_text())
                self.assertTrue(base.checked(report,driver,folder))
                rec=report['records'][2];reflow=rec['preview']['reflow'];plan=reflow['plan']
                self.assertNotEqual(reflow['overlay_sha256'],reflow['prior_diagram_sha256'])
                self.assertTrue(rec['preview']['approved']);self.assertTrue(report['recovery']['undo'])
                self.assertEqual(report['records'][3]['graph']['nodes'],report['records'][1]['graph']['nodes'])
                self.assertEqual(report['records'][3]['ledger_after']['auto_nodes'],['n1','n2'])
                self.assertTrue(plan['moves'])
                self.assertEqual(report['worker_calls'][2]['validation'][0]['result'],'layout-rejected')
                for move in plan['moves']:
                    node=rec['graph']['nodes'][move['id']];self.assertEqual([node['x'],node['y']],move['new'])
                faults=[lambda q:q['records'][2]['preview'].pop('reflow'),
                        lambda q:q['worker_calls'][2]['validation'][0].update(result='fit'),
                        lambda q:q['worker_calls'][2]['validation'].clear(),
                        lambda q:q['worker_calls'][2]['validation'][0].update(document_sha='7'*64),
                        lambda q:q['worker_calls'][2]['validation'][0].update(route_deadline_ns=0),
                        lambda q:q['records'][2]['preview']['host_timing'].update(present_by_ns=5_000_000_000),
                        lambda q:q['records'][2]['preview']['host_timing'].update(model_received_ns=2_000_000_000),
                        lambda q:q['records'][2]['preview']['reflow']['plan']['moves'][0].update(new=[5,1]),
                        lambda q:q['records'][2]['preview']['reflow']['move_pixels'].pop(3),
                        lambda q:q['records'][2]['preview']['reflow']['thumbnail_labels'].reverse(),
                        lambda q:q['records'][2]['preview']['reflow'].update(prior_diagram_sha256='e'*64),
                        lambda q:q['records'][2]['graph']['nodes']['n1'].update(x=3),
                        lambda q:q['records'][2]['graph']['edges']['e1'].update(label='Changed handle'),
                        lambda q:q['records'][2]['ledger_after']['position_history'].clear(),
                        lambda q:q['records'][3]['ledger_after'].update(auto_nodes=['n1']),
                        lambda q:q['records'][2]['preview']['reflow']['thumbnail_labels'][0].update(
                            {k:v for k,v in q['records'][2]['preview']['approve_pixels'].items() if k!='text'})]
                for fault in faults:
                    bad=deepcopy(report);fault(bad)
                    self.assertFalse(base.checked(bad,driver,folder))
                # Valid v4 shape and fresh artifact hash do not legitimize a
                # changed auto-membership set on disk.
                path=Path(folder)/'final.drawvoice.json';want_bytes=path.read_bytes()
                doc=json.loads(want_bytes);doc['auto_nodes']=['n1'];path.write_text(json.dumps(doc))
                bad=deepcopy(report);bad['recovery_artifacts']['saved_board']=nm._artifact_evidence(path)
                self.assertFalse(base.checked(bad,driver,folder));path.write_bytes(want_bytes)
                self.assertTrue(base.checked(report,driver,folder))

    def test_host_timing_resealed_before_worker_issue_or_actual_read_rejected(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder)
            self.run_fake(canvas,driver);self.assertIsNone(driver.failure);self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/'report.json').read_text())
            self.assertTrue(base.checked(report,driver,folder))
            # Reproduce the previous timing-gap exploit: shift the launch and
            # all external observations forward while leaving accepted_ns=0.
            # Keep the previous arithmetic satisfied, and reseal the JSON.
            bad=deepcopy(report);delta=500_000_000
            for k in bad['child_clock']:bad['child_clock'][k]+=delta
            for call in bad['worker_calls']:
                call['observed_ns']+=delta;call['returned_ns']+=delta
                for key in call['dispatch']:call['dispatch'][key]+=delta
                for response in call['responses']:
                    for key in ('received_ns','reported_ns'):response[key]+=delta
                for row in call['validation']:
                    for key in ('started_ns','ended_ns','controller_deadline_ns'):row[key]+=delta
            for image in bad['images']:image['observed_ns']+=delta
            bad['initial_frame']['observed_ns']+=delta
            for rec in bad['records']:
                rec['issued_ns']+=delta;rec['frame']['observed_ns']+=delta
                preview=rec.get('preview')
                if preview:
                    preview['observed_ns']+=delta
                    for key in preview['host_timing']:preview['host_timing'][key]+=delta
            # Coherent rebasing is a valid positive control. Shift back only
            # the accepted time and its associated deadlines: the previous
            # arithmetic still held, but now they predate the observed issue.
            self.assertTrue(base.checked(bad,driver,folder))
            for rec in bad['records']:
                preview=rec.get('preview')
                if preview:
                    for key in ('accepted_ns','model_deadline_ns','turn_deadline_ns','present_by_ns'):
                        preview['host_timing'][key]-=delta
            self.assertFalse(base.checked(bad,driver,folder))
            # Each witness must agree with its actual bound, not merely fall
            # somewhere in the 4-second interval.
            for fault in (lambda q:q['records'][2]['preview']['host_timing'].update(observed_preview_ns=1),
                          lambda q:q['records'][2].update(issued_ns=1),
                          lambda q:q['worker_calls'][2].update(returned_ns=1),
                          lambda q:q['images'][-2].update(observed_ns=1),
                          lambda q:q['records'][2]['preview'].update(observed_ns=1)):
                bad=deepcopy(report);fault(bad);self.assertFalse(base.checked(bad,driver,folder))

    def test_original_budget_must_bind_exact_return_and_confirmed_read(self):
        timing=dict(accepted_ns=500_000_000,model_deadline_ns=2_500_000_000,
                    model_received_ns=700_000_000,turn_deadline_ns=4_500_000_000,
                    present_by_ns=4_500_000_000,observed_preview_ns=1_000_000_000)
        witness=dict(issued_ns=450_000_000,returned_ns=650_000_000,worker_bound_ns=400_000_000)
        r.verify_host_timing(timing,550_000_000,1_000_000_000,**witness)
        for patch in ({'issued_ns':525_000_000},{'returned_ns':725_000_000}):
            with self.assertRaises(ValueError):
                r.verify_host_timing(timing,550_000_000,1_000_000_000,**{**witness,**patch})
        with self.assertRaises(ValueError):
            r.verify_host_timing(timing,550_000_000,1_000_000_001,**witness)

    def test_fabricated_reflow_despite_actual_direct_fit_is_refused(self):
        with TemporaryDirectory() as folder:
            canvas,driver=self.setup_driver(folder);canvas.fabricate=True
            self.run_fake(canvas,driver)
            self.assertEqual(driver.failure,"frame-capture")
            self.assertTrue(driver.calls[-1]['validation'])
            self.assertEqual(driver.calls[-1]['validation'][0]['result'],"fit")
            self.assertFalse(canvas.controller.board.edges)
            self.assertFalse(driver.preview['approved'])
            self.assertTrue(driver.confirm_cleanup())
            report=json.loads((Path(folder)/'report.json').read_text())
            self.assertFalse(base.checked(report,driver,folder))

    def test_missing_move_or_thumbnail_refused_before_click(self):
        for which in ('move','thumb'):
            with self.subTest(which=which),TemporaryDirectory() as folder:
                canvas,driver=self.setup_driver(folder)
                def sabotage(c,d):
                    sheet=nm._reflow_sheet(c)
                    if sheet:
                        if which=='move':
                            obj=next(o for o in sheet.submobjects if getattr(o,'text','')==c.shown_proposal.reflow.rows[0])
                            sheet.submobjects.remove(obj)
                        else:sheet.submobjects[-1].submobjects[0].text='Wrong node label'
                self.run_fake(canvas,driver,fault=sabotage)
                self.assertEqual(driver.failure,'frame-capture')
                self.assertFalse(canvas.controller.board.edges)
                self.assertFalse(driver.preview['approved'])

    def test_injected_provenance_tamper_fails_without_credit(self):
        from drawvoice.controller import Controller
        class Corrupted(Controller):
            def ack(self,*a,**kw):
                value=super().ack(*a,**kw)
                if value:self.board.position_history.clear()
                return value
        with patch("m6_support.replay.Controller",Corrupted):
            result=injected_replay(base.tiny_captioned())
        self.assertFalse(result["score"]["public_graph_exact"])
        self.assertEqual(result["failure"]["phase"],"wrong-ack-or-atomic-undo")
        self.assertIsNone(result["failure"]["ledger_after"])

    @skipUnless(os.environ.get("DRAWVOICE_TEST_M6_PUBLIC_MATRIX")=="1",
                "opt-in wall-clock public layout capability (not native/model acceptance)")
    def test_actual_public_stripe_injected_reflow_first_attempt(self):
        for variant,expected in (('forward',[24,25]),('alternate',[23])):
            result=injected_replay(load_corpus()['stripe'],variant,files=True)
            self.assertIsNone(result['failure'],None if result['failure'] is None else
                {k:result['failure'].get(k) for k in ('turn','phase','reason')})
            self.assertTrue(result['score']['public_graph_exact'])
            self.assertEqual([row['turn'] for row in result['reflows']],expected)
            self.assertTrue(all(result['recovery'].values()))
