from pathlib import Path
import sys,csv
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'data/paper-tools/deps'))
import numpy as np
with (here/'budgets.csv').open() as stream:
    by={(r['project'],int(r['budget'])):float(r['M3_pp']) for r in csv.DictReader(stream)
        if r['project']!='MACRO' and r['target']=='D' and r['metric']=='EA' and r['scope']=='original'}
projects=sorted(set(k[0] for k in by))
assert len(projects)==16
rng=np.random.default_rng(20261219)
with (here/'paired-budgets.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['budget','reference','difference_pp','low','high','positive_projects','negative_projects'])
    for pct in (5,15,20):
        d=np.array([by[p,pct]-by[p,10] for p in projects])
        lo,hi=np.quantile(rng.choice(d,(10000,len(d))).mean(axis=1),[.025,.975])
        w.writerow([pct,10,d.mean(),lo,hi,sum(d>0),sum(d<0)])
