"""Recheck the PMD endpoint against original Git hunks and alternative definitions."""
from pathlib import Path
import sys,csv
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'phase3'))
from panel import ranges
from quarterly import *
def annotate(spec):
    name=spec['repo'].split('/')[1]
    info=load(out/(name+'.scan.gz'))
    rows=load(out/(name+'.panel.gz'))['panel']
    by=defaultdict(list)
    for r in rows:by[r['date']].append(r)
    res=[]
    for d,group in by.items():
        a,b=info['cuts'][d]
        old,new=info['trees'][a],info['trees'][b]
        hunks=ranges(repos/name,a,b)
        for r in group:
            path=r['path']
            if r['outcome'] not in ('Y2','Y3_overlap') or r['deleted']:continue
            assert hunks[path]
            start=info['scores'][old[path]]
            after=Counter(w['rule'] for w in info['scores'][new[path]])
            before=Counter(w['rule'] for w in start)
            def reduced(pad):
                return {w['rule'] for w in start if before[w['rule']]>after[w['rule']] and
                       any(x<=w['endline']+pad and y>=w['beginline']-pad for x,y in hunks[path])}
            original=reduced(2)
            assert sorted(original)==r['reduced'] and bool(original)==r['y3_resolved']
            if original:
                exact=reduced(0)
                gone={k for k in original if after[k]==0}
                res.append(dict(project=name,date=d,path=path,zero=int(bool(exact)),absent=int(bool(gone)),
                           both=int(bool(exact & gone)),single=int(any(before[k]==1 for k in exact & gone))))
    assert len(res)==sum(r['y3_resolved'] for r in rows)
    print(name,len(res),flush=True)
    return res

if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:rows=sum(pool.map(annotate,specs),[])
    with (here/'endpoint-check.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print({k:sum(r[k] for r in rows) for k in ['zero','absent','both','single']})
