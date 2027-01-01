"""Public regression gates and scoring adversaries. Never opens the sealed archive."""
import importlib.util
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location('m3_eval_'+name,ROOT/'scripts/m3_eval'/f'{name}.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
transport=module('score');metrics=module('metrics')
from drawvoice.baseline import propose
from drawvoice.controller import Controller
from drawvoice.voice import VoiceEvent


class FrozenProtocol(unittest.TestCase):
    def test_public_hashes_and_held_container_seal_without_unsealing(self):
        folder=ROOT/'tests/fixtures/m3_eval'
        seal=json.loads((folder/'seal.json').read_text())
        self.assertEqual(transport.sha(folder/'held-v1.zip'),seal['held_archive_sha256'])
        self.assertEqual(transport.sha(ROOT/'scripts/m3_eval/metrics.py'),seal['scorer_sha256'])
        self.assertEqual(sum(seal['groups'].values()),130)
        for name,want in seal['dev'].items():
            self.assertEqual(transport.sha(folder/('dev-'+name)),want)

    def test_no_credit_for_plausible_dsl_partial_extra_reversed_or_double_revision(self):
        files=ROOT/'tests/fixtures/m3_eval'
        case=json.loads((files/'dev-inputs.json').read_text())[9]
        g=json.loads((files/'dev-gold.json').read_text())[9]
        correct=dict(after=g['expected'],ack=True,reversible=True)
        self.assertTrue(metrics.evaluate(case,g,correct)['correct'])
        for key in ('instances','x','y','label','kind','color'):
            bad=deepcopy(correct);bad['after']['nodes'][-1][1][key]='wrong'
            self.assertFalse(metrics.evaluate(case,g,bad)['correct'],key)
        for what in ('reverse','extra','revision','history','heads','proposal','clarify'):
            record=deepcopy(correct); edge=record['after']['edges'][0][1]
            if what=='reverse': edge['from'],edge['to']=edge['to'],edge['from']
            if what=='extra':record['after']['nodes'].append(['n99',{}])
            if what=='revision':record['after']['revision']+=1
            if what=='history':record['after']['undo_depth']+=1
            if what=='heads':edge['heads']='both'
            if what=='proposal':record['proposal_matches']=False
            if what=='clarify':record.update(after=case['initial'],ack=False)
            self.assertFalse(metrics.evaluate(case,g,record)['correct'],what)
        self.assertFalse(metrics.evaluate(case,g,dict(correct,reversible=False))['correct'])

    def test_choice_requires_correct_ordered_targets(self):
        state=dict(nodes=[],edges=[])
        case=dict(initial=state);g=dict(expected=state,intent='choice',allowed_ids=['n2','n4'])
        self.assertFalse(metrics.evaluate(case,g,dict(after=state,status='Which?',choice_ids=['n4','n2']))['correct'])
        self.assertTrue(metrics.evaluate(case,g,dict(after=state,status='Which?',choice_ids=['n2','n4']))['correct'])
        self.assertFalse(metrics.evaluate(case,g,dict(after=state,error='malformed',choice_ids=['n2','n4']))['correct'])


class RealFinalTranscripts(unittest.TestCase):
    def setUp(self):
        self.c=Controller(whole_turn=False); self.c.begin(17);self.c.receive(VoiceEvent(17,'ready'));self.n=0
        self.say('Draw a box labeled RAM');self.say('Draw a box labeled CPU')
        self.seed=transport.snap(self.c.board)
    def say(self,text):
        self.n+=1
        return transport.deliver(self.c,text,self.n,propose)
    def test_retracted_label(self):
        self.say('Draw a box labeled Redis actually no')
        self.assertEqual(transport.snap(self.c.board),self.seed)
    def test_hedged_label(self):
        self.say('Draw a box labeled Kafka maybe later')
        self.assertEqual(transport.snap(self.c.board),self.seed)
    def test_second_displayed_id_exactly_once(self):
        self.say('Draw a box labeled RAM')
        graph=transport.snap(self.c.board)
        result=self.say('Connect RAM to CPU')
        self.assertEqual(result['choice_ids'],['n1','n3']);self.assertEqual(transport.snap(self.c.board),graph)
        self.say('the second one')
        self.assertEqual(self.c.board.edges.get('e1'),dict(label='',color='white',direction='auto',heads='end',**{'from':'n3','to':'n2'}))
        self.assertEqual([r[0] for r in transport.snap(self.c.board)['nodes']],['n1','n2','n3'])
        self.assertEqual((len(self.c.board.history),self.c.board.revision),(4,4));self.assertFalse(self.c.speech_paused)
    def test_compound_and_one_undo(self):
        self.say('Draw a box labeled Kafka then connect it to CPU'); b=self.c.board
        self.assertEqual(list(b.nodes),['n1','n2','n3'])
        self.assertEqual([(x['label'],x['instances']) for x in b.nodes.values()],[('RAM',1),('CPU',1),('Kafka',1)])
        self.assertEqual(b.edges.get('e1'),dict(label='',color='white',direction='auto',heads='end',**{'from':'n3','to':'n2'}))
        self.assertEqual((len(b.history),b.revision),(3,3));self.say('undo')
        restored=transport.snap(b)
        for key in ('nodes','edges','last','undo_depth'):self.assertEqual(restored[key],self.seed[key],key)
        self.assertEqual((b.revision,len(b.redo_history)),(4,1))
    def check_edge(self,text,frm,to):
        self.say(text);s=transport.snap(self.c.board)
        self.assertEqual(s['nodes'],self.seed['nodes'])
        self.assertEqual(s['edges'],[['e1',{'from':frm,'to':to,'color':'white','label':'','direction':'auto','heads':'end'}]])
        self.assertEqual((s['revision'],s['undo_depth']),(3,3))
    def test_polite_edge(self):self.check_edge('Can you connect RAM to CPU?','n1','n2')
    def test_return_edge(self):self.check_edge('Connect CPU back to RAM','n2','n1')


if __name__=='__main__':unittest.main()
