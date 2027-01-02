"""Exercise the production subprocess request loop without loading a model."""
from contextlib import contextmanager
from io import BytesIO
import json
from types import SimpleNamespace
import unittest

from drawvoice.board import Board
from drawvoice.gemma_wire import GEMMA_COMMAND_KIND, TRANSACTION_SCHEMA
from drawvoice.npu_worker import MAX_LINE, serve
from drawvoice.planner_contract import Binding, make_gemma_request, messages


class WorkerProtocol(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.replies=[]
        self.api=SimpleNamespace(
            ConstrainedDecodingConfig=lambda **kwargs:kwargs,
            LiteRtLmConstraintProviderType=SimpleNamespace(LL_GUIDANCE="checked-provider"),
            SamplerConfig=lambda **kwargs:kwargs,
            ResponseFormat=SimpleNamespace(json=lambda schema: ("structured",schema)),
        )
        self.engine=SimpleNamespace(create_conversation=self.conversation)
        transcript="  um, draw a CPU labeled box "
        self.request=make_gemma_request(transcript,Board(),Binding("d",1,1,0,0))
        system,user=messages(self.request)
        self.row=dict(kind=GEMMA_COMMAND_KIND,request_id=self.request.request_id,
                      system=system,user=user,schema=TRANSACTION_SCHEMA)

    @contextmanager
    def conversation(self, **kwargs):
        self.calls.append(("open",kwargs))
        def answer(text, **options):
            self.calls.append(("send",text,options))
            return '{"v":"plan","ops":["BOX CPU"]}'
        try:
            yield SimpleNamespace(send_message=answer)
        finally:
            self.calls.append(("close",))

    def run_rows(self, *rows):
        data=b"".join((json.dumps(row,ensure_ascii=False)+"\n").encode() for row in rows)
        serve(self.engine,self.api,BytesIO(data),lambda **row:self.replies.append(row))

    def test_one_live_format_pinned_budget_correlation_and_verbatim(self):
        self.run_rows(self.row)
        self.assertEqual(self.replies,[{"ready":True},
                         {"text":'{"v":"plan","ops":["BOX CPU"]}',"metrics":{},"request_id":self.request.request_id}])
        self.assertEqual([c[0] for c in self.calls],["open","send","close"])
        self.assertEqual(self.calls[0][1]["max_output_tokens"],64)
        self.assertEqual(self.calls[0][1]["sampler_config"],{"temperature":0.0})
        self.assertEqual(self.calls[0][1]["constrained_decoding_config"],
                         {"enable":True,"provider":"checked-provider"})
        self.assertEqual(self.calls[1][1],self.request.transcript)
        self.assertEqual(self.calls[1][2],{"response_format":("structured",TRANSACTION_SCHEMA)})

    def test_legacy_unknown_missing_or_mismatched_wire_never_infers(self):
        rows=[
            {"system":"discard","user":"discard"},
            dict(self.row,kind="stack_intent"),dict(self.row,kind="experiment_d"),
            dict(self.row,kind="preview"),dict(self.row,request_id="stale"),
            dict(self.row,schema={"type":"string"}),dict(self.row,user=[]),
            dict(self.row,extra=True),
        ]
        self.run_rows(*rows)
        self.assertEqual(self.replies,[{"ready":True}]+[{"error":"ValueError"}]*len(rows))
        self.assertEqual(self.calls,[])

    def test_oversized_line_does_not_admit_following_work(self):
        tail=(json.dumps(self.row)+"\n").encode()
        serve(self.engine,self.api,BytesIO(b"x"*(MAX_LINE+1)+b"\n"+tail),
              lambda **row:self.replies.append(row))
        self.assertEqual(self.replies,[{"ready":True}])
        self.assertEqual(self.calls,[])
