"""Score four budgets with one set of model fits. Maintain separate policy histories."""
from pathlib import Path
import sys,csv
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase3'))
from evaluate import *
def grid(panel):
    groups=defaultdict(list)
    features=np.array([(*pilot.feat_m3(r),np.log1p(r['sloc'])) for r in panel])
    columns={'Count':[5],'M2':list(range(5)),'M2Count':list(range(6)),'M2Sloc':[0,1,2,3,4,8],'M3':list(range(8))}
    labels=np.array([[f(r) for f in TARGETS.values()] for r in panel],dtype=float)
    for i,r in enumerate(panel):
        groups[r['project'],date.fromisoformat(r['date'])].append(i)
    rows=defaultdict(list)
    history=defaultdict(list)
    for (p,t),ids in sorted(groups.items()):
        g=[panel[i] for i in ids]
        train=[i for (q,s),grp in groups.items() if q!=p and s+HORIZON<t for i in grp]
        x=features[train]
        test=features[ids]
        for j,(name,pos) in enumerate(TARGETS.items()):
            n=sum(map(pos,g))
            y=labels[train,j]
            if not n or not len(y) or y.min()==y.max(): continue
            base=dict(project=p,date=t,target=name,files=len(g),positive=n,train=len(train))
            models={m:fit(x[:,cols],y,test[:,cols]) for m,cols in columns.items()}
            blend=(models['M2'][1]+models['M3'][1])/2
            models['Blend']=blend,blend
            raw=np.array([r['debtCount'] for r in g])
            models['RawCount']=raw,raw
            index={id(r):i for i,r in enumerate(g)}
            for pct in (5,10,15,20):
                for metric,fn,col in [('FC',pilot.recall_fc,0),('EA',pilot.recall_ea,1)]:
                    scores={m:float(fn(g,lambda r:v[col][index[id(r)]],pos,pct/100)) for m,v in models.items()}
                    hist=history[p,name,metric,pct]
                    d=[delta for s,delta in hist if s+HORIZON<t]
                    gate=len(d)>=3 and mean(d)>.5*stdev(d)/sqrt(len(d))
                    dyn=bool(d) and mean(d)>0
                    scores.update(Dynamic=scores['M3' if dyn else 'M2'],BAWP=scores['M3' if gate else 'M2'],
                                  Oracle=max(scores['M2'],scores['M3']))
                    hist.append((t,scores['M3']-scores['M2']))
                    rows[pct].append(dict(**base,metric=metric,history=len(d),use_M3=int(gate),**scores))
    return rows
if __name__=='__main__':
    panel=[r for spec in specs for r in load(out/(spec['repo'].split('/')[1]+'.panel.gz'))['panel']]
    results=grid(panel)
    with (out/'snapshots.csv').open() as f:ref=list(csv.DictReader(f))
    for pct,rows in results.items():
        assert len(rows)==len(ref)
        for a,b in zip(rows,ref):
            assert all(str(a[k])==b[k] for k in ('project','date','target','metric'))
            if pct==10: assert max(abs(a[k]-float(b[k])) for k in METHODS)<1e-10
    pilot.OUT=Path(__file__).resolve().parent
    for name,func in [('budgets',pilot.summarize),('uncertainty',robustness),('predictions',lambda rows:rows)]:
        write(name+'.csv',[dict(budget=pct,**r) for pct,rows in results.items() for r in func(rows)])
    print('Validated',len(ref),'reference rows')
