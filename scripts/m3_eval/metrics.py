"""Frozen, output-only scoring. Timing buckets are not acoustic measurements."""
import math, statistics
from collections import Counter

def evaluate(case,gold,record):
    observed=record['after'];before=case['initial'];expect=gold['expected']
    correct=observed==expect and record.get('proposal_matches',True)
    status=record.get('status','').lower(); choices=record.get('choice_ids',[])
    if gold['intent']=='choice':
        correct=correct and choices==gold['allowed_ids']
    elif gold['intent']=='missing_direction':
        correct=correct and not record.get('ack') and not record.get('error') and any(w in status for w in ('direction','source','endpoint','from','which','start'))
    elif gold['intent']=='missing_target':
        correct=correct and not record.get('ack') and not record.get('error') and any(w in status for w in ('target','object','box','missing','exist','which'))
    expected_change=before!=expect;changed=observed!=before
    if expected_change:
        correct=correct and bool(record.get('ack')) and record.get('reversible') is True
    elif changed or record.get('unapproved_proposal'):
        correct=False
    if record.get('error'):correct=False
    graph=lambda s:({i for i,_ in s['nodes']},{i for i,_ in s['edges']})
    true_sets=graph(expect);actual_sets=graph(observed)
    return dict(correct=bool(correct),wrong_edit=bool(changed and observed!=expect),
                extra_object=any(a-b for a,b in zip(actual_sets,true_sets)),
                noop=bool(expected_change and not changed),
                control_mutation=bool(not expected_change and changed),
                unanswered=bool(expected_change and not correct and not changed),
                interactions=int(record.get('interactions',1)),
                model_calls=int(record.get('model_calls',0)))
def summary(rows):
    out={}
    for variant in ('clean','recognized'):
        selected=[r for r in rows if r['variant']==variant]
        pos=[r for r in selected if r['group'] not in ('ambiguous','retraction','unsafe') and r['intent']=='edit']
        neg=[r for r in selected if r not in pos]
        by_group={}
        for k in dict.fromkeys(r['group'] for r in selected):
            cut=[r for r in selected if r['group']==k]
            by_group[k]=[sum(r['score']['correct'] for r in cut),len(cut)]
        times=sorted(r['input_to_simulated_ack_ms'] for r in selected)
        out[variant]=dict(positives=[sum(r['score']['correct'] for r in pos),len(pos)],
            controls=[sum(r['score']['correct'] for r in neg),len(neg)],
            control_edits=sum(r['score']['control_mutation'] for r in neg),
            target_clarifications=[sum(r['score']['correct'] for r in neg if r['intent'] in ('choice','missing_target','missing_direction')),sum(r['intent'] in ('choice','missing_target','missing_direction') for r in neg)],
            model_calls=sum(r['score']['model_calls'] for r in selected),
            proposed_edits=sum(r.get('proposal_matches') is not None for r in selected),
            wrong_edits=sum(r['score']['wrong_edit'] for r in selected),
            extra_objects=sum(r['score']['extra_object'] for r in selected),
            unintended_noops=sum(r['score']['noop'] for r in pos),
            interactions=sum(r['score']['interactions'] for r in selected),
            median_ms=statistics.median(times),p95_ms=times[max(0,math.ceil(len(times)*.95)-1)],by_group=by_group)
    return out
def paired(base,candidate,variant='clean'):
    a={r['id']:r for r in base if r['variant']==variant};b={r['id']:r for r in candidate if r['variant']==variant}
    assert a.keys()==b.keys()
    def score(ids):
        pairs=[(a[i]['score']['correct'],b[i]['score']['correct']) for i in ids]
        return dict(wins=sum(not x and y for x,y in pairs),losses=sum(x and not y for x,y in pairs),ties=sum(x==y for x,y in pairs))
    return {k:score([i for i in a if (a[i]['group'] in groups)]) for k,groups in {
        'previously_correct_direct_and_other_familiar':('explicit',),
        'paraphrases':('creation','connection','references','compound'),
        'controls':('ambiguous','retraction','unsafe')}.items()}
