from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base import *
from scipy.stats import rankdata

panel,X,y,groups=dataset()
ref={(r['project'],r['date'],r['learner']):r for r in read(root/'results/learners/scores.csv') if r['target']=='D' and r['metric']=='EA' and r['budget']=='10'}
probs=defaultdict(list)
all_y=[]
sensitivity=[]
moves=[]
bins=defaultdict(list)
count=0
for (p,t),ids in sorted(groups.items()):
    if t<=date(2023,4,1):continue
    pred=np.load(cache/f'{p}_{t}.npz')
    assert list(pred['ids'])==ids
    g=[panel[i] for i in ids]
    cost=np.array([r['bytes'] for r in g])
    index={id(r):i for i,r in enumerate(g)}
    all_y.extend(y[ids])
    count+=1
    for k in ['LR','RF','HGB']:
        for m in ('M2','M3'):probs[k+m].extend(pred[k+m])
    if not y[ids].sum():continue
    for k in ['LR','RF','HGB','L0.001','L0.1','RF30','HGB7']:
        row=dict(project=p,date=t,positive=int(y[ids].sum()),learner=k)
        for m in ['M2','M3']:
            a=pred[k+m]
            row[m]=pilot.recall_ea(g,lambda r:a[index[id(r)]],TARGETS['D'])
            if k in ['LR','RF','HGB']:
                assert abs(row[m]-float(ref[p,str(t),k][m]))<1e-10
        sensitivity.append(row)
        if k not in ['LR','RF','HGB']:continue
        rank=lambda m:rankdata(-pred[k+m]/cost,method='average')
        old,new=rank('M2'),rank('M3')
        for i,r in enumerate(g):
            delta=100*(old[i]-new[i])/len(g)
            bins[k,1 if r['debtCount']==1 else 2 if r['debtCount']<5 else 5,
                 'small' if r['bytes']<=np.median(cost) else 'large',r['severity']].append((delta,r['y3_resolved']))
            if r['y3_resolved'] or abs(delta)>=40:
                moves.append(dict(learner=k,project=p,date=t,path=r['path'],positive=int(r['y3_resolved']),
                   bytes=r['bytes'],count=r['debtCount'],severity=r['severity'],files=len(g),rank_before=old[i],rank_after=new[i],gain=delta))
write(results/'rank-moves.csv',sorted(moves,key=lambda r:-abs(r['gain'])))
write(results/'strata.csv',[dict(learner=k,count_from=b,size=s,severity=v,n=len(a),positives=sum(z[1] for z in a),
    mean_gain=np.mean([z[0] for z in a])) for (k,b,s,v),a in sorted(bins.items())])
write(results/'sensitivity.csv',sensitivity)
binned=[]
cal=[]
z=np.array(all_y)
for k,values in probs.items():
    a=np.array(values)
    row=dict(model=k,n=len(z),quarters=count,positive=int(z.sum()),observed=z.mean(),predicted=a.mean(),brier=((a-z)**2).mean())
    for j,(l,h) in enumerate(zip([0,.005,.01,.02,.05,.10],[.005,.01,.02,.05,.10,1.01])):
        ix=(a>=l)&(a<h)
        if ix.sum():binned.append(dict(model=k,lower=l,upper=min(1,h),n=ix.sum(),predicted=a[ix].mean(),observed=z[ix].mean()))
    row['ece']=sum(r['n']*abs(r['predicted']-r['observed']) for r in binned if r['model']==k)/len(z)
    cal.append(row)
write(results/'calibration.csv',cal)
write(results/'reliability.csv',binned)
for k in sorted(set(r['learner'] for r in sensitivity)):
    part=[r for r in sensitivity if r['learner']==k]
    print(k,len(part),round(aggregate(part,'M3')['macro']-aggregate(part,'M2')['macro'],3))
for k in ['LR','RF','HGB']:
    a=[r for r in moves if r['positive'] and r['learner']==k]
    print(k,'median positive rank gains',np.median([r['gain'] for r in a]),max(a,key=lambda r:abs(r['gain'])))
