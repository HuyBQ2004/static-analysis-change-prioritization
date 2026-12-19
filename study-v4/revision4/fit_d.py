"""Predict D on every temporally eligible fold, including zero-event quarters."""
from pathlib import Path
import sys,subprocess
here=Path(__file__).resolve().parent
root=here.parent
sys.path.insert(0,str(root/'phase4'))
from learners import *
here=Path(__file__).resolve().parent
results=here/'tables'
cache=root/'data/v4fits'
cache.mkdir(exist_ok=True,parents=True)
def dataset():
    panel=[r for s in specs for r in load(out/(s['repo'].split('/')[1]+'.panel.gz'))['panel']]
    X=np.array([pilot.feat_m3(r) for r in panel])
    y=np.array([r['y3_resolved'] for r in panel],dtype=float)
    groups=defaultdict(list)
    for i,r in enumerate(panel):groups[r['project'],date.fromisoformat(r['date'])].append(i)
    return panel,X,y,groups
def run(index,n):
    panel,X,y,groups=dataset()
    for (p,t),ids in sorted(groups.items(),key=lambda item:item[0][1],reverse=True)[index::n]:
        path=cache/f'{p}_{t}.npz'
        if path.exists():continue
        train=[i for (q,s),grp in groups.items() if q!=p and s+HORIZON<t for i in grp]
        if not train or not y[train].sum():continue
        values={'ids':np.array(ids)}
        for m,k in [('M2',5),('M3',8)]:
            x,z,yt=X[train,:k],X[ids,:k],y[train]
            for kind in ['LR','RF','HGB']:
                values[kind+m]=solve(kind,x,yt,z)[1]
            if not y[ids].sum():continue
            for penalty in (.001,.1):
                values['L'+str(penalty)+m]=pilot.fit_logistic_custom([panel[i] for i in train],
                    pilot.feat_m2 if m=='M2' else pilot.feat_m3,TARGETS['D'],penalty)[1]
                values['L'+str(penalty)+m]=np.array([values['L'+str(penalty)+m](panel[i]) for i in ids])
            forest=RandomForestClassifier(n_estimators=64,max_depth=10,min_samples_leaf=30,max_features='sqrt',
                 max_samples=min(4096,len(yt)),random_state=seed,n_jobs=1)
            boost=HistGradientBoostingClassifier(max_iter=60,learning_rate=.08,max_leaf_nodes=7,min_samples_leaf=20,
                   l2_regularization=1,early_stopping=False,random_state=seed)
            for typ,model in [('RF30',forest),('HGB7',boost)]:
                values[typ+m]=model.fit(x,yt).predict_proba(z)[:,1]
        for m in ('M2Count','CD'):
            cols=list(range(6))+([7] if m=='CD' else [])
            values['LR'+m]=solve('LR',X[train][:,cols],y[train],X[ids][:,cols])[1]
        tmp=path.with_suffix('.part.npz')
        np.savez(tmp,**values)
        tmp.replace(path)
    print(index,'finished',flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:run(int(sys.argv[1]),int(sys.argv[2]))
    else:
        jobs=[subprocess.Popen([sys.executable,str(Path(__file__).resolve()),str(i),'4']) for i in range(4)]
        codes=[j.wait() for j in jobs]
        if any(codes):raise SystemExit(codes)

