"""Exploratory sensitivity to sparse outcomes and PMD exposure."""
from pathlib import Path
import sys, csv, gzip, json
from statistics import mean
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parent))
from aggregate import read,save,dest,here,np
def exposure():
    data=defaultdict(list)
    for p in sorted((here.parent/'results/quarterly').glob('*.panel.gz')):
        with gzip.open(p) as f:
            for r in json.load(f)['panel']:
                k=r['debtCount']
                b='1' if k==1 else '2-4' if k<5 else '5-9' if k<10 else '10+'
                data[b].append(r)
    rows=[]
    for b in ('1','2-4','5-9','10+'):
        g=data[b]
        c=sum(r['outcome']=='Y3_overlap' for r in g)
        n=sum(r['y3_resolved'] for r in g)
        rows.append(dict(warnings=b,files=len(g),mean_bytes=mean(r['bytes'] for r in g),overlap=c,
                         reduction=n,rate_pct=100*n/len(g),given_overlap_pct=100*n/c))
    save('exposure',rows)
def sparse():
    allrows=read(dest/'scores.csv')
    output=[]
    for model in ['LR','RF','HGB']:
        for pct in ['5','10','15','20']:
            rows=[r for r in allrows if r['target']=='D' and r['learner']==model and r['metric']=='EA' and r['budget']==pct]
            assert len(rows)==102
            keep={r['project'] for r in rows if int(r['positive'])>=2}
            for rule in ['all','same_projects','two_or_more','singleton']:
                by=defaultdict(list)
                for r in rows:
                    p=r['project']
                    if rule=='same_projects' and p not in keep:continue
                    if rule=='two_or_more' and int(r['positive'])<2:continue
                    if rule=='singleton' and int(r['positive'])!=1:continue
                    by[p].append(r)
                for m in ['M3','M2Count','BAWP']:
                    v=np.array([100*mean(float(r[m])-float(r['M2']) for r in g) for g in by.values()])
                    lo,hi=np.quantile(np.random.default_rng(20261219).choice(v,(10000,len(v))).mean(axis=1),[.025,.975])
                    output.append(dict(learner=model,budget=pct,subset=rule,method=m,ref='M2',projects=len(v),
                        snapshots=sum(map(len,by.values())),delta=v.mean(),low=lo,high=hi))
    save('sparse',output)
if __name__=='__main__':
    exposure()
    sparse()
