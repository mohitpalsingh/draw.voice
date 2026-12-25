"""LiteRT-LM Core AI NPU worker; JSONL transport, no network."""
import hashlib
import json
import os
import sys
from pathlib import Path

out=os.fdopen(os.dup(1),"w",encoding="utf-8")
os.dup2(2,1)
def reply(**fields): print(json.dumps(fields),file=out,flush=True)

# The existing verified E2B bundle. Refuse unknown model weights.
model=Path(sys.argv[1])
cache=Path(sys.argv[2])
expected="219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772"
with model.open("rb") as f:
    if hashlib.file_digest(f,"sha256").hexdigest()!=expected:
        raise RuntimeError("Unexpected model checksum")
cache.mkdir(parents=True,exist_ok=True)
import litert_lm as lm
with lm.Engine(selected_signatures=["prefill_128_cache_4096","decode_cache_4096"],
    model_path=str(model),backend=lm.Backend.NPU(),max_num_tokens=4096,cache_dir=str(cache)) as engine:
    reply(ready=True)
    for line in sys.stdin:
        try:
            r=json.loads(line)
            with engine.create_conversation(system_message=r["system"],
                sampler_config=lm.SamplerConfig(temperature=0.0),max_output_tokens=512) as c:
                reply(text=str(c.send_message(r["user"])))
        except Exception as e:
            reply(error=type(e).__name__)
