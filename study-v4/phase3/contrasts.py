"""Exploratory paired contrasts on common project-dates after primary analysis."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from evaluate import *
from report import read
def main():
    rows=read('snapshots.csv')
    rng=np.random.default_rng(20261219)
    output=[]
    for metric in ['EA','FC']:
        by=defaultdict(dict)
        for r in rows:
            if r['metric']==metric:
                by[r['project'],r['date']][r['target']]=r
        for name,m,ref in [('D','RawCount','M2'),('D','RawCount','BAWP'),('D','RawCount','M2Count'),('D-A','M3','M2'),('D-C','M3','M2'),('D-A','M2Count','M2')]:
            projects=defaultdict(list)
            for (p,t),scores in by.items():
                if len(scores)!=4:continue
                def delta(target):
                    return 100*(float(scores[target][m])-float(scores[target][ref]))
                projects[p].append(delta('D')-(delta(name[-1]) if len(name)>1 else 0))
            vals=np.array([mean(a) for a in projects.values()])
            boot=rng.choice(vals,(10000,len(vals))).mean(axis=1)
            lo,hi=np.quantile(boot,[.025,.975])
            output.append(dict(metric=metric,outcome=name,method=m,reference=ref,projects=len(projects),
                snapshots=sum(map(len,projects.values())),delta_pp=vals.mean(),low=lo,high=hi))
    write('exploratory.csv',output)
if __name__=='__main__':main()
