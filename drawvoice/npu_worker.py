"""One local LiteRT E2B worker, constrained text and one fresh conversation per request."""
import dataclasses
import hashlib
import json
import math
import os
import sys
from pathlib import Path

if __package__:
    from .gemma_wire import SCHEMA, check_worker_message
else:
    from gemma_wire import SCHEMA, check_worker_message

MAX_LINE = 32768
MODEL_SHA = "219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772"


def serve(engine, lm, source, reply, *, benchmark=False):
    """Validated loop, testable with an inert SDK; this never starts a model."""
    reply(ready=True)
    while True:
        line=source.readline(MAX_LINE+1)
        if not line or len(line)>MAX_LINE or not line.endswith(b"\n"): return
        try:
            request=json.loads(line)
            check_worker_message(request)
            config=lm.ConstrainedDecodingConfig(
                enable=True,provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE)
            with engine.create_conversation(system_message=request["system"],
                 sampler_config=lm.SamplerConfig(temperature=0.0),max_output_tokens=64,
                 constrained_decoding_config=config) as conversation:
                answer=str(conversation.send_message(request["user"],response_format=lm.ResponseFormat.json(SCHEMA)))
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
            reply(error=type(exc).__name__)


def main(argv):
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
            serve(engine,lm,sys.stdin.buffer,reply,benchmark=benchmark)


if __name__=="__main__":
    main(sys.argv)
