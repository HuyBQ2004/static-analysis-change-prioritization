"""Time-strict cross-project scoring and project-paired sensitivity analyses."""
from pathlib import Path
import os,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
from quarterly import *
import paired_pmd as pilot
from paired_pmd import np, TARGETS, METHODS, mean, stdev, sqrt, HORIZON
pilot.OUT=out
write=pilot.write
def fit(x,y,test):
    center=x.mean(axis=0)
    spread=x.std(axis=0)
    spread[spread==0]=1
    z=np.column_stack((np.ones(len(x)),(x-center)/spread))
    reg=np.diag([0]+[.01]*x.shape[1])
    w=np.zeros(z.shape[1])
    for _ in range(100):
        p=1/(1+np.exp(-np.clip(z@w,-700,700)))
        grad=z.T@(p-y)/len(z)+reg@w
        if np.max(np.abs(grad))<1e-8:
            logit=w[0]+((test-center)/spread)@w[1:]
            return logit,1/(1+np.exp(-np.clip(logit,-50,50)))
        w-=np.linalg.solve((z.T*(p*(1-p)))@z/len(z)+reg,grad)
    raise RuntimeError('no convergence')

def evaluate(panel,family=False):
    groups=defaultdict(list)
    features=np.array([(*pilot.feat_m3(r),np.log1p(r['sloc'])) for r in panel])
    columns={'Count':[5],'M2':list(range(5)),'M2Count':list(range(6)),'M2Sloc':[0,1,2,3,4,8],'M3':list(range(8))}
    labels=np.array([[f(r) for f in TARGETS.values()] for r in panel],dtype=float)
    for i,r in enumerate(panel):
        groups[r['project'],date.fromisoformat(r['date'])].append(i)
    rows,coverage=[],[]
    history=defaultdict(list)
    for (p,t),ids in sorted(groups.items()):
        if family and not p.startswith('jackson-'):continue
        g=[panel[i] for i in ids]
        train=[i for (q,s),grp in groups.items() if q!=p and s+HORIZON<t and
               not (family and q.startswith('jackson-')) for i in grp]
        x=features[train]
        test=features[ids]
        for j,(name,pos) in enumerate(TARGETS.items()):
            n=sum(map(pos,g))
            y=labels[train,j]
            status='no_positive' if not n else 'no_train' if not len(y) or y.min()==y.max() else 'ok'
            base=dict(project=p,date=t,target=name,files=len(g),positive=n,train=len(train))
            coverage.append(dict(**base,status=status))
            if status!='ok':continue
            models={m:fit(x[:,cols],y,test[:,cols]) for m,cols in columns.items()}
            blend=(models['M2'][1]+models['M3'][1])/2
            models['Blend']=blend,blend
            raw=np.array([r['debtCount'] for r in g])
            models['RawCount']=raw,raw
            index={id(r):i for i,r in enumerate(g)}
            for metric,fn,col in [('FC',pilot.recall_fc,0),('EA',pilot.recall_ea,1)]:
                scores={m:float(fn(g,lambda r:v[col][index[id(r)]],pos)) for m,v in models.items()}
                hist=history[p,name,metric]
                d=[delta for s,delta in hist if s+HORIZON<t]
                gate=len(d)>=3 and mean(d)>.5*stdev(d)/sqrt(len(d))
                dyn=bool(d) and mean(d)>0
                scores.update(Dynamic=scores['M3' if dyn else 'M2'],BAWP=scores['M3' if gate else 'M2'],
                              Oracle=max(scores['M2'],scores['M3']))
                hist.append((t,scores['M3']-scores['M2']))
                rows.append(dict(**base,metric=metric,history=len(d),use_M3=int(gate),**scores))
    return rows,coverage

def robustness(rows):
    rng=np.random.default_rng(20261219)
    for name in TARGETS:
        for metric in ('FC','EA'):
            sub=[r for r in rows if r['target']==name and r['metric']==metric]
            by=defaultdict(list)
            for r in sub:by[r['project']].append(r)
            draws=rng.integers(0,len(by),(10000,len(by)))
            for m,ref in [('M3','M2'),('M2Count','M2'),('M3','M2Count'),('BAWP','M2'),('BAWP','M3'),('BAWP','Dynamic'),('BAWP','M2Count')]:
                parts={p:np.array([100*(r[m]-r[ref]) for r in group]) for p,group in by.items()}
                values=np.array([a.mean() for a in parts.values()])
                weighted=mean(float(np.average(a,weights=[r['positive'] for r in by[p]])) for p,a in parts.items())
                lo,hi=np.quantile(values[draws].mean(axis=1),[.025,.975])
                lop=(values.sum()-values)/(len(values)-1)
                loq=[mean(float(np.mean([v for v,r in zip(a,by[p]) if r['date']!=t])) for p,a in parts.items()
                          if any(r['date']!=t for r in by[p])) for t in sorted(set(r['date'] for r in sub))]
                yield dict(target=name,metric=metric,method=m,reference=ref,projects=len(by),n=len(sub),
                    wins=int(sum(values>1e-9)),losses=int(sum(values< -1e-9)),delta_pp=values.mean(),
                    boot_low=lo,boot_high=hi,weighted_pp=weighted,drop_project_min=lop.min(),drop_project_max=lop.max(),
                    drop_quarter_min=min(loq),drop_quarter_max=max(loq))
def main():
    panel,info=[],[]
    for spec in specs:
        p=spec['repo'].split('/')[1]
        data=load(out/(p+'.panel.gz'))
        panel.extend(data['panel'])
        info.extend(data['coverage'])
    assert len(info)==204 and len({(r['project'],r['date'],r['path']) for r in panel})==len(panel)
    assert sum(i['candidates'] for i in info if i['status']=='ok')==len(panel)
    assert all(r['outcome']=='Y3_overlap' or not r['y3_resolved'] for r in panel)
    write('quarters.csv',[{**{k:'' for k in ('Y0','Y1','Y2','Y3_overlap','D')},**r} for r in info])
    rows,coverage=evaluate(panel)
    assert all(0<=r[m]<=1.0000001 for r in rows for m in METHODS)
    assert all(not r['use_M3'] or r['history']>=3 for r in rows)
    write('snapshots.csv',rows)
    write('coverage.csv',coverage)
    write('summary.csv',list(pilot.summarize(rows)))
    write('robustness.csv',list(robustness(rows)))
    family,_=evaluate(panel,True)
    combined=[r for r in rows if not r['project'].startswith('jackson-')]+family
    write('family.csv',list(pilot.summarize(combined)))
    print(len(panel),len(rows),Counter(r['status'] for r in info),flush=True)
if __name__=='__main__':main()
