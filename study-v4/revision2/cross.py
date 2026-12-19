from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from checks import *
tags={identity(r):r for r in read(here/'endpoint-check.csv')}
panel=[r for s in specs for r in load(out/(s['repo'].split('/')[1]+'.panel.gz'))['panel']]
X=np.array([pilot.feat_m3(r) for r in panel])
Y=np.array([[r['y3_resolved'],int(tags.get(identity(r),{}).get('single',0))] for r in panel],dtype=float)
groups=defaultdict(list)
for i,r in enumerate(panel):groups[r['project'],date.fromisoformat(r['date'])].append(i)
rows=[]
for (p,t),ids in sorted(groups.items()):
    ids=sorted(ids,key=lambda i:panel[i]['path'])
    train=[i for (q,s),grp in groups.items() if p!=q and s+HORIZON<t for i in grp]
    if not train or not Y[ids,1].sum() or not Y[train,1].sum():continue
    cost=np.array([panel[i]['bytes'] for i in ids])
    for j,trained in enumerate(['D','single']):
        pred={m:fit(X[train,:n],Y[train,j],X[ids,:n])[1]/cost for m,n in [('M2',5),('M3',8)]}
        for k,scored in enumerate(['D','single']):
            values={m:score(v,Y[ids,k],cost,'fractional') for m,v in pred.items()}
            rows.append(dict(project=p,date=t,trained=trained,scored=scored,**values))
assert len(rows)==332
save('cross-scores.csv',rows)
by=defaultdict(lambda:defaultdict(list))
for r in rows:by[r['trained'],r['scored']][r['project']].append(100*(r['M3']-r['M2']))
vals={k:np.array([mean(v[p]) for p in sorted(v)]) for k,v in by.items()}
for k in vals:print(k,vals[k].mean())
vals['score_change_fixed_D']=vals['D','single']-vals['D','D']
vals['refit_scored_single']=vals['single','single']-vals['D','single']
vals['combined_change']=vals['single','single']-vals['D','D']
draw=np.random.default_rng(20261219).integers(0,16,(10000,16))
summary=[]
for k,v in vals.items():
    lo,hi=np.quantile(v[draw].mean(axis=1),[.025,.975])
    summary.append(dict(contrast=str(k),delta=v.mean(),low=lo,high=hi))
save('cross-summary.csv',summary)
