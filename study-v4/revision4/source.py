from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base import *
from evaluate import fit
def main():
    panel,X,y,groups=dataset()
    stats=[]
    for label,ids in [('checkstyle',[i for i,r in enumerate(panel) if r['project']=='checkstyle']),('other',[i for i,r in enumerate(panel) if r['project']!='checkstyle'])]:
        for sev in [2,3,4,5]:
            sel=[i for i in ids if panel[i]['severity']==sev]
            stats.append(dict(subset=label,severity=sev,n=len(sel),positive=y[sel].sum()))
    write(results/'source.csv',stats)
    rows=[]
    for (p,t),ids in sorted(groups.items()):
        if p=='checkstyle' or not y[ids].sum():continue
        train=[i for (q,s),grp in groups.items() if q!=p and s+HORIZON<t for i in grp]
        if not train:continue
        g=[panel[i] for i in ids]
        ix={id(r):j for j,r in enumerate(g)}
        for source in ['all','without','omit_first_only','omit_later_only']:
            sel=[i for i in train if panel[i]['project']!='checkstyle' or source=='all' or
                (source=='omit_first_only' and panel[i]['date']!='2023-01-01') or
                (source=='omit_later_only' and panel[i]['date']=='2023-01-01')]
            if not y[sel].sum():continue
            vals={}
            for m,k in [('M2',5),('M3',8)]:
                test=np.vstack([X[ids,:k],np.zeros((1,k)),np.eye(k)])
                logit,prob=fit(X[sel,:k],y[sel],test)
                vals[m]=pilot.recall_ea(g,lambda r:prob[ix[id(r)]],TARGETS['D'])
                if m=='M3':
                    coef=logit[-k:]-logit[-k-1]
                    vals.update(count=coef[5],severity_unit=coef[6]/5,density=coef[7])
            rows.append(dict(project=p,date=t,source=source,positive=int(y[ids].sum()),train=len(sel),**vals))
    write(results/'source-folds.csv',rows)
    for source in sorted(set(r['source'] for r in rows)):
        part=[r for r in rows if r['source']==source]
        print(source,len(part),[round(aggregate(part,k)['macro'],3) for k in ('M2','M3')],np.median([r['severity_unit'] for r in part]))
if __name__=='__main__':main()

