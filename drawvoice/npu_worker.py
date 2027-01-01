"""One local LiteRT E2B worker, constrained text and one fresh conversation per request."""
import dataclasses
import hashlib
import json
import math
import os
import sys
from pathlib import Path

if __package__:
    from .gemma_wire import check_worker_message, check_endpoint_response, endpoint_json, endpoint_id, endpoint_literal, ENDPOINT_KINDS, ENDPOINT_PROMPT_BYTES
else:
    from gemma_wire import check_worker_message, check_endpoint_response, endpoint_json, endpoint_id, endpoint_literal, ENDPOINT_KINDS, ENDPOINT_PROMPT_BYTES

MAX_LINE = 32768
ENDPOINT_ERROR_STAGES = frozenset((
    'wire_request','sdk_setup','sdk_dispatch','returned_reply_validation','post_validation_io',
))
_FIXED_REPLY_REASONS={
    'Invalid endpoint JSON bounds':'reply_bounds','Repeated endpoint JSON key':'duplicate_json_key',
    'Invalid endpoint JSON constant':'non_json_constant','Invalid endpoint JSON shape':'root_not_object',
    'Invalid endpoint intent reply':'intent_keys','Invalid endpoint voice role reply':'voice_role_shape',
    'Invalid endpoint plan reply':'confirmed_shape',
    'Invalid confirmed edge keys':'confirmed_edge_keys',
    'Invalid confirmed edge array':'confirmed_edge_array',
    'Invalid confirmed edge count':'confirmed_edge_count',
    'Invalid confirmed edge literal':'confirmed_edge_literal',
    'Confirmed edge reversed':'confirmed_edge_reversed',
    'Confirmed edge label mismatch':'confirmed_edge_label_mismatch',
    'Invalid symbolic confirmation input':'request_revalidation',
    'Invalid authored symbolic request':'request_revalidation',
    'Invalid authored connect keys':'authored_connect_keys',
    'Invalid authored connect array':'authored_connect_array',
    'Invalid authored connect count':'authored_connect_count',
    'Invalid authored connect literal':'authored_connect_literal',
    'Authored connect reversed':'authored_connect_reversed',
    'Authored connect mention mismatch':'authored_connect_mention_mismatch',
    'Invalid exact existing request':'request_revalidation',
    'Invalid exact existing keys':'exact_existing_keys',
    'Invalid exact existing array':'exact_existing_array',
    'Invalid exact existing count':'exact_existing_count',
    'Invalid exact existing literal':'exact_existing_literal',
    'Exact existing reversed':'exact_existing_reversed',
    'Exact existing label mismatch':'exact_existing_label_mismatch',
    'Invalid endpoint input bounds':'request_revalidation','Invalid endpoint intent input':'request_revalidation',
    'Invalid endpoint voice facts':'request_revalidation',
    'Invalid endpoint confirmed input':'request_revalidation','Unrecognized endpoint phase':'request_revalidation',
}
ENDPOINT_REPLY_REASONS=frozenset(_FIXED_REPLY_REASONS.values())|frozenset((
    'reply_unicode','reply_syntax','empty_reply','intent_verdict','noncanonical_abstention',
    'choice_attestation','operand_shape','operand_literal','candidate_id','duplicate_candidate_id',
    'validation_other',
))
MODEL_SHA = "219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772"


def returned_reply_reason(request,answer,exc):
    """Select fixed metadata for a failure already decided by the validator."""
    if type(exc) is json.JSONDecodeError:
        return 'reply_syntax'
    if isinstance(exc,UnicodeError):
        return 'reply_unicode'
    message=exc.args[0] if type(exc) is ValueError and len(exc.args)==1 and type(exc.args[0]) is str else None
    if message=='Invalid endpoint JSON bounds' and answer=='':
        return 'empty_reply'
    if message in _FIXED_REPLY_REASONS:
        return _FIXED_REPLY_REASONS[message]
    if message!='Invalid endpoint choice reply':
        return 'validation_other'
    # The unchanged validator has already decoded and rejected this reply.
    # Inspect only the bounded, already-local packet; never repair or return it.
    try:
        obj=endpoint_json(answer,1024)
        if obj['v']=='none':return 'noncanonical_abstention'
        if obj['v']!='choice':return 'intent_verdict'
        if obj['a'] is not True:return 'choice_attestation'
        operands=(obj['s'],obj['t'])
        data=endpoint_json(request['user'],ENDPOINT_PROMPT_BYTES)
        ids={row['id'] for row in data['visible']}
        if any(type(o) is not list or not 2<=len(o)<=4 for o in operands):return 'operand_shape'
        if any(type(o[0]) is not str or not endpoint_literal(o[0].removesuffix('*')) for o in operands):
            return 'operand_literal'
        if any(not endpoint_id(i) or i not in ids for o in operands for i in o[1:]):return 'candidate_id'
        if any(len(set(o[1:]))!=len(o)-1 for o in operands):return 'duplicate_candidate_id'
    except (KeyError,ValueError,TypeError,RecursionError):
        pass
    return 'validation_other'


