from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fit_d import *
from collections import Counter
from statistics import mean
def read(path):
    with path.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def aggregate(rows,m):
    groups=defaultdict(list)
    for r in rows:groups[r['project']].append(r)
    def weighted(g):return np.average([float(r[m]) for r in g],weights=[int(r['positive']) for r in g])
    return dict(macro=100*mean(mean(float(r[m]) for r in g) for g in groups.values()),
        within=100*mean(float(weighted(g)) for g in groups.values()),micro=100*weighted(rows))
def main():
    panel,X,y,groups=dataset()
    previous=read(root/'results/learners/scores.csv')
    scores=[r for r in previous if r['budget']=='10']
    lookup={(r['project'],r['date'],r['target'],r['metric']):r for r in scores if r['learner']=='LR'}
    shared={(p,d) for p,d,n,m in lookup if n=='D'}
    rows=[]
    rng=np.random.default_rng(20261219)
    for (p,t),ids in sorted(groups.items()):
        g=[panel[i] for i in ids]
        size=np.array([r['bytes'] for r in g])
        # Expected performance of a random permutation with fractional credit.
        order=np.argsort(rng.random((1000,len(g))),axis=1)
        amounts=size[order]
        fraction=np.clip((size.sum()*.1-amounts.cumsum(axis=1)+amounts)/amounts,0,1)
        random_share=np.bincount(order.ravel(),weights=fraction.ravel(),minlength=len(g))/1000
        assert abs(random_share@size-.1*size.sum())<1e-5
        for target,pos in TARGETS.items():
            for metric in ['FC','EA']:
                old=lookup.get((p,t.isoformat(),target,metric))
                if not old:continue
                n=int(old['positive'])
                score=lambda fn:pilot.recall_fc(g,fn,pos) if metric=='FC' else pilot.recall_ea(g,lambda r:fn(r)*r['bytes'],pos)
                def val(key,divide):
                    if divide:
                        return pilot.recall_ea(g,lambda r:r[key],pos) if metric=='EA' else pilot.recall_fc(g,lambda r:r[key]/r['bytes'],pos)
                    return score(lambda r:r[key])
                row=dict(project=p,date=t.isoformat(),target=target,metric=metric,positive=n,
                    random=len(g)//10/len(g) if metric=='FC' else random_share@np.array(list(map(pos,g)))/n,
                    smallest=score(lambda r:-r['bytes']),recent=val('pastChanges',False),recent_byte=val('pastChanges',True),
                    count=val('debtCount',False),count_byte=val('debtCount',True))
                assert abs(row['count' if metric=='FC' else 'count_byte']-float(old['RawCount']))<1e-9
                rows.append(row)
    assert len(rows)==1134
    write(results/'baselines.csv',rows)
    summaries=[]
    intervals=[]
    for scope in ('eligible','common'):
        for metric in ('EA','FC'):
            for target in 'ABCD':
                def use(r):
                    return r['target']==target and r['metric']==metric and (scope=='eligible' or (r['project'],r['date']) in shared)
                for learner in ['simple','LR','RF','HGB']:
                    sub=[r for r in rows if use(r)] if learner=='simple' else [r for r in scores if use(r) and r['learner']==learner]
                    for method in (list(rows[0])[5:] if learner=='simple' else ['M2','M2Count','M3','Dynamic','BAWP']):
                        summaries.append(dict(scope=scope,target=target,metric=metric,learner=learner,method=method,
                            n=len(sub),positive=sum(int(r['positive']) for r in sub),**aggregate(sub,method)))
                    if learner=='LR' and metric=='EA':
                        pairs=defaultdict(list)
                        for r in sub:pairs[r['project']].append(100*(float(r['M3'])-float(r['M2'])))
                        a=np.array([mean(g) for g in pairs.values()])
                        boot=np.random.default_rng(20261219).choice(a,(100000,len(a))).mean(axis=1)
                        lo,hi=np.quantile(boot,[.025/4,1-.025/4])
                        intervals.append(dict(scope=scope,target=target,delta=a.mean(),low=lo,high=hi))
    write(results/'aggregation.csv',summaries)
    write(results/'multiplicity.csv',intervals)
    rules=Counter()
    files=Counter()
    for spec in specs:
        key=spec['repo'].split('/')[1]
        d=load(out/(key+'.scan.gz'))
        for r in load(out/(key+'.panel.gz'))['panel']:
            a=d['cuts'][r['date']][0]
            hits=d['scores'][d['trees'][a][r['path']]]
            assert len(hits)==r['debtCount'] and max(6-int(v['priority']) for v in hits)==r['severity']
            names=[v['rule'] for v in hits]
            rules.update(names)
            files.update(set(names))
    write(results/'rules.csv',[dict(rule=k,warnings=v,files=files[k],pct=100*files[k]/len(panel)) for k,v in rules.most_common()])
    write(results/'severity.csv',[dict(severity=k,files=v,pct=v*100/len(panel)) for k,v in sorted(Counter(r['severity'] for r in panel).items())])
    print('verified',len(rows),'rules',len(rules))
if __name__=='__main__':main()
