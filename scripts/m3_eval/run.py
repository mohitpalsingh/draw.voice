#!/usr/bin/env python3
"""One independent frozen candidate, exercising finalized input and simulated presentation.

Development first. Sealed cases must never be used for tuning. Each variant starts
from its own identical epoch. No arbitrary correction is supplied after the turn.
"""
import argparse, copy, importlib.util, json, os, platform, sys, time, zipfile
from pathlib import Path
from score import inject_checkout, deliver, public_repro, snap, sha, write
from metrics import evaluate, summary
from report import candidate_digest

ROOT=Path(__file__).resolve().parents[2]; FIX=ROOT/'tests/fixtures/m3_eval'

def load(split):
    seal=json.loads((FIX/'seal.json').read_text())
    assert sha(Path(__file__).with_name('metrics.py'))==seal['scorer_sha256'],"scorer differs from seal"
    import hashlib
    if split=='held':
        assert sha(FIX/'held-v1.zip')==seal['held_archive_sha256']
        with zipfile.ZipFile(FIX/'held-v1.zip') as z: blobs={n:z.read(n) for n in seal['held']}
    else:blobs={n:(FIX/('dev-'+n)).read_bytes() for n in seal['dev']}
    assert all(hashlib.sha256(v).hexdigest()==seal[split][k] for k,v in blobs.items())
    return [json.loads(blobs[k]) for k in ('inputs.json','gold.json','sessions.json')]

def build_board(case):
    from drawvoice.board import Board
    board=Board()
    for group in case['initial_transactions']:
        ops=[];ni=board.next_ids['n'];ei=board.next_ids['e']
        for op in group:
            if op[0]=='add':
                _,lbl,k,a,d,count=op;p=dict(op='add',id=f'n{ni}',kind=k,label=lbl,instances=count);ni+=1
                if a is not None:p.update(anchor=a,direction=d)
            elif op[0]=='edge':
                _,a,b,hd,title,d=op;p={'op':'connect','id':f'e{ei}','from':a,'to':b,'label':title,'heads':hd,'direction':d};ei+=1
            else:raise AssertionError(op)
            ops.append(p)
        board.apply({'revision':board.revision,'ops':ops})
    assert snap(board)==case['initial'],f"seed mismatch {case['id']}"
    return board

def new_controller(board=None):
    from drawvoice.controller import Controller
    from drawvoice.voice import VoiceEvent
    c=Controller(board, whole_turn=False); c.begin(73);c.receive(VoiceEvent(73,'ready'))
    return c

def object_graph(state):
    return (state['nodes'],state['edges'],state['last'])

def route(c,text,seq,*,mode,source,stale,model=None,expected=None):
    from drawvoice.baseline import propose
    from drawvoice.voice import VoiceEvent
    if mode=='m2':
        t=time.perf_counter()
        out=deliver(c,text,seq,propose,source=source,stale=stale)
        out['input_to_simulated_ack_ms']=round((time.perf_counter()-t)*1000,3);out['model_calls']=0
        return out
    start=time.perf_counter();before=snap(c.board);calls=0;preview_ok=None;out={}
    if source=='voice':c.receive(VoiceEvent(c.session-int(stale),'final',seq,text))
    else:
        if stale: # old final is always voice regardless of paired clean variant
            c.receive(VoiceEvent(c.session-1,'final',seq,text))
        else:c.submit(text)
    job=c.advance()
    if job is not None:
        # Model-only experiments supply an adapter implementing its own host seam;
        # ordinary revised and combined are evaluated through the UI controller.
        if mode=='prompted':
            req_cb=getattr(model,'prompted_route')
            out.update(req_cb(c,job,text));calls=out.get('model_calls',1)
        else:
            req=c.route(job,mode='rules' if mode=='rules' else 'preview',worker_ready=model is not None and model.ready())
            if req is not None:
                calls+=1
                if model is None:raise AssertionError('model request but no actual adapter')
                response=model.infer(req)
                # Adapter is responsible for bounded late/error notification. All
                # semantic decisions, bindings and review actions use production host.
                if isinstance(response,str): response={'raw':response}
                if 'runtime' in response:out['runtime']=response['runtime']
                if response.get('error'):
                    out['error']=response['error']
                    c.model_result(req,error=response['error'])
                else:
                    from scripts.m3_eval.historical_contract import resolve_response
                    raw=response['raw']; kind=None
                    # A malformed model answer is not credited even on controls
                    # for which abort happened to preserve the graph.
                    try:kind=resolve_response(req,raw,c.board,req.binding).status
                    except (TypeError,ValueError):out['error']='invalid_model_response'
                    applied=c.model_result(req,raw)
                    if kind=='proposal' and not applied:out['error']='proposal_withheld_or_late'
                    out['first_model_status']=kind
    assert snap(c.board)==before,"proposal mutated authoritative state"
    if getattr(c,'proposal_summary',None):
        # Model proposal is evaluated at its own first attempt. This simulated Apply
        # does not fix/rewrite it. Host stage then exposes the exact graph before ACK.
        out['proposal_reviewed']=True
        c.apply_proposal(c.proposal)
        if c.staged and expected is not None:
            candidate=next((v for v in c.staged[1:] if hasattr(v,'nodes')),None)
            if candidate is None:raise AssertionError('cannot inspect proposal graph before acceptance')
            preview_ok=snap(candidate)==expected
        elif expected is not None:preview_ok=False
        assert snap(c.board)==before,"not allowed to publish review before ACK"
    if out.get('standalone_proposal') and expected is not None:
        preview_ok=bool(c.staged) and snap(c.staged[1])==expected
    ack=False
    if c.staged:
        token=c.staged[0];ack=c.ack(token)
        assert ack and not c.ack(token)
    out.update(ack=ack,status=c.status,choice_ids=list(c.choice_ids),model_calls=calls,
               input_to_simulated_ack_ms=round((time.perf_counter()-start)*1000,3))
    if preview_ok is not None:out['proposal_matches']=preview_ok
    return out

