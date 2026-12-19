from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fit_d import *
def main():
    panel,X,y,groups=dataset()
    results.mkdir(exist_ok=True)
    rows=[]
    costs=np.array([r['bytes'] for r in panel])
    from evaluate import fit
    for omit in sorted({p for p,t in groups}):
        scores=defaultdict(list)
        for (p,t),ids in sorted(groups.items()):
            if omit==p or not y[ids].sum():continue
            train=[i for (q,s),grp in groups.items() if q not in [omit,p] and s+HORIZON<t for i in grp]
            if not train or not y[train].sum():continue
            x=X[train]
            g=[panel[i] for i in ids]
            idx={id(r):i for i,r in enumerate(g)}
            values=[]
            for k in (5,8):
                probs=fit(x[:,:k],y[train],X[ids,:k])[1]
                values.append(pilot.recall_ea(g,lambda r:probs[idx[id(r)]],TARGETS['D']))
            scores[p].append(values)
        m2,m3=np.mean([np.mean(v,axis=0) for v in scores.values()],axis=0)*100
        rows.append(dict(omitted=omit,n=len(scores),quarters=sum(map(len,scores.values())),M2=m2,M3=m3,delta=m3-m2))
        print(omit,round(m3-m2,2),flush=True)
    write(results/'refit.csv',rows)
if __name__=='__main__':main()