def serve(engine, lm, source, reply, *, benchmark=False, endpoint_error_stages=False):
    """Validated loop, testable with an inert SDK; this never starts a model."""
    reply(ready=True)
    while True:
        line=source.readline(MAX_LINE+1)
        if not line or len(line)>MAX_LINE or not line.endswith(b"\n"): return
        stage='wire_request'
        endpoint=False
        try:
            request=json.loads(line)
            endpoint=type(request) is dict and request.get("kind") in ENDPOINT_KINDS
            if endpoint:
                request=endpoint_json(line.decode("utf-8"),MAX_LINE)
            check_worker_message(request)
            stage='sdk_setup'
            config=lm.ConstrainedDecodingConfig(
                enable=True,provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE)
            with engine.create_conversation(system_message=request["system"],
                 sampler_config=lm.SamplerConfig(temperature=0.0),max_output_tokens=64,
                 constrained_decoding_config=config) as conversation:
                stage='sdk_dispatch'
                answer=str(conversation.send_message(request["user"],response_format=lm.ResponseFormat.json(request["schema"])))
                stage='returned_reply_validation'
                check_endpoint_response(request,answer)
                stage='post_validation_io'
                metrics={}
                if benchmark:
                    try:
                        observed=dataclasses.asdict(conversation.get_benchmark_info())
                        metrics={k:(v if type(v) in (float,int) and math.isfinite(v) and v>0 else None)
                                 for k,v in observed.items() if k in {
                                    "init_time_in_second","time_to_first_token_in_second",
                                    "last_prefill_token_count","last_prefill_tokens_per_second",
                                    "last_decode_token_count","last_decode_tokens_per_second"}}
                    except (TypeError,AttributeError,RuntimeError):
                        pass
                reply(text=answer,metrics=metrics,request_id=request["request_id"])
        except Exception as exc:
            # Only this detached endpoint profile may opt in. Ordinary stock
            # packets retain exactly the historical response, with no raw
            # content, new exception text, extra SDK call, or error recovery.
            error=type(exc).__name__
            if endpoint_error_stages is True and endpoint:
                fields=dict(error=error,endpoint_error_stage=stage)
                if stage=='returned_reply_validation':
                    fields['endpoint_reply_reason']=returned_reply_reason(request,answer,exc)
                reply(**fields)
            else:
                reply(error=error)


def main(argv):
    # Test custodian synchronization only. No admission or model access.
    ready = os.environ.pop("DRAWVOICE_READY_FD", None)
    if ready is not None:
        import stat
        fd = int(ready)
        if fd < 3 or not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise RuntimeError("Invalid worker handshake pipe")
        try:
            if os.write(fd,b"W") != 1:
                raise RuntimeError("Worker handshake failed")
        finally:
            os.close(fd)
    model,cache=Path(argv[1]),Path(argv[2])
    benchmark=argv[3]=="1"
    # Third-party diagnostics must never enter the host's bounded JSON pipe.
    with os.fdopen(os.dup(1),"w",encoding="utf-8") as out:
        os.dup2(2,1)
        def reply(**fields):
            print(json.dumps(fields,allow_nan=False),file=out,flush=True)
        with model.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=MODEL_SHA:
                raise RuntimeError("Unexpected model checksum")
        cache.mkdir(parents=True,exist_ok=True)
        import litert_lm as lm
        with lm.Engine(selected_signatures=["prefill_128_cache_4096","decode_cache_4096"],
            model_path=str(model),backend=lm.Backend.NPU(),max_num_tokens=4096,cache_dir=str(cache),
            enable_benchmark=benchmark) as engine:
            # The detached native test uses endpoint kinds to opt in. Stock
            # command successes and failures are byte-for-byte unaffected.
            serve(engine,lm,sys.stdin.buffer,reply,benchmark=benchmark,endpoint_error_stages=True)


if __name__=="__main__":
    main(sys.argv)
