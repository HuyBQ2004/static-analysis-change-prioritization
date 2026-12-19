"""Summarize out-of-project folds. Check the previous logistic results before reporting."""
from pathlib import Path
import sys, csv, math
from statistics import mean, stdev
from collections import defaultdict
from datetime import date,timedelta
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parent/'data/paper-tools/deps')]
import numpy as np
dest=here.parent/'results/learners'
def read(path):
    with path.open(newline='',encoding='utf8') as f:return list(csv.DictReader(f))
def save(name,rows):
    with (dest/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def key(r):
    return tuple(r[k] for k in ('project','date','budget','target','metric'))
def collect():
    ref={key(r):r for r in read(here/'predictions.csv')}
    rows=[r for path in sorted((dest/'parts').glob('*.csv')) for r in read(path)]
    assert len(rows)==3*len(ref)==13608,len(rows)
    for method in ['LR','RF','HGB']:
        assert {key(r) for r in rows if r['learner']==method}==ref.keys()
    history=defaultdict(list)
    for r in sorted(rows,key=key):
        prev=ref[key(r)]
        assert all(r[k]==prev[k] for k in ('positive','train'))
        for k in ('M2','M2Count','M3','CS','CD','S','Dens','SD'):
            if r[k]!='':
                r[k]=float(r[k])
                assert 0<=r[k]<=1+1e-10
        t=date.fromisoformat(r['date'])
        h=history[tuple(r[k] for k in ('project','learner','budget','target','metric'))]
        d=[v for s,v in h if s+timedelta(days=90)<t]
        use=len(d)>=3 and mean(d)>.5*stdev(d)/math.sqrt(len(d))
        r.update(history=len(d),use_M3=int(use),BAWP=r['M3'] if use else r['M2'],
                 Dynamic=r['M3'] if d and mean(d)>0 else r['M2'],RawCount=float(prev['RawCount']))
        h.append((t,r['M3']-r['M2']))
        if r['learner']=='LR':
            for k in ['M2','M2Count','M3','BAWP','Dynamic','history','use_M3']:
                assert abs(r[k]-float(prev[k]))<1e-10,(k,r,prev)
    save('scores',rows)
    return rows

def summarize(rows):
    shared={(r['project'],r['date']) for r in rows if r['target']=='D'}
    groups=defaultdict(lambda:defaultdict(list))
    for r in rows:
        for scope in ('eligible','common'):
            if scope=='common' and (r['project'],r['date']) not in shared:continue
            groups[scope,r['learner'],r['target'],r['metric'],int(r['budget'])][r['project']].append(r)
    summary,contrasts,project=[],[],[]
    rng=np.random.default_rng(20261219)
    draws={}
    for target in 'ABCD':
        for metric in ['FC','EA']:
            n=len(groups['eligible','LR',target,metric,10])
            draws[target,metric]=rng.integers(0,n,(10000,n))
    methods=['M2','M2Count','M3','CS','CD','S','Dens','SD','BAWP','Dynamic','RawCount']
    for (scope,learner,target,metric,pct),by in sorted(groups.items()):
        flat=sum(by.values(),[])
        base=dict(scope=scope,learner=learner,target=target,metric=metric,budget=pct)
        scores={}
        for m in methods:
            if flat[0][m]=='':continue
            scores[m]=np.array([mean(r[m] for r in g)*100 for g in by.values()])
        for i,(p,g) in enumerate(by.items()):
            project.append(dict(**base,project=p,n=len(g),**{m:scores[m][i] if m in scores else '' for m in methods}))
        summary.append(dict(**base,projects=len(by),n=len(flat),positive=sum(int(r['positive']) for r in flat),
             **{m:scores[m].mean() if m in scores else '' for m in methods},uses=sum(r['use_M3'] for r in flat),
             **{m+'_losses':sum(r[m]<r['M2']-1e-12 for r in flat) for m in ['M3','BAWP','Dynamic']}))
        idx=draws['D' if scope=='common' else target,metric]
        for a,b in [('M3','M2'),('M2Count','M2'),('M3','M2Count'),('CS','M2Count'),('CD','M2Count'),
                    ('M3','CD'),('M3','CS'),('M3','SD'),('S','M2'),('Dens','M2'),('SD','M2'),
                    ('BAWP','M2'),('BAWP','Dynamic'),('BAWP','M3'),('BAWP','M2Count'),('RawCount','M2')]:
            if a not in scores or b not in scores:continue
            v=scores[a]-scores[b]
            lo,hi=np.quantile(v[idx].mean(axis=1),[.025,.975])
            leave=(v.sum()-v)/(len(v)-1)
            wt=mean(sum((r[a]-r[b])*int(r['positive']) for r in g)*100/sum(int(r['positive']) for r in g) for g in by.values())
            contrasts.append(dict(**base,method=a,ref=b,projects=len(by),n=len(flat),delta=v.mean(),low=lo,high=hi,
                 wins=sum(v>1e-9),losses=sum(v<-1e-9),drop_min=min(leave),drop_max=max(leave),weighted=wt))
    save('summary',summary)
    save('contrasts',contrasts)
    save('projects',project)
    print('Checked',len(rows),'scores and',len(rows)//3,'reference rows')
if __name__=='__main__':summarize(collect())

