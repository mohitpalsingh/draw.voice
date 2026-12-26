"""Build a blind-safe comparison: case IDs, observed differences and rounded timings only."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from metrics import paired
from score import write


def candidate_digest(checkout):
    p=Path(checkout).resolve()
    files=sorted(set(p.glob('drawvoice/*.py'))|set(p.glob('scripts/draw-cli.py'))|
        set(p.glob('scripts/m3_runtime.py')))
    # Includes code contents and relative paths, not timestamps or personal absolute paths.
    h=hashlib.sha256()
    for f in files:
        h.update(f.relative_to(p).as_posix().encode()+b'\0'+hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()

def load(p):
    if str(p).endswith('.gz'):
        import gzip
        with gzip.open(p,'rt') as f:return json.load(f)
    return json.loads(Path(p).read_text())

def p95(vals):
    return sorted(vals)[math.ceil(len(vals)*.95)-1] if vals else None

def comparison(cands,base):
    out={}
    for c in cands:
        import statistics
        s={'source_digest':c['candidate'],'mode':c['mode'],'summary':c['summary'],
           'paired_against':{k:paired(base['rows'],c['rows'],k) for k in ('clean','recognized')},
           'sessions':{},'timing_scope':'synthetic input to controller (+ simulated presentation, not acoustic or native)',
           'unavailable_counters':['microphone/recognition finalization','physical visible frame','physical correction time'],
           'ablation_proposals':{},'run_errors':{}}
        for v in ('clean','recognized'):
            runs=[r for r in c['sessions'] if r['variant']==v];seq=[t for run in runs for t in run['turns']]
            s['sessions'][v]={'complete':[sum(r['complete'] for r in runs),len(runs)],
                 'turns':[sum(t['correct'] for t in seq),len(seq)]}
            rr=[r for r in c['rows'] if r['variant']==v]; md=[r for r in rr if r['score']['model_calls']]
            s['ablation_proposals'][v]=dict(calls=len(md),of=len(rr),call_rate=len(md)/len(rr),
                model_returns=[{'case':r['id'],'error':r.get('error'),'first_proposal_exact':r.get('proposal_matches'),
                    'ms':r.get('runtime',{}).get('wall_ms'),'kind':r.get('runtime',{}).get('kind')} for r in md])
            s['run_errors'][v]={x:sum(r.get('error')==x for r in rr) for x in sorted({r['error'] for r in rr if r.get('error')})}
            edit=[r['input_to_simulated_ack_ms'] for r in rr if r['ack']]
            s['summary'][v]['input_to_simulated_accepted_edit_ms']={'median':statistics.median(edit) if edit else None,'p95':p95(edit),'count':len(edit)}
        s['disagreements']=[{'id':r['id'],'variant':r['variant'],'wrong_edit':r['score']['wrong_edit'],
                'extra_object':r['score']['extra_object'],'abstention_or_noop':r['score']['noop'],
                'model_calls':r['score']['model_calls']} for r in c['rows'] if not r['score']['correct']]
        out[c['mode']]=s
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
    q=s.add_parser('digest');q.add_argument('checkout')
    q=s.add_parser('compare');q.add_argument('reference');q.add_argument('out');q.add_argument('result',nargs='+')
    a=p.parse_args()
    if a.cmd=='digest':print(candidate_digest(a.checkout))
    else:write(a.out,comparison([load(n) for n in a.result],load(a.reference)))
