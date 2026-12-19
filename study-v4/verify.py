"""Verify archive integrity and recompute matched-quarter logistic contrasts."""
from pathlib import Path
import csv, gzip, hashlib, json
from statistics import mean
root=Path(__file__).resolve().parent
def check(ok,label):
    if not ok:raise SystemExit('FAIL '+label)
def read(name):
    with (root/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
manifest=(root/'SHA256SUMS').read_text().splitlines()
for line in manifest:
    digest,name=line.split('  ',1)
    check(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,name)
print('PASS',len(manifest),'file hashes')
panels=list((root/'results/quarterly').glob('*.panel.gz'))
n=0
quarters=set()
for p in panels:
    with gzip.open(p,'rt',encoding='utf8') as f:rows=json.load(f)['panel']
    quarters.update((r['project'],r['date']) for r in rows)
    n+=len(rows)
check((len(panels),n,len(quarters))==(17,49323,201),'panel dimensions')
print('PASS 17 projects, 201 quarters, 49323 file snapshots')
scores=[r for r in read('results/learners/scores.csv') if (r['learner'],r['metric'],r['budget'])==('LR','EA','10')]
def key(r):return r['project'],r['date']
common=set.intersection(*[{key(r) for r in scores if r['target']==t} for t in 'ABCD'])
projects={p for p,d in common}
check((len(common),len(projects))==(102,16),'common sample')
for t,expected in zip('ABCD',[0.94,0.73,-0.11,-3.32]):
    part=[r for r in scores if r['target']==t and key(r) in common]
    check(len(part)==102,t)
    if t=='D':check(sum(int(r['positive']) for r in part)==737,'D events')
    a,b=[100*mean(mean(float(r[m]) for r in part if r['project']==p) for p in projects) for m in ('M2','M3')]
    check(round(b-a,2)==expected,t+' contrast')
    print(f'PASS {t}  M2 {a:.2f}%  M3 {b:.2f}%  difference {b-a:+.2f} pp')
