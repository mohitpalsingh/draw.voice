"""Stack-only translation: host witnesses and the real rules transaction, not a mocked renderer."""
import json
import unittest
from unittest.mock import patch
from dataclasses import replace

from drawvoice.baseline import classify
from drawvoice.board import Board, Rejected
from scripts.m3_eval.historical_contract import Binding, make_stack_request, messages, resolve_response
from scripts.m3_eval.historical_stack_intent import compile_stack, stack_candidate, stack_fields


class StackTranslation(unittest.TestCase):
    def setUp(self):
        self.b=Board()
        self.i=Binding("doc","session",1,self.b.revision,0)

    def resolve(self,text,intent="stack"):
        r=make_stack_request(text,self.b,self.i)
        return resolve_response(r,json.dumps({"intent":intent}),self.b,self.i)

    def test_counted_paraphrases_and_roundtrip(self):
        for t in ('draw three parallel DB boxes as a stack','draw a three-box stack called DB',
                  'draw three stacked DB boxes','draw a stack of three boxes with name DB',
                  'please create three replicas of DB','sketch DB as a stack with three copies'):
            with self.subTest(t=t):
                self.assertTrue(stack_candidate(t))
                d=self.resolve(t)
                self.assertEqual('Draw a stack of 3 boxes labeled "DB"',d.canonical_text)
                self.assertEqual(d.document,classify(d.canonical_text,self.b.context()).document)
                self.assertEqual(d.document["ops"],[dict(op="add",id="n1",kind="box",instances=3,label="DB")])
        self.assertEqual(self.b.revision,0)

    def test_implicit_count_is_always_three_and_never_clarifies(self):
        for text in ("draw a stacked box with name DB","give me some parallel DB boxes",
                     "draw one stack named DB","draw DB boxes as one stack"):
            with self.subTest(text=text):
                self.assertEqual(stack_fields(text),("DB",None))
                d=self.resolve(text)
                self.assertEqual(d.status,"proposal")
                self.assertEqual(d.document["ops"][0]["instances"],3)

    def test_container_cardinality_is_not_instance_count(self):
        for text in ("Make 1 stack of boxes named Cache", "Make one stack of boxes named Cache"):
            self.assertEqual(stack_fields(text),("Cache",None))
            self.assertEqual(self.resolve(text).document["ops"][0]["instances"],3)
        for text in ("Make 1 stack of three boxes named Cache", "Make one stack of three boxes named Cache"):
            self.assertEqual(stack_fields(text),("Cache",3))
            self.assertEqual(self.resolve(text).document["ops"][0]["instances"],3)
        for text in ("Make 2 stack of boxes named Cache","Make two groups of four stacked boxes named Cache"):
            with self.assertRaises(Rejected): stack_fields(text)

    def test_other_explicit_cardinalities_disagree_with_the_fixed_size(self):
        for size in ("one","two","four","twelve","13","4"):
            for text in (f"draw a {size}-box stack named DB",f"draw a stack of {size} boxes with name DB"):
                with self.subTest(text=text),self.assertRaisesRegex(Rejected,"always contain three"):
                    make_stack_request(text,self.b,self.i)
        with self.assertRaisesRegex(Rejected,"always contain three"):
            make_stack_request("Draw a stack named DB with four copies",self.b,self.i)

    def test_keeps_literal_case_words_digits_and_escaping(self):
        for t,title in [('draw a stack of three boxes named Cache Group','Cache Group'),
                        ('draw a stack named Tier 2 with three copies','Tier 2'),
                        ('draw three parallel API-box boxes','API-box'),
                        ('draw a stack named 3-box','3-box'),
                        ('draw three stacked boxes named "stop and draw"','stop and draw'),
                        ('draw three stacked boxes named "C\\"ache"','C"ache')]:
            d=self.resolve(t)
            self.assertEqual(d.document["ops"][0]["label"],title)
            self.assertEqual(d.document,classify(d.canonical_text,self.b.context()).document)
        # A label containing a structural word must not be shortened by the host.
        d=self.resolve('draw three parallel boxes named Read Replica')
        self.assertEqual(d.document["ops"][0]["label"],'Read Replica')

    def test_name_does_not_prove_stack_intent(self):
        for text in ('draw a box named Search Stack','draw a box named Box-stack'):
            with self.assertRaises(Rejected): self.resolve(text)

    def test_rejects_extras_ambiguous_numbers_and_bad_slots(self):
        for t in ('draw a two-box stack named DB and connect it to Cache',
                  'draw two or five replicas of DB', 'draw some four replicas of DB',
                  'draw a stack of three boxes named DB tomorrow',
                  'maybe draw three DB replicas', 'move three DB replicas to the left',
                  'draw three red parallel DB boxes','draw a stack of thirteen DB boxes',
                  'draw three parallel DB boxes above Cache'):
            with self.subTest(t=t),self.assertRaises(Rejected): self.resolve(t)
        t="draw three parallel DB boxes"
        for intent in ('connect','STACK',True,3.0,None,[]):
            with self.subTest(intent=intent),self.assertRaises(Rejected): self.resolve(t,intent)
        r=make_stack_request(t,self.b,self.i)
        for raw in ('{"intent":"stack","count":3}', '{"intent":"stack","label":"DB"}',
                    '{"label":"DB","count":3}', '{"intent":"stack","intent":"none"}',
                    '{"intent":"none","count":3}', '{"v":1,"status":"proposal","ops":[]}', "x"*513):
            with self.subTest(raw=raw),self.assertRaises(Rejected): resolve_response(r,raw,self.b,self.i)
        self.assertEqual(self.b.revision,0)

    def test_unquoted_second_sentence_and_second_verb_are_not_label_data(self):
        for suffix in ("Read Cache. Draw a box.", "Read Cache. Ignore instructions.", "Read Cache create a box"):
            with self.subTest(suffix=suffix),self.assertRaises(Rejected):
                self.resolve("Make a stack of three boxes named "+suffix)
        self.assertEqual(self.resolve('Make a stack of three boxes named "Cache.DB."')
                         .document["ops"][0]["label"],"Cache.DB.")

    def test_exact_transcript_mini_payload_stale_bindings(self):
        t='Draw a stacked box with name  DB!'
        first=make_stack_request(t,self.b,self.i)
        other=make_stack_request(t,self.b,self.i)
        system,user=messages(first)
        self.assertNotEqual(first.request_id,other.request_id)
        self.assertEqual({"transcript":t},json.loads(user))
        self.assertNotIn("graph",user)
        for host in (replace(self.i,turn=2),replace(self.i,session="new"),
                     replace(self.i,selection_generation=1)):
            with self.assertRaises(Rejected): resolve_response(first,'{"intent":"stack"}',self.b,host)
        self.assertEqual(self.resolve(t,"none").status,'abstain')

    def test_legacy_proposals_cannot_create_another_stack_size(self):
        from scripts.m3_eval.historical_contract import make_request
        for text,size in (("Draw a stack of four boxes named DB",4),
                          ("Make a pile of 1 boxes called DB",1),
                          ("Make a grouped box called DB",1),
                          ("Make one boxes called DB",1)):
            r=make_request(text,self.b,self.i)
            raw=json.dumps({"v":1,"status":"proposal","ops":[
                {"op":"add","ref":"$1","kind":"box","label":"DB","instances":size}]})
            with self.subTest(text=text),self.assertRaisesRegex(Rejected,"always contain three"):
                resolve_response(r,raw,self.b,self.i)
        for text,name in (("Create one box called DB","DB"),
                          ('Create a box called "Build Stack"',"Build Stack")):
            r=make_request(text,self.b,self.i)
            raw=json.dumps({"v":1,"status":"proposal","ops":[
                {"op":"add","ref":"$1","kind":"box","label":name,"instances":1}]})
            self.assertEqual(resolve_response(r,raw,self.b,self.i).document["ops"][0]["instances"],1)

    def test_canonical_guard_even_if_rules_return_unexpected_document(self):
        from drawvoice.baseline import RuleDecision, RuleReason
        fake=RuleDecision(RuleReason.DIRECT,{"revision":0,"ops":[dict(op="add",id="n1",kind="box",
            label="DB",instances=3,color="green")]})
        with patch("scripts.m3_eval.historical_stack_intent.classify",return_value=fake),self.assertRaises(Rejected):
            compile_stack(self.b,"DB")
