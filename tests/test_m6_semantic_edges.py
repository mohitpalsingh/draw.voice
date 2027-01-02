"""Injected replies exercise production Commands contracts, not inference or native paint."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree

from drawvoice.app import _runtime_controller, options
from drawvoice.board import Board, Rejected
from drawvoice.geometry import build_geometry
from drawvoice.model_authority import compile_plan, PlanError
from drawvoice.persistence import export_svg, load_board, save_board
from drawvoice.voice import VoiceEvent


def packet(*ops):
    return json.dumps({"v": "plan", "ops": list(ops)})


def stored(c):
    return copy.deepcopy((c.board.snapshot(), c.board.next_ids, c.board.next_labels,
                          c.board.history, c.board.redo_history))


def harness(voice=False):
    c = _runtime_controller(options([]))
    c.clock = lambda: 0.
    if voice:
        c.begin(91)
        c.receive(VoiceEvent(c.session, "ready"))
    return c


def submit(c, text, *ops):
    if c.session is not None:
        c.receive(VoiceEvent(c.session, "final", c.last_final + 1, text))
    else:
        assert c.submit(text)
    q = c.route(c.advance(), worker_ready=True)
    assert q is not None and q.transcript == text
    return c.model_result(q, packet(*ops))


class SemanticEdgeTests(TestCase):
    def nodes(self, c):
        for text, plan in (("Make a box called Input Port.", "BOX Input Port"),
                           ("Draw a stacked box named Compute Pool.", "STACK Compute Pool")):
            self.assertTrue(submit(c, text, plan))
            self.assertTrue(c.ack(c.staged[0]))

    def reviewed(self, c, text, op, rows):
        before = stored(c)
        self.assertFalse(submit(c, text, op))
        shown = c.reviewable_proposal()
        self.assertIsNotNone(shown, (c.status, c.last_model_diagnostic))
        self.assertEqual(shown.rows, rows)
        self.assertFalse(c.approve_proposal(shown))
        self.assertIsNone(c.staged)
        c.proposal_presented(shown)
        self.assertTrue(c.approve_proposal(shown))
        self.assertFalse(c.approve_proposal(shown))
        self.assertEqual(stored(c), before)
        token = c.staged[0]
        self.assertTrue(c.preflight_frame(token))
        self.assertTrue(c.ack(token))
        self.assertFalse(c.ack(token))
        self.assertEqual(len(c.board.history), len(before[3]) + 1)
        return shown

    def test_both_script_orders_speech_and_typed_two_flows_reverse_undo_and_v3(self):
        for voice in (False, True):
            c = harness(voice)
            self.nodes(c)
            steps = (
                ('Connect Input Port to Compute Pool with the caption "call: stream open".',
                 'Input Port', 'Compute Pool', 'call: stream open', 'Arrow'),
                ('Draw an arrow into Compute Pool from Input Port and caption it "write: stream bytes".',
                 'Input Port', 'Compute Pool', 'write: stream bytes', 'Arrow 1'),
                ('Connect Compute Pool to Input Port with caption "data: stream result".',
                 'Compute Pool', 'Input Port', 'data: stream result', 'Arrow 2'),
            )
            for i,(text,a,b,cap,handle) in enumerate(steps,1):
                plan = f'CONNECT {a} -> {b} : {cap}'
                self.reviewed(c, text, plan, (f'From box: {a}', f'To box: {b}', f'{handle}: "{cap}"'))
                edge = c.board.edges[f'e{i}']
                self.assertEqual((edge['from'], edge['to'], edge['heads'], edge['label'], edge['caption']),
                                 ('n1' if i<3 else 'n2','n2' if i<3 else 'n1','end',handle,cap))
                self.assertEqual(build_geometry(c.board).edges[f'e{i}'].label.value, cap)
            self.assertEqual(len({edge.path for edge in build_geometry(c.board).edges.values()}), 3)
            with TemporaryDirectory() as d:
                f = Path(d) / 'board.json'
                save_board(f, c.board)
                self.assertEqual(json.loads(f.read_text())['version'],4)
                opened = load_board(f)
                self.assertEqual(opened.snapshot(), c.board.snapshot())
                self.assertEqual(opened.next_ids, c.board.next_ids)
                self.assertEqual(opened.next_labels, c.board.next_labels)
                image = Path(d) / 'board.svg'
                export_svg(image, opened)
                svg = ElementTree.parse(image)
                labels = [item.text for item in svg.findall('.//{*}text')]
                for _,_,_,cap,handle in steps:
                    self.assertIn(cap, labels)
                    self.assertNotIn(handle,labels)
                self.assertEqual({p.get('data-tip') for p in svg.findall('.//{*}polygon[@data-tip]')},
                                 {'e1','e2','e3'})
            self.assertTrue(c.undo_from_ui())
            self.assertTrue(c.ack(c.staged[0]))
            self.assertEqual(tuple(c.board.edges),('e1','e2'))
            self.assertEqual(c.board.edges['e2']['caption'],'write: stream bytes')
            self.assertEqual(c.board.next_labels['Arrow'],3)

    def test_no_synthesis_no_review_on_reversed_omitted_modified_or_extra(self):
        first = 'Connect Input Port to Compute Pool with the caption "call: stream open".'
        second = 'Draw an arrow into Compute Pool from Input Port and caption it "call: stream open".'
        correct = 'CONNECT Input Port -> Compute Pool : call: stream open'
        for voice in (False, True):
            for text,ops in [
                (first,('CONNECT Compute Pool -> Input Port : call: stream open',)),
                (second,('CONNECT Compute Pool -> Input Port : call: stream open',)),
                (first,('CONNECT Input Port -> Compute Pool',)),
                (first,('CONNECT Input Port -> Compute Pool : data: stream open',)),
                (first,('CONNECT Input Port -> Compute Pool : call: stream Open',)),
                (first,('CONNECT Input Port -> Compute Pool : stream open',)),
                (first.replace('Compute Pool','Compute'),(correct,)),
                (first.replace('with the','and maybe use the'),(correct,)),
                (first+' Also add a node.',(correct,)),
                (first.replace('stream open','requests or undo'),
                    ('CONNECT Input Port -> Compute Pool : call: requests or undo',)),
                (first,(correct,'BOX Extra')),
                ('Connect Input Port to Compute Pool.',(correct,)),
                (first.replace('stream open','stream never mind'),
                    ('CONNECT Input Port -> Compute Pool : call: stream never mind',)),
            ]:
                with self.subTest(voice=voice,text=text,ops=ops):
                    c=harness(voice)
                    self.nodes(c)
                    before=stored(c)
                    self.assertFalse(submit(c,text,*ops))
                    self.assertIsNone(c.reviewable_proposal())
                    self.assertIsNone(c.staged)
                    self.assertEqual(stored(c), before)

    def test_retracted_literals_never_stage_or_offer_approval_on_either_channel(self):
        for voice in (False, True):
            for tail in ('never mind', 'Nevermind', 'forget that', 'scratch that', 'wait', 'abort'):
                with self.subTest(voice=voice, tail=tail):
                    c=harness(voice)
                    before=stored(c)
                    self.assertFalse(submit(c,'Draw a box named RAM '+tail,'BOX RAM '+tail))
                    self.assertIsNone(c.staged)
                    self.assertIsNone(c.reviewable_proposal())
                    self.assertEqual(stored(c), before)
        c=harness()
        self.assertTrue(submit(c,'Draw a box named "RAM never mind".','BOX RAM never mind'))
        self.assertTrue(c.ack(c.staged[0]))
        self.assertEqual(c.board.nodes['n1']['label'], 'RAM never mind')

    def test_namespace_not_caption_parallel_dedup_and_blank_legacy_mixed(self):
        b = Board()
        def publish(*ops):
            b.ack(b.stage(compile_plan(packet(*ops), b).document))
        publish('BOX Alpha','BOX Beta','CONNECT $1 -> $2 : queue')
        publish('BOX Queue')  # okay: captions are not object handles
        publish('CONNECT Beta -> Alpha : queue')  # reverse role is distinct
        for op in ('BOX Arrow', 'CONNECT Alpha -> Beta : Queue', 'CONNECT Alpha -> Beta',
                   'CONNECT queue -> Beta : alpha'):
            # Last op can resolve the newly named BOX Queue, never the caption.
            if op.startswith('CONNECT queue ->'):
                self.assertEqual(compile_plan(packet(op), b).document['ops'][0]['from'], 'n3')
            else:
                with self.assertRaises(PlanError):
                    compile_plan(packet(op), b)
        publish('RENAME Arrow : Backlog')
        self.assertEqual((b.edges['e1']['caption'],b.edges['e1']['label']),('queue','Backlog'))
        b.apply({'revision':b.revision,'ops':[{'op':'connect','id':'e17','from':'n1','to':'n3','label':''}]})
        with self.assertRaises(PlanError):
            compile_plan(packet('CONNECT Alpha -> Queue : write: job'), b)
        with TemporaryDirectory() as d:
            path=Path(d)/'mixed.json'; save_board(path,b)
            self.assertEqual(load_board(path).snapshot(),b.snapshot())
            for edit in (
                lambda doc: doc.update(version=2),
                lambda doc: doc['edges'][0].update(caption=''),
                lambda doc: doc['edges'][0].update(label=''),
                lambda doc: doc['edges'][0].update(label='Alpha'),
                lambda doc: doc['edges'][0].update(heads='none'),
                lambda doc: doc['edges'][0].update(relation='outside-schema'),
            ):
                save_board(path,b)
                doc=json.loads(path.read_text())
                edit(doc); path.write_text(json.dumps(doc)); before=path.read_bytes()
                with self.assertRaises(Rejected):
                    load_board(path)
                self.assertEqual(path.read_bytes(),before)

    def test_v1_v2_label_like_caption_preserved_and_never_parsed_on_open(self):
        b = Board()
        b.apply({'revision':0,'ops':[{'op':'add','id':'n1','kind':'box','label':'Cloud'},
                                      {'op':'add','id':'n2','kind':'box','label':'Core'},
                                      {'op':'connect','id':'e1','from':'n2','to':'n1','label':'event: ping'}]})
        with TemporaryDirectory() as d:
            path=Path(d)/'legacy.json'; save_board(path,b)
            for v in (2,1):
                doc=json.loads(path.read_text())
                doc.pop('auto_nodes',None);doc.update(version=v)
                if v==1:
                    doc.pop('next_labels')
                path.write_text(json.dumps(doc)); original=path.read_bytes()
                restored=load_board(path)
                self.assertEqual(restored.auto_nodes,frozenset())
                self.assertNotIn('caption',restored.edges['e1'])
                self.assertEqual(restored.edges['e1']['label'],'event: ping')
                self.assertEqual(build_geometry(restored).edges['e1'].label.value,'event: ping')
                self.assertEqual(restored.snapshot(),b.snapshot())
                self.assertEqual(path.read_bytes(),original)

    def test_publish_and_receiver_first_consume_are_model_authored_review_only(self):
        p = 'Upload Coordinator publishes a transcoding job to Job Queue.'
        q = 'Transcoding Workers consume jobs from Job Queue.'
        for voice in (False,True):
            c=harness(voice)
            for name,kind in (('Upload Coordinator','BOX'),('Job Queue','BOX'),('Transcoding Workers','STACK')):
                desc='a stacked box' if kind=='STACK' else 'a box'
                self.assertTrue(submit(c,f'Draw {desc} named {name}.',f'{kind} {name}'))
                self.assertTrue(c.ack(c.staged[0]))
            for text,plan in (
                    (p, 'CONNECT Job Queue -> Upload Coordinator'),
                    (q, 'CONNECT Transcoding Workers -> Job Queue'),
                    (q, 'CONNECT Job Queue -> Transcoding Workers : jobs'),
                    (p.replace('a transcoding job','jobs then delete RAM'), 'CONNECT Upload Coordinator -> Job Queue'),
                    (p.replace('a transcoding job','nothing'), 'CONNECT Upload Coordinator -> Job Queue'),
                    (q.replace('jobs','zero jobs'), 'CONNECT Job Queue -> Transcoding Workers'),
                    (q.replace('jobs','jobs never mind'), 'CONNECT Job Queue -> Transcoding Workers'),
                    (q+' Also rename Job Queue.', 'CONNECT Job Queue -> Transcoding Workers')):
                before=stored(c)
                self.assertFalse(submit(c,text,plan))
                self.assertIsNone(c.reviewable_proposal())
                self.assertIsNone(c.staged)
                self.assertEqual(stored(c),before)
            for text,a,b,handle in ((p,'Upload Coordinator','Job Queue','Arrow'),
                                    (q,'Job Queue','Transcoding Workers','Arrow 1')):
                self.reviewed(c,text,f'CONNECT {a} -> {b}',
                              (f'Existing box: {a}',f'Existing box: {b}',f'{handle}: {a} → {b}'))
            self.assertEqual([(e['from'],e['to']) for e in c.board.edges.values()],[('n1','n2'),('n2','n3')])
            self.assertTrue(all('caption' not in e for e in c.board.edges.values()))

    def test_explicit_replica_label_is_one_stack_not_a_quantity(self):
        for voice in (False,True):
            c=harness(voice)
            for name in ('Model Replicas', 'Cache Replicas'):
                self.assertTrue(submit(c,'Draw a stacked box with label '+name+'.','STACK '+name))
                self.assertIsNone(c.reviewable_proposal())
                self.assertTrue(c.ack(c.staged[0]))
            self.assertEqual(c.board.nodes['n1']['instances'],3)
            for tail in ('two replicas','zero replicas','extra replicas','new replicas','count replicas',
                         'Model 3 replicas','wait replicas','Model Replicas never mind','Model Replicas then stop'):
                self.assertFalse(submit(c,'Add a stacked box called '+tail,'STACK '+tail))
                self.assertIsNone(c.reviewable_proposal())
                self.assertIsNone(c.staged)
                self.assertEqual(tuple(c.board.nodes),('n1','n2'))
