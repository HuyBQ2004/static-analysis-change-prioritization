from pathlib import Path
import sys,csv,re
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'phase3'))
from quarterly import *
def markers(code):
    return [len(re.findall(p,code)) for p in (rb'\bNOPMD\b',rb'@(?:java\.lang\.)?SuppressWarnings\b')]
tags=list(csv.DictReader((here/'endpoint-check.csv').open()))
for spec in specs:
    name=spec['repo'].split('/')[1]
    dat=load(out/(name+'.scan.gz'))
    rows=[r for r in tags if r['project']==name]
    unique=set()
    for r in rows:
        a,b=[dat['trees'][s][r['path']][:40] for s in dat['cuts'][r['date']]]
        r.update(before=a,after=b)
        unique.update([a,b])
    data=blobs(repos/name,sorted(unique))
    for r in rows:
        x,z=[data[r[s]] for s in ('before','after')]
        n,m=markers(x)
        v,w=markers(z)
        r.update(more_NOPMD=int(v>n),more_suppress=int(w>m),half_bytes=int(len(z)*2<=len(x)),flag=int(v>n or w>m or len(z)*2<=len(x)))
with (here/'tables/markers.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(tags[0]))
    w.writeheader()
    w.writerows(tags)
for v in (tags,[r for r in tags if int(r['single'])]):
    print(len(v),[sum(r[k] for r in v) for k in ('more_NOPMD','more_suppress','half_bytes','flag')])
