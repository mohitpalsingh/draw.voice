#!/usr/bin/env python3
"""One V2 run per frozen candidate. Separate, post-V1 safety check; no model."""
import argparse,gzip,hashlib,json,zipfile
from pathlib import Path
from run import FIX,case_run
from score import inject_checkout,sha
from report import candidate_digest

p=argparse.ArgumentParser();p.add_argument('checkout');p.add_argument('out')
p.add_argument('--set',choices=('v2','v3'),default='v2')
p.add_argument('--mode',choices=('m2','rules'),required=True);p.add_argument('--freeze',required=True)
args=p.parse_args()
if Path(args.out).exists(): raise FileExistsError('safety result is write-once')
inject_checkout(args.checkout)
manifest=json.loads((FIX/f'safety-{args.set}-seal.json').read_text())
assert sha(FIX/f'safety-{args.set}.zip')==manifest['archive_sha256']
assert sha(Path(__file__).with_name('metrics.py'))==manifest['scorer_sha256']
if args.mode=='rules':assert candidate_digest(args.checkout)==args.freeze
with zipfile.ZipFile(FIX/f'safety-{args.set}.zip') as z:
    data={k:z.read(k) for k in manifest['contents']}
assert all(hashlib.sha256(b).hexdigest()==manifest['contents'][k] for k,b in data.items())
cs,gold=json.loads(data['inputs.json']),json.loads(data['gold.json'])
rows=[case_run(c,g,'clean',args.mode,None,i+1) for i,(c,g) in enumerate(zip(cs,gold))]
assert all(r['id']==g['id'] for r,g in zip(rows,gold))
if args.mode=='rules':assert candidate_digest(args.checkout)==args.freeze
summary={}
for group in ('direct','varied','controls'):
    xs=[r for r in rows if r['group']==group]
    summary[group]={'correct':sum(r['score']['correct'] for r in xs),'of':len(xs),
                    'wrong_edit':sum(r['score']['wrong_edit'] for r in xs),'positive_noop':sum(r['score']['noop'] for r in xs)}
report=dict(source_digest=args.freeze,mode=args.mode,archive_sha256=manifest['archive_sha256'],summary=summary,rows=rows)
with open(args.out,'xb') as f:f.write(gzip.compress((json.dumps(report,sort_keys=True)+'\n').encode(),mtime=0))
print(summary)
