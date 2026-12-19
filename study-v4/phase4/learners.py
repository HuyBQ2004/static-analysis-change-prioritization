"""Additional learner checks on the frozen PMD panel. No target-project tuning."""
import os,sys,csv,subprocess,hashlib,json
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parent
dest=root/'results'/'learners'
dest.mkdir(parents=True,exist_ok=True)
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
sys.path[:0]=[str(root/'phase3'),str(root/'data/models4'),str(root/'data/paper-tools/deps')]
from evaluate import pilot,np,specs,out,load,TARGETS,date,HORIZON,fit,defaultdict
from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
from sklearn import __version__
seed=20261219
extra={'M2':[],'M2Count':[5],'M3':[5,6,7],'CS':[5,6],'CD':[5,7],'S':[6],'Dens':[7],'SD':[6,7]}
def solve(kind,x,y,test):
    if kind=='LR':return fit(x,y,test)
    if kind=='RF':
        model=RandomForestClassifier(n_estimators=64,max_depth=10,min_samples_leaf=10,max_features='sqrt',
                                     max_samples=min(4096,len(y)),random_state=seed,n_jobs=1)
    else:
        model=HistGradientBoostingClassifier(max_iter=60,learning_rate=.08,max_leaf_nodes=15,
             min_samples_leaf=20,l2_regularization=1,early_stopping=False,random_state=seed)
    p=model.fit(x,y).predict_proba(test)[:,1]
    return p,p

def write(path,rows):
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
def worker(offset,stride):
    panel=[r for spec in specs for r in load(out/(spec['repo'].split('/')[1]+'.panel.gz'))['panel']]
    X=np.array([pilot.feat_m3(r) for r in panel])
    Y=np.array([[f(r) for f in TARGETS.values()] for r in panel],dtype=float)
    groups=defaultdict(list)
    for i,r in enumerate(panel):groups[r['project'],date.fromisoformat(r['date'])].append(i)
    folder=dest/'parts'
    folder.mkdir(exist_ok=True)
    for p,t in sorted(groups,key=lambda pair:(pair[1],pair[0]),reverse=True)[offset::stride]:
        part=folder/f'{p}_{t}.csv'
        if part.exists():continue
        ids=groups[p,t]
        train=[i for (q,s),grp in groups.items() if q!=p and s+HORIZON<t for i in grp]
        if not train:continue
        g=[panel[i] for i in ids]
        index={id(r):i for i,r in enumerate(g)}
        x,test=X[train],X[ids]
        rows=[]
        for j,(target,pos) in reversed(list(enumerate(TARGETS.items()))):
            y=Y[train,j]
            n=int(Y[ids,j].sum())
            if not n or y.min()==y.max():continue
            for kind in ('LR','RF','HGB'):
                pred={}
                for method,additional in extra.items():
                    if kind!='LR' and method not in (['M2','M3','M2Count','CS','CD'] if target=='D' else ['M2','M3','M2Count']):continue
                    cols=list(range(5))+additional
                    pred[method]=solve(kind,x[:,cols],y,test[:,cols])
                for pct in (5,10,15,20):
                    for metric,fn,col in [('FC',pilot.recall_fc,0),('EA',pilot.recall_ea,1)]:
                        row=dict(project=p,date=t,target=target,learner=kind,budget=pct,metric=metric,positive=n,train=len(y))
                        for m in extra:
                            row[m]=fn(g,lambda r:pred[m][col][index[id(r)]],pos,pct/100) if m in pred else ''
                        rows.append(row)
        if rows:
            write(part,rows)
            print(p,t,len(rows),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:worker(int(sys.argv[1]),int(sys.argv[2]))
    else:
        n=4
        jobs=[subprocess.Popen([sys.executable,str(Path(__file__).resolve()),str(i),str(n)]) for i in range(n)]
        codes=[j.wait() for j in jobs]
        if any(codes):raise SystemExit(codes)
