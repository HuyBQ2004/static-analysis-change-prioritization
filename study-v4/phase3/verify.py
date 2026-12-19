"""Cross-check the path-filtered log against first-parent changes without history simplification."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import *
def verify(row):
    repo=repos/row['repo'].split('/')[1]
    raw=git(repo,'log','--first-parent','--diff-merges=first-parent','--no-renames','--name-only','-z','--format=%x1e%ct%x00%P','--since-as-filter=2019-12-30',row['baseline'])
    q=Counter()
    merges=0
    for block in raw.split(b'\x1e')[1:]:
        ts,parents,*paths=block.split(b'\x00')
        d=datetime.fromtimestamp(int(ts),timezone.utc)
        if 2020<=d.year<=2022 and any(re.search(rb'(^|/)src/main/java/.+\.java$',p.lstrip(b'\n')) for p in paths):
            q[(d.year-2020)*4+(d.month-1)//3]+=1
            merges+=int(b' ' in parents)
    counts=' '.join(str(q[i]) for i in range(12))
    if row['candidates']!='':
        with gzip.open(dest/(repo.name+'.json.gz')) as f:
            data=json.load(f)
        assert data['commit']==row['baseline']
        assert set(data['warnings']).issubset(data['paths'])
        assert len(data['warnings'])==int(row['candidates'])
        assert sum(len(v) for v in data['warnings'].values())==int(row['warnings'])
    return dict(repo=row['repo'],quarters=counts,active=len(q),merges=merges,match=counts==row['quarters'])
if __name__=='__main__':
    rows=list(csv.DictReader((dest/'screen.csv').open()))
    with ThreadPoolExecutor(2) as pool:
        checked=list(pool.map(verify,rows))
    with (dest/'verification.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(checked[0]))
        w.writeheader()
        w.writerows(checked)
    print([x for x in checked if not x['match']],len(checked))