def case_run(case,gold,variant,mode,model,ordinal):
    c=new_controller(build_board(case));seq=0
    if case['selected'] is not None:assert c.select(case['selected'])
    if case['pending_setup']:
        for s in case['pending_setup']:
            seq+=1
            if s=='@cancel':
                c.cancel(); c.begin(83)
                from drawvoice.voice import VoiceEvent
                c.receive(VoiceEvent(83,'ready'))
            else:route(c,s,seq,mode=mode if mode!='prompted' else 'rules',source='typed',stale=False,model=model)
    assert snap(c.board)==case['initial'],f"{case['id']}: pending setup mutated seed"
    source='voice' if variant=='recognized' or case['stale'] else case['source']
    out=route(c,case[variant],seq+1,mode=mode,source=source,stale=case['stale'],model=model,expected=gold['expected'])
    out['after']=snap(c.board)
    if out['ack']:
        # Verify the actual planned transaction, not whether its schema can be undone.
        b=copy.deepcopy(c.board)
        out['reversible']=(b.undo() and object_graph(snap(b))==object_graph(case['initial'])
                           and len(b.history)==case['initial']['undo_depth'] and b.redo()
                           and object_graph(snap(b))==object_graph(out['after']))
    out['interactions']=len([q for q in case['pending_setup'] if q!='@cancel'])+1+int(bool(out.get('proposal_reviewed')))
    score=evaluate(case,gold,out)
    return dict(id=case['id'],group=case['group'],intent=gold['intent'],variant=variant,source=source,
        ordinal=ordinal,score=score,**out)

def run(args):
    from drawvoice.baseline import propose
    cases,oracle,sessions=load(args.split)
    assert [c['id'] for c in cases]==[e['id'] for e in oracle]
    model=None
    if args.adapter:
        spec=importlib.util.spec_from_file_location('m3_local_adapter',args.adapter);model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
    if args.mode in ('prompted','preview') and not model:raise ValueError('model candidate requires a real adapter')
    rows=[];runs=[]
    if args.split=='held' and not args.freeze:raise ValueError('declare --freeze SHA before unsealing')
    if args.split=='held' and args.mode!='m2' and args.freeze!=candidate_digest(args.checkout):
        raise ValueError('candidate source digest differs before evaluation')
    if Path(args.out).exists():raise FileExistsError('no overwrite: one result per frozen candidate')
    if model is not None:
        import atexit
        atexit.register(model.finish)
        model.start()
    for ix,(case,gold) in enumerate(zip(cases,oracle)):
        for variant in ('clean','recognized'):
            rows.append(case_run(case,gold,variant,args.mode,model,len(rows)+1))
    for sess in sessions:
        for variant in ('clean','recognized'):
            c=new_controller();steps=[]
            for n,turn in enumerate(sess['steps'],1):
                result=route(c,turn[variant],n,mode=args.mode,source='voice' if variant=='recognized' else 'typed',stale=False,model=model,expected=turn['expected'])
                steps.append(dict(turn=n,correct=snap(c.board)==turn['expected'],state=snap(c.board),model_calls=result['model_calls']))
            runs.append({'session':sess['session'],'variant':variant,'turns':steps,'complete':all(s['correct'] for s in steps)})
    if args.split=='held' and args.mode!='m2' and args.freeze!=candidate_digest(args.checkout):
        raise ValueError('candidate changed during evaluation; discard this run as contaminated')
    write(args.out,{'candidate':args.freeze,'mode':args.mode,'split':args.split,'platform':platform.platform(),
          'python':platform.python_version(),'harness_sha':sha(__file__),'source':'synthetic; no physical microphone or GPU acknowledgement',
          'deadline_seconds':int(os.environ.get('DRAWVOICE_EVAL_OFFLINE_PROMPTED_S','1')) if args.mode=='prompted' else 1 if args.mode=='preview' else None,
          'worker':model.finish() if model is not None else None,'summary':summary(rows),'sessions':runs,'rows':rows})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('checkout');p.add_argument('out')
    p.add_argument('--split',choices=('dev','held'),default='dev');p.add_argument('--mode',choices=('m2','rules','preview','prompted'),default='m2')
    p.add_argument('--adapter');p.add_argument('--freeze',default='')
    args=p.parse_args();inject_checkout(args.checkout);run(args)
