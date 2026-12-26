"""Opt-in local benchmark adapter. Never starts a worker on import.
Use only via run.py --adapter … after the resource owner clears the target Mac.
"""
import os
from pathlib import Path
from drawvoice.board import Rejected
from drawvoice.baseline import classify,RuleReason
from .historical_contract import make_request, resolve_response

_probe=None
_started=False
_start_error=None
_final={}
def start():
    raise RuntimeError("Historical planner measurements require their recorded, frozen source snapshot.")

def ready():return _probe is not None
def finish():
    global _probe,_final
    if _probe is not None:
        p=_probe
        p.close()
        _final={'profile':p.report,'resource_metrics':p.final_stats}
        _probe=None
    return _final

def _infer(req, *, timeout):
    if _probe is None:return {'error':_start_error or 'worker_not_ready','runtime':{'kind':'worker_not_ready','called':False}}
    record=_probe.infer(req,timeout=timeout)
    raw=record.pop('text',None)
    if record['kind']!='ok':
        # Production never retries a failed user turn. Real-time availability is
        # part of this *candidate*, not a fresh cold load per benchmark row.
        record['called']=True
        finish()
        return {'error':record['kind'],'runtime':record}
    return {'raw':raw,'runtime':dict(record,called=True)}

def infer(req):
    # Production hybrid router: this limit is never read from the environment.
    return _infer(req,timeout=1.0)

def prompted_route(c,job,transcript):
    """Offline prompt-first ablation, NOT a production router.

    Every safely eligible direct/unsupported drawing instruction is offered to the
    same bounded local worker; host-only controls/choices keep normal semantics.
    It is deliberately not a model-backed fallback to the revised rules.
    """
    token,text,context=job;active=c.active[1]
    classification=classify(text,context,c._answers)
    destructive=any(op.get('op') in ('delete','clear') for op in classification.document.get('ops',()))
    if classification.reason not in (RuleReason.DIRECT,RuleReason.UNSUPPORTED) or destructive or c._answers:
        c.route(job,mode='rules');return {'model_calls':0,'candidate_route':'protected_host'}
    if not ready():
        c.resolved(token,error='Local worker unavailable.');return {'error':'worker_not_ready','model_calls':0,'candidate_route':'model_unavailable'}
    binding=c._binding(active,token[1])
    try:req=make_request(text,c.board,binding,selected=c.selected,recent=(c.board.last,) if c.board.last else ())
    except Rejected:
        c.resolved(token,error='Context unavailable.');return {'error':'context_rejected','model_calls':0}
    # Pinned offline ablation: over-budget returns are evidence about model
    # semantics only, never counted as passing the 1-second live gate.
    budget=int(os.environ.get('DRAWVOICE_EVAL_OFFLINE_PROMPTED_S','1'))
    if budget not in (1,8):raise ValueError('use declared 1 or 8 second budget')
    response=_infer(req,timeout=float(budget))
    if response.get('error'):
        c.resolved(token,error=response['error']);return {'error':response['error'],'model_calls':1,'runtime':response['runtime']}
    try:decision=resolve_response(req,response['raw'],c.board,binding)
    except (ValueError,TypeError) as exc:
        c.resolved(token,error=str(exc));return {'error':'proposal_rejected','model_calls':1,'runtime':response['runtime']}
    if decision.status=='proposal':
        # Pure ablation reports the candidate's first proposed edit, not a learner
        # correction. Stage isolated data; ordinary simulated ACK publishes once.
        c._stage(token,decision.document)
    else:c.resolved(token,error=decision.message)
    return {'model_calls':1,'runtime':response['runtime'],'candidate_route':'prompted_'+decision.status,
            'standalone_proposal':decision.status=='proposal'}
