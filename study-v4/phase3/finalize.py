"""Write a frozen input manifest and validate baseline cache and activity counts."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import *
from verify import verify

def main():
    assert len(set(s.split('/')[1] for s in slugs))==len(slugs)
    checks=[]
    inputs={}
    for slug in slugs:
        name=slug.split('/')[1]
        repo=repos/name
        path=dest/(name+'.json')
        if not path.exists():
            raise RuntimeError(f"Missing {path.name}. Run fetch.py and screen.py first.")
        r=json.loads(path.read_bytes())
        assert r['repo']==slug and git(repo,'rev-parse',pins.get(slug,'HEAD')).decode().strip()==r['head']
        assert git(repo,'remote','get-url','origin').decode().strip().lower()==('https://github.com/'+slug+'.git').lower()
        inputs[slug]=r['head']
        test=verify(r)
        checks.append(test)
        print(name,r['status'],test['match'],flush=True)
    aggregate()
    with (dest/'verification.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(checks[0]))
        w.writeheader()
        w.writerows(checks)
    assert all(t['match'] for t in checks)
    lock=root/'phase3/heads.json'
    if lock.exists():
        assert json.loads(lock.read_bytes())==inputs
    else:
        lock.write_text(json.dumps(inputs,indent=2))
    rows=list(csv.DictReader((dest/'screen.csv').open()))
    assert len(rows)==len(slugs)
    print(Counter(r['status'] for r in rows))
if __name__=='__main__':
    main()
