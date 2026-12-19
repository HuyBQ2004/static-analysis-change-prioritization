"""Post-hoc paired tests of budget, ranking and label choices."""
from pathlib import Path
import sys,csv
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'phase3'))
from evaluate import *
def read(path):
    with path.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def identity(r):return r['project'],r['date'],r['path']
def save(name,rows):
    with (here/name).open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
def score(values,y,cost,mode):
    # Tie order for whole-file variants follows lexicographic path order.
    ix=np.argsort(-values,kind='stable')
    y=y[ix]
    if mode=='files':
        n=len(ix)//10
        v=values[ix[n-1]]
        ahead=(values[ix]>v)
        ties=(values[ix]==v)
        return (y[ahead].sum()+y[ties].sum()*(n-ahead.sum())/ties.sum())/y.sum()
    cap=cost.sum()/10
    cost=cost[ix]
    if mode=='fractional':
        starts=np.r_[0,np.where(np.diff(values[ix])!=0)[0]+1]
        c=np.add.reduceat(cost,starts)
        z=np.add.reduceat(y,starts)
        return float(z@np.clip((cap-np.cumsum(c)+c)/c,0,1)/y.sum())
    if mode=='prefix':return y[np.cumsum(cost)<=cap].sum()/y.sum()
    assert mode=='skip'
    captured=0
    for size,v in zip(cost,y):
        if size<=cap:
            captured+=v
            cap-=size
    return captured/y.sum()

def main():
    tags={identity(r):r for r in read(here/'endpoint-check.csv')}
    panel=[r for s in specs for r in load(out/(s['repo'].split('/')[1]+'.panel.gz'))['panel']]
    assert {identity(r) for r in panel if r['y3_resolved']}==set(tags)
    variants=['D','zero','absent','both','single']
    X=np.array([pilot.feat_m3(r) for r in panel])
    Y=np.array([[r['y3_resolved']]+[int(tags.get(identity(r),{}).get(k,0)) for k in variants[1:]] for r in panel],dtype=float)
    groups=defaultdict(list)
    for i,r in enumerate(panel):groups[r['project'],date.fromisoformat(r['date'])].append(i)
    rows=[]
    old={(r['project'],r['date'],r['metric']):r for r in read(out/'snapshots.csv') if r['target']=='D'}
    for (p,t),ids in sorted(groups.items()):
        ids=sorted(ids,key=lambda i:panel[i]['path'])
        train=[i for (q,s),grp in groups.items() if p!=q and s+HORIZON<t for i in grp]
        if not train or not Y[ids,0].sum():continue
        cost=np.array([panel[i]['bytes'] for i in ids])
        x=X[train]
        for j,label in enumerate(variants):
            y=Y[ids,j]
            target=Y[train,j]
            if not y.sum() or target.min()==target.max():continue
            models={m:fit(x[:,:n],target,X[ids,:n]) for m,n in [('M2',5),('M2Count',6),('M3',8)]}
            for rank in ['p','p_per_byte']:
                for mode in ['files','fractional','prefix','skip']:
                    if label!='D' and (rank!='p_per_byte' or mode!='fractional'):continue
                    scores={m:score(v[0] if rank=='p' else v[1]/cost,y,cost,mode) for m,v in models.items()}
                    if label=='D' and (rank,mode) in [('p','files'),('p_per_byte','fractional')]:
                        ref=old[p,t.isoformat(),'FC' if mode=='files' else 'EA']
                        assert all(abs(v-float(ref[m]))<1e-9 for m,v in scores.items())
                    rows.append(dict(project=p,date=t,endpoint=label,rank=rank,budget=mode,positive=int(y.sum()),**scores))
    save('sensitivity-scores.csv',rows)
    sets=defaultdict(set)
    for r in rows:sets[r['endpoint']].add((r['project'],r['date']))
    shared=set.intersection(*sets.values())
    table=[]
    for scope in ['eligible','shared']:
        grouped=defaultdict(lambda:defaultdict(list))
        for r in rows:
            if scope=='shared' and (r['project'],r['date']) not in shared:continue
            grouped[r['endpoint'],r['rank'],r['budget']][r['project']].append(r)
        for (label,rank,mode),by in grouped.items():
            vals={m:np.array([mean(r[m] for r in group)*100 for group in by.values()]) for m in ('M2','M2Count','M3')}
            diff=vals['M3']-vals['M2']
            draws=np.random.default_rng(20261219).choice(diff,(10000,len(diff))).mean(axis=1)
            low,high=np.quantile(draws,[.025,.975])
            table.append(dict(scope=scope,endpoint=label,rank=rank,budget=mode,projects=len(by),quarters=sum(map(len,by.values())),
                     positives=sum(r['positive'] for grp in by.values() for r in grp),**{k:v.mean() for k,v in vals.items()},
                     delta=diff.mean(),low=low,high=high))
    save('sensitivity.csv',table)
    print('Verified original FC/EA logistic scores',len(old))
if __name__=='__main__':main()
